#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Compile the real RPMh ID translator/table; do not access clock hardware."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]

SHIM = r"""
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define pr_err(...) ((void)0)
struct device_node { const char *compatible; };
struct of_phandle_args { struct device_node *np; unsigned args[1]; };
struct clk_hw { const char *name; };
struct holder { struct clk_hw hw; };
struct clk_rpmh_desc { struct clk_hw **clks; unsigned num_clks; };
static bool of_device_is_compatible(struct device_node *n, const char *s)
{ return n && !strcmp(n->compatible, s); }
"""

MAIN = r"""
int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    struct device_node node = { !strcmp(argv[1], "legacy") ?
        "qcom,waipio-rpmh-clk" : "qcom,sm8450-rpmh-clk" };
    struct of_phandle_args args = { .np = &node, .args = { strtoul(argv[2], NULL, 0) } };
    struct clk_rpmh_desc desc = { sm8450_rpmh_clocks, ARRAY_SIZE(sm8450_rpmh_clocks) };
    struct clk_hw *result = of_clk_rpmh_hw_get(&args, &desc);
    if (IS_ERR(result)) printf("error\t%ld\n", PTR_ERR(result));
    else for (unsigned i = 0; i < desc.num_clks; i++)
        if (desc.clks[i] == result) printf("clock\t%u\t%s\n", i, result->name);
    return 0;
}
"""


def block(text, marker):
    start = text.index(marker)
    end = text.index("};", start) + 2
    return text[start:end] + "\n"


class RpmhLegacyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-rpmh-id-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/clk/qcom/clk-rpmh.c").read_text()
        binding = (KERNEL / "include/dt-bindings/clock/qcom,rpmh.h").read_text()
        cls.ids = {name: int(value) for name, value in re.findall(r"^#define\s+(\w+)\s+(\d+)\s*$", binding, re.M)}
        table = block(source, "static struct clk_hw *sm8450_rpmh_clocks[]")
        declarations = "".join(f'static struct holder {name} = {{ {{ "{name}" }} }};\n'
                               for name in sorted(set(re.findall(r"&(\w+)\.hw", table))))
        translation = block(source, "static const int waipio_legacy_rpmh_ids[]")
        start = source.index("static struct clk_hw *of_clk_rpmh_hw_get(")
        end = source.index("\n}", start) + 2
        path = Path(cls.tmp.name) / "rpmh.c"
        path.write_text(SHIM + binding + declarations + table + translation + source[start:end] + MAIN)
        cls.binary = Path(cls.tmp.name) / "rpmh-test"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                                ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                                 "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                                 str(path), "-o", str(cls.binary)],
                                capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def lookup(self, mode, value):
        result = subprocess.run([str(self.binary), mode, str(value)], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip().split("\t")

    def test_legacy_ipa_22_not_rf_clk5(self):
        value = self.lookup("legacy", 22)
        self.assertEqual(value[:2], ["clock", str(self.ids["RPMH_IPA_CLK"])])
        self.assertEqual(value[2], "clk_rpmh_ipa")

    def test_legacy_ln_bb_clk2_4(self):
        value = self.lookup("legacy", 4)
        self.assertEqual(value[:2], ["clock", str(self.ids["RPMH_LN_BB_CLK2"])])
        self.assertIn("ln_bb_clk2", value[2])

    def test_modern_binding_unchanged(self):
        value = self.lookup("modern", 22)
        self.assertEqual(value[:2], ["clock", "22"])
        self.assertIn("rf_clk5", value[2])

    def test_unsupported_legacy_holes(self):
        for index in (6, 7, 18, 19, 20, 21):
            with self.subTest(index=index):
                self.assertEqual(self.lookup("legacy", index), ["error", "-2"])

    def test_out_of_range(self):
        for index in (23, 255, 4294967295):
            with self.subTest(index=index):
                self.assertEqual(self.lookup("legacy", index), ["error", "-22"])

    def test_all_stock_supported_clock_ids(self):
        stock = KERNEL.parent / "liuqin-5.10-oss"
        binding = stock / "include/dt-bindings/clock/qcom,rpmh.h"
        driver = stock / "drivers/clk/qcom/clk-rpmh.c"
        if not binding.is_file() or not driver.is_file():
            self.skipTest("stock Waipio RPMh source not available")
        old_ids = {name: int(value) for name, value in re.findall(r"^#define\s+(\w+)\s+(\d+)\s*$", binding.read_text(), re.M)}
        clocks = block(driver.read_text(), "static struct clk_hw *waipio_rpmh_clocks[]")
        names = re.findall(r"\[(RPMH_\w+)\]", clocks)
        self.assertEqual(len(names), 17)
        for name in names:
            with self.subTest(clock=name):
                value = self.lookup("legacy", old_ids[name])
                self.assertEqual(value[:2], ["clock", str(self.ids[name])])


if __name__ == "__main__":
    unittest.main()
