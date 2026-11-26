#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Run the production QMP sequence decoder/writer with fake MMIO and delays."""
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
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t resource_size_t;
#define U32_MAX UINT32_MAX
#define IS_ALIGNED(v, n) (!((v) % (n)))
#define dev_err(...) ((void)0)
struct device { int unused; };
struct usb_phy { struct device *dev; };
struct qmp_reg_val { u32 offset, val, delay; };
struct msm_ssphy_qmp {
    struct usb_phy phy;
    void *base;
    resource_size_t base_size;
    struct qmp_reg_val *qmp_phy_init_seq;
    int init_seq_len;
};
static unsigned char *mmio;
static unsigned writes, delays;
static unsigned long last_delay;
static void writel_relaxed(u32 value, void *address)
{
    assert(address >= (void *)mmio && (char *)address <= (char *)mmio + 0x2000 - 4);
    assert(!((uintptr_t)address % 4));
    *(u32 *)address = value;
    writes++;
}
static void usleep_range(unsigned long min, unsigned long max)
{
    assert(max > min && max - min == 10);
    last_delay = min;
    delays++;
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct qmp_reg_val output[16] = { 0 };
    unsigned count = 999;
    mmio = calloc(1, 0x2000);
    assert(mmio);
    struct msm_ssphy_qmp phy = { .base = mmio, .base_size = 0x2000,
                                 .qmp_phy_init_seq = output };
    if (!strcmp(argv[1], "pairs")) {
        u32 raw[] = {0x1000, 0x55, 0x1004, 0x0e};
        assert(!qmp_decode_init_seq(raw, 4, 0x2000, output, &count));
        assert(count == 2 && output[1].offset == 0x1004 && output[1].val == 0x0e);
        assert(!output[0].delay && !output[1].delay);
    } else if (!strcmp(argv[1], "legacy_triples")) {
        u32 raw[] = {0x1000, 0x55, 5, 0x1004, 0x0e, 0, U32_MAX, U32_MAX, 0};
        assert(!qmp_decode_init_seq(raw, 9, 0x2000, output, &count));
        assert(count == 2 && output[1].offset == 0x1004 && output[0].delay == 5);
        phy.init_seq_len = count;
        assert(!configure_phy_regs(&phy));
        assert(writes == 2 && delays == 1 && last_delay == 5);
        assert(*(u32 *)(mmio + 0x1000) == 0x55 && *(u32 *)(mmio + 0x1004) == 0x0e);
    } else if (!strcmp(argv[1], "ambiguous")) {
        u32 raw[] = {0, 4, 0, U32_MAX, U32_MAX, 0};
        assert(qmp_decode_init_seq(raw, 6, 0x2000, output, &count) == -EINVAL);
        assert(count == 999 && !writes);
    } else if (!strcmp(argv[1], "bounds")) {
        u32 good[] = {0x1ffc, 1};
        u32 bad[] = {0x2000, 1};
        assert(!qmp_decode_init_seq(good, 2, 0x2000, output, &count));
        assert(qmp_decode_init_seq(bad, 2, 0x2000, output, &count) == -EINVAL);
    } else if (!strcmp(argv[1], "unaligned")) {
        u32 raw[] = {0x0e, 1};
        assert(qmp_decode_init_seq(raw, 2, 0x2000, output, &count) == -EINVAL);
    } else if (!strcmp(argv[1], "truncated")) {
        u32 raw[] = {0x1000, 0x55, 0x1004};
        assert(qmp_decode_init_seq(raw, 3, 0x2000, output, &count) == -EINVAL);
        assert(qmp_decode_init_seq(raw, 1, 0x2000, output, &count) == -EINVAL);
    } else if (!strcmp(argv[1], "terminator_not_written")) {
        u32 raw[] = {0x1000, 0x55, U32_MAX, U32_MAX};
        assert(!qmp_decode_init_seq(raw, 4, 0x2000, output, &count));
        assert(count == 1);
        phy.init_seq_len = count;
        assert(!configure_phy_regs(&phy) && writes == 1);
    } else if (!strcmp(argv[1], "no_partial_writes")) {
        output[0] = (struct qmp_reg_val){0x1000, 0x55, 0};
        output[1] = (struct qmp_reg_val){0x0e, 1, 0};
        phy.init_seq_len = 2;
        assert(configure_phy_regs(&phy) == -EINVAL && !writes);
    } else if (!strcmp(argv[1], "no_mapping")) {
        output[0] = (struct qmp_reg_val){0x1000, 0x55, 0};
        phy.init_seq_len = 1;
        phy.base = NULL;
        assert(configure_phy_regs(&phy) == -EINVAL && !writes);
    } else if (!strcmp(argv[1], "decode_input")) {
        unsigned cells;
        assert(scanf("%u", &cells) == 1 && cells < 100000);
        u32 *raw = calloc(cells, sizeof(*raw));
        struct qmp_reg_val *seq = calloc(cells / 2 + 1, sizeof(*seq));
        assert(raw && seq);
        for (unsigned i = 0; i < cells; i++) assert(scanf("%u", &raw[i]) == 1);
        assert(!qmp_decode_init_seq(raw, cells, 0x2000, seq, &count));
        for (unsigned i = 0; i < count; i++)
            printf("%u %u %u\n", seq[i].offset, seq[i].val, seq[i].delay);
        free(raw); free(seq);
    } else { assert(!"unknown case"); }
    free(mmio);
    return 0;
}
"""


class QmpSequenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-qmp-seq-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/usb/phy/phy-msm-ssusb-qmp.c").read_text()
        body = "".join(function_source(source, name) for name in (
            "static bool qmp_reg_offset_valid(", "static bool qmp_init_seq_valid(",
            "static int qmp_decode_init_seq(", "static int configure_phy_regs("))
        path = Path(cls.tmp.name) / "qmp.c"
        path.write_text(SHIM + body + CASES)
        cls.binary = Path(cls.tmp.name) / "qmp-test"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                                ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                                 "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                                 str(path), "-o", str(cls.binary)],
                                capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_actual_overlay_and_base_sequences(self):
        paths = [KERNEL / "dist/bringup-init-20261118/merged.validation-only.dtb",
                 KERNEL / "dist/bringup-rpmh-id-20261119/platform.dtb"]
        if not all(path.is_file() for path in paths):
            self.skipTest("local stock/merged DTB reference not available")
        for path, stride in zip(paths, (3, 2)):
            with self.subTest(dtb=str(path)):
                result = subprocess.run(["fdtget", "-t", "x", str(path), "/soc/ssphy@88e8000",
                                         "qcom,qmp-phy-init-seq"], capture_output=True, text=True, check=True)
                raw = [int(word, 16) for word in result.stdout.split()]
                expected = []
                for i in range(0, len(raw), stride):
                    if raw[i] == 0xffffffff:
                        break
                    expected.append((raw[i], raw[i + 1], raw[i + 2] if stride == 3 else 0))
                result = subprocess.run([str(self.binary), "decode_input"],
                                        input=str(len(raw)) + "\n" + " ".join(map(str, raw)),
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([tuple(map(int, line.split())) for line in result.stdout.splitlines()], expected)


def case_test(case):
    def test(self):
        self.check_case(case)
    return test


for _case in ("pairs", "legacy_triples", "ambiguous", "bounds", "unaligned", "truncated",
              "terminator_not_written", "no_partial_writes", "no_mapping"):
    setattr(QmpSequenceTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
