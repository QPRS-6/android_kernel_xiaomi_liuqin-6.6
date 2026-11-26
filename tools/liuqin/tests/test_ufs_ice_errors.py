#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""An ICE enable/resume failure must propagate, never downgrade a live profile.

Production UFS wrappers and PRE_CHANGE notification run with synthetic calls.
There is no UFS, PHY, clock, hardware reset or real device action in this test.
"""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from test_geni_binding import function_source

KERNEL = Path(__file__).resolve().parents[3]
SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define UFSHCD_CAP_CRYPTO 0x200U
#define dev_warn(...) ((void)0)
#define dev_err(...) ((void)0)
#define liuqin_probe_enter(...) ((void)0)
#define liuqin_probe_return(...) ((void)0)
#define liuqin_probe_return_void(...) ((void)0)
#define trace_ufs_qcom_hce_enable_notify(...) ((void)0)
#define dev_name(...) "fake"
struct ufs_qcom_host;
struct ufs_hba { unsigned int caps; void *dev; struct ufs_qcom_host *variant; };
struct ufs_qcom_host { struct ufs_hba *hba; void *ice; bool dbg_en; };
enum ufs_notify_change_status { PRE_CHANGE, POST_CHANGE };
static int ice_error, lane_error, power_error, ice_calls, lane_calls, power_calls;
static int qcom_ice_enable(void *ice) { assert(ice); ice_calls++; return ice_error; }
static int qcom_ice_resume(void *ice) { assert(ice); ice_calls++; return ice_error; }
static struct ufs_qcom_host *ufshcd_get_variant(struct ufs_hba *hba) { return hba->variant; }
static void ufs_qcom_force_mem_config(struct ufs_hba *hba) { assert(hba); }
static int ufs_qcom_power_up_sequence(struct ufs_hba *hba) { assert(hba); power_calls++; return power_error; }
static int ufs_qcom_enable_lane_clks(struct ufs_qcom_host *host) { assert(host); lane_calls++; return lane_error; }
static int ufs_qcom_config_shared_ice(struct ufs_qcom_host *host) { assert(host); return 0; }
static int ufs_qcom_check_hibern8(struct ufs_hba *hba) { assert(hba); return 0; }
static void ufs_qcom_enable_hw_clk_gating(struct ufs_hba *hba) { assert(hba); }
static void ufs_qcom_log_str(struct ufs_qcom_host *host, const char *fmt, ...) { assert(host && fmt); }
"""
CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct ufs_hba hba = { .caps = UFSHCD_CAP_CRYPTO };
    struct ufs_qcom_host host = { .hba = &hba, .ice = &hba };
    hba.variant = &host;
    if (!strcmp(argv[1], "enable-error")) {
        ice_error = -EIO;
        assert(ufs_qcom_ice_enable(&host) == -EIO && ice_calls == 1);
        assert(hba.caps == UFSHCD_CAP_CRYPTO);
    } else if (!strcmp(argv[1], "resume-error")) {
        ice_error = -ETIMEDOUT;
        assert(ufs_qcom_ice_resume(&host) == -ETIMEDOUT && ice_calls == 1);
        assert(hba.caps == UFSHCD_CAP_CRYPTO);
    } else if (!strcmp(argv[1], "disabled")) {
        hba.caps = 0;
        assert(ufs_qcom_ice_enable(&host) == 0 && ufs_qcom_ice_resume(&host) == 0);
        assert(!ice_calls);
    } else if (!strcmp(argv[1], "hce-ice-error")) {
        ice_error = -EIO;
        assert(ufs_qcom_hce_enable_notify(&hba, PRE_CHANGE) == -EIO);
        assert(ice_calls == 1 && lane_calls == 1 && power_calls == 1);
        assert(hba.caps == UFSHCD_CAP_CRYPTO);
    } else if (!strcmp(argv[1], "hce-lane-error")) {
        lane_error = -EINVAL;
        assert(ufs_qcom_hce_enable_notify(&hba, PRE_CHANGE) == -EINVAL);
        assert(!ice_calls && lane_calls == 1);
    } else if (!strcmp(argv[1], "hce-power-error")) {
        power_error = -EIO;
        assert(ufs_qcom_hce_enable_notify(&hba, PRE_CHANGE) == -EIO);
        assert(power_calls == 1 && !lane_calls && !ice_calls);
    } else if (!strcmp(argv[1], "success")) {
        assert(ufs_qcom_hce_enable_notify(&hba, PRE_CHANGE) == 0);
        assert(ice_calls == 1 && lane_calls == 1);
    } else assert(!"unknown case");
    puts("ok");
    return 0;
}
"""


class UfsIceErrorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-ufs-ice-errno-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/ufs/host/ufs-qcom.c").read_text()
        functions = ("static inline int ufs_qcom_ice_enable(",
                     "static inline int ufs_qcom_ice_resume(",
                     "static int ufs_qcom_hce_enable_notify(")
        path = Path(cls.tmp.name) / "ice-errors.c"
        path.write_text(SHIM + "\n".join(function_source(source, name) for name in functions) + CASES)
        cls.binary = Path(cls.tmp.name) / "ice-errors"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer", str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("production UFS ICE wrappers failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_enable_errno_is_preserved_without_revoking_crypto(self): self.check("enable-error")
    def test_resume_errno_is_preserved_without_revoking_crypto(self): self.check("resume-error")
    def test_disabled_crypto_does_not_call_ice(self): self.check("disabled")
    def test_hce_enable_propagates_ice_failure(self): self.check("hce-ice-error")
    def test_hce_lane_failure_is_not_overwritten_by_ice(self): self.check("hce-lane-error")
    def test_hce_power_failure_stops_before_lane_clocks_or_ice(self): self.check("hce-power-error")
    def test_successful_hce_sequence_is_preserved(self): self.check("success")

    def test_variant_resume_checks_ice_before_enabling_lane_clocks(self):
        source = (KERNEL / "drivers/ufs/host/ufs-qcom.c").read_text()
        body = function_source(source, "static int ufs_qcom_resume(")
        self.assertIn("err = ufs_qcom_ice_resume(host);\n\tif (err)\n\t\treturn err;", body)
        self.assertLess(body.index("err = ufs_qcom_ice_resume(host);"),
                        body.index("err = ufs_qcom_enable_lane_clks(host);"))


if __name__ == "__main__":
    unittest.main()
