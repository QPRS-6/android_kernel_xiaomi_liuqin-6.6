#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Actual production ROI outer lifetime plus unchanged real geometric checks.

Fault callbacks verify every outer helper-error exit and both connector loop
iterations free the heap scratch exactly once. A separate binary executes the
real five ROI helpers and rectangle helpers on host DRM/resource fixtures.
"""
import hashlib
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function
from test_liuqin_backlight import DISPLAY, REVIEW, declaration, define
from liuqin_sde_roi_host_support import (
    ROI_PREAMBLE, ROI_TYPES, ROI_FAULT_HELPERS, ROI_SETUP, ROI_LIFETIME_CASES, ROI_GEOMETRY_CASES)

BASELINE = REVIEW / "display-backlight05-previous-source/msm/sde/sde_crtc.c"
SOURCE_PATHS = {name: DISPLAY / name for name in (
    "sde/sde_crtc.c", "sde/sde_crtc.h", "sde/sde_kms.h", "sde/sde_kms_utils.c",
    "sde/sde_hw_mdss.h", "sde/sde_hw_catalog.h", "msm_drv.h")}
SOURCE_PATHS.update({"drm_dsc.h": KERNEL / "include/drm/display/drm_dsc.h",
                     "baseline-sde-crtc.c": BASELINE})
PROVENANCE = {}
NATIVE_RUNS = []
HELPERS = ("static int _sde_crtc_set_crtc_roi(", "static int _sde_crtc_check_autorefresh(",
           "static int _sde_crtc_set_lm_roi(", "static u32 _sde_crtc_get_displays_affected(",
           "static int _sde_crtc_check_rois_centered_and_symmetric(",
           "static int _sde_crtc_check_planes_within_crtc_roi(")
RECT_FUNCTIONS = ("static inline bool sde_kms_rect_is_equal(", "static inline bool sde_kms_rect_is_null(")
OUTER = "static noinline int _sde_crtc_check_rois("


def compilation_prefix(sources):
    result = ROI_PREAMBLE + define(sources["drm_dsc.h"], "DSC_NUM_BUF_RANGES")
    for signature in ("struct drm_dsc_rc_range_parameters {", "struct drm_dsc_config {"):
        result += declaration(sources["drm_dsc.h"], signature)
    for signature in ("enum msm_display_compression_type {", "struct msm_roi_alignment {",
                      "struct msm_roi_caps {", "struct msm_display_dsc_info {",
                      "struct msm_display_vdc_info {", "struct msm_compression_info {",
                      "struct msm_display_topology {", "struct msm_dyn_clk_list {", "struct msm_mode_info {"):
        result += declaration(sources["msm_drv.h"], signature)
    result += define(sources["msm_drv.h"], "MSM_MAX_ROI")
    result += declaration(sources["msm_drv.h"], "struct msm_roi_list {")
    result += declaration(sources["sde/sde_hw_mdss.h"], "struct sde_rect {")
    for macro in ("MAX_MIXERS_PER_CRTC", "CRTC_DUAL_MIXERS_ONLY"):
        result += define(sources["sde/sde_hw_catalog.h"], macro)
    return result + ROI_TYPES


class LiuqinSdeRoiLifetimeTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = {name: path.read_bytes() for name, path in SOURCE_PATHS.items()}
        cls.sources = {name: data.decode() for name, data in raw.items()}
        cls.outer = production_function(cls.sources["sde/sde_crtc.c"], OUTER)
        source = compilation_prefix(cls.sources) + ROI_FAULT_HELPERS + cls.outer + ROI_SETUP + ROI_LIFETIME_CASES
        record = {"source_sha256": {str(SOURCE_PATHS[name]): hashlib.sha256(data).hexdigest() for name, data in raw.items()},
                  "compiled_source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                  "production_functions": [OUTER], "helpers_are_fault_callbacks": True,
                  "real_msm_mode_info_and_compression_declarations": True}
        PROVENANCE[cls.__name__] = record
        cls.compile(source, "liuqin-sde-roi-lifetime-c-", extra_flags=("-fno-pie", "-no-pie"))
        record["host_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()

    def check(self, case):
        NATIVE_RUNS.append({"class": type(self).__name__, "case": case, "expect": "ok"})
        return super().check(case)

    def test_each_original_helper_error_exit_frees_exactly_once(self):
        for stage in (1, 2, 3, 10, 11, 12, 13, 20, 21):
            for occurrence in (1, 2):
                with self.subTest(stage=stage, connector_iteration=occurrence):
                    self.check(f"helper-error-{stage}-{occurrence}")

    def test_heap_conversion_retains_original_roi_loop_and_all_helper_checks(self):
        current = self.sources["sde/sde_crtc.c"]
        old = self.sources["baseline-sde-crtc.c"]
        for signature in HELPERS:
            with self.subTest(helper=signature):
                self.assertEqual(production_function(current, signature), production_function(old, signature))
        before = production_function(old, OUTER)
        before = before[before.index("sde_crtc ="):before.rindex("return 0;")]
        after = self.outer[self.outer.index("sde_crtc ="):self.outer.index("out:")]
        before = before.replace("&mode_info", "mode_info").replace("mode_info.", "mode_info->")
        before = before.replace("return -EINVAL;", "rc = -EINVAL; goto out;")
        before = before.replace("return -E2BIG;", "rc = -E2BIG; goto out;")
        before = before.replace("return rc;", "goto out;")
        normalized = lambda text: re.sub(r"\s+", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))
        self.assertEqual(normalized(before), normalized(after))
        self.assertRegex(self.outer, r"mode_info\s*=\s*kzalloc\(sizeof\(\*mode_info\),\s*GFP_KERNEL\)")
        self.assertEqual(len(re.findall(r"\bkfree\(mode_info\)", self.outer)), 1)
        self.assertNotRegex(self.outer, r"struct msm_mode_info\s+mode_info\s*;")


def case_test(case):
    def test(self):
        self.check(case)
    return test


for _case in ("allocation-failure", "invalid-inputs", "all-checks-all-connectors-success",
              "roi-count-error", "no-connectors-success", "disabled-and-missing-connector-skips"):
    setattr(LiuqinSdeRoiLifetimeTests, "test_" + _case.replace("-", "_"), case_test(_case))


class LiuqinSdeRoiGeometryTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = {name: path.read_bytes() for name, path in SOURCE_PATHS.items()}
        sources = {name: data.decode() for name, data in raw.items()}
        source = compilation_prefix(sources)
        for signature in RECT_FUNCTIONS:
            source += production_function(sources["sde/sde_kms.h"], signature)
        for signature in ("void sde_kms_rect_intersect(", "void sde_kms_rect_merge_rectangles("):
            source += production_function(sources["sde/sde_kms_utils.c"], signature)
        for signature in HELPERS + (OUTER,):
            source += production_function(sources["sde/sde_crtc.c"], signature)
        source += ROI_SETUP + ROI_GEOMETRY_CASES
        record = {"source_sha256": {str(SOURCE_PATHS[name]): hashlib.sha256(data).hexdigest() for name, data in raw.items()},
                  "compiled_source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                  "production_functions": list(HELPERS + (OUTER,) + RECT_FUNCTIONS) +
                                          ["void sde_kms_rect_intersect(", "void sde_kms_rect_merge_rectangles("],
                  "helpers_are_real_production_c": True,
                  "real_msm_mode_info_and_compression_declarations": True}
        PROVENANCE[cls.__name__] = record
        cls.compile(source, "liuqin-sde-roi-geometry-c-", extra_flags=("-fno-pie", "-no-pie"))
        record["host_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()

    def check(self, case):
        NATIVE_RUNS.append({"class": type(self).__name__, "case": case, "expect": "ok"})
        return super().check(case)


for _case in ("valid-centered-partial", "outer-mode-error", "inner-mode-error", "too-many-rois",
              "dirty-mismatch", "clone-dirty-mismatch-allowed", "connector-crtc-roi-mismatch",
              "partial-autorefresh-refused", "missing-kms", "missing-catalog", "dest-scaler-partial-refused",
              "merge-dsc-partial-refused", "too-many-mixers-refused", "asymmetric-dual-roi-refused",
              "plane-outside-roi-refused", "plane-state-error-propagates", "fullscreen-clears-roi-and-allows-autorefresh",
              "no-roi-is-full-frame", "ppsplit-centered-success", "ppsplit-asymmetric-refused",
              "ppsplit-left-only-success", "dual-left-only-success", "single-mixer-success",
              "unchanged-atomic-connectors-use-cached-list"):
    setattr(LiuqinSdeRoiGeometryTests, "test_" + _case.replace("-", "_"), case_test(_case))


if __name__ == "__main__":
    unittest.main()
