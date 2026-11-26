#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run real catalog/selector and 6.6 core pixel-format checks with host shims."""
import os
from pathlib import Path
import re
import shlex
import shutil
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
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define __user
#include <drm/drm_fourcc.h>
#include <drm/sde_drm.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
struct sde_format_extended { uint32_t fourcc_format; uint64_t modifier; };
struct sde_sspp_sub_blks {
    const struct sde_format_extended *format_list, *virt_format_list;
};
struct drm_plane;
struct drm_plane_funcs { bool (*format_mod_supported)(struct drm_plane *, uint32_t, uint64_t); };
struct drm_plane {
    const struct drm_plane_funcs *funcs;
    uint32_t *format_types;
    unsigned format_count;
    uint64_t *modifiers;
    unsigned modifier_count;
};
struct sde_plane { struct drm_plane base; const struct sde_sspp_sub_blks *pipe_sblk; bool is_virtual; };
#define to_sde_plane(p) ((struct sde_plane *)(p))
"""

CASES = r"""
static const struct drm_plane_funcs legacy_funcs;
static const struct drm_plane_funcs fixed_funcs = {.format_mod_supported = sde_plane_format_mod_supported};
static uint32_t formats[128];
static uint64_t modifiers[65];
static void setup(struct sde_plane *plane, struct sde_sspp_sub_blks *blocks,
                  const struct sde_format_extended *table, bool virt)
{
    blocks->format_list = table;
    blocks->virt_format_list = virt ? table : NULL;
    plane->pipe_sblk = blocks;
    plane->is_virtual = virt;
    plane->base.funcs = &fixed_funcs;
    plane->base.format_count = sde_populate_formats(table, formats, NULL, ARRAY_SIZE(formats));
    plane->base.format_types = formats;
    int count = sde_populate_format_modifiers(table, modifiers, ARRAY_SIZE(modifiers));
    assert(count > 0 && modifiers[count] == DRM_FORMAT_MOD_INVALID);
    plane->base.modifier_count = count;
    plane->base.modifiers = modifiers;
}
int main(int argc, char **argv)
{
    assert(argc == 2);
    struct sde_plane plane = {0};
    struct sde_sspp_sub_blks blocks = {0};
    if (!strcmp(argv[1], "legacy_linear_only_rejects_ubwc")) {
        setup(&plane, &blocks, plane_formats, false);
        uint64_t linear[] = {DRM_FORMAT_MOD_LINEAR};
        plane.base.funcs = &legacy_funcs;
        plane.base.modifiers = linear;
        plane.base.modifier_count = 1;
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_XBGR8888,
                    DRM_FORMAT_MOD_QCOM_COMPRESSED) == -EINVAL);
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_XBGR8888, 0) == 0);
        return 0;
    }
    if (!strcmp(argv[1], "all_real_catalog_pairs")) {
        const struct sde_format_extended *tables[] = {plane_formats, plane_formats_vig, cursor_formats,
            wb2_formats, true_inline_rot_v1_fmts, true_inline_rot_v2_fmts, fp16_formats,
            true_inline_rot_v201_fmts};
        for (unsigned t = 0; t < ARRAY_SIZE(tables); ++t) {
            setup(&plane, &blocks, tables[t], false);
            for (const struct sde_format_extended *p = tables[t]; p->fourcc_format; ++p) {
                assert(sde_plane_format_mod_supported(&plane.base, p->fourcc_format, p->modifier));
                assert(drm_plane_check_pixel_format(&plane.base, p->fourcc_format, p->modifier) == 0);
            }
        }
        return 0;
    }
    if (!strcmp(argv[1], "full_catalog_cross_product")) {
        setup(&plane, &blocks, plane_formats_vig, false);
        for (unsigned f = 0; f < plane.base.format_count; ++f) {
            for (unsigned m = 0; m < plane.base.modifier_count; ++m) {
                bool listed = false;
                for (const struct sde_format_extended *p = plane_formats_vig; p->fourcc_format; ++p)
                    if (p->fourcc_format == formats[f] && p->modifier == modifiers[m]) listed = true;
                assert(sde_plane_format_mod_supported(&plane.base, formats[f], modifiers[m]) == listed);
                assert(drm_plane_check_pixel_format(&plane.base, formats[f], modifiers[m]) ==
                        (listed ? 0 : -EINVAL));
            }
        }
        return 0;
    }
    setup(&plane, &blocks, plane_formats, false);
    if (!strcmp(argv[1], "rgbx_ubwc_accepted")) {
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_XBGR8888, DRM_FORMAT_MOD_QCOM_COMPRESSED) == 0);
    } else if (!strcmp(argv[1], "rgba_ubwc_accepted")) {
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_ABGR8888, DRM_FORMAT_MOD_QCOM_COMPRESSED) == 0);
    } else if (!strcmp(argv[1], "unlisted_compressed_pair_rejected")) {
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_ARGB8888, DRM_FORMAT_MOD_QCOM_COMPRESSED) == -EINVAL);
    } else if (!strcmp(argv[1], "unknown_modifier_rejected")) {
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_XBGR8888, UINT64_C(0xee00000000000001)) == -EINVAL);
    } else if (!strcmp(argv[1], "modifier_bits_not_discarded")) {
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_XBGR8888,
                    DRM_FORMAT_MOD_QCOM_COMPRESSED | DRM_FORMAT_MOD_QCOM_TILE) == -EINVAL);
    } else if (!strcmp(argv[1], "invalid_modifier_rejected")) {
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_XBGR8888, DRM_FORMAT_MOD_INVALID) == -EINVAL);
    } else if (!strcmp(argv[1], "cursor_stays_linear_only")) {
        setup(&plane, &blocks, cursor_formats, false);
        assert(plane.base.modifier_count == 1 && modifiers[0] == DRM_FORMAT_MOD_LINEAR);
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_ABGR8888, DRM_FORMAT_MOD_QCOM_COMPRESSED) == -EINVAL);
    } else if (!strcmp(argv[1], "virtual_uses_restricted_table")) {
        setup(&plane, &blocks, plane_formats_vig, false);
        blocks.virt_format_list = plane_formats;
        plane.is_virtual = true;
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_NV12, 0) == -EINVAL);
        assert(drm_plane_check_pixel_format(&plane.base, DRM_FORMAT_XBGR8888, DRM_FORMAT_MOD_QCOM_COMPRESSED) == 0);
    } else if (!strcmp(argv[1], "missing_virtual_table_rejected")) {
        plane.is_virtual = true;
        assert(!sde_plane_format_mod_supported(&plane.base, DRM_FORMAT_XBGR8888, 0));
    } else if (!strcmp(argv[1], "null_plane_or_catalog_rejected")) {
        assert(!sde_plane_format_mod_supported(NULL, DRM_FORMAT_XBGR8888, 0));
        plane.pipe_sblk = NULL;
        assert(!sde_plane_format_mod_supported(&plane.base, DRM_FORMAT_XBGR8888, 0));
        assert(!sde_format_mod_supported(NULL, DRM_FORMAT_XBGR8888, 0));
    } else if (!strcmp(argv[1], "modifiers_unique_and_terminated")) {
        for (unsigned i = 0; i < plane.base.modifier_count; ++i)
            for (unsigned j = i + 1; j < plane.base.modifier_count; ++j) assert(modifiers[i] != modifiers[j]);
        assert(modifiers[plane.base.modifier_count] == DRM_FORMAT_MOD_INVALID);
        assert(plane.base.modifier_count < 65);
    } else if (!strcmp(argv[1], "capacity_error_preserves_terminator")) {
        uint64_t small[2] = {55, 66};
        assert(sde_populate_format_modifiers(plane_formats, small, 2) == -E2BIG);
        assert(small[1] == DRM_FORMAT_MOD_INVALID);
    } else if (!strcmp(argv[1], "empty_or_invalid_tables_rejected")) {
        const struct sde_format_extended empty[] = {{0, 0}};
        const struct sde_format_extended invalid[] = {{DRM_FORMAT_ABGR8888, DRM_FORMAT_MOD_INVALID}, {0, 0}};
        assert(sde_populate_format_modifiers(empty, modifiers, 65) == -EINVAL);
        assert(modifiers[0] == DRM_FORMAT_MOD_INVALID);
        assert(sde_populate_format_modifiers(invalid, modifiers, 65) == -EINVAL);
        assert(sde_populate_format_modifiers(NULL, modifiers, 65) == -EINVAL);
        assert(sde_populate_format_modifiers(plane_formats, NULL, 65) == -EINVAL);
        assert(sde_populate_format_modifiers(plane_formats, modifiers, 1) == -EINVAL);
    } else assert(false);
    return 0;
}
"""


class DisplayFormatModifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="liuqin-display-modifiers-", dir="/tmp/opencode")
        cls.addClassCleanup(cls.tmp.cleanup)
        # Keep the exact shipped DRM tokens, but use the host's installed Linux
        # UAPI types rather than pointing a userspace test at raw kernel headers.
        include = Path(cls.tmp.name) / "include"
        shutil.copytree(KERNEL / "include/uapi/drm", include / "drm")
        shutil.copy2(DISPLAY / "include/uapi/display/drm/sde_drm.h", include / "drm/sde_drm.h")
        formats = (DISPLAY / "msm/sde/sde_formats.c").read_text()
        planes = (DISPLAY / "msm/sde/sde_plane.c").read_text()
        core = (KERNEL / "drivers/gpu/drm/drm_plane.c").read_text()
        catalog = (DISPLAY / "msm/sde/sde_hw_catalog_format.h").read_text()
        catalog = re.sub(r'^#include .*\n', '', catalog, flags=re.M)
        body = function_source(formats, "uint32_t sde_populate_formats(")
        body += function_source(formats, "bool sde_format_mod_supported(")
        body += function_source(formats, "int sde_populate_format_modifiers(")
        body += function_source(planes, "static bool sde_plane_format_mod_supported(")
        body += function_source(core, "int drm_plane_check_pixel_format(")
        source = Path(cls.tmp.name) / "format-modifiers.c"
        source.write_text(SHIM + catalog + body + CASES)
        cls.binary = Path(cls.tmp.name) / "format-modifiers-test"
        command = shlex.split(os.environ.get("HOSTCC", "cc")) + [
            "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-fsanitize=address,undefined",
            "-fno-omit-frame-pointer", "-I" + str(include), str(source), "-o", str(cls.binary)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def check_case(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_driver_wires_pair_callback(self):
        text = (DISPLAY / "msm/sde/sde_plane.c").read_text()
        self.assertRegex(text, r'\.format_mod_supported\s*=\s*sde_plane_format_mod_supported,')

    def test_plane_init_advertises_real_modifier_list_not_null(self):
        text = function_source((DISPLAY / "msm/sde/sde_plane.c").read_text(), "struct drm_plane *sde_plane_init(")
        self.assertIn("sde_populate_format_modifiers(format_list, modifiers,", text)
        self.assertRegex(text, r'drm_universal_plane_init\([^;]+psde->nformats,\s*modifiers,')
        self.assertIn("psde->pipe_sblk->virt_format_list", text)

    def test_66_null_modifier_default_is_linear(self):
        core = (KERNEL / "drivers/gpu/drm/drm_plane.c").read_text()
        self.assertRegex(core, r'default_modifiers\[\]\s*=\s*\{\s*DRM_FORMAT_MOD_LINEAR\s*,?\s*\}')
        self.assertIn("format_modifiers = default_modifiers;", core)


def case_test(name):
    def test(self):
        self.check_case(name)
    return test


for _case in ("legacy_linear_only_rejects_ubwc", "all_real_catalog_pairs", "full_catalog_cross_product",
              "rgbx_ubwc_accepted", "rgba_ubwc_accepted", "unlisted_compressed_pair_rejected",
              "unknown_modifier_rejected", "modifier_bits_not_discarded", "invalid_modifier_rejected",
              "cursor_stays_linear_only", "virtual_uses_restricted_table", "missing_virtual_table_rejected",
              "null_plane_or_catalog_rejected", "modifiers_unique_and_terminated",
              "capacity_error_preserves_terminator", "empty_or_invalid_tables_rejected"):
    setattr(DisplayFormatModifierTests, "test_" + _case, case_test(_case))


if __name__ == "__main__":
    unittest.main()
