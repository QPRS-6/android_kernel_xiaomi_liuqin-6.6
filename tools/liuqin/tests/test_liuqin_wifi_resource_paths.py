#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Production resource-name selection; RAM compiler fixture, no device writes."""
import hashlib
from pathlib import Path
import unittest

from qseecom_test_support import KERNEL, NativeTest, without_includes

WLAN = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/wlan/qcacld-3.0"
HEADER = WLAN / "core/hdd/inc/wlan_hdd_misc.h"
PROVENANCE = {}

class WifiResourcePathTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = HEADER.read_bytes()
        header = without_includes(raw.decode())
        # Compile the literal shipped macro algorithm; no kernel runtime or
        # filesystem shim can manufacture configuration/MAC bytes in this test.
        body = r'''
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#define MSM_PLATFORM 1
#define DYNAMIC_SINGLE_CHIP "qca6490"
''' + header + r'''
int main(int argc, char **argv) {
    assert(argc==2);
    assert(!strcmp(WLAN_INI_FILE,"wlan/qca_cld/qca6490/WCNSS_qcom_cfg.ini"));
    assert(!strcmp(WLAN_MAC_FILE,"wlan/qca_cld/qca6490/wlan_mac.bin"));
    assert(strstr(WLAN_INI_FILE,"qca6750")==NULL);
    puts("ok");return 0;
}
'''
        cls.compile(body, "wifi-resource-path-production-", extra_flags=("-fno-pie", "-no-pie"))
        PROVENANCE[cls.__name__] = {"source_sha256": {str(HEADER): hashlib.sha256(raw).hexdigest()},
                                  "production_header_compiled": True, "device_operations": False,
                                  "factory_mac_or_ini_changed": False}

    def test_qca6490_exact_ini_and_factory_mac_names(self):
        self.check("qca6490")

    def test_native_makefile_uses_matching_single_chip_selector(self):
        text = (WLAN / "Makefile").read_text()
        self.assertIn("DYNAMIC_SINGLE_CHIP=$(LOCAL_DEV_NAME)", text)
        self.assertIn("WLAN_PROFILE=$(LOCAL_DEV_NAME)", text)
        kbuild = (WLAN / "Kbuild").read_text()
        self.assertIn('ccflags-y += -DDYNAMIC_SINGLE_CHIP=\\"$(DYNAMIC_SINGLE_CHIP)\\"', kbuild)
        build = KERNEL / "dist/host-v56-wifi-review-20261125-01/build-radio.py"
        self.assertIn('"DYNAMIC_SINGLE_CHIP=qca6490"', build.read_text())
        self.assertIn('"WLAN_PROFILE=qca6490"', build.read_text())

if __name__ == "__main__":
    unittest.main()
