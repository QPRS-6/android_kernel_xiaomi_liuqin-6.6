#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Compile the actual Cape table builder and compare it with stock pin data.

No GPIO or hardware is accessed. Kernel allocation is mocked, while the real
msm_pinctrl structs, production tables and Cape conversion are compiled unchanged.
The optional reference is Xiaomi's local 5.10 OSS pinctrl-cape.h.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
REFERENCE = Path(os.environ.get(
    "CAPE_PINCTRL_REFERENCE",
    str(KERNEL.parent / "liuqin-5.10-oss/drivers/pinctrl/qcom/pinctrl-cape.h")))

SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define GFP_KERNEL 0
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
struct device { int unused; };
struct pinctrl_pin_desc { unsigned number; const char *name; void *drv_data; };
struct pingroup { const char *name; const unsigned *pins; unsigned npins; };
struct pinfunction { const char *name; const char * const *groups; unsigned ngroups; };
#define PINCTRL_PIN(id, text) { (id), (text), NULL }
#define PINCTRL_PINGROUP(text, pins, count) { (text), (pins), (count) }
#define PINCTRL_PINFUNCTION(text, groups, count) { (text), (groups), (count) }
static void *allocations[128];
static unsigned allocation_count;
static int call_count, fail_at = -1;
static void *devm_kmemdup(struct device *dev, const void *src, size_t size, int flags)
{
    (void)dev;
    (void)flags;
    if (call_count++ == fail_at)
        return NULL;
    void *p = malloc(size);
    assert(p && allocation_count < ARRAY_SIZE(allocations));
    memcpy(p, src, size);
    allocations[allocation_count++] = p;
    return p;
}
static void cleanup(void)
{
    while (allocation_count)
        free(allocations[--allocation_count]);
    call_count = 0;
}
"""

CASES = r"""
static const struct msm_pinctrl_soc_data *build(void)
{
    static struct device dev;
    const struct msm_pinctrl_soc_data *data = cape_pinctrl_data(&dev);
    assert(!IS_ERR(data));
    return data;
}
static void basic(void)
{
    const struct msm_pinctrl_soc_data *data = build();
    assert(data->ngpios == 211 && data->npins == 214 && data->ngroups == 214);
    assert(data->groups[210].grp.pins[0] == 210);
    assert(!strcmp(data->groups[210].grp.name, "ufs_reset"));
    assert(data->groups[210].ctl_reg == 0x1de000);
    assert(data->groups[210].io_reg == 0x1de004);
    /* Keep the 5.10 normal-mux ownership update in the 6.6 common driver. */
    assert(data->egpio_func == 9);
}
static void corrections(void)
{
    const struct msm_pinctrl_soc_data *data = build();
    assert(data->groups[98].funcs[3] == msm_mux_pll_clk);
    assert(data->functions[msm_mux_pll_clk].ngroups == 2);
    assert(!strcmp(data->functions[msm_mux_pll_clk].groups[0], "gpio98"));
    assert(!strcmp(data->functions[msm_mux_pll_clk].groups[1], "gpio107"));
    assert(data->functions[msm_mux_egpio].ngroups == 0);
    assert(data->functions[msm_mux_egpio].groups == NULL);
    for (unsigned i = 165; i <= 209; i++) {
        assert(data->groups[i].funcs[9] == msm_mux_NA);
        assert(data->groups[i].funcs != waipio_groups[i].funcs);
    }
    /* The real Waipio tables must not be changed by a Cape device. */
    assert(waipio_groups[98].funcs[3] == msm_mux_NA);
    assert(waipio_groups[165].funcs[9] == msm_mux_egpio);
    assert(waipio_functions[msm_mux_pll_clk].ngroups == 1);
    assert(waipio_functions[msm_mux_egpio].ngroups > 0);
}
static void allocation_failures(void)
{
    static struct device dev;
    for (int failure = 0; failure < 48; failure++) {
        fail_at = failure;
        const struct msm_pinctrl_soc_data *data = cape_pinctrl_data(&dev);
        assert(IS_ERR(data) && PTR_ERR(data) == -ENOMEM);
        cleanup();
    }
    fail_at = -1;
    build();
}
static void reference_dump(void)
{
    const struct msm_pinctrl_soc_data *data = build();
    for (unsigned i = 0; i < data->npins; i++)
        printf("pin\t%u\t%s\n", data->pins[i].number, data->pins[i].name);
    for (unsigned i = 0; i < 210; i++) {
        const struct msm_pingroup *g = &data->groups[i];
        printf("group\t%u\t%x\t%x\t%x\t%x\t%x\t%x", i, g->ctl_reg,
               g->io_reg, g->intr_cfg_reg, g->intr_status_reg, g->wake_reg, g->wake_bit);
        for (unsigned j = 0; j < g->nfuncs; j++) {
            unsigned selector = g->funcs[j];
            printf("\t%s", selector < data->nfunctions ? data->functions[selector].name : "NA");
        }
        puts("");
    }
    for (unsigned i = 0; i < data->nfunctions; i++) {
        const struct pinfunction *f = &data->functions[i];
        if (!f->ngroups)
            continue;
        printf("function\t%s", f->name);
        for (unsigned j = 0; j < f->ngroups; j++)
            printf("\t%s", f->groups[j]);
        puts("");
    }
    for (unsigned i = 0; i < data->nwakeirq_map; i++)
        printf("wake\t%u\t%u\n", data->wakeirq_map[i].gpio, data->wakeirq_map[i].wakeirq);
    for (unsigned i = 0; i < data->nqup_regs; i++)
        printf("qup\t%u\t%x\n", data->qup_regs[i].mode, data->qup_regs[i].offset);
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    if (!strcmp(argv[1], "basic")) basic();
    else if (!strcmp(argv[1], "corrections")) corrections();
    else if (!strcmp(argv[1], "allocation_failures")) allocation_failures();
    else if (!strcmp(argv[1], "reference_dump")) reference_dump();
    else abort();
    cleanup();
    return 0;
}
"""


class CapePinctrlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-cape-pinctrl-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        base = KERNEL / "drivers/pinctrl/qcom"
        header = (base / "pinctrl-msm.h").read_text()
        source = (base / "pinctrl-waipio.c").read_text()
        source = source[:source.index("static int waipio_pinctrl_probe")]
        strip_includes = lambda text: re.sub(r"^#include[^\n]*\n", "", text, flags=re.MULTILINE)
        path = Path(cls.tmp.name) / "cape.c"
        path.write_text(SHIM + strip_includes(header) + strip_includes(source) + CASES)
        cls.binary = Path(cls.tmp.name) / "cape-test"
        compiler = shlex.split(os.environ.get("HOSTCC", "cc"))
        result = subprocess.run(compiler + ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                                "-Wno-pointer-sign", "-Wno-unused-const-variable",
                                "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                                str(path), "-o", str(cls.binary)],
                                capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def run_case(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_reset_gpio_and_registers(self):
        self.run_case("basic")

    def test_cape_mux_corrections_without_mutating_waipio(self):
        self.run_case("corrections")

    def test_all_allocation_failures(self):
        self.run_case("allocation_failures")

    def test_matches_stock_cape_tables(self):
        if not REFERENCE.is_file():
            self.skipTest("stock pinctrl-cape.h not available; set CAPE_PINCTRL_REFERENCE")
        stock = REFERENCE.read_text()
        output = [line.split("\t") for line in self.run_case("reference_dump").splitlines()]
        pins = {int(row[1]): row[2] for row in output if row[0] == "pin"}
        expected_pins = {int(m[0]): m[1] for m in re.findall(r'PINCTRL_PIN\((\d+),\s*"([^"]+)"\)', stock)}
        self.assertEqual(pins, expected_pins)
        expected_groups = {int(m.group(1)): [re.sub(r"\s+", "", part) for part in m.group(2).split(",")]
                           for m in re.finditer(r"\[(\d+)\]\s*=\s*PINGROUP\(([^)]*)\)", stock, re.S)}
        groups = {int(row[1]): row for row in output if row[0] == "group"}
        self.assertEqual(groups.keys(), expected_groups.keys())
        for gpio, args in expected_groups.items():
            row = groups[gpio]
            base = 0x100000 + gpio * 0x1000
            expected_regs = [base, base + 4, base + 8, base + 12,
                             0x100000 + int(args[10], 0), int(args[11], 0) & 0xffffffff]
            self.assertEqual([int(value, 16) for value in row[2:8]], expected_regs, gpio)
            self.assertEqual(row[8:], ["gpio"] + args[1:10], gpio)
        declared_groups = {m.group(1): frozenset(re.findall(r'"([^"]+)"', m.group(2)))
                           for m in re.finditer(r"static const char \* const (\w+)_groups\[\]\s*=\s*\{(.*?)\};", stock, re.S)}
        fn_block = stock.split("static const struct msm_function cape_functions[]", 1)[1].split("};", 1)[0]
        fn_names = set(re.findall(r"FUNCTION\((\w+)\)", fn_block))
        expected_functions = {name: declared_groups[name] for name in fn_names}
        actual_functions = {row[1]: frozenset(row[2:]) for row in output if row[0] == "function"}
        self.assertEqual(actual_functions, expected_functions)
        wake_block = stock.split("cape_pdc_map[]", 1)[1].split("};", 1)[0]
        expected_wake = [(int(a), int(b)) for a, b in re.findall(r"\{\s*(\d+),\s*(\d+)\s*\}", wake_block)]
        self.assertEqual([(int(row[1]), int(row[2])) for row in output if row[0] == "wake"], expected_wake)
        qup_block = stock.split("cape_qup_regs[]", 1)[1].split("};", 1)[0]
        expected_qup = []
        for mode, macro in re.findall(r"QUP_I3C\((\d+),\s*(\w+)\)", qup_block):
            value = re.search(r"#define\s+" + re.escape(macro) + r"\s+(0x[0-9a-fA-F]+)", stock)
            expected_qup.append((int(mode), int(value.group(1), 16)))
        self.assertEqual([(int(row[1]), int(row[2], 16)) for row in output if row[0] == "qup"], expected_qup)


if __name__ == "__main__":
    unittest.main()
