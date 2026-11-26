#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Test advertised recovery formats and real pitched RGB/BGR pixel conversion."""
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
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint32_t __u32;
typedef uint32_t __le32;
#define __iomem
#define ARRAY_SIZE(array) (sizeof(array) / sizeof((array)[0]))
#define DRM_FORMAT_MAX_PLANES 4
#define fourcc_code(a, b, c, d) ((__u32)(a) | ((__u32)(b) << 8) | ((__u32)(c) << 16) | ((__u32)(d) << 24))
PRODUCTION_FOURCC_DEFINES
#define GENMASK(high, low) ((UINT32_MAX >> (31 - (high))) & (UINT32_MAX << (low)))
#define le32_to_cpu(value) (value)
#define cpu_to_le32(value) (value)
#define GFP_KERNEL 0
#define ARCH_KMALLOC_MINALIGN 16
#define round_up(value, alignment) (((value) + (alignment) - 1) & ~((alignment) - 1))
#define DIV_ROUND_UP(value, divisor) (((value) + (divisor) - 1) / (divisor))
#define drm_warn(...) ((void)0)
#define drm_info(...) ((void)0)
#define drm_dbg_kms(...) ((void)0)
static unsigned warnings;
#define drm_warn_once(...) (++warnings)
struct drm_device { int unused; };
struct drm_format_info { u32 format; unsigned cpp[4], num_planes; };
struct drm_framebuffer {
    struct drm_device *dev;
    const struct drm_format_info *format;
    unsigned pitches[4];
};
struct drm_rect { int x1, y1, x2, y2; };
static unsigned drm_rect_width(const struct drm_rect *rect) { return rect->x2 - rect->x1; }
static unsigned drm_rect_height(const struct drm_rect *rect) { return rect->y2 - rect->y1; }
static unsigned drm_format_info_bpp(const struct drm_format_info *format, unsigned plane)
{ return format->cpp[plane] * 8; }
struct iosys_map {
    union { void *vaddr; void *vaddr_iomem; };
    bool is_iomem;
};
static void iosys_map_incr(struct iosys_map *map, size_t offset) { map->vaddr += offset; }
static void iosys_map_memcpy_to(struct iosys_map *map, size_t offset, const void *src, size_t size)
{ memcpy(map->vaddr + offset, src, size); }
static void memcpy_toio(void *destination, const void *source, size_t size)
{ memcpy(destination, source, size); }
static bool fail_allocation;
static void *kmalloc(size_t size, unsigned flags)
{ (void)flags; return fail_allocation ? NULL : malloc(size); }
static void kfree(void *pointer) { free(pointer); }
/* Unrelated conversions are never expected in the tested paths. */
#define drm_fb_swab(...) abort()
#define drm_fb_xrgb8888_to_rgb565(...) abort()
#define drm_fb_xrgb8888_to_xrgb1555(...) abort()
#define drm_fb_xrgb8888_to_argb1555(...) abort()
#define drm_fb_xrgb8888_to_rgba5551(...) abort()
#define drm_fb_xrgb8888_to_rgb888(...) abort()
#define drm_fb_xrgb8888_to_xrgb2101010(...) abort()
#define drm_fb_xrgb8888_to_argb2101010(...) abort()
"""

CASES = r"""
static u32 swapped(u32 value, bool alpha)
{
    return (value & 0x0000ff00) | ((value & 0x00ff0000) >> 16) |
           ((value & 0x000000ff) << 16) | (alpha ? 0xff000000 : value & 0xff000000);
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    const char *test = argv[1];
    struct drm_device device = { 0 };
    u32 formats[4] = { 0xa5a5a5a5, 0xa5a5a5a5, 0xa5a5a5a5, 0xa5a5a5a5 };
    if (!strcmp(test, "advertise_argb") || !strcmp(test, "advertise_xrgb")) {
        u32 native = !strcmp(test, "advertise_argb") ? DRM_FORMAT_ARGB8888 : DRM_FORMAT_XRGB8888;
        size_t count = simpledrm_get_supported_formats(&device, native, formats, 4);
        assert(count == 2 && formats[0] == DRM_FORMAT_XRGB8888 && formats[1] == DRM_FORMAT_XBGR8888);
        assert(formats[2] == 0xa5a5a5a5);
        return 0;
    } else if (!strcmp(test, "capacity_zero") || !strcmp(test, "capacity_one")) {
        size_t capacity = !strcmp(test, "capacity_zero") ? 0 : 1;
        assert(simpledrm_get_supported_formats(&device, DRM_FORMAT_ARGB8888, formats, capacity) == capacity);
        assert(formats[capacity] == 0xa5a5a5a5);
        return 0;
    } else if (!strcmp(test, "rgb565_no_bgr_emulation")) {
        size_t count = simpledrm_get_supported_formats(&device, DRM_FORMAT_RGB565, formats, 4);
        assert(count == 2 && formats[0] == DRM_FORMAT_RGB565 && formats[1] == DRM_FORMAT_XRGB8888);
        return 0;
    }

    u32 source[12], target[14];
    for (unsigned i = 0; i < 12; i++)
        source[i] = 0x99000000 | ((0x30 + i) << 16) | ((0x20 + i) << 8) | (0x10 + i);
    memset(target, 0xa5, sizeof(target));
    struct drm_format_info format = { DRM_FORMAT_XBGR8888, {4}, 1 };
    struct drm_framebuffer fb = { &device, &format, {16} };
    struct drm_rect clip = { 1, 1, 3, 3 };
    struct iosys_map src = { .vaddr = source }, dst = { .vaddr = target + 2 };
    unsigned pitch = 20;
    u32 destination_format = DRM_FORMAT_ARGB8888;
    bool alpha = true, swap = true, identity = false;
    if (!strcmp(test, "xbgr_to_xrgb")) { destination_format = DRM_FORMAT_XRGB8888; alpha = false; }
    else if (!strcmp(test, "xbgr_to_argb_io")) dst.is_iomem = true;
    else if (!strcmp(test, "legacy_xrgb_to_argb")) { format.format = DRM_FORMAT_XRGB8888; swap = false; }
    else if (!strcmp(test, "legacy_xrgb_to_abgr")) {
        format.format = DRM_FORMAT_XRGB8888; destination_format = DRM_FORMAT_ABGR8888;
    } else if (!strcmp(test, "identity_xrgb")) {
        format.format = destination_format = DRM_FORMAT_XRGB8888; identity = true;
    } else if (!strcmp(test, "allocation_failure") || !strcmp(test, "io_allocation_failure")) {
        fail_allocation = true; dst.is_iomem = !strcmp(test, "io_allocation_failure");
    } else if (!strcmp(test, "unsupported_conversion")) destination_format = DRM_FORMAT_RGB565;
    else if (!strcmp(test, "default_destination_pitch")) pitch = 0;
    else if (!strcmp(test, "rgba_color_channels")) {
        source[5] = 0x000000ff; source[6] = 0x0000ff00;
        source[9] = 0x00ff0000; source[10] = 0x00332211;
    } else if (strcmp(test, "xbgr_to_argb")) assert(!"unknown case");

    int ret = drm_fb_blit(&dst, pitch ? &pitch : NULL, destination_format, &src, &fb, &clip);
    if (fail_allocation || !strcmp(test, "unsupported_conversion")) {
        assert(ret == (fail_allocation ? -ENOMEM : -EINVAL));
        for (unsigned i = 0; i < 14; i++) assert(target[i] == 0xa5a5a5a5);
        return 0;
    }
    assert(ret == 0 && !warnings);
    unsigned locations[] = { 2, 3, pitch ? 7 : 4, pitch ? 8 : 5 };
    unsigned inputs[] = { 5, 6, 9, 10 };
    for (unsigned i = 0; i < 4; i++) {
        u32 expected = identity ? source[inputs[i]] : swap ? swapped(source[inputs[i]], alpha) :
                       source[inputs[i]] | 0xff000000;
        assert(target[locations[i]] == expected);
    }
    if (!strcmp(test, "rgba_color_channels")) {
        assert(target[2] == 0xffff0000 && target[3] == 0xff00ff00);
        assert(target[7] == 0xff0000ff && target[8] == 0xff112233);
    }
    for (unsigned i = 0; i < 14; i++) {
        bool written = false;
        for (unsigned j = 0; j < 4; j++) written |= i == locations[j];
        if (!written) assert(target[i] == 0xa5a5a5a5);
    }
    return 0;
}
"""


class SimpleDrmFormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-simpledrm-formats-")
        cls.addClassCleanup(cls.tmp.cleanup)
        helper = (KERNEL / "drivers/gpu/drm/drm_format_helper.c").read_text()
        cls.simpledrm = (KERNEL / "drivers/gpu/drm/tiny/simpledrm.c").read_text()
        body = "".join(function_source(helper, name) for name in (
            "static unsigned int clip_offset(", "static int __drm_fb_xfrm(",
            "static int __drm_fb_xfrm_toio(", "static int drm_fb_xfrm(", "void drm_fb_memcpy(",
            "static void drm_fb_xrgb8888_to_argb8888_line(", "void drm_fb_xrgb8888_to_argb8888(",
            "static void drm_fb_xrgb8888_to_abgr8888_line(", "static void drm_fb_xrgb8888_to_abgr8888(",
            "static void drm_fb_xrgb8888_to_xbgr8888_line(", "static void drm_fb_xrgb8888_to_xbgr8888(",
            "int drm_fb_blit(", "static uint32_t drm_fb_nonalpha_fourcc(",
            "static bool is_listed_fourcc(", "size_t drm_fb_build_fourcc_list("))
        body += function_source(cls.simpledrm, "static size_t simpledrm_get_supported_formats(")
        fourcc = (KERNEL / "include/uapi/drm/drm_fourcc.h").read_text()
        names = set(re.findall(r"\bDRM_FORMAT_[A-Z0-9_]+\b", body + CASES)) - {"DRM_FORMAT_MAX_PLANES"}
        definitions = []
        for name in sorted(names):
            definitions.append(re.search(r"^#define\s+" + name + r"\s+[^\n]+", fourcc, re.M).group())
        path = Path(cls.tmp.name) / "formats.c"
        path.write_text(SHIM.replace("PRODUCTION_FOURCC_DEFINES", "\n".join(definitions)) + body + CASES)
        cls.binary = Path(cls.tmp.name) / "formats-test"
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

    def test_atomic_blits_use_bounded_clip_and_check_errors(self):
        update = function_source(self.simpledrm, "static void simpledrm_primary_plane_helper_atomic_update(")
        self.assertIn("shadow_plane_state->data, fb, &dst_clip)", update)
        self.assertRegex(update, r"if \(ret\)\s*\{[^}]*continue;")


def case_test(case):
    def test(self):
        self.check_case(case)
    return test


for _case in ("advertise_argb", "advertise_xrgb", "capacity_zero", "capacity_one",
              "rgb565_no_bgr_emulation", "xbgr_to_argb", "xbgr_to_xrgb", "xbgr_to_argb_io",
              "legacy_xrgb_to_argb", "legacy_xrgb_to_abgr", "identity_xrgb", "allocation_failure",
              "io_allocation_failure", "unsupported_conversion", "default_destination_pitch",
              "rgba_color_channels"):
    setattr(SimpleDrmFormatTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
