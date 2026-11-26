#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Test actual ICE resource lookup/create/put with mock MMIO and devres.

No register, clock, firmware or device operation is performed on the host.
The tests exercise the production C helpers unchanged under ASan/UBSan.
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
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define __iomem
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define IORESOURCE_MEM 1
#define QCOM_ICE_MMIO_MIN_SIZE 0x1004
#define QCOM_ICE_HWKM_REG_OFFSET 0x8000
#define QCOM_ICE_HWKM_MMIO_MIN_SIZE 0x5014
#define DL_FLAG_AUTOREMOVE_SUPPLIER 2
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define ERR_CAST(p) ((void *)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p) || IS_ERR(p))
#define dev_warn(...) ((void)0)
#define dev_err(...) ((void)0)
#define dev_dbg(...) ((void)0)
#define dev_info(...) ((void)0)
#define liuqin_probe_trace false
#define liuqin_probe_enter(...) ((void)0)
#define liuqin_probe_return(...) ((void)0)
#define liuqin_probe_return_bool(...) ((void)0)
#define guard(type) test_guard
struct clk { int unused; };
typedef uint32_t u32;
typedef uint64_t resource_size_t;
struct resource { const char *name; resource_size_t start, end; };
static resource_size_t resource_size(const struct resource *res)
{ return res->end - res->start + 1; }
struct device_node {
    const char *compatible;
    bool manage_clocks, use_hwkm;
    unsigned int phandle;
    struct device_node *supplier;
    int refs;
};
struct device { struct device_node *of_node; };
struct platform_device {
    struct device dev;
    struct resource *ice, *ufs_ice, *ufs_ice_hwkm;
    int refs;
};
struct device_link { int unused; };
struct qcom_ice {
    struct device *dev;
    void *base;
    struct device_link *link;
    struct clk *core_clk;
    bool handle_clks, use_hwkm;
};
struct qcom_ice_mmio {
    struct qcom_ice ice;
    void *hwkm_base;
    resource_size_t ice_size;
};
static struct qcom_ice_mmio allocated_mmio;
#define allocated_engine allocated_mmio.ice
static struct qcom_ice supplier_engine;
static bool legacy_ufs_hwkm;
static struct platform_device supplier;
static struct resource upstream = { "ice", 0x1d88000, 0x1d8ffff };
static struct resource downstream = { "ufs_ice", 0x1d88000, 0x1d8ffff };
static struct resource hwkm_resource = { "ufs_ice_hwkm", 0x1d90000, 0x1d98fff };
static struct clk clocks[2];
static struct device_link link;
static int ice_mutex, ice_handles;
static int map_calls, map_error, hwkm_map_error, clk_calls, clock_error, put_calls, guard_calls;
static unsigned char mapped_ice[0x11000], mapped_hwkm[0x9000];
static bool scm_available = true, scm_crypto_available = true;
static bool allocation_fails, check_succeeds = true, supplier_missing, link_fails;
static void *supplier_value = &supplier_engine;
static struct resource *mapped_resource;
static const char *clock_names[3];
static bool qcom_scm_is_available(void) { return scm_available; }
static bool qcom_scm_ice_available(void) { return scm_crypto_available; }
static bool of_device_is_compatible(struct device_node *node, const char *value)
{ return node && node->compatible && !strcmp(node->compatible, value); }
static bool of_property_read_bool(struct device_node *node, const char *name)
{
    if (!strcmp(name, "qcom,ice-handle-clks")) return node->manage_clocks;
    assert(!strcmp(name, "qcom,ice-use-hwkm"));
    return node->use_hwkm;
}
static void *devm_kzalloc(struct device *dev, size_t size, int flags)
{
    (void)dev; (void)flags;
    assert(size == sizeof(allocated_mmio));
    memset(&allocated_mmio, 0, sizeof(allocated_mmio));
    return allocation_fails ? NULL : &allocated_mmio;
}
static struct clk *devm_clk_get_optional_enabled(struct device *dev, const char *name)
{
    (void)dev;
    assert(clk_calls < 3);
    clock_names[clk_calls++] = name;
    return clock_error ? ERR_PTR(clock_error) : &clocks[0];
}
static struct clk *devm_clk_get_enabled(struct device *dev, const char *name)
{ return devm_clk_get_optional_enabled(dev, name); }
static bool qcom_ice_check_supported(struct qcom_ice *engine)
{
    assert(engine && engine->dev && engine->base);
    return check_succeeds;
}
static struct platform_device *to_platform_device(struct device *dev)
{ assert(dev); return (struct platform_device *)dev; }
static struct resource *platform_get_resource_byname(struct platform_device *pdev,
                                                    int type, const char *name)
{
    assert(type == IORESOURCE_MEM);
    if (!strcmp(name, "ice")) return pdev->ice;
    if (!strcmp(name, "ufs_ice")) return pdev->ufs_ice;
    assert(!strcmp(name, "ufs_ice_hwkm"));
    return pdev->ufs_ice_hwkm;
}
static void *devm_ioremap_resource(struct device *dev, struct resource *res)
{
    (void)dev;
    map_calls++;
    mapped_resource = res;
    if (res == &hwkm_resource)
        return hwkm_map_error ? ERR_PTR(hwkm_map_error) : mapped_hwkm;
    return map_error ? ERR_PTR(map_error) : mapped_ice;
}
static void test_guard(int *lock) { assert(lock == &ice_mutex); guard_calls++; }
static struct device_node *of_parse_phandle(struct device_node *node,
                                           const char *name, int index)
{
    assert(!strcmp(name, "qcom,ice") && !index);
    if (node->supplier) node->supplier->refs++;
    return node->supplier;
}
static void of_node_put(struct device_node *node)
{ if (node) { assert(node->refs > 0); node->refs--; } }
static struct platform_device *of_find_device_by_node(struct device_node *node)
{
    assert(node == supplier.dev.of_node);
    if (supplier_missing) return NULL;
    supplier.refs++;
    return &supplier;
}
static void platform_device_put(struct platform_device *pdev)
{ assert(pdev->refs > 0); pdev->refs--; put_calls++; }
static void *xa_load(int *array, unsigned int phandle)
{ assert(array == &ice_handles && phandle == supplier.dev.of_node->phandle); return supplier_value; }
static struct device_link *device_link_add(struct device *dev, struct device *owner, int flags)
{
    assert(dev != owner && owner == &supplier.dev && flags == DL_FLAG_AUTOREMOVE_SUPPLIER);
    return link_fails ? NULL : &link;
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct device_node node = { .compatible = "qcom,ufshc" };
    struct device_node supplier_node = { .compatible = "qcom,inline-crypto-engine",
                                         .phandle = 42 };
    struct platform_device pdev = { .dev = { .of_node = &node }, .refs = 1 };
    supplier = (struct platform_device) { .dev = { .of_node = &supplier_node }, .refs = 1 };
    supplier_engine.dev = &supplier.dev;
    struct qcom_ice *engine;
    if (!strcmp(argv[1], "legacy-ufs")) {
        pdev.ufs_ice = &downstream;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &allocated_engine && mapped_resource == &downstream);
        assert(!engine->handle_clks && !clk_calls && !guard_calls);
        qcom_ice_put(engine);
        assert(!put_calls && pdev.refs == 1);
    } else if (!strcmp(argv[1], "upstream-wins")) {
        pdev.ice = &upstream; pdev.ufs_ice = &downstream;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &allocated_engine && mapped_resource == &upstream);
        qcom_ice_put(engine);
        assert(!put_calls);
    } else if (!strcmp(argv[1], "unrelated-consumer")) {
        node.compatible = "qcom,unrelated"; pdev.ufs_ice = &downstream;
        assert(of_qcom_ice_get(&pdev.dev) == NULL && !map_calls);
    } else if (!strcmp(argv[1], "missing-resource")) {
        assert(of_qcom_ice_get(&pdev.dev) == NULL && !map_calls);
    } else if (!strcmp(argv[1], "null-device")) {
        assert(PTR_ERR(of_qcom_ice_get(NULL)) == -ENODEV);
    } else if (!strcmp(argv[1], "no-of-node")) {
        pdev.dev.of_node = NULL;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -ENODEV);
    } else if (!strcmp(argv[1], "map-failure")) {
        pdev.ufs_ice = &downstream; map_error = -EBUSY;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EBUSY);
    } else if (!strcmp(argv[1], "scm-defer")) {
        pdev.ufs_ice = &downstream; scm_available = false;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EPROBE_DEFER);
    } else if (!strcmp(argv[1], "scm-unsupported")) {
        pdev.ufs_ice = &downstream; scm_crypto_available = false;
        assert(of_qcom_ice_get(&pdev.dev) == NULL);
    } else if (!strcmp(argv[1], "check-failure")) {
        pdev.ufs_ice = &downstream; check_succeeds = false;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EOPNOTSUPP);
    } else if (!strcmp(argv[1], "allocation-failure")) {
        pdev.ufs_ice = &downstream; allocation_fails = true;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -ENOMEM);
    } else if (!strcmp(argv[1], "explicit-clock-management")) {
        pdev.ice = &upstream; node.manage_clocks = true;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &allocated_engine && engine->handle_clks && clk_calls == 1);
        assert(!strcmp(clock_names[0], "core_clk_ice"));
    } else if (!strcmp(argv[1], "clock-defer")) {
        pdev.ice = &upstream; node.manage_clocks = true; clock_error = -EPROBE_DEFER;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EPROBE_DEFER);
    } else if (!strcmp(argv[1], "legacy-hwkm-opt-in")) {
        pdev.ufs_ice = &downstream; pdev.ufs_ice_hwkm = &hwkm_resource;
        legacy_ufs_hwkm = true;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &allocated_engine && engine->use_hwkm);
        assert(allocated_mmio.hwkm_base == mapped_hwkm && engine->base == mapped_ice);
        assert(map_calls == 2 && !clk_calls);
        qcom_ice_put(engine); assert(!put_calls && pdev.refs == 1);
    } else if (!strcmp(argv[1], "hwkm-default-off")) {
        pdev.ufs_ice = &downstream; pdev.ufs_ice_hwkm = &hwkm_resource;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &allocated_engine && !engine->use_hwkm);
        assert(!allocated_mmio.hwkm_base && map_calls == 1 && !clk_calls);
    } else if (!strcmp(argv[1], "hwkm-param-not-global")) {
        node.compatible = "qcom,unrelated"; pdev.ice = &upstream;
        legacy_ufs_hwkm = true;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &allocated_engine && !engine->use_hwkm && map_calls == 1);
    } else if (!strcmp(argv[1], "hwkm-phandle-not-overridden")) {
        node.supplier = &supplier_node; legacy_ufs_hwkm = true;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &supplier_engine && !engine->use_hwkm && !map_calls);
        qcom_ice_put(engine); assert(supplier.refs == 1);
    } else if (!strcmp(argv[1], "hwkm-missing-mapping")) {
        pdev.ufs_ice = &downstream; legacy_ufs_hwkm = true;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EINVAL && map_calls == 1);
    } else if (!strcmp(argv[1], "hwkm-mapping-failure")) {
        pdev.ufs_ice = &downstream; pdev.ufs_ice_hwkm = &hwkm_resource;
        legacy_ufs_hwkm = true; hwkm_map_error = -EBUSY;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EBUSY && map_calls == 2);
    } else if (!strcmp(argv[1], "hwkm-resource-too-small")) {
        pdev.ufs_ice = &downstream; pdev.ufs_ice_hwkm = &hwkm_resource;
        legacy_ufs_hwkm = true; hwkm_resource.end = hwkm_resource.start + 0x5012;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EINVAL && map_calls == 1);
    } else if (!strcmp(argv[1], "hwkm-resource-overlaps")) {
        pdev.ufs_ice = &downstream; pdev.ufs_ice_hwkm = &hwkm_resource;
        legacy_ufs_hwkm = true; hwkm_resource.start = downstream.start;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EINVAL && map_calls == 1);
    } else if (!strcmp(argv[1], "hwkm-combined-mapping")) {
        pdev.ice = &upstream; upstream.end = upstream.start + 0xffff;
        node.use_hwkm = true;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &allocated_engine && engine->use_hwkm);
        assert(allocated_mmio.hwkm_base == mapped_ice + 0x8000 && map_calls == 1);
    } else if (!strcmp(argv[1], "ice-resource-too-small")) {
        pdev.ice = &upstream; upstream.end = upstream.start + 0x1002;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EINVAL);
    } else if (!strcmp(argv[1], "phandle")) {
        node.supplier = &supplier_node;
        engine = of_qcom_ice_get(&pdev.dev);
        assert(engine == &supplier_engine && !map_calls && supplier.refs == 2);
        assert(supplier_node.refs == 0 && guard_calls == 1);
        qcom_ice_put(engine);
        assert(put_calls == 1 && supplier.refs == 1);
    } else if (!strcmp(argv[1], "supplier-missing")) {
        node.supplier = &supplier_node; supplier_missing = true;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EPROBE_DEFER);
        assert(supplier.refs == 1 && !supplier_node.refs);
    } else if (!strcmp(argv[1], "supplier-not-ready")) {
        node.supplier = &supplier_node; supplier_value = NULL;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EPROBE_DEFER);
        assert(supplier.refs == 1 && !supplier_node.refs);
    } else if (!strcmp(argv[1], "supplier-error")) {
        node.supplier = &supplier_node; supplier_value = ERR_PTR(-EIO);
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EIO);
        assert(supplier.refs == 1 && !supplier_node.refs);
    } else if (!strcmp(argv[1], "link-failure")) {
        node.supplier = &supplier_node; link_fails = true;
        assert(PTR_ERR(of_qcom_ice_get(&pdev.dev)) == -EINVAL);
        assert(supplier.refs == 1 && !supplier_node.refs);
    } else {
        assert(!"unknown case");
    }
    puts("ok");
    return 0;
}
"""


class IceLegacyBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-ice-binding-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        source = (KERNEL / "drivers/soc/qcom/ice.c").read_text()
        body = (SHIM
                + function_source(source, "static bool qcom_ice_is_legacy_ufs(")
                + function_source(source, "static int qcom_ice_init_hwkm_mmio(")
                + function_source(source, "static struct qcom_ice *qcom_ice_create(")
                + function_source(source, "static struct resource *qcom_ice_get_legacy_resource(")
                + function_source(source, "struct qcom_ice *of_qcom_ice_get(")
                + function_source(source, "static void qcom_ice_put(")
                + CASES)
        path = Path(cls.tmp.name) / "binding.c"
        path.write_text(body)
        cls.binary = Path(cls.tmp.name) / "binding"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
            str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("actual ICE helpers failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_legacy_ufs_resource_preserves_external_clock_and_device_ownership(self):
        self.check("legacy-ufs")

    def test_modern_resource_takes_precedence(self):
        self.check("upstream-wins")

    def test_alias_is_not_applied_to_unrelated_consumers(self):
        self.check("unrelated-consumer")

    def test_missing_device_or_resource_is_not_claimed_as_supported(self):
        for case in ("missing-resource", "null-device", "no-of-node"):
            with self.subTest(case=case):
                self.check(case)

    def test_mapping_firmware_and_allocation_errors_are_preserved(self):
        for case in ("map-failure", "scm-defer", "scm-unsupported", "check-failure", "allocation-failure"):
            with self.subTest(case=case):
                self.check(case)

    def test_explicit_clock_management_and_error_propagation_remain_unchanged(self):
        for case in ("explicit-clock-management", "clock-defer"):
            with self.subTest(case=case):
                self.check(case)

    def test_supplier_reference_is_released_exactly_once(self):
        self.check("phandle")

    def test_legacy_hwkm_requires_explicit_opt_in_and_maps_second_resource(self):
        self.check("legacy-hwkm-opt-in")

    def test_hwkm_resource_does_not_enable_mode_by_its_presence_alone(self):
        self.check("hwkm-default-off")

    def test_legacy_hwkm_parameter_does_not_override_other_consumers_or_suppliers(self):
        for case in ("hwkm-param-not-global", "hwkm-phandle-not-overridden"):
            with self.subTest(case=case): self.check(case)

    def test_hwkm_mapping_errors_and_bad_resource_bounds_are_preserved(self):
        for case in ("hwkm-missing-mapping", "hwkm-mapping-failure", "hwkm-resource-too-small",
                     "hwkm-resource-overlaps", "ice-resource-too-small"):
            with self.subTest(case=case): self.check(case)

    def test_modern_combined_mapping_still_supports_explicit_hwkm(self):
        self.check("hwkm-combined-mapping")

    def test_exported_opaque_handle_layout_has_no_new_public_members(self):
        source = (KERNEL / "drivers/soc/qcom/ice.c").read_text()
        expected = ("struct qcom_ice {\n\tstruct device *dev;\n\tvoid __iomem *base;\n"
                    "\tstruct device_link *link;\n\n\tstruct clk *core_clk;\n"
                    "\tu8 hwkm_version;\n\tbool use_hwkm;\n"
                    "\tbool hwkm_init_complete;\n\tbool handle_clks;\n};")
        self.assertIn(expected, source)
        self.assertIn("static bool legacy_ufs_hwkm;\n"
                      "module_param_named(legacy_ufs_hwkm, legacy_ufs_hwkm, bool, 0400);", source)

    def test_failed_supplier_lookup_or_link_does_not_leak_references(self):
        for case in ("supplier-missing", "supplier-not-ready", "supplier-error", "link-failure"):
            with self.subTest(case=case):
                self.check(case)


if __name__ == "__main__":
    unittest.main()
