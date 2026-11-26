#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Exercise production SimpleDRM mapping/flush and OF address-translation code."""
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
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint32_t __be32;
typedef uint64_t resource_size_t;
#define __iomem
#define IORESOURCE_SYSTEM_RAM 1
#define IORES_DESC_NONE 0
#define REGION_DISJOINT 0
#define REGION_INTERSECTS 1
#define REGION_MIXED 2
#define MEMREMAP_WB 1
#define MEMREMAP_WC 4
#define IS_ENABLED(option) (option)
static bool cache_api = true;
#define CONFIG_ARCH_HAS_PMEM_API cache_api
#define ERR_PTR(err) ((void *)(intptr_t)(err))
#define IS_ERR(ptr) ((uintptr_t)(ptr) >= (uintptr_t)-4095)
#define PTR_ERR(ptr) ((int)(intptr_t)(ptr))
#define check_mul_overflow(a, b, out) __builtin_mul_overflow(a, b, out)
#define drm_err(...) ((void)0)
#define drm_warn(...) ((void)0)
#define drm_dbg(...) ((void)0)
#define pr_debug(...) ((void)0)
#define of_dump_addr(...) ((void)0)
#define OF_BAD_ADDR UINT64_MAX
struct device { int unused; };
struct drm_driver { const char *name; };
struct drm_device { struct device *dev; struct drm_driver *driver; };
struct drm_format_info { unsigned cpp; };
static uint64_t drm_format_info_min_pitch(const struct drm_format_info *format,
                                         unsigned plane, unsigned width)
{ (void)plane; return (uint64_t)format->cpp * width; }
struct resource { resource_size_t start, end; };
static resource_size_t resource_size(const struct resource *res)
{ return res->end - res->start + 1; }
struct iosys_map { void *vaddr; bool is_iomem; };
static void iosys_map_set_vaddr(struct iosys_map *map, void *addr)
{ map->vaddr = addr; map->is_iomem = false; }
static void iosys_map_set_vaddr_iomem(struct iosys_map *map, void *addr)
{ map->vaddr = addr; map->is_iomem = true; }
struct drm_rect { int x1, y1, x2, y2; };
struct simpledrm_device {
    struct drm_device dev;
    struct iosys_map screen_base;
    size_t screen_size;
    bool screen_cached;
    unsigned pitch;
    struct { unsigned hdisplay, vdisplay; } mode;
};
#define FB_SIZE (7200UL * 2880)
static unsigned char *buffer;
static int ram_kind = REGION_DISJOINT, aperture_error, mapping_error;
static bool request_error;
static unsigned apertures, requests, memremaps, ioremaps, flushes;
static unsigned long mapping_flags;
static void *flush_address;
static size_t flush_size;
static int region_intersects(resource_size_t start, resource_size_t size,
                              unsigned flags, unsigned desc)
{ (void)start; (void)size; (void)flags; (void)desc; return ram_kind; }
static int devm_aperture_acquire_from_firmware(struct drm_device *dev,
                                              resource_size_t start, resource_size_t size)
{ (void)dev; (void)start; (void)size; apertures++; return aperture_error; }
static void *devm_memremap(struct device *dev, resource_size_t start,
                          resource_size_t size, unsigned long flags)
{
    (void)dev; (void)start; (void)size;
    memremaps++; mapping_flags = flags;
    return mapping_error ? ERR_PTR(mapping_error) : buffer;
}
static struct resource requested;
static struct resource *devm_request_mem_region(struct device *dev, resource_size_t start,
                                                resource_size_t size, const char *name)
{
    (void)dev; (void)name; requests++;
    requested = (struct resource){ start, start + size - 1 };
    return request_error ? NULL : &requested;
}
static void *devm_ioremap_wc(struct device *dev, resource_size_t start, resource_size_t size)
{ (void)dev; (void)start; (void)size; ioremaps++; return mapping_error ? NULL : buffer; }
static void arch_wb_cache_pmem(void *addr, size_t size)
{
    assert(addr >= (void *)buffer && addr <= (void *)(buffer + FB_SIZE));
    assert(size > 0 && size <= FB_SIZE - ((unsigned char *)addr - buffer));
    flushes++; flush_address = addr; flush_size = size;
}
struct device_node { bool ranges_present; };
struct of_bus {
    unsigned flag_cells;
    u64 (*map)(__be32 *, const __be32 *, int, int, int);
    int (*translate)(__be32 *, u64, int);
};
static const __be32 *of_get_property(struct device_node *node, const char *name,
                                     unsigned *length)
{
    static __be32 empty;
    assert(!strcmp(name, "ranges")); *length = 0;
    return node->ranges_present ? &empty : NULL;
}
static bool of_empty_ranges_quirk(struct device_node *node) { (void)node; return false; }
static u64 of_read_number(const __be32 *cells, int count)
{
    u64 result = 0;
    for (int i = 0; i < count; i++) result = (result << 32) | __builtin_bswap32(cells[i]);
    return result;
}
static int translate(__be32 *cells, u64 offset, int count)
{
    u64 addr = of_read_number(cells, count) + offset;
    for (int i = count - 1; i >= 0; i--) { cells[i] = __builtin_bswap32(addr); addr >>= 32; }
    return 0;
}
"""

CASES = r"""
int main(int argc, char **argv)
{
    assert(argc == 2);
    buffer = calloc(1, FB_SIZE);
    assert(buffer);
    struct device dev = { 0 };
    struct drm_driver driver = { "simpledrm" };
    struct simpledrm_device sdev = {
        .dev = { &dev, &driver }, .screen_size = FB_SIZE,
        .pitch = 7200, .mode = { 1800, 2880 }
    };
    struct resource res = { 0xb8000000, 0xb8000000 + FB_SIZE - 1 };
    const char *test = argv[1];
    if (!strcmp(test, "ram_reg") || !strcmp(test, "ram_memory_region")) {
        ram_kind = REGION_INTERSECTS;
        assert(!simpledrm_device_init_memory(&sdev, &res, !strcmp(test, "ram_memory_region")));
        assert(memremaps == 1 && mapping_flags == MEMREMAP_WB && !requests && !ioremaps);
        assert(sdev.screen_cached && !sdev.screen_base.is_iomem && sdev.screen_base.vaddr == buffer);
    } else if (!strcmp(test, "io_wc") || !strcmp(test, "io_resource_fallback")) {
        request_error = !strcmp(test, "io_resource_fallback");
        assert(!simpledrm_device_init_memory(&sdev, &res, false));
        assert(requests == 1 && ioremaps == 1 && !memremaps);
        assert(!sdev.screen_cached && sdev.screen_base.is_iomem);
    } else if (!strcmp(test, "system_wc")) {
        assert(!simpledrm_device_init_memory(&sdev, &res, true));
        assert(memremaps == 1 && mapping_flags == MEMREMAP_WC && !requests && !ioremaps);
        assert(!sdev.screen_cached && !sdev.screen_base.is_iomem);
    } else if (!strcmp(test, "missing_resource")) {
        assert(simpledrm_device_init_memory(&sdev, NULL, false) == -EINVAL && !apertures);
    } else if (!strcmp(test, "undersized") || !strcmp(test, "inverted") ||
               !strcmp(test, "empty_screen")) {
        if (!strcmp(test, "undersized")) res.end--;
        if (!strcmp(test, "inverted")) res.end = res.start - 1;
        if (!strcmp(test, "empty_screen")) sdev.screen_size = 0;
        assert(simpledrm_device_init_memory(&sdev, &res, false) == -EINVAL && !apertures);
    } else if (!strcmp(test, "mixed_range")) {
        ram_kind = REGION_MIXED;
        assert(simpledrm_device_init_memory(&sdev, &res, false) == -EINVAL && !apertures);
    } else if (!strcmp(test, "no_cache_api")) {
        ram_kind = REGION_INTERSECTS; cache_api = false;
        assert(simpledrm_device_init_memory(&sdev, &res, false) == -ENXIO && !apertures);
    } else if (!strcmp(test, "aperture_error")) {
        aperture_error = -EBUSY;
        assert(simpledrm_device_init_memory(&sdev, &res, false) == -EBUSY);
        assert(!memremaps && !requests && !ioremaps);
    } else if (!strcmp(test, "memremap_error")) {
        ram_kind = REGION_INTERSECTS; mapping_error = -EIO;
        assert(simpledrm_device_init_memory(&sdev, &res, false) == -EIO);
        assert(!sdev.screen_cached && !sdev.screen_base.vaddr && !ioremaps);
    } else if (!strcmp(test, "ioremap_error")) {
        mapping_error = -EIO;
        assert(simpledrm_device_init_memory(&sdev, &res, false) == -ENOMEM);
        assert(!sdev.screen_base.vaddr);
    } else if (!strcmp(test, "flush_full") || !strcmp(test, "flush_partial") ||
               !strcmp(test, "flush_invalid") || !strcmp(test, "flush_wc")) {
        sdev.screen_base.vaddr = buffer;
        sdev.screen_cached = strcmp(test, "flush_wc") != 0;
        if (!strcmp(test, "flush_partial")) {
            struct drm_rect clip = { 32, 2878, 80, 2880 };
            simpledrm_flush_screen(&sdev, &clip);
            assert(flushes == 1 && flush_address == buffer + 2878UL * 7200 && flush_size == 14400);
        } else if (!strcmp(test, "flush_invalid")) {
            struct drm_rect clips[] = { {0, -1, 1, 1}, {0, 0, 1, 2881}, {0, 2, 1, 2} };
            for (unsigned i = 0; i < 3; i++) simpledrm_flush_screen(&sdev, &clips[i]);
            assert(!flushes);
        } else {
            simpledrm_flush_screen(&sdev, NULL);
            if (sdev.screen_cached)
                assert(flushes == 1 && flush_address == buffer && flush_size == FB_SIZE);
            else assert(!flushes);
        }
    } else if (!strcmp(test, "layout_native") || !strcmp(test, "short_stride") ||
               !strcmp(test, "invalid_geometry")) {
        struct drm_format_info format = { 4 };
        size_t size = 0;
        if (!strcmp(test, "layout_native")) {
            assert(!simplefb_get_validated_size(&sdev.dev, 1800, 2880, 7200, &format, &size));
            assert(size == FB_SIZE);
        } else if (!strcmp(test, "short_stride")) {
            assert(simplefb_get_validated_size(&sdev.dev, 1800, 2880, 7196, &format, &size) == -EINVAL);
        } else {
            assert(simplefb_get_validated_size(&sdev.dev, 0, 2880, 7200, &format, &size) == -EINVAL);
            assert(simplefb_get_validated_size(&sdev.dev, 1800, -1, 7200, &format, &size) == -EINVAL);
        }
    } else if (!strcmp(test, "of_missing_ranges") || !strcmp(test, "of_identity_ranges")) {
        struct device_node chosen = { !strcmp(test, "of_identity_ranges") };
        struct of_bus bus = { .translate = translate };
        __be32 address[] = { 0, __builtin_bswap32(0xb8000000U) };
        int ret = of_translate_one(&chosen, &bus, &bus, address, 2, 2, 2, "ranges");
        assert(ret == (chosen.ranges_present ? 0 : 1));
        assert(of_read_number(address, 2) == 0xb8000000U);
    } else { assert(!"unknown test case"); }
    free(buffer);
    return 0;
}
"""


class SimpleDrmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-simpledrm-test-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.source = (KERNEL / "drivers/gpu/drm/tiny/simpledrm.c").read_text()
        body = "".join(function_source(cls.source, name) for name in (
            "static int simplefb_get_validated_size(",
            "static int simpledrm_device_init_memory(",
            "static void simpledrm_flush_screen("))
        body += function_source((KERNEL / "drivers/of/address.c").read_text(),
                                "static int of_translate_one(")
        path = Path(cls.tmp.name) / "simpledrm.c"
        path.write_text(SHIM + body + CASES)
        cls.binary = Path(cls.tmp.name) / "simpledrm-test"
        result = subprocess.run(
            shlex.split(os.environ.get("HOSTCC", "cc")) +
            ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter",
             "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
             str(path), "-o", str(cls.binary)], capture_output=True, text=True, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, case):
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_atomic_paths_write_back_the_cache(self):
        update = function_source(self.source, "static void simpledrm_primary_plane_helper_atomic_update(")
        disable = function_source(self.source, "static void simpledrm_primary_plane_helper_atomic_disable(")
        self.assertLess(update.index("drm_fb_blit("), update.index("simpledrm_flush_screen("))
        self.assertLess(disable.index("iosys_map_memset("), disable.index("simpledrm_flush_screen("))


def case_test(case):
    def test(self):
        self.check_case(case)
    return test


for _case in ("ram_reg", "ram_memory_region", "io_wc", "io_resource_fallback", "system_wc",
              "missing_resource", "undersized", "inverted", "empty_screen", "mixed_range",
              "no_cache_api", "aperture_error", "memremap_error", "ioremap_error",
              "flush_full", "flush_partial", "flush_invalid", "flush_wc", "layout_native",
              "short_stride", "invalid_geometry", "of_missing_ranges", "of_identity_ranges"):
    setattr(SimpleDrmTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
