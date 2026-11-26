#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only production M81 clone C, kernel parsing C, and connector lifecycle.

No kernel/module build, device, live sysfs mount, HAL or network. ASan/UBSan
cover bounded RAM fixtures; notifications are real production calls with a
fixture kobject. Full driver-core concurrency and SELinux remain unobserved.
"""
import hashlib
import json
from pathlib import Path
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes
from liuqin_display_clone_host_support import C_PREAMBLE, C_TYPES, C_CORE, C_CASES

DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"
REVIEW = KERNEL / "dist/host-radio-qca6490-review-20261123-01"
SOURCE_PATHS = {
    name: DISPLAY / name for name in (
        "dsi/dsi_display_clone.c", "dsi/dsi_display_clone.h", "dsi/dsi_display_mi.c",
        "dsi/dsi_display_mi.h", "dsi/dsi_backlight_liuqin.c", "dsi/dsi_panel.h",
        "sde/sde_connector.c", "sde/sde_connector.h", "Kbuild")
}
SOURCE_PATHS.update({
    "sde_drm.h": DISPLAY.parent / "include/uapi/display/drm/sde_drm.h",
    "mi_disp.h": DISPLAY.parent / "include/uapi/display/drm/mi_disp.h",
    "mi_disp/mi_disp_feature.c": DISPLAY / "mi_disp/mi_disp_feature.c",
    "mi_disp/mi_disp_feature.h": DISPLAY / "mi_disp/mi_disp_feature.h",
    "lib/kstrtox.c": KERNEL / "lib/kstrtox.c",
    "lib/kstrtox.h": KERNEL / "lib/kstrtox.h",
    "linux/ctype.h": KERNEL / "include/linux/ctype.h",
    "stock-clone-abi.json": REVIEW / "v43-stock-clone-abi.json",
    "stock-clone.asm": REVIEW / "v43-stock-clone-pass01.asm",
    "stock-clone-events.asm": REVIEW / "v43-stock-clone-events-pass01.asm",
})
PROVENANCE = {}
NATIVE_RUNS = []
FUNCTIONS = {
    "lib/kstrtox.c": (
        "const char *_parse_integer_fixup_radix(", "unsigned int _parse_integer_limit(",
        "unsigned int _parse_integer(", "static int _kstrtoull(", "int kstrtoull("),
    "dsi/dsi_backlight_liuqin.c": ("bool liuqin_backlight_supported(",),
    "dsi/dsi_display_mi.c": ("void dsi_display_mi_init(", "void dsi_display_mi_deinit("),
    "sde/sde_connector.c": (
        "static inline struct sde_kms *_sde_connector_get_kms(",
        "static int sde_backlight_device_update_status(",
        "static int sde_backlight_device_get_brightness(",
        "static int sde_backlight_cooling_cb(",
        "static int sde_clone_cdev_get_max_state(", "static int sde_clone_cdev_get_cur_state(",
        "static int sde_clone_cdev_set_cur_state(", "static void sde_clone_cdev_register(",
        "static int sde_backlight_setup(", "static void sde_backlight_cleanup(",
        "struct drm_connector *sde_connector_init(", "void sde_connector_destroy("),
}


def declaration(text, signature):
    return production_function(text, signature) + ";\n"


def define(text, name):
    match = re.search(r"^#define[ \t]+" + re.escape(name) + r"\b[^\n]*(?:\n)?", text, re.M)
    if not match:
        raise AssertionError(f"production macro missing: {name}")
    return match.group()


def connector_fields(text):
    body = production_function(text, "struct sde_connector {")
    names = ("thermal_max_brightness", "clone_cdev", "clone_state", "allow_bl_update",
             "unset_bl_level", "bl_update_pending", "bl_applied_brightness", "bl_applied_valid", "bl_last_nonzero")
    fields = []
    for name in names:
        match = re.search(r"^[ \t]+[^\n;]+\b" + name + r"[ \t]*;[ \t]*$", body, re.M)
        if not match:
            raise AssertionError(f"production connector field missing: {name}")
        fields.append(match.group() + "\n")
    return "".join(fields)


class LiuqinDisplayCloneTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = {name: path.read_bytes() for name, path in SOURCE_PATHS.items()}
        cls.sources = s = {name: data.decode() for name, data in raw.items()}
        declarations = without_includes(s["mi_disp.h"])
        declarations += without_includes(s["mi_disp/mi_disp_feature.h"])
        declarations += without_includes(s["dsi/dsi_display_clone.h"])
        declarations += without_includes(s["dsi/dsi_display_mi.h"])
        declarations += declaration(s["dsi/dsi_panel.h"], "enum dsi_backlight_type {")
        declarations += declaration(s["dsi/dsi_panel.h"], "enum bl_update_flag {")
        declarations += declaration(s["dsi/dsi_panel.h"], "struct dsi_backlight_config {")
        declarations += define(s["sde/sde_connector.c"], "SDE_CLONE_CDEV_MAX_STATE")
        declarations += define(s["sde_drm.h"], "DRM_EVENT_SYS_BACKLIGHT")
        declarations += without_includes(s["lib/kstrtox.h"])
        declarations += production_function(s["linux/ctype.h"], "static inline char _tolower(")
        body = C_PREAMBLE + declarations + C_TYPES.replace("HOST_CONNECTOR_FIELDS", connector_fields(s["sde/sde_connector.h"]))
        body += C_CORE
        for signature in FUNCTIONS["lib/kstrtox.c"]:
            body += production_function(s["lib/kstrtox.c"], signature)
        body += production_function(s["dsi/dsi_backlight_liuqin.c"], "bool liuqin_backlight_supported(")
        body += without_includes(s["dsi/dsi_display_clone.c"])
        for signature in FUNCTIONS["dsi/dsi_display_mi.c"]:
            body += production_function(s["dsi/dsi_display_mi.c"], signature)
        for signature in FUNCTIONS["sde/sde_connector.c"]:
            if signature == "static int sde_backlight_cooling_cb(":
                body += declaration(s["sde/sde_connector.c"], "static const struct backlight_ops sde_backlight_device_ops =")
            if signature == "static void sde_clone_cdev_register(":
                body += declaration(s["sde/sde_connector.c"], "static const struct thermal_cooling_device_ops sde_clone_cdev_ops =")
            body += production_function(s["sde/sde_connector.c"], signature)
        body += C_CASES
        record = {
            "source_sha256": {str(SOURCE_PATHS[name]): hashlib.sha256(data).hexdigest() for name, data in raw.items()},
            "compiled_source_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "whole_new_clone_translation_unit_compiled": True,
            "kernel_kstrtoull_production_algorithm_compiled": True,
            "production_functions": {name: list(signatures) for name, signatures in FUNCTIONS.items()},
            "production_function_sha256": {
                name: {sig: hashlib.sha256(production_function(s[name], sig).encode()).hexdigest() for sig in signatures}
                for name, signatures in FUNCTIONS.items()},
            "stock_module_sha256": "d2ba07fc8231c546f4d75e846e5f14b898c784e5b9447db6e32efa56d512c13e",
            "stock_evidence_ids": ["ev_4d992ffd25a91a749d4e9f1aa37d83ddf43c43d7118ab5d375f80387dfdd0f79",
                                   "ev_8998871b8cf919b7cfa166168befec9fcc82daa853b9dc7325d44790b6e88203"],
            "hardware_executed": False,
            "kernel_build": False,
            "char_events_implemented": True,
            "mi_event_dependency_here": "faultable ownership/call proxy, not an event implementation",
            "real_mi_event_translation_unit_test": "test_liuqin_mi_display.py",
            "driver_core_concurrency_observed": False,
            "compile_extra_flags": ["-fno-pie", "-no-pie"],
        }
        PROVENANCE[cls.__name__] = record
        cls.compile(body, "liuqin-display-clone-production-c-", extra_flags=("-fno-pie", "-no-pie"))
        record["host_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()

    def check(self, case):
        NATIVE_RUNS.append({"case": case, "expect": "ok"})
        return super().check(case)

    def test_offline_stock_abi_identity_is_not_full_feature_support(self):
        abi = json.loads(self.sources["stock-clone-abi.json"])
        self.assertEqual(abi["module_sha256"], PROVENANCE[type(self).__name__]["stock_module_sha256"])
        self.assertEqual(len(abi["rows"]), 16)
        self.assertEqual(abi["rows"][7]["command_hex"], "0x400c4407")
        self.assertEqual(abi["rows"][11]["command_hex"], "0x8010440b")
        self.assertFalse(abi["shipped_execution_observed"])
        self.assertNotIn("cdev_add(", self.sources["dsi/dsi_display_clone.c"])
        self.assertNotIn("alloc_chrdev_region(", self.sources["dsi/dsi_display_clone.c"])
        feature = self.sources["mi_disp/mi_disp_feature.c"]
        self.assertIn("alloc_chrdev_region(", feature)
        self.assertIn("cdev_device_add(", feature)
        self.assertIn("cdev_device_del(", feature)
        self.assertIn("get_device(&feature->dev)", feature)
        self.assertIn("put_device(&feature->dev)", feature)
        setter = production_function(self.sources["dsi/dsi_display_clone.c"], "int dsi_display_clone_set_brightness(")
        self.assertIn("ret = mi_disp_feature_event_notify(display,", setter)
        self.assertIn("return ret;", setter)
        self.assertLess(setter.index("ret = mi_disp_feature_event_notify(display,"),
                        setter.rindex("mutex_unlock(&display->panel->panel_lock);"))
        self.assertIn("MI_DISP_EVENT_BRIGHTNESS_CLONE, value", setter)
        self.assertTrue(PROVENANCE[type(self).__name__]["char_events_implemented"])

    def test_kbuild_and_existing_mi_lifetime_hook_are_scoped(self):
        self.assertEqual(self.sources["Kbuild"].count("dsi/dsi_display_clone.o"), 1)
        self.assertEqual(self.sources["Kbuild"].count("mi_disp/mi_disp_feature.o"), 1)
        self.assertEqual(self.sources["Kbuild"].count("mi_disp/mi_disp_ioctl.o"), 1)
        init = production_function(self.sources["dsi/dsi_display_mi.c"], "void dsi_display_mi_init(")
        deinit = production_function(self.sources["dsi/dsi_display_mi.c"], "void dsi_display_mi_deinit(")
        self.assertIn("dsi_display_clone_init(display);", init)
        self.assertIn("dsi_display_clone_deinit(display);", deinit)


def case_test(case):
    def test(self):
        self.check(case)
    return test


CASES = {
    "defaults_and_every_u16_request_no_hardware_alias": "defaults-and-all-u16-requests",
    "show_format_permissions_same_value_notify_nul_and_setter_errors": "shows-notify-and-error-contract",
    "null_invalid_generic_and_both_m81_id_guards": "null-errors-and-generic-panels",
    "duplicate_attach_foreign_remove_cannot_steal_owner": "duplicate-and-foreign-remove",
    "publication_and_removal_callbacks_drain_before_panel_release": "publish-and-drain-callbacks",
    "connector_duplicate_failure_preserves_live_owner_then_retries": "connector-duplicate-unwind",
    "generic_connector_caps_and_no_new_namespace_or_notify": "connector-generic-unchanged",
    "connector_reprobe_resets_real_initial_thermal_limit_without_notify": "connector-cooling-reprobe",
    "resource_deinit_then_connector_teardown_is_idempotent": "connector-resource-deinit-first",
    "clone_delegates_real_char_parent_attach_detach_and_namespace": "feature-namespace-delegation",
}
for name, case in CASES.items():
    setattr(LiuqinDisplayCloneTests, "test_" + name, case_test(case))
for n in range(7):
    setattr(LiuqinDisplayCloneTests, f"test_dt_config_zero_u32_max_and_independent_defaults_{n}", case_test(f"config-{n}"))
for n in range(16):
    setattr(LiuqinDisplayCloneTests, f"test_kstrtoull_base0_plus_newline_and_stock_u32_narrowing_{n}", case_test(f"parse-valid-{n}"))
for n in range(20):
    setattr(LiuqinDisplayCloneTests, f"test_kstrtoull_parse_and_u64_overflow_error_without_notification_{n}", case_test(f"parse-invalid-{n}"))
for android in (0, 1):
    for huge in (0, 1):
        setattr(LiuqinDisplayCloneTests, f"test_all_200_thermal_states_android_{android}_u32max_{huge}",
                case_test(f"thermal-{android}-{huge}"))
    setattr(LiuqinDisplayCloneTests, f"test_connector_cooling_genuine_notify_and_hardware_cap_android_{android}",
            case_test(f"connector-cooling-{android}"))
    setattr(LiuqinDisplayCloneTests, f"test_mi_resource_lifetime_hooks_generic_{android}",
            case_test(f"mi-resource-hooks-{android}"))
for n in range(1, 9):
    setattr(LiuqinDisplayCloneTests, f"test_class_device_group_allocation_error_unwind_retry_{n}", case_test(f"attach-failure-{n}"))
    setattr(LiuqinDisplayCloneTests, f"test_connector_every_new_and_existing_allocation_unwinds_{n}", case_test(f"connector-allocation-{n}"))
for reverse in (0, 1):
    for second_fail in (0, 1):
        setattr(LiuqinDisplayCloneTests, f"test_two_displays_class_owner_reverse_{reverse}_second_fail_{second_fail}",
                case_test(f"two-displays-{reverse}-{second_fail}"))
for n in range(10):
    setattr(LiuqinDisplayCloneTests, f"test_connector_probe_failure_cleanup_and_retry_stage_{n}", case_test(f"connector-fault-{n}"))
for sysfs in (0, 1):
    for error in (12, 28):  # ENOMEM and ENOSPC from the actual producer contract.
        setattr(LiuqinDisplayCloneTests, f"test_event_error_not_swallowed_sysfs_{sysfs}_errno_{error}",
                case_test(f"feature-event-error-{sysfs}-{error}"))
for second in (0, 1):
    setattr(LiuqinDisplayCloneTests, f"test_feature_attach_failure_unwinds_without_stealing_other_display_{second}",
            case_test(f"feature-attach-unwind-{second}"))


if __name__ == "__main__":
    unittest.main()
