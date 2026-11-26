#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the production cape MMIO helper without touching hardware."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
SOURCE = KERNEL / "drivers/soc/qcom/llcc-qcom.c"


def function_source(text, signature):
    start = text.index(signature)
    body = text.index("{", start)
    depth, end = 1, body + 1
    while depth:
        depth += (text[end] == "{") - (text[end] == "}")
        end += 1
    return text[start:end] + "\n"


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
#define __iomem
#define SZ_512K 0x80000U
#define SZ_1M 0x100000U
#define SZ_4M 0x400000U
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define GFP_KERNEL 0
#define IORESOURCE_MEM 0
#define LLCC_VERSION_2_1_0_0 0x02010000U
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define dev_info(...) ((void)0)
struct device_node { bool v21; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; };
struct resource { size_t start, end; };
struct regmap_config { int reg_bits, reg_stride, val_bits; bool fast_io;
    u32 max_register; const char *name; };
struct regmap { unsigned char *base; };
struct llcc_drv_data { u32 num_banks, version; struct regmap **regmaps;
    struct regmap *bcast_regmap; };
static struct llcc_drv_data storage, *drv_data = &storage;
static struct resource banks = {0, 0x57ffff}, broadcast = {0, 0x7ffff};
static unsigned char bank_memory[0x580000], broadcast_memory[0x80000];
static struct regmap maps[5];
static bool missing_banks, missing_broadcast, fail_alloc;
static int map_calls, regmap_calls, fail_map = -1, fail_regmap = -1;
static size_t resource_size(struct resource *r) { return r->end - r->start + 1; }
static bool of_device_is_compatible(struct device_node *n, const char *name)
{ assert(!strcmp(name, "qcom,llcc-v21")); return n->v21; }
static struct resource *platform_get_resource_byname(struct platform_device *p,
    int type, const char *name)
{
    (void)p; (void)type;
    if (!strcmp(name, "llcc_base")) return missing_banks ? NULL : &banks;
    assert(!strcmp(name, "llcc_broadcast_base"));
    return missing_broadcast ? NULL : &broadcast;
}
static void *devm_platform_ioremap_resource_byname(struct platform_device *p,
    const char *name)
{
    (void)p;
    if (map_calls++ == fail_map) return ERR_PTR(-EBUSY);
    if (!strcmp(name, "llcc_base")) return bank_memory;
    assert(!strcmp(name, "llcc_broadcast_base"));
    return broadcast_memory;
}
static void *devm_kcalloc(struct device *d, size_t n, size_t size, int flags)
{
    (void)d; (void)flags;
    assert(n == 4 && size == sizeof(struct regmap *));
    return fail_alloc ? NULL : calloc(n, size);
}
static struct regmap *devm_regmap_init_mmio(struct device *d, void *base,
    struct regmap_config *c)
{
    (void)d;
    int i = regmap_calls++;
    assert(i < 5);
    assert(c->reg_bits == 32 && c->val_bits == 32 && c->reg_stride == 4);
    assert(c->fast_io && c->max_register == 0x7fffc);
    if (i == fail_regmap) return ERR_PTR(-ENOMEM);
    const char * const names[] = {"llcc0_base", "llcc1_base", "llcc2_base",
                                 "llcc3_base", "llcc_broadcast_base"};
    assert(!strcmp(c->name, names[i]));
    maps[i].base = base;
    return &maps[i];
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct device_node node = {.v21 = true};
    struct platform_device p = {.dev = {.of_node = &node}};
    int expected = 0;
    if (!strcmp(argv[1], "wrong_version")) { node.v21 = false; expected = -EINVAL; }
    else if (!strcmp(argv[1], "missing_banks")) { missing_banks = true; expected = -EINVAL; }
    else if (!strcmp(argv[1], "missing_broadcast")) { missing_broadcast = true; expected = -EINVAL; }
    else if (!strcmp(argv[1], "short_banks")) { banks.end--; expected = -EINVAL; }
    else if (!strcmp(argv[1], "short_broadcast")) { broadcast.end--; expected = -EINVAL; }
    else if (!strcmp(argv[1], "map_banks_error")) { fail_map = 0; expected = -EBUSY; }
    else if (!strcmp(argv[1], "map_broadcast_error")) { fail_map = 1; expected = -EBUSY; }
    else if (!strcmp(argv[1], "allocation_error")) { fail_alloc = true; expected = -ENOMEM; }
    else if (!strncmp(argv[1], "regmap_error_", 13)) {
        fail_regmap = atoi(argv[1] + 13); expected = -ENOMEM;
    }
    else assert(!strcmp(argv[1], "valid_layout"));
    assert(qcom_llcc_init_cape_mmio(&p) == expected);
    if (!expected) {
        static const size_t offsets[] = {0, 0x400000, 0x100000, 0x500000};
        assert(map_calls == 2 && regmap_calls == 5);
        assert(drv_data->num_banks == 4 && drv_data->version == 0x02010000);
        for (int i = 0; i < 4; i++)
            assert(drv_data->regmaps[i]->base == bank_memory + offsets[i]);
        assert(drv_data->bcast_regmap->base == broadcast_memory);
    } else {
        assert(drv_data->version == 0);
        assert(!drv_data->bcast_regmap || IS_ERR(drv_data->bcast_regmap));
        if (expected == -EINVAL) assert(map_calls == 0 && regmap_calls == 0);
    }
    free(drv_data->regmaps);
    return 0;
}
"""


class LlccCapeBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-llcc-cape-",
                                             dir=os.environ.get("TMPDIR", "/tmp/opencode"))
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.source = SOURCE.read_text()
        offsets = re.search(r"static const u32 cape_llcc_bank_offsets\[\].*?\n};",
                            cls.source, re.S).group()
        body = function_source(cls.source, "static int qcom_llcc_init_cape_mmio(")
        path = Path(cls.tmp.name) / "llcc.c"
        path.write_text(SHIM + offsets + "\n" + body + CASES)
        cls.binary = Path(cls.tmp.name) / "llcc-test"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                                ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                                 "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                                 str(path), "-o", str(cls.binary)],
                                capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_cape_match_uses_cape_table(self):
        self.assertIn('{ .compatible = "qcom,cape-llcc", .data = &cape_cfg }', self.source)
        self.assertIn(".sct_data\t= cape_data", self.source)

    def test_slice_31_fits_bitmap(self):
        self.assertIn("devm_bitmap_zalloc(dev, drv_data->max_slices + 1,", self.source)

    def test_cape_does_not_use_hw_bank_enumeration(self):
        body = function_source(self.source, "static int qcom_llcc_init_cape_mmio(")
        self.assertNotIn("regmap_read(", body)
        self.assertNotIn("qcom_llcc_init_mmio(", body)

    def test_cape_table_preserves_stock_mdmpng_priority(self):
        table = re.search(r"static const struct llcc_slice_config cape_data\[\].*?\n};",
                          self.source, re.S).group()
        self.assertRegex(table, r"\{LLCC_MDMPNG,\s+21,\s+1024,\s+0,\s+1,")


def case_test(name):
    def test(self):
        self.check_case(name)
    return test


for _case in ("valid_layout", "wrong_version", "missing_banks", "missing_broadcast",
              "short_banks", "short_broadcast", "map_banks_error", "map_broadcast_error",
              "allocation_error", *(f"regmap_error_{i}" for i in range(5))):
    setattr(LlccCapeBindingTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
