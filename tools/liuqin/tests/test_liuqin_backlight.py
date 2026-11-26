#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Execute extracted production liuqin C, not a Python driver replica.

Stock JSON/bin supply independent expected LUT bytes and mapping/inverse test
oracles. All register transactions, scheduling and driver-core resources are
RAM fixtures. This is not hardware, ABI, concurrency or full-kernel validation.
"""
from bisect import bisect_left
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import struct
import subprocess
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes
from liuqin_backlight_host_support import C_PREAMBLE, C_TYPES, C_IO, C_PLATFORM, C_CASES

DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"
REVIEW = KERNEL / "dist/host-radio-qca6490-review-20261123-01"
ORIGINAL_U32_SHA256 = "c24e55fd830fc5774abae7d572a939773eed3b1b706a7eb2b66b1a254a1224cf"
SOURCE_PATHS = {
    name: DISPLAY / name for name in (
        "dsi/dsi_backlight_liuqin.c", "dsi/dsi_backlight_liuqin.h",
        "dsi/dsi_backlight_liuqin_lut.h", "dsi/dsi_panel.c", "dsi/dsi_panel.h",
        "dsi/dsi_panel_mi.c", "dsi/dsi_panel_mi.h", "dsi/dsi_defs.h",
        "dsi/dsi_display.c", "sde/sde_connector.c", "sde/sde_connector.h")
}
SOURCE_PATHS.update({
    "msm_drm_pp.h": DISPLAY.parent / "include/uapi/display/drm/msm_drm_pp.h",
    "sde_drm.h": DISPLAY.parent / "include/uapi/display/drm/sde_drm.h",
    "linux/i2c.h": KERNEL / "include/uapi/linux/i2c.h",
    "stock-backlight-lut.json": REVIEW / "stock-backlight-lut.json",
    "stock-backlight-lut.bin": REVIEW / "stock-backlight-lut.bin",
})
PROVENANCE = {}
NATIVE_RUNS = []
ARCHIVED_CONNECTOR = REVIEW / "display-backlight14-previous-source/msm/sde/sde_connector.c"
ARCHIVED_DISPLAY = REVIEW / "display-backlight14-previous-source/msm/dsi/dsi_display.c"

FUNCTIONS = {
    "dsi/dsi_backlight_liuqin.c": (
        "bool liuqin_backlight_supported(", "int liuqin_backlight_ready(",
        "static int liuqin_bl_read(", "static int liuqin_bl_program(",
        "int liuqin_backlight_set(", "int liuqin_backlight_get(",
        "static int liuqin_bl_probe(", "static void liuqin_bl_remove(",
        "int liuqin_backlight_register(", "void liuqin_backlight_unregister("),
    "dsi/dsi_panel_mi.c": (
        "bool dsi_panel_mi_has_doze(", "bool dsi_panel_mi_doze_ignores_bl(",
        "static void dsi_panel_mi_dimming_work(", "static void dsi_panel_mi_queue_dimming(",
        "void dsi_panel_mi_external_backlight_done("),
    "dsi/dsi_panel.c": (
        "int dsi_panel_set_backlight(", "static int dsi_panel_bl_register(",
        "static u32 dsi_panel_get_brightness(", "void dsi_panel_bl_handoff("),
    "dsi/dsi_panel.h": ("static inline bool dsi_panel_initialized(",),
    "dsi/dsi_display.c": ("int dsi_display_set_backlight(",),
    "sde/sde_connector.c": (
        "static inline struct sde_kms *_sde_connector_get_kms(",
        "static void sde_dimming_bl_notify(", "static int sde_backlight_device_update_status(",
        "static int sde_backlight_device_get_brightness(",
        "static int _sde_connector_update_dimming_bl_lut(",
        "static int _sde_connector_update_bl_scale(",
        "static int _sde_connector_update_hdr_metadata(", "void sde_connector_set_colorspace(",
        "static int _sde_connector_update_dirty_properties("),
}


def declaration(text, signature):
    return production_function(text, signature) + ";\n"


def define(text, name):
    # Preserve the production macro, including continued lines.
    match = re.search(r"^#define[ \t]+" + re.escape(name) + r"\b[^\n]*(?:\n)?", text, re.M)
    if not match:
        raise AssertionError(f"production define missing: {name}")
    end = match.end()
    while text[match.start():end].rstrip().endswith("\\"):
        end = text.index("\n", end) + 1
    return text[match.start():end]


def connector_fields(text):
    body = production_function(text, "struct sde_connector {")
    names = ("thermal_max_brightness", "clone_cdev", "clone_state", "bl_scale_dirty",
             "bl_scale", "bl_scale_sv", "unset_bl_level", "bl_update_pending",
             "bl_applied_brightness", "bl_applied_valid", "allow_bl_update",
             "dimming_bl_notify_enabled", "colorspace_updated", "bl_last_nonzero")
    result = []
    for name in names:
        match = re.search(r"^[ \t]+[^\n;]+\b" + name + r"[ \t]*;[ \t]*$", body, re.M)
        if not match:
            raise AssertionError(f"production connector field missing: {name}")
        result.append(match.group() + "\n")
    return "".join(result)


def c_array(name, values):
    rows = [", ".join(map(str, values[i:i + 16])) for i in range(0, len(values), 16)]
    return f"static const u16 {name}[{len(values)}] = {{\n" + ",\n".join(rows) + "\n};\n"


class LiuqinBacklightTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source_paths = dict(SOURCE_PATHS)
        source_paths.update(getattr(cls, "source_overrides", {}))
        raw_sources = {name: path.read_bytes() for name, path in source_paths.items()}
        cls.sources = {name: data.decode() for name, data in raw_sources.items() if not name.endswith(".bin")}
        cls.stock_binary = raw_sources["stock-backlight-lut.bin"]
        cls.stock_json = json.loads(cls.sources["stock-backlight-lut.json"])
        cls.stock = cls.stock_json["entries"]
        if len(cls.stock) != 2048 or not all(type(v) is int and 0 <= v <= 2047 for v in cls.stock):
            raise AssertionError("stock LUT must contain exactly 2048 11-bit integer entries")
        cls.expected_mapping = [cls.stock[level * 1700 // 2047 if level <= 2047 else
                                         1700 + (level - 2048) * 347 // 2047]
                                for level in range(4096)]
        cls.expected_inverse = [min(bisect_left(cls.expected_mapping, raw), 4095) for raw in range(65536)]
        # The compact C oracle needs only physically encodable register values.
        oracle = c_array("host_stock_raw", cls.expected_mapping)
        oracle += c_array("host_stock_inverse", cls.expected_inverse[:2048])
        s = cls.sources
        declarations = ""
        for signature in ("enum dsi_backlight_type {", "enum bl_update_flag {", "struct dsi_backlight_config {"):
            declarations += declaration(s["dsi/dsi_panel.h"], signature)
        for signature in ("enum dsi_cmd_set_type {", "enum dsi_cmd_set_state {", "struct dsi_panel_cmd_set {"):
            declarations += declaration(s["dsi/dsi_defs.h"], signature)
        # struct dsi_backlight_config only refers to LUT/device types by pointer.
        declarations += declaration(s["msm_drm_pp.h"], "struct drm_msm_backlight_info {")
        declarations += define(s["msm_drm_pp.h"], "DIMMING_BL_LUT_LEN")
        declarations += declaration(s["msm_drm_pp.h"], "struct drm_msm_dimming_bl_lut {")
        declarations += declaration(s["dsi/dsi_panel_mi.h"], "enum dsi_panel_mi_doze {")
        declarations += declaration(s["dsi/dsi_panel_mi.h"], "struct dsi_panel_mi {")
        for file, names in (
            ("dsi/dsi_panel.h", ("MAX_BL_SCALE_LEVEL", "MAX_SV_BL_SCALE_LEVEL", "SV_BL_SCALE_CAP")),
            ("msm_drm_pp.h", ("DIMMING_ENABLE", "DIMMING_MIN_BL_VALID")),
            ("sde_drm.h", ("DRM_EVENT_DIMMING_BL", "DRM_EVENT_SYS_BACKLIGHT")),
            ("sde/sde_connector.c", ("SDE_CLONE_CDEV_MAX_STATE",)),
            ("linux/i2c.h", ("I2C_FUNC_SMBUS_READ_BYTE_DATA", "I2C_FUNC_SMBUS_WRITE_BYTE_DATA", "I2C_FUNC_SMBUS_BYTE_DATA")),
        ):
            declarations += "".join(define(s[file], name) for name in names)
        backlight = s["dsi/dsi_backlight_liuqin.c"]
        prefix = without_includes(backlight[:backlight.index("bool liuqin_backlight_supported(")])
        body = C_PREAMBLE + declarations + C_TYPES.replace("HOST_CONNECTOR_FIELDS", connector_fields(s["sde/sde_connector.h"]))
        body += without_includes(s["dsi/dsi_backlight_liuqin.h"])
        body += without_includes(s["dsi/dsi_backlight_liuqin_lut.h"]) + oracle + prefix + C_IO
        for signature in FUNCTIONS["dsi/dsi_backlight_liuqin.c"][:-2]:
            body += production_function(backlight, signature)
        body += declaration(backlight, "static const struct of_device_id liuqin_bl_match[] =")
        body += declaration(backlight, "static struct i2c_driver liuqin_bl_driver =")
        for signature in FUNCTIONS["dsi/dsi_backlight_liuqin.c"][-2:]:
            body += production_function(backlight, signature)
        body += C_PLATFORM
        for file in ("dsi/dsi_panel_mi.c", "dsi/dsi_panel.c", "dsi/dsi_panel.h", "dsi/dsi_display.c", "sde/sde_connector.c"):
            for signature in FUNCTIONS[file]:
                body += production_function(s[file], signature)
        body += C_CASES
        record = {
            "source_sha256": {str(source_paths[name]): hashlib.sha256(data).hexdigest() for name, data in raw_sources.items()},
            "compiled_source_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "production_functions": {name: list(signatures) for name, signatures in FUNCTIONS.items()},
            "production_function_sha256": {name: {signature: hashlib.sha256(production_function(s[name], signature).encode()).hexdigest()
                                                   for signature in signatures} for name, signatures in FUNCTIONS.items()},
            "lut_header_compiled_without_algorithm_replacement": True,
            "compile_extra_flags": ["-fno-pie", "-no-pie"],
            "archived_negative_controls": bool(getattr(cls, "source_overrides", {})),
        }
        PROVENANCE[cls.__name__] = record
        cls.compile(body, "liuqin-backlight-production-c-", extra_flags=("-fno-pie", "-no-pie"))
        record["host_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()

    def check(self, case):
        NATIVE_RUNS.append({"case": case, "expect": "ok"})
        return super().check(case)

    def native_u32(self, case):
        NATIVE_RUNS.append({"case": case, "expect": "little-endian-u32"})
        result = subprocess.run([str(self.binary), case], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        self.assertEqual(len(result.stdout) % 4, 0)
        return list(struct.unpack(f"<{len(result.stdout) // 4}I", result.stdout))

    def test_compiled_lut_all_2048_entries_and_original_u32_sha256(self):
        actual = self.native_u32("lut-bytes")
        self.assertEqual(actual, self.stock)
        packed = struct.pack("<2048I", *actual)
        self.assertEqual(packed, self.stock_binary)
        self.assertEqual(len(packed), 8192)
        self.assertEqual(hashlib.sha256(packed).hexdigest(), ORIGINAL_U32_SHA256)
        self.assertEqual(self.stock_json["sha256"], ORIGINAL_U32_SHA256)

    def test_production_mapping_all_4096_inputs_against_stock_oracle(self):
        actual = self.native_u32("mapping-bytes")
        self.assertEqual(actual, self.expected_mapping)
        self.assertEqual(actual[0], 0)
        self.assertEqual(actual[2047], self.stock[1700])
        self.assertEqual(actual[2048], self.stock[1700])
        self.assertEqual(actual[4095], 2047)
        self.assertTrue(all(a <= b for a, b in zip(actual, actual[1:])))

    def test_production_inverse_all_u16_values_boundaries_and_saturation(self):
        actual = self.native_u32("inverse-bytes")
        self.assertEqual(actual, self.expected_inverse)
        self.assertEqual(actual[0], 0)
        self.assertEqual(actual[2048], 4095)
        self.assertEqual(actual[65535], 4095)
        for raw in range(1, 2048):
            level = actual[raw]
            self.assertLess(self.expected_mapping[level - 1], raw)
            self.assertGreaterEqual(self.expected_mapping[level], raw)

    def test_all_finite_rollback_cleanup_failure_subsets(self):
        for path in range(4):
            first = 4 if path == 0 else 5
            cleanups = 3 if path == 1 else 2
            for primary in (first, first + 1):
                for mask in range(1 << cleanups):
                    for committed in (0, 1):
                        for layer in ("", "sde-"):
                            with self.subTest(path=path, primary=primary, cleanup_mask=mask,
                                              write_committed_despite_error=committed, layer=layer or "driver"):
                                self.check(f"{layer}failure-{path}-{primary}-{mask}-{committed}")

    def test_remove_errors_and_all_cleanup_failure_subsets_release_owner(self):
        for primary in range(1, 7):
            for mask in range(2 if primary == 4 else (4 if primary >= 5 else 1)):
                with self.subTest(primary=primary, cleanup_mask=mask):
                    self.check(f"remove-failure-{primary}-{mask}")
        for initially_off in (0, 1):
            for primary_committed in (0, 1):
                for cleanup_fails in (0, 1):
                    for cleanup_committed in (0, 1):
                        with self.subTest(remove_control_failure=True, initially_off=initially_off,
                                          primary_committed=primary_committed, cleanup_fails=cleanup_fails,
                                          cleanup_committed=cleanup_committed):
                            self.check(f"remove-control-failure-{initially_off}-{primary_committed}-{cleanup_fails}-{cleanup_committed}")

    def test_control_errors_require_one_safe_off_all_independent_commit_outcomes(self):
        # Replaces the single uncertain-enable fixture with complete primary /
        # OFF-cleanup commit matrices. Success is never inferred from an error.
        for path in (1, 2, 3):
            for primary_committed in (0, 1):
                for cleanup_fails in (0, 1):
                    for cleanup_committed in (0, 1):
                        for timeout_error in (0, 1):
                            for layer in ("", "sde-"):
                                with self.subTest(path=path, primary_committed=primary_committed,
                                                  cleanup_fails=cleanup_fails, cleanup_committed=cleanup_committed,
                                                  timeout_error=timeout_error, layer=layer or "driver"):
                                    self.check(f"{layer}control-failure-{path}-{primary_committed}-{cleanup_fails}-{cleanup_committed}-{timeout_error}")


BASIC_CASES = {
    "success_on_nonzero_preserves_control_byte": "success-0",
    "success_off_to_nonzero_enables_before_brightness": "success-1",
    "success_on_to_zero_disables_then_delays_then_writes": "success-2",
    "success_already_off_zero_keeps_required_discharge_protocol": "success-3",
    "actual_set_programs_all_4096_stock_mapped_levels": "all-levels-programmed",
    "actual_get_all_2048_raw_values_on_and_off": "all-raw-readbacks",
    "cache_is_returned_only_after_matching_hardware_reads": "get-cache-is-verified",
    "actual_get_all_256_control_bytes_uses_enable_bit": "all-control-byte-readbacks",
    "exact_two_panel_ids_supported": "identity-supported",
    "foreign_panel_ids_missing_id_and_wrong_type_refused": "identity-rejected",
    "down_panel_refuses_nonzero_but_allows_safe_off": "down-refuses-nonzero-allows-zero",
    "invalid_u32_input_rejected_before_bus_or_cache_mutation": "invalid-levels",
    "ready_and_panel_registration_defer_without_controller": "no-controller-and-ready",
    "probe_requires_both_smbus_read_and_write_capabilities": "probe-0",
    "probe_allocation_failure_not_published": "probe-1",
    "probe_device_id_read_failure_is_not_fabricated": "probe-2",
    "probe_only_reads_id_remove_disables_and_releases_owner": "probe-3",
    "duplicate_probe_and_other_remove_cannot_steal_owner": "probe-4",
    "register_unregister_driver_identity_and_error_propagation": "registration-ownership",
    "panel_external_completion_and_dimming_only_after_success": "panel-external-success-and-failure",
    "mi_dimming_queue_real_command_presence_and_on_transition_guards": "dimming-queue-guards",
    "mi_dimming_worker_all_16_power_doze_hbm_guard_combinations": "dimming-worker-guards",
    "sde_zero_pending_replayed_successfully_by_real_dirty_path": "sde-deferred-1-0",
    "sde_nonzero_pending_replayed_successfully_by_real_dirty_path": "sde-deferred-0-0",
    "sde_zero_error_preserves_pending_scale_dirty_and_dimming_state": "sde-deferred-1-1",
    "sde_nonzero_error_preserves_pending_scale_dirty_and_dimming_state": "sde-deferred-0-1",
    "sde_vm_unowned_zero_request_stays_pending": "sde-vm-zero-pending",
    "sde_missing_callback_zero_request_stays_pending": "sde-missing-callback-zero-pending",
    "sde_invalid_kms_error_has_no_bus_or_callback": "sde-missing-kms",
    "sde_success_notifications_and_actual_hardware_get": "sde-success-and-hardware-get",
    "sde_generic_get_reports_only_last_success_or_enodata": "sde-generic-readback-is-not-fabricated",
    "sde_power_blank_and_suspend_each_force_real_zero": "sde-power-and-blank-force-zero",
    "sde_ui_thermal_clone_caps_and_nonzero_floor": "sde-ui-thermal-clone-caps",
    "production_display_two_scales_and_hardware_get_unit_conversion": "display-two-scale-and-readback-units",
    "production_display_down_does_not_publish_level_or_notify": "display-down-does-not-publish",
    "sde_dimming_lut_success_can_clear_matching_pending": "sde-lut-0",
    "sde_dimming_lut_error_propagates_and_keeps_pending": "sde-lut-1",
    "sde_dimming_lut_cannot_falsely_consume_pending_zero_with_old_level": "sde-lut-2",
    "sde_dimming_lut_respects_blocked_backlight_updates": "sde-lut-3",
    "sde_dimming_lut_new_error_marks_request_pending": "sde-lut-4",
    "sde_dimming_lut_error_must_not_replace_pending_zero_with_old_level": "sde-lut-5",
    "sde_blocked_scale_preserves_queued_zero": "sde-blocked-scale-1-0",
    "sde_blocked_dirty_scale_preserves_queued_zero": "sde-blocked-scale-1-1",
    "sde_blocked_scale_preserves_queued_nonzero": "sde-blocked-scale-0-0",
    "sde_blocked_dirty_scale_preserves_queued_nonzero": "sde-blocked-scale-0-1",
    "display_u64_scaling_edges_and_preclamp_overflow": "display-scaling-edges",
    "display_lying_lut_length_cannot_authorize_indices_at_or_past_8192": "display-lut-boundaries-0",
    "display_lut_last_valid_entry_and_exclusive_length": "display-lut-boundaries-1",
    "display_lut_claimed_length_and_zero_length": "display-lut-boundaries-2",
    "display_lut_min_max_zero_and_doze_guards": "display-lut-boundaries-3",
    "external_panel_handoff_uses_hardware_not_fixed_half_brightness": "external-handoff-hardware-read",
    "external_panel_handoff_read_error_does_not_publish_fabricated_level": "external-handoff-read-error-not-published",
}


def case_test(case):
    def test(self):
        self.check(case)
    return test


for _name, _case in BASIC_CASES.items():
    setattr(LiuqinBacklightTests, "test_" + _name, case_test(_case))
for _path in range(4):
    for _primary in range(1, (4 if _path == 0 else 5) + 2):
        for _layer in ("", "sde-"):
            _name = f"test_{_layer.replace('-', '_')}all_primary_smbus_failures_path_{_path}_step_{_primary}"
            setattr(LiuqinBacklightTests, _name, case_test(f"{_layer}failure-{_path}-{_primary}-0-0"))
for _step in range(1, 4):
    setattr(LiuqinBacklightTests, f"test_actual_read_and_sde_get_error_step_{_step}", case_test(f"get-failure-{_step}"))


class LiuqinBacklightArchivedConnectorTests(NativeTest, unittest.TestCase):
    """Witness pre-fix bugs in exact preserved production bytes, not mutants.

These are deliberately negative controls. A PASS means the archived code
violates the safety assertion; it is not a successful current-driver test.
"""
    source_overrides = {"sde/sde_connector.c": ARCHIVED_CONNECTOR,
                        "dsi/dsi_display.c": ARCHIVED_DISPLAY}

    @classmethod
    def setUpClass(cls):
        LiuqinBacklightTests.setUpClass.__func__(cls)

    def rejects_safety_assertion(self, case, expected):
        NATIVE_RUNS.append({"case": case, "expect": "archived-production-safety-violation",
                            "source": str(ARCHIVED_CONNECTOR if case.startswith("sde-") else ARCHIVED_DISPLAY)})
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10,
                                env={**os.environ, "ASAN_OPTIONS": "symbolize=0"})
        self.assertEqual(result.returncode, -signal.SIGABRT, result.stderr)
        self.assertIn(expected, result.stderr)

    def test_archived_lut_set_error_was_falsely_returned_as_success(self):
        self.rejects_safety_assertion("sde-lut-1", "ret == -EIO")

    def test_archived_blocked_scale_overwrote_pending_zero(self):
        self.rejects_safety_assertion("sde-blocked-scale-1-0", "conn.unset_bl_level")

    def test_archived_u32_multiply_wrapped_before_max_clamp(self):
        self.rejects_safety_assertion("display-scaling-edges", "fixture_bl.applied_level == cases[i].expected")

    def test_archived_lying_lut_length_caused_actual_out_of_bounds_read(self):
        case = "display-lut-boundaries-0"
        NATIVE_RUNS.append({"case": case, "expect": "archived-production-ASan-out-of-bounds",
                            "source": str(ARCHIVED_DISPLAY)})
        result = subprocess.run([str(self.binary), case], capture_output=True, text=True, timeout=10,
                                env={**os.environ, "ASAN_OPTIONS": "symbolize=0"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AddressSanitizer", result.stderr)
        self.assertIn("global-buffer-overflow", result.stderr)


if __name__ == "__main__":
    unittest.main()
