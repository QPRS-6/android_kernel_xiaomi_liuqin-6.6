#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Opt-in probe logs must not change the actual UFS initialization/cleanup.

Run the production helpers against native mocks under ASan/UBSan. No clocks,
registers, firmware commands, partitions or device operations are performed.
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
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#define module_param_named(name, variable, type, mode) _Static_assert((mode) == 0400, "read-only opt-in")
#define MODULE_PARM_DESC(name, description)
#define dev_err(...) ((void)0)
#define dev_warn(...) ((void)0)
#define pr_err(...) ((void)0)
struct device { int unused; };
static char messages[8192];
static void dev_info(struct device *dev, const char *format, ...)
{
    assert(dev);
    size_t offset = strlen(messages);
    va_list args;
    va_start(args, format);
    vsnprintf(messages + offset, sizeof(messages) - offset, format, args);
    va_end(args);
}
#define REF_CLK_FREQ_INVAL (-1)
struct blk_crypto_profile { int unused; };
struct blk_crypto_key { int unused; };
struct ufs_qcom_host { bool reset_in_progress; void *ice; };
struct ufs_hba {
    struct device *dev;
    int dev_ref_clk_freq;
    bool is_powered;
    struct blk_crypto_profile crypto_profile;
    struct ufs_qcom_host *variant;
    unsigned int ufshcd_state;
};
#define container_of(ptr, type, field) ((type *)((char *)(ptr) - offsetof(type, field)))
static int calls[32], num_calls, fail_step, scm_error;
static unsigned int seen_slot;
static int step(int id)
{
    assert(num_calls < 32);
    calls[num_calls++] = id;
    return id == fail_step ? -EIO : 0;
}
static int ufshcd_init_hba_vreg(struct ufs_hba *hba) { (void)hba; return step(1); }
static int ufshcd_setup_hba_vreg(struct ufs_hba *hba, bool on) { (void)hba; return step(on ? 2 : 102); }
static int ufshcd_init_clocks(struct ufs_hba *hba) { (void)hba; return step(3); }
static int ufshcd_parse_ref_clk_property(struct ufs_hba *hba) { (void)hba; step(9); return 19200000; }
static int ufshcd_setup_clocks(struct ufs_hba *hba, bool on) { (void)hba; return step(on ? 4 : 104); }
static int ufshcd_init_vreg(struct ufs_hba *hba) { (void)hba; return step(5); }
static int ufshcd_setup_vreg(struct ufs_hba *hba, bool on) { (void)hba; return step(on ? 6 : 106); }
static int ufshcd_variant_hba_init(struct ufs_hba *hba) { (void)hba; return step(7); }
static void ufs_debugfs_hba_init(struct ufs_hba *hba) { (void)hba; step(8); }
static struct ufs_qcom_host *ufshcd_get_variant(struct ufs_hba *hba) { return hba->variant; }
static void ufshcd_hold(struct ufs_hba *hba) { (void)hba; step(21); }
static void ufshcd_release(struct ufs_hba *hba) { (void)hba; step(23); }
static int qcom_ice_evict_key(void *ice, unsigned int slot)
{ assert(ice); seen_slot = slot; step(22); return scm_error; }
"""

CASES = r"""
static void reset(void)
{
    messages[0] = 0;
    num_calls = 0;
    seen_slot = 0;
    memset(calls, 0, sizeof(calls));
}
static void compare_init(bool traced)
{
    struct device dev = {0};
    struct ufs_hba original = { .dev = &dev, .dev_ref_clk_freq = REF_CLK_FREQ_INVAL };
    struct ufs_hba logged = original;
    int expected_calls[32], expected_count;
    reset();
    int expected = plain_hba_init(&original);
    memcpy(expected_calls, calls, sizeof(calls)); expected_count = num_calls;
    reset(); liuqin_probe_trace = traced;
    int ret = ufshcd_hba_init(&logged);
    assert(ret == expected && num_calls == expected_count);
    assert(!memcmp(calls, expected_calls, sizeof(calls)));
    assert(logged.is_powered == original.is_powered);
    assert(logged.dev_ref_clk_freq == original.dev_ref_clk_freq);
    if (!traced) assert(!strstr(messages, "liuqin-init-trace"));
    else {
        assert(strstr(messages, "enter hba-regulator\n"));
        assert(strstr(messages, "return hba-regulator errno="));
        if (!fail_step) assert(strstr(messages, "return variant errno=0\n"));
    }
}
static void compare_clear(bool traced, bool init_clear, bool reset_active)
{
    struct device dev = {0};
    struct ufs_qcom_host host = { .reset_in_progress = reset_active, .ice = &dev };
    struct ufs_hba hba = { .dev = &dev, .variant = &host };
    struct blk_crypto_key key = {0};
    const struct blk_crypto_key *request = init_clear ? NULL : &key;
    int expected_calls[32], expected_count;
    reset();
    int expected = plain_keyslot_evict(&hba.crypto_profile, request, 3);
    memcpy(expected_calls, calls, sizeof(calls)); expected_count = num_calls;
    reset(); liuqin_probe_trace = traced;
    int ret = ufshcd_qti_crypto_keyslot_evict(&hba.crypto_profile, request, 3);
    assert(ret == expected && num_calls == expected_count);
    assert(!memcmp(calls, expected_calls, sizeof(calls)));
    if (!reset_active) assert(seen_slot == 3);
    if (traced && init_clear && !reset_active) {
        assert(strstr(messages, "enter clear-slot=3\n"));
        assert(strstr(messages, "enter clear-slot-ice=3\n"));
        assert(strstr(messages, "return clear-slot-ice=3 errno="));
        assert(strstr(messages, "return clear-slot=3 errno="));
    } else assert(!strstr(messages, "liuqin-init-trace"));
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    assert(!liuqin_probe_trace); /* default must be off */
    if (!strcmp(argv[1], "default-off")) {
        for (int i = 0; i <= 7; i++) { fail_step = i; compare_init(false); }
    } else if (!strcmp(argv[1], "enabled-init")) {
        for (int i = 0; i <= 7; i++) { fail_step = i; compare_init(true); }
    } else if (!strcmp(argv[1], "clear-semantics")) {
        for (int enable = 0; enable < 2; enable++)
            for (int initial = 0; initial < 2; initial++)
                for (int active = 0; active < 2; active++) {
                    scm_error = 0; compare_clear(enable, initial, active);
                    scm_error = -EOPNOTSUPP; compare_clear(enable, initial, active);
                }
    } else if (!strcmp(argv[1], "void-return")) {
        struct device dev = {0};
        liuqin_probe_trace = true;
        liuqin_probe_return_void(&dev, "reset");
        assert(strstr(messages, "return reset (void; no status)"));
        assert(!strstr(messages, "errno=0"));
    } else if (!strcmp(argv[1], "bool-return")) {
        struct device dev = {0};
        liuqin_probe_trace = true;
        liuqin_probe_return_bool(&dev, "query", false);
        assert(strstr(messages, "return query supported=0"));
        assert(!strstr(messages, "errno="));
    } else assert(!"unknown case");
    puts("ok");
    return 0;
}
"""


def without_checkpoints(body):
    body = re.sub(r"^\s*liuqin_probe_(?:enter|return|return_void)\([^\n]+;\n", "", body, flags=re.M)
    body = re.sub(r"\tif \(!key && liuqin_probe_trace\)\n\t\tdev_info\([\s\S]*?;\n", "", body)
    return body


class UfsProbeTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-probe-trace-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        header = (KERNEL / "include/linux/liuqin_probe_trace.h").read_text()
        header = re.sub(r"^#include [^\n]+\n", "", header, flags=re.M)
        core = (KERNEL / "drivers/ufs/core/ufshcd.c").read_text()
        crypto = (KERNEL / "drivers/ufs/host/ufshcd-crypto-qti.c").read_text()
        hba = function_source(core, "static int ufshcd_hba_init(")
        clear = function_source(crypto, "static int ufshcd_qti_crypto_keyslot_evict(")
        baseline_hba = without_checkpoints(hba).replace("ufshcd_hba_init(", "plain_hba_init(", 1)
        baseline_clear = without_checkpoints(clear).replace("ufshcd_qti_crypto_keyslot_evict(", "plain_keyslot_evict(", 1)
        path = Path(cls.tmp.name) / "trace.c"
        path.write_text(SHIM + header + baseline_hba + hba + baseline_clear + clear + CASES)
        cls.binary = Path(cls.tmp.name) / "trace"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("production probe helpers failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_default_off_preserves_hba_initialization_and_cleanup(self): self.check("default-off")
    def test_enabled_checkpoints_preserve_all_hba_errno_and_cleanup_paths(self): self.check("enabled-init")
    def test_slot_clear_diagnostics_do_not_change_scm_requests_or_errno(self): self.check("clear-semantics")
    def test_void_return_logs_do_not_claim_a_success_errno(self): self.check("void-return")
    def test_boolean_query_logs_do_not_invent_firmware_errno(self): self.check("bool-return")


if __name__ == "__main__":
    unittest.main()
