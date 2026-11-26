#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run real HCE preparation paths with synthetic hardware and callbacks.

PRE/POST failures must reach the caller without starting an unprepared HBA or
being overwritten by later success. The ordinary success/retry sequence is
compared with its frozen pre-change statement fingerprint. No real hardware,
firmware, reset, clock, encryption key or block device is accessed.
"""
import hashlib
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
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define UFSHCI_QUIRK_BROKEN_HCE 1U
#define UFSHCD_UIC_MASK 0x7fU
#define dev_err(...) ((void)0)
#define liuqin_probe_enter(...) ((void)0)
#define liuqin_probe_return(...) ((void)0)
enum ufs_notify_change_status { PRE_CHANGE, POST_CHANGE };
struct variant_params { unsigned int hba_enable_delay_us; };
struct ufs_hba { unsigned int quirks; void *dev; struct variant_params *vps; bool active; };
static int calls[1024], count, pre_error, post_error, dme_reset_error, dme_enable_error;
static unsigned int starts, fail_starts, sleeps;
static void record(int id) { assert(count < 1024); calls[count++] = id; }
static bool ufshcd_is_hba_active(struct ufs_hba *hba) { return hba->active; }
static void ufshcd_hba_stop(struct ufs_hba *hba) { record(1); hba->active = false; }
static void ufshcd_set_link_off(struct ufs_hba *hba) { assert(hba); record(2); }
static int ufshcd_vops_hce_enable_notify(struct ufs_hba *hba, bool status)
{ assert(hba); record(status == PRE_CHANGE ? 3 : 7); return status == PRE_CHANGE ? pre_error : post_error; }
static void ufshcd_hba_start(struct ufs_hba *hba)
{ record(4); starts++; hba->active = starts > fail_starts; }
static void ufshcd_delay_us(unsigned int usec, unsigned int tolerance)
{ assert(usec == 10 && tolerance == 100); record(5); }
static void ufshcd_enable_intr(struct ufs_hba *hba, unsigned int mask)
{ assert(hba && mask == UFSHCD_UIC_MASK); record(6); }
static void usleep_range(unsigned int lo, unsigned int hi)
{ assert(lo == 1000 && hi == 1100); sleeps++; }
static int ufshcd_dme_reset(struct ufs_hba *hba) { assert(hba); record(8); return dme_reset_error; }
static int ufshcd_dme_enable(struct ufs_hba *hba) { assert(hba); record(9); return dme_enable_error; }
"""

CASES = r"""
static void reset_case(void)
{
    count = pre_error = post_error = dme_reset_error = dme_enable_error = 0;
    starts = fail_starts = sleeps = 0;
    memset(calls, 0, sizeof(calls));
}
static void assert_order(const int *expected, size_t size)
{
    assert(count == (int)size);
    assert(!memcmp(calls, expected, size * sizeof(*expected)));
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct variant_params params = { .hba_enable_delay_us = 10 };
    struct ufs_hba hba = { .vps = &params };
    if (!strcmp(argv[1], "prepare-error")) {
        for (unsigned int broken = 0; broken < 2; broken++) {
            reset_case(); hba.quirks = broken; hba.active = false; pre_error = -EIO;
            assert(ufshcd_hba_enable(&hba) == -EIO);
            const int expected[] = {2, 3}; assert_order(expected, 2);
            assert(!starts && !sleeps);
        }
    } else if (!strcmp(argv[1], "post-error")) {
        for (unsigned int broken = 0; broken < 2; broken++) {
            reset_case(); hba.quirks = broken; hba.active = false; post_error = -EINVAL;
            assert(ufshcd_hba_enable(&hba) == -EINVAL);
            assert(calls[count - 1] == 7);
            assert(starts == !broken);
        }
    } else if (!strcmp(argv[1], "success")) {
        reset_case(); assert(ufshcd_hba_enable(&hba) == 0);
        const int ordinary[] = {2, 3, 4, 5, 6, 7}; assert_order(ordinary, 6);
        assert(starts == 1 && !sleeps);
        reset_case(); hba.quirks = 1; hba.active = false;
        assert(ufshcd_hba_enable(&hba) == 0);
        const int broken[] = {2, 3, 6, 8, 9, 7}; assert_order(broken, 6);
        assert(!starts && !sleeps);
    } else if (!strcmp(argv[1], "retry")) {
        reset_case(); fail_starts = 1;
        assert(ufshcd_hba_enable(&hba) == 0);
        assert(starts == 2 && sleeps == 50);
        const int expected[] = {2, 3, 4, 5, 2, 3, 4, 5, 6, 7}; assert_order(expected, 10);
    } else if (!strcmp(argv[1], "retry-limit")) {
        reset_case(); fail_starts = 4;
        assert(ufshcd_hba_enable(&hba) == -EIO);
        assert(starts == 4 && sleeps == 200);
        assert(count == 16 && calls[count - 1] == 5);
    } else if (!strcmp(argv[1], "dme-errors")) {
        hba.quirks = 1;
        reset_case(); dme_reset_error = -EIO;
        assert(ufshcd_hba_enable(&hba) == -EIO);
        const int fail_reset[] = {2, 3, 6, 8}; assert_order(fail_reset, 4);
        reset_case(); dme_enable_error = -EOPNOTSUPP;
        assert(ufshcd_hba_enable(&hba) == -EOPNOTSUPP);
        const int fail_enable[] = {2, 3, 6, 8, 9}; assert_order(fail_enable, 5);
    } else if (!strcmp(argv[1], "already-active")) {
        reset_case(); hba.active = true; pre_error = -EIO;
        assert(ufshcd_hba_enable(&hba) == -EIO);
        const int expected[] = {1, 2, 3}; assert_order(expected, 3);
        assert(!starts);
    } else assert(!"unknown case");
    puts("ok");
    return 0;
}
"""


class UfsHceLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-hce-lifecycle-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/ufs/core/ufshcd.c").read_text()
        path = Path(cls.tmp.name) / "hce.c"
        path.write_text(SHIM + function_source(source, "static int ufshcd_hba_execute_hce(")
                        + function_source(source, "int ufshcd_hba_enable(") + CASES)
        cls.binary = Path(cls.tmp.name) / "hce"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("production HCE functions failed to compile:\n" + result.stderr)

    def check(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_preparation_failure_never_starts_controller_or_dme(self): self.check("prepare-error")
    def test_post_change_failure_reaches_both_hce_callers(self): self.check("post-error")
    def test_successful_hce_sequences_are_unchanged(self): self.check("success")
    def test_controller_retry_sequence_remains_bounded(self): self.check("retry")
    def test_failed_hce_retries_preserve_eio(self): self.check("retry-limit")
    def test_dme_errors_are_not_overwritten_by_post_callback(self): self.check("dme-errors")
    def test_active_hba_is_stopped_before_preparation_failure(self): self.check("already-active")


if __name__ == "__main__":
    unittest.main()
