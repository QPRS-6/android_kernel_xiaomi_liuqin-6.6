#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the real display PRIME selector and 6.6 import/map helpers with mocks."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

KERNEL = Path(__file__).resolve().parents[3]
DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers"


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
#include <stdio.h>
#include <string.h>
#define ERR_PTR(e) ((void *)(intptr_t)(e))
#define PTR_ERR(p) ((int)(intptr_t)(p))
#define ERR_CAST(p) ((void *)(p))
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define DRM_ERROR(...) ((void)0)
#define dev_info_once(...) ((void)0)
#define might_sleep() ((void)0)
#define WARN_ON(x) (assert(!(x)), false)
#define MSM_SMMU_DOMAIN_UNSECURE 0
enum dma_data_direction { DMA_BIDIRECTIONAL };
struct device { bool smmu; };
struct dma_resv { bool locked; int locks, unlocks; };
struct dma_buf_ops { int unused; };
struct dma_buf;
struct dma_buf_attachment { struct dma_buf *dmabuf; struct device *dev; };
struct sg_table { int unused; };
struct drm_device;
struct drm_gem_object { struct drm_device *dev; struct dma_buf_attachment *import_attach;
    struct dma_resv *resv; int refs; };
struct drm_driver { struct drm_gem_object *(*gem_prime_import_sg_table)(struct drm_device *,
    struct dma_buf_attachment *, struct sg_table *); };
struct drm_device { struct device *dev; struct drm_driver *driver; void *dev_private; };
struct dma_buf { const struct dma_buf_ops *ops; void *priv; struct dma_resv *resv; int refs; };
struct msm_kms;
struct msm_kms_funcs { struct device *(*get_address_space_device)(struct msm_kms *, unsigned); };
struct msm_kms { const struct msm_kms_funcs *funcs; };
struct msm_drm_private { struct msm_kms *kms; };
static int platform_bus_type;
static bool has_iommu = true, low_physical;
static const struct dma_buf_ops drm_gem_prime_dmabuf_ops, foreign_ops;
static struct dma_buf_attachment attachment;
static struct sg_table sg;
static struct drm_gem_object imported;
static struct device *selected;
static int attach_error, map_error, import_error;
static int attach_calls, detach_calls, map_calls, unmap_calls, import_calls, outstanding;
static bool iommu_present(void *bus) { assert(bus == &platform_bus_type); return has_iommu; }
static struct device *select_smmu(struct msm_kms *kms, unsigned domain)
{ assert(kms && domain == MSM_SMMU_DOMAIN_UNSECURE); return selected; }
static void drm_gem_object_get(struct drm_gem_object *obj) { obj->refs++; }
static void get_dma_buf(struct dma_buf *buf) { buf->refs++; }
static void dma_buf_put(struct dma_buf *buf) { assert(buf->refs > 1); buf->refs--; }
static struct dma_buf_attachment *dma_buf_attach(struct dma_buf *buf, struct device *dev)
{
    attach_calls++;
    if (attach_error) return ERR_PTR(attach_error);
    assert(!outstanding && dev && !IS_ERR(dev));
    attachment = (struct dma_buf_attachment){.dmabuf = buf, .dev = dev};
    outstanding++;
    return &attachment;
}
static void dma_buf_detach(struct dma_buf *buf, struct dma_buf_attachment *a)
{ assert(a == &attachment && a->dmabuf == buf && outstanding == 1); detach_calls++; outstanding--; }
static void dma_resv_lock(struct dma_resv *resv, void *ctx)
{ assert(!resv->locked && !ctx); resv->locked = true; resv->locks++; }
static void dma_resv_unlock(struct dma_resv *resv)
{ assert(resv->locked); resv->locked = false; resv->unlocks++; }
static struct sg_table *dma_buf_map_attachment(struct dma_buf_attachment *a, enum dma_data_direction dir)
{
    assert(a && a->dmabuf->resv->locked && dir == DMA_BIDIRECTIONAL);
    map_calls++;
    if (map_error) return ERR_PTR(map_error);
    /* This models the observed high-RAM overflow on the default DRM device. */
    if (!a->dev->smmu && !low_physical) return ERR_PTR(-EOVERFLOW);
    return &sg;
}
static void dma_buf_unmap_attachment(struct dma_buf_attachment *a, struct sg_table *table,
    enum dma_data_direction dir)
{
    assert(a && a->dmabuf->resv->locked && table == &sg && dir == DMA_BIDIRECTIONAL);
    unmap_calls++;
}
static struct drm_gem_object *import_sg(struct drm_device *dev,
    struct dma_buf_attachment *a, struct sg_table *table)
{
    assert(a == &attachment && table == &sg && !a->dmabuf->resv->locked);
    import_calls++;
    if (import_error) return ERR_PTR(import_error);
    imported = (struct drm_gem_object){.dev = dev, .refs = 1};
    return &imported;
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct device drm_platform = {.smmu = false}, context = {.smmu = true};
    struct dma_resv resv = {0};
    struct msm_kms_funcs funcs = {.get_address_space_device = select_smmu};
    struct msm_kms kms = {.funcs = &funcs};
    struct msm_drm_private priv = {.kms = &kms};
    struct drm_driver driver = {.gem_prime_import_sg_table = import_sg};
    struct drm_device dev = {.dev = &drm_platform, .driver = &driver, .dev_private = &priv};
    unsigned char foreign_private[1] = {0};
    struct dma_buf buf = {.ops = &foreign_ops, .priv = foreign_private, .resv = &resv, .refs = 1};
    struct drm_gem_object self = {.dev = &dev, .refs = 1};
    struct dma_buf *arg = &buf;
    selected = &context;
    int expected = 0;
    if (!strcmp(argv[1], "null_buf")) { arg = NULL; expected = -EINVAL; }
    else if (!strcmp(argv[1], "null_private")) { dev.dev_private = NULL; expected = -EINVAL; }
    else if (!strcmp(argv[1], "null_kms")) { priv.kms = NULL; expected = -EINVAL; }
    else if (!strcmp(argv[1], "null_funcs")) { kms.funcs = NULL; expected = -EINVAL; }
    else if (!strcmp(argv[1], "null_getter")) { funcs.get_address_space_device = NULL; expected = -EINVAL; }
    else if (!strcmp(argv[1], "missing_domain")) { selected = NULL; expected = -EAGAIN; }
    else if (!strcmp(argv[1], "domain_error")) { selected = ERR_PTR(-ENODEV); expected = -ENODEV; }
    else if (!strcmp(argv[1], "missing_sg_import")) { driver.gem_prime_import_sg_table = NULL; expected = -EINVAL; }
    else if (!strcmp(argv[1], "attach_error")) { attach_error = -ENOMEM; expected = -ENOMEM; }
    else if (!strcmp(argv[1], "map_error")) { map_error = -ENOMEM; expected = -ENOMEM; }
    else if (!strcmp(argv[1], "import_error")) { import_error = -EINVAL; expected = -EINVAL; }
    else if (!strcmp(argv[1], "self_import")) { buf.ops = &drm_gem_prime_dmabuf_ops; buf.priv = &self; }
    else if (!strcmp(argv[1], "no_iommu_low_ram")) { has_iommu = false; low_physical = true; }
    else assert(!strcmp(argv[1], "high_ram_uses_smmu") || !strcmp(argv[1], "foreign_private_not_gem"));
    struct drm_gem_object *obj = msm_gem_prime_import(&dev, arg);
    if (expected) {
        assert(IS_ERR(obj) && PTR_ERR(obj) == expected);
        assert(buf.refs == 1 && outstanding == 0);
        if (expected == -EAGAIN || selected == ERR_PTR(-ENODEV)) assert(attach_calls == 0 && map_calls == 0);
        if (map_error) assert(attach_calls == 1 && detach_calls == 1 && unmap_calls == 0);
        if (import_error) assert(unmap_calls == 1 && detach_calls == 1);
    } else if (obj == &self) {
        assert(self.refs == 2 && buf.refs == 1 && attach_calls == 0 && map_calls == 0);
        self.refs--;
    } else {
        assert(obj == &imported && obj->resv == &resv && obj->import_attach == &attachment);
        assert(buf.refs == 2 && map_calls == 1 && import_calls == 1 && outstanding == 1);
        assert(attachment.dev == (has_iommu ? &context : &drm_platform));
        dma_buf_unmap_attachment_unlocked(obj->import_attach, &sg, DMA_BIDIRECTIONAL);
        dma_buf_detach(&buf, obj->import_attach);
        dma_buf_put(&buf);
        assert(buf.refs == 1 && outstanding == 0);
    }
    assert(!resv.locked && resv.locks == resv.unlocks);
    return 0;
}
"""


class DisplayPrimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-display-prime-",
                                             dir=os.environ.get("TMPDIR", "/tmp/opencode"))
        cls.addClassCleanup(cls.tmp.cleanup)
        dmabuf = (KERNEL / "drivers/dma-buf/dma-buf.c").read_text()
        prime = (KERNEL / "drivers/gpu/drm/drm_prime.c").read_text()
        selector = (DISPLAY / "msm/msm_gem_prime.c").read_text()
        body = function_source(dmabuf, "struct sg_table *\ndma_buf_map_attachment_unlocked(")
        body += function_source(dmabuf, "void dma_buf_unmap_attachment_unlocked(")
        body += function_source(prime, "struct drm_gem_object *drm_gem_prime_import_dev(")
        body += function_source(selector, "struct drm_gem_object *msm_gem_prime_import(")
        path = Path(cls.tmp.name) / "prime.c"
        path.write_text(SHIM + body + CASES)
        cls.binary = Path(cls.tmp.name) / "prime-test"
        result = subprocess.run(shlex.split(os.environ.get("HOSTCC", "cc")) +
                                ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra",
                                 "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                                 str(path), "-o", str(cls.binary)],
                                capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_driver_wires_smmu_selector(self):
        source = (DISPLAY / "msm/msm_drv.c").read_text()
        self.assertRegex(source, r"\.gem_prime_import\s*=\s*msm_gem_prime_import,")

    def test_selector_leaves_refcount_and_locking_to_66_helper(self):
        source = function_source((DISPLAY / "msm/msm_gem_prime.c").read_text(),
                                 "struct drm_gem_object *msm_gem_prime_import(")
        self.assertIn("drm_gem_prime_import_dev(dev, dma_buf, attach_dev)", source)
        self.assertNotIn("dma_buf->priv", source)
        self.assertNotIn("get_dma_buf(", source)
        self.assertNotIn("DMA_ATTR_DELAYED_UNMAP", source)


def case_test(name):
    def test(self):
        self.check_case(name)
    return test


for _case in ("null_buf", "null_private", "null_kms", "null_funcs", "null_getter", "missing_domain",
              "domain_error", "missing_sg_import", "attach_error", "map_error", "import_error",
              "self_import", "no_iommu_low_ram", "high_ram_uses_smmu", "foreign_private_not_gem"):
    setattr(DisplayPrimeTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
