#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""SCM capability checks must cover the commands the QTI profile actually uses.

Run the production predicate against a synthetic command table. No SMC,
firmware query, encryption key or device is accessed by these host tests.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]
SHIM = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#define IS_ENABLED(value) (value)
struct scm { void *dev; };
static struct scm instance;
static struct scm *__scm = &instance;
static unsigned int available, queried;
static bool __qcom_scm_is_call_available(void *dev, unsigned int service, unsigned int command)
{
    assert(dev == instance.dev && service == QCOM_SCM_SVC_ES);
    assert(command >= 3 && command <= 7);
    queried |= 1U << command;
    return !!(available & (1U << command));
}
"""
CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    available = strtoul(argv[1], NULL, 0);
    const unsigned int old = (1U << 3) | (1U << 4);
    const unsigned int qti = (1U << 5) | (1U << 6) | (1U << 7);
    const unsigned int required = old |
        ((CONFIG_SCSI_UFS_CRYPTO_QTI || CONFIG_MMC_CRYPTO_QTI) ? qti : 0);
    assert(qcom_scm_ice_available() == ((available & required) == required));
    assert(!(queried & ~required));
    if ((available & required) == required) assert(queried == required);
    puts("ok");
    return 0;
}
"""


class ScmIceCapabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-scm-caps-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        header = (KERNEL / "drivers/firmware/qcom_scm.h").read_text()
        constants = ("QCOM_SCM_SVC_ES", "QCOM_SCM_ES_INVALIDATE_ICE_KEY",
                     "QCOM_SCM_ES_CONFIG_SET_ICE_KEY", "QCOM_SCM_ES_CONFIG_SET_ICE_KEY_V2",
                     "QCOM_SCM_ES_CLEAR_ICE_KEY", "QCOM_SCM_ES_DERIVE_RAW_SECRET")
        defines = "".join(re.search(r"^#define " + name + r"\s+[^\n]+\n", header, re.M).group(0)
                          for name in constants)
        source = (KERNEL / "drivers/firmware/qcom_scm.c").read_text()
        path = Path(cls.tmp.name) / "availability.c"
        path.write_text(defines + SHIM + function_source(source, "bool qcom_scm_ice_available(") + CASES)
        cls.binaries = {}
        for ufs, mmc in ((0, 0), (1, 0), (0, 1), (1, 1)):
            binary = Path(cls.tmp.name) / f"caps-{ufs}-{mmc}"
            command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
                "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                f"-DCONFIG_SCSI_UFS_CRYPTO_QTI={ufs}", f"-DCONFIG_MMC_CRYPTO_QTI={mmc}",
                str(path), "-o", str(binary)]
            result = subprocess.run(command, capture_output=True, text=True, timeout=30)
            if result.returncode:
                raise AssertionError("production SCM predicate failed to compile:\n" + result.stderr)
            cls.binaries[ufs, mmc] = binary

    def check(self, config, available):
        result = subprocess.run([str(self.binaries[config]), str(available)],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_legacy_only_configuration_needs_only_its_two_commands(self):
        self.check((0, 0), (1 << 3) | (1 << 4))

    def test_qti_configurations_require_program_clear_and_derive_interfaces(self):
        for config in ((1, 0), (0, 1), (1, 1)):
            for command in (5, 6, 7):
                with self.subTest(config=config, missing=command):
                    self.check(config, 0xf8 & ~(1 << command))

    def test_each_possible_command_table_is_checked_for_all_configurations(self):
        for config in self.binaries:
            for available in range(32):
                with self.subTest(config=config, available=available):
                    self.check(config, available << 3)

    def test_supported_qti_firmware_keeps_all_available_operations(self):
        for config in ((1, 0), (0, 1), (1, 1)):
            self.check(config, 0xf8)


if __name__ == "__main__":
    unittest.main()
