#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Post-capability and USB binding checkpoints must remain observation-only.

Native ASan/UBSan tests run the actual filter/platform DMA helpers with fake
devices; statement fingerprints compare all four touched probe functions with
the frozen pre-trace source. No tty, device, firmware or block access is used.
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

# Normalized pre-trace function hashes: frozen 2026-11-21, before this delta.
# See dist/host-postcap-usb-trace-review-20261121/before-source.json. These hashes
# require no dist files at test runtime and cannot bless changed hardware calls.
STATEMENT_HASHES = {
    ("drivers/ufs/host/ufs-qcom.c", "static int ufs_qcom_init("):
        "8aad2e8f8a2bda493362c912863a5b8682e6cb4fad0a24a29bc90ceb47f910e3",
    ("drivers/base/platform.c", "static int platform_dma_configure("):
        "56086b62a9ad62192116228f81cd24c80dd5be41fa82f6a8041344eeeb504a7f",
    ("drivers/base/dd.c", "static int really_probe("):
        "db0eeae6e4ffd63bc71564b230d8438fbd34142666705b588fe44ae69970c88a",
    ("drivers/usb/dwc3/core.c", "static int dwc3_probe("):
        "513f2a2995c209f88728e7b3d2eaad5f8905a1db5e282365fab5afcdc2a9ec93",
}


def strip_trace(text):
    """Remove only the explicit logging delta, not arbitrary executable code."""
    text = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", text)
    text = re.sub(r"\bif\s*\(liuqin_probe_trace\)\s*dev_info\([^;]+;", "", text)
    text = re.sub(r"\bif\s*\(trace\)\s*(?=liuqin_probe_)", "", text)
    text = re.sub(r"\bliuqin_probe_(?:enter|return_bool|return_void|return)\([^;]+;", "", text)
    text = re.sub(r"\bbool trace = liuqin_probe_boot_target\(dev\);", "", text)
    text = re.sub(r"\bint trace_ret;", "", text)
    text = re.sub(r"\btrace_ret = (ufs_qcom_init_(?:sysfs|bus_vote_sysfs)\([^;]+;)", r"\1", text)
    text = re.sub(r"#ifdef CONFIG_SCSI_UFS_CRYPTO\s*#endif", "", text)
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"\bif\s*(\([^{};]*?\))\s*\{\s*([^{};]+;)\s*\}", r"if \1 \2", text)
    return re.sub(r"\s+", "", text)


SHIM = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define EPROBE_DEFER 517
#define module_param_named(name, variable, type, mode) _Static_assert((mode) == 0400, "read-only opt-in")
#define MODULE_PARM_DESC(name, description)
struct device_node { const char *compatible; };
struct platform_driver { bool driver_managed_dma; };
struct device { struct device_node *of_node; const char *name;
                struct platform_driver *driver; bool acpi; struct device *fwnode; };
#define to_platform_driver(driver) (driver)
#define to_acpi_device_node(node) (node)
enum dev_dma_attr { DEV_DMA_COHERENT };
static char messages[4096];
static void dev_info(struct device *dev, const char *format, ...)
{
    assert(dev);
    size_t offset = strlen(messages);
    va_list args;
    va_start(args, format);
    vsnprintf(messages + offset, sizeof(messages) - offset, format, args);
    va_end(args);
}
static int device_property_match_string(const struct device *dev, const char *property,
                                        const char *compatible)
{
    assert(dev && !strcmp(property, "compatible"));
    return dev->of_node && dev->of_node->compatible &&
           !strcmp(dev->of_node->compatible, compatible) ? 0 : -EINVAL;
}
static const char *dev_name(struct device *dev) { assert(dev && dev->name); return dev->name; }
static bool has_acpi_companion(struct device *dev) { return dev->acpi; }
static enum dev_dma_attr acpi_get_dma_attr(struct device *dev) { assert(dev); return DEV_DMA_COHERENT; }
static int calls[8], count, of_error, domain_error, acpi_error;
static void record_call(int number) { assert(count < 8); calls[count++] = number; }
static int of_dma_configure(struct device *dev, struct device_node *node, bool force)
{ assert(dev && node && force); record_call(1); return of_error; }
static int acpi_dma_configure(struct device *dev, enum dev_dma_attr attr)
{ assert(dev && attr == DEV_DMA_COHERENT); record_call(2); return acpi_error; }
static int iommu_device_use_default_domain(struct device *dev)
{ assert(dev); record_call(3); return domain_error; }
static void arch_teardown_dma_ops(struct device *dev) { assert(dev); record_call(4); }
"""

CASES = r"""
static void reset(void) { count = 0; messages[0] = 0; memset(calls, 0, sizeof(calls)); }
static void compare_platform(struct device *dev, bool enable)
{
    int expected_calls[8], expected_count;
    reset(); liuqin_probe_trace = false;
    int expected = platform_dma_configure(dev);
    memcpy(expected_calls, calls, sizeof(calls)); expected_count = count;
    assert(!messages[0]);
    reset(); liuqin_probe_trace = enable;
    int result = platform_dma_configure(dev);
    assert(result == expected && count == expected_count);
    assert(!memcmp(calls, expected_calls, sizeof(calls)));
    if (liuqin_probe_boot_target(dev)) {
        assert(strstr(messages, "enter platform-of-dma\n"));
        assert(strstr(messages, "return platform-of-dma errno="));
        if (!of_error && !dev->driver->driver_managed_dma) {
            assert(strstr(messages, "enter platform-default-domain\n"));
            assert(strstr(messages, "return platform-default-domain errno="));
        }
    } else assert(!messages[0]);
}
int main(int argc, char **argv)
{
    assert(argc == 2 && !liuqin_probe_trace);
    struct platform_driver driver = {0};
    struct device_node node = { .compatible = "snps,dwc3" };
    struct device dev = { .of_node = &node, .name = "a600000.dwc3", .driver = &driver };
    dev.fwnode = &dev;
    if (!strcmp(argv[1], "default-off")) {
        assert(!liuqin_probe_boot_target(&dev));
        compare_platform(&dev, false);
    } else if (!strcmp(argv[1], "target-filter")) {
        liuqin_probe_trace = true;
        assert(liuqin_probe_boot_target(&dev));
        dev.name = "a700000.dwc3"; assert(!liuqin_probe_boot_target(&dev));
        node.compatible = "qcom,unrelated"; dev.name = "a600000.dwc3";
        assert(!liuqin_probe_boot_target(&dev));
        node.compatible = "qcom,ufshc"; dev.name = "1d84000.ufshc";
        assert(liuqin_probe_boot_target(&dev));
        dev.name = "1d85000.ufshc"; assert(!liuqin_probe_boot_target(&dev));
        dev.of_node = NULL; assert(!liuqin_probe_boot_target(&dev));
        assert(!liuqin_probe_boot_target(NULL));
    } else if (!strcmp(argv[1], "dma-errors")) {
        const int errors[] = {0, -EIO, -EPROBE_DEFER};
        for (unsigned int i = 0; i < 3; i++)
            for (unsigned int j = 0; j < 3; j++) {
                of_error = errors[i]; domain_error = errors[j];
                compare_platform(&dev, true);
            }
    } else if (!strcmp(argv[1], "managed-dma")) {
        driver.driver_managed_dma = true; domain_error = -EIO;
        compare_platform(&dev, true);
        assert(count == 1 && !strstr(messages, "platform-default-domain"));
    } else if (!strcmp(argv[1], "non-target")) {
        dev.name = "other.dwc3"; compare_platform(&dev, true);
        dev.of_node = NULL; dev.acpi = true; acpi_error = -EIO;
        compare_platform(&dev, true);
    } else assert(!"unknown case");
    puts("ok");
    return 0;
}
"""


class BootWindowTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-boot-window-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        helper = (KERNEL / "include/linux/liuqin_probe_trace.h").read_text()
        target = (KERNEL / "drivers/base/liuqin_probe_target.h").read_text()
        helper = re.sub(r"^#include[^\n]+\n", "", helper, flags=re.M)
        target = re.sub(r"^#include[^\n]+\n", "", target, flags=re.M)
        source = (KERNEL / "drivers/base/platform.c").read_text()
        body = function_source(source, "static int platform_dma_configure(")
        matcher = function_source(source, "bool liuqin_probe_match_boot_target(")
        path = Path(cls.tmp.name) / "window.c"
        path.write_text(SHIM + helper + target + matcher + body + CASES)
        cls.binary = Path(cls.tmp.name) / "window"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
            "-fsanitize=address,undefined", "-fno-omit-frame-pointer", str(path), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise AssertionError("production boot-window helpers failed to compile:\n" + result.stderr)

    def check(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_driver_core_trace_is_default_off(self): self.check("default-off")
    def test_driver_core_filter_requires_exact_device_and_compatible(self): self.check("target-filter")
    def test_platform_dma_errno_order_and_cleanup_unchanged_with_trace(self): self.check("dma-errors")
    def test_driver_managed_dma_does_not_acquire_a_default_domain(self): self.check("managed-dma")
    def test_other_devices_and_acpi_are_not_logged(self): self.check("non-target")

    def test_filter_uses_existing_property_api_without_expanding_of_types(self):
        header = (KERNEL / "drivers/base/liuqin_probe_target.h").read_text()
        self.assertNotIn("#include <linux/property.h>", header)
        self.assertNotIn("#include <linux/of.h>", header)
        self.assertNotIn("__GENKSYMS__", header)
        source = (KERNEL / "drivers/base/platform.c").read_text()
        matcher = function_source(source, "bool liuqin_probe_match_boot_target(")
        self.assertIn('device_property_match_string(dev, "compatible", "snps,dwc3") >= 0', matcher)
        self.assertIn('device_property_match_string(dev, "compatible", "qcom,ufshc") >= 0', matcher)
        self.assertNotIn("EXPORT_SYMBOL(liuqin_probe_match_boot_target)", source)
        self.assertNotIn("EXPORT_SYMBOL_GPL(liuqin_probe_match_boot_target)", source)

    def test_all_non_trace_statements_match_the_frozen_prechange_functions(self):
        for (name, signature), expected in STATEMENT_HASHES.items():
            with self.subTest(file=name):
                source = (KERNEL / name).read_text()
                body = strip_trace(function_source(source, signature))
                self.assertEqual(hashlib.sha256(body.encode()).hexdigest(), expected)

    def test_ufs_tail_has_typed_entry_and_return_for_each_stage(self):
        body = function_source((KERNEL / "drivers/ufs/host/ufs-qcom.c").read_text(), "static int ufs_qcom_init(")
        expected = {
            "variant-ref-clock": "return_void", "variant-host-index": "return_void",
            "variant-testbus": "return", "variant-sysfs": "return", "variant-bus-sysfs": "return",
            "variant-cooling": "return", "variant-host-alias": "return_void",
            "variant-clusters": "return_void", "variant-qos": "return_void",
            "variant-irq-affinity": "return_void", "variant-ber": "return_void",
            "variant-storage-boost": "return_void", "variant-ipc-log": "return_void",
            "variant-minidump": "return_void", "variant-panic-notifier": "return",
        }
        for stage, kind in expected.items():
            with self.subTest(stage=stage):
                self.assertIn(f'liuqin_probe_enter(dev, "{stage}");', body)
                self.assertIn(f'liuqin_probe_{kind}(dev, "{stage}"', body)
        self.assertIn("hba->crypto_profile.num_slots", body)
        self.assertIn("hba->crypto_profile.key_types_supported", body)

    def test_dwc3_early_and_cleanup_returns_preserve_original_errno(self):
        body = function_source((KERNEL / "drivers/usb/dwc3/core.c").read_text(), "static int dwc3_probe(")
        for value in ("-ENOMEM", "-ENODEV", "PTR_ERR(regs)", "PTR_ERR(dwc->usb_psy)", "ret", "0"):
            self.assertIn(f'liuqin_probe_return(dev, "dwc3-core-probe", {value});', body)
        self.assertIn('liuqin_probe_enter(dev, "dwc3-core-init-mode");', body)


if __name__ == "__main__":
    unittest.main()
