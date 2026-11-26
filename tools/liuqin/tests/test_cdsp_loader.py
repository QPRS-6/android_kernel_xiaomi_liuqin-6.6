#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run production CDSP loader functions against host-only lifecycle fixtures.

No remote processor is booted. These checks prove error/ownership handling,
not firmware authentication, IRQs, PM, DSP operation or hardware concurrency.
"""
from pathlib import Path
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function

SOURCE = KERNEL / "drivers/soc/qcom/cdsp-loader.c"

SHIM = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
typedef uint32_t u32;
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
struct device_node { int placeholder; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; void *data; };
struct rproc { int marker; };
struct kobject { int marker; };
struct attribute { int mode; };
struct kobj_attribute { struct attribute attr; };
struct cdsp_loader {
    struct device *dev;
    struct rproc *rproc;
    struct kobject *boot_kobj;
    bool boot_owned;
};
static int cdsp_loader_lock;
static struct cdsp_loader *cdsp_loader_owner;
static struct rproc processor;
static struct kobject boot_kobj, unrelated_kobj;
static struct kobject *kernel_kobj = &unrelated_kobj;
static struct kobj_attribute cdsp_boot_attribute;
static struct cdsp_loader allocated;
static bool locked, string_missing, wrong_image, handle_missing;
static bool lookup_missing, alloc_fail, kobject_fail;
static int lookup_error, sysfs_error, boot_error, shutdown_error;
static int gets, put_count, boots, shutdowns, kobjects, kobject_puts;
static int sysfs_created, sysfs_removed, errors;
static void mutex_lock(int *lock) {
    assert(lock == &cdsp_loader_lock && !locked); locked = true;
}
static void mutex_unlock(int *lock) {
    assert(lock == &cdsp_loader_lock && locked); locked = false;
}
static int kstrtou32(const char *text, unsigned base, u32 *value) {
    char *end;
    unsigned long raw;
    if (text[0] == '-') return -EINVAL;
    errno = 0; raw = strtoul(text, &end, base);
    if (errno || raw > UINT32_MAX) return -ERANGE;
    if (text == end || (*end && strcmp(end, "\n"))) return -EINVAL;
    *value = raw; return 0;
}
static int of_property_read_string(struct device_node *node,
                                   const char *name, const char **value) {
    assert(node && !strcmp(name, "qcom,proc-img-to-load"));
    if (string_missing) return -EINVAL;
    *value = wrong_image ? "adsp" : "cdsp"; return 0;
}
static int of_property_read_u32(struct device_node *node,
                                const char *name, u32 *value) {
    assert(node && !strcmp(name, "qcom,rproc-handle"));
    if (handle_missing) return -EINVAL;
    *value = 42; return 0;
}
#define IS_ERR(ptr) ((uintptr_t)(ptr) >= (uintptr_t)-4095)
#define PTR_ERR(ptr) ((int)(intptr_t)(ptr))
static struct rproc *rproc_get_by_phandle(u32 handle) {
    assert(handle == 42);
    if (lookup_error) return (struct rproc *)(intptr_t)lookup_error;
    if (lookup_missing) return NULL;
    gets++; return &processor;
}
static void rproc_put(struct rproc *rproc) {
    assert(rproc == &processor && put_count < gets); put_count++;
}
static int rproc_boot(struct rproc *rproc) {
    assert(rproc == &processor && locked); boots++; return boot_error;
}
static int rproc_shutdown(struct rproc *rproc) {
    assert(rproc == &processor && locked); shutdowns++; return shutdown_error;
}
static void *devm_kzalloc(struct device *dev, size_t size, int flags) {
    assert(dev && size == sizeof(allocated) && flags == GFP_KERNEL);
    if (alloc_fail) return NULL;
    memset(&allocated, 0, sizeof(allocated)); return &allocated;
}
static struct kobject *kobject_create_and_add(const char *name, struct kobject *parent) {
    assert(locked && !strcmp(name, "boot_cdsp") && parent == kernel_kobj);
    if (kobject_fail) return NULL;
    kobjects++; return &boot_kobj;
}
static void kobject_put(struct kobject *kobj) {
    assert(kobj == &boot_kobj && kobject_puts < kobjects); kobject_puts++;
}
static int sysfs_create_file(struct kobject *kobj, const struct attribute *attr) {
    assert(locked && kobj == &boot_kobj && attr == &cdsp_boot_attribute.attr);
    if (sysfs_error) return sysfs_error;
    sysfs_created++; return 0;
}
static void sysfs_remove_file(struct kobject *kobj, const struct attribute *attr) {
    assert(!locked && cdsp_loader_owner && kobj == &boot_kobj);
    assert(attr == &cdsp_boot_attribute.attr); sysfs_removed++;
}
static void platform_set_drvdata(struct platform_device *pdev, void *data) { pdev->data = data; }
static void *platform_get_drvdata(struct platform_device *pdev) { return pdev->data; }
static int dev_err_probe(struct device *dev, int error, const char *message) {
    assert(dev && message); errors++; return error;
}
#define dev_err(...) (++errors)
#define dev_info(...) ((void)0)
'''

MAIN = r'''
int main(int argc, char **argv) {
    assert(argc == 2);
    struct device_node node = {0};
    struct platform_device pdev = {.dev = {.of_node = &node}};
    const char *case_name = argv[1];
    int expected = 0;
    if (!strcmp(case_name, "no-node")) { pdev.dev.of_node = NULL; expected = -EINVAL; }
    else if (!strcmp(case_name, "missing-image")) { string_missing = true; expected = -EINVAL; }
    else if (!strcmp(case_name, "wrong-image")) { wrong_image = true; expected = -EINVAL; }
    else if (!strcmp(case_name, "missing-phandle")) { handle_missing = true; expected = -EINVAL; }
    else if (!strcmp(case_name, "defer")) { lookup_missing = true; expected = -EPROBE_DEFER; }
    else if (!strcmp(case_name, "lookup-error")) { lookup_error = -EIO; expected = -EIO; }
    else if (!strcmp(case_name, "allocation")) { alloc_fail = true; expected = -ENOMEM; }
    else if (!strcmp(case_name, "kobject")) { kobject_fail = true; expected = -ENOMEM; }
    else if (!strcmp(case_name, "sysfs")) { sysfs_error = -EACCES; expected = -EACCES; }
    if (expected) {
        assert(cdsp_loader_probe(&pdev) == expected);
        assert(!pdev.data && !cdsp_loader_owner && !boots);
        assert(gets == put_count && kobjects == kobject_puts && !locked);
        puts("ok"); return 0;
    }
    assert(cdsp_loader_probe(&pdev) == 0);
    assert(cdsp_loader_owner && !cdsp_loader_owner->boot_owned && !boots);
    if (!strcmp(case_name, "parse")) {
        assert(cdsp_boot_store(&boot_kobj, NULL, "bad", 3) == -EINVAL);
        assert(cdsp_boot_store(&boot_kobj, NULL, "2", 1) == -EINVAL);
        assert(cdsp_boot_store(&boot_kobj, NULL, "-1", 2) == -EINVAL);
        assert(!boots);
    } else if (!strcmp(case_name, "wrong-kobject")) {
        assert(cdsp_boot_store(&unrelated_kobj, NULL, "1", 1) == -ENODEV);
    } else if (!strcmp(case_name, "duplicate")) {
        /* devm allocation is represented by one fixture, so reserve the
         * singleton via a separate object before the second probe. */
        struct cdsp_loader first = *cdsp_loader_owner;
        cdsp_loader_owner = &first;
        struct platform_device another = {.dev = {.of_node = &node}};
        assert(cdsp_loader_probe(&another) == -EBUSY);
        assert(!another.data && gets == 2 && put_count == 1);
        allocated = first; cdsp_loader_owner = &allocated; pdev.data = &allocated;
    } else if (!strcmp(case_name, "boot-error")) {
        boot_error = -EIO;
        assert(cdsp_boot_store(&boot_kobj, NULL, "1", 1) == -EIO);
        assert(!cdsp_loader_owner->boot_owned && boots == 1 && errors);
    } else if (!strcmp(case_name, "shutdown-error")) {
        assert(cdsp_boot_store(&boot_kobj, NULL, "1", 1) == 1);
        shutdown_error = -EIO;
        assert(cdsp_boot_store(&boot_kobj, NULL, "0", 1) == -EIO);
        assert(cdsp_loader_owner->boot_owned && shutdowns == 1);
        shutdown_error = 0;
    } else if (!strcmp(case_name, "idempotent")) {
        assert(cdsp_boot_store(&boot_kobj, NULL, "0", 1) == 1 && !shutdowns);
        assert(cdsp_boot_store(&boot_kobj, NULL, "1\n", 2) == 2);
        assert(cdsp_boot_store(&boot_kobj, NULL, "1", 1) == 1 && boots == 1);
        assert(cdsp_boot_store(&boot_kobj, NULL, "0", 1) == 1 && shutdowns == 1);
        assert(cdsp_boot_store(&boot_kobj, NULL, "0", 1) == 1 && shutdowns == 1);
    } else if (!strcmp(case_name, "remove-owned")) {
        assert(cdsp_boot_store(&boot_kobj, NULL, "1", 1) == 1);
    } else if (strcmp(case_name, "probe")) {
        assert(!"unknown case");
    }
    cdsp_loader_remove(&pdev);
    assert(!pdev.data && !cdsp_loader_owner && gets == put_count);
    assert(sysfs_created == sysfs_removed && kobjects == kobject_puts && !locked);
    assert(cdsp_boot_store(&boot_kobj, NULL, "1", 1) == -ENODEV);
    if (!strcmp(case_name, "remove-owned")) assert(shutdowns == 1);
    if (!strcmp(case_name, "probe")) assert(!boots && !shutdowns);
    puts("ok"); return 0;
}
'''


class CdspLoaderTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SOURCE.read_text()
        body = SHIM
        for signature in ("static int cdsp_loader_set_boot(",
                          "static ssize_t cdsp_boot_store(",
                          "static int cdsp_loader_probe(",
                          "static void cdsp_loader_remove("):
            body += production_function(text, signature)
        cls.compile(body + MAIN, "liuqin-cdsp-loader-", extra_flags=("-Werror",))

    def test_real_remoteproc_ownership_and_all_failures(self):
        cases = ("no-node", "missing-image", "wrong-image", "missing-phandle", "defer",
                 "lookup-error", "allocation", "kobject", "sysfs", "probe", "parse",
                 "wrong-kobject", "duplicate", "boot-error", "shutdown-error",
                 "idempotent", "remove-owned")
        for case in cases:
            with self.subTest(case=case):
                self.check(case)

    def test_exact_stock_interface_and_no_autoboot_or_abi_bypass(self):
        text = SOURCE.read_text()
        self.assertIn('__ATTR(boot, 0220, NULL, cdsp_boot_store)', text)
        self.assertIn('kobject_create_and_add("boot_cdsp", kernel_kobj)', text)
        self.assertIn('.compatible = "qcom,cdsp-loader"', text)
        self.assertIn('"qcom,rproc-handle"', text)
        self.assertNotIn("rproc_boot(", production_function(text, "static int cdsp_loader_probe("))
        self.assertIn("sysfs_remove_file(", production_function(text, "static void cdsp_loader_remove("))
        self.assertNotIn("setprop", text)
        self.assertNotIn("request_firmware", text)


if __name__ == "__main__":
    unittest.main()
