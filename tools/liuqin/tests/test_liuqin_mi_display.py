#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only whole production MI event C and exact recovered wire ABI.

No kernel/module build, device commands, mounted sysfs, HAL or hardware. Native
ASan/UBSan execute the production event queue and ioctl front end with RAM-only
dependencies. Selected clone setter/store and kernel kstrtoull functions prove
the actual type-5 producer integration, not a substitute queue implementation.
Driver-core internals, concurrent scheduling, 32-bit compat and hardware ioctl
execution remain unobserved. mi_disp_ioctl_execute is explicitly faultable stub
evidence here; tests do not duplicate or claim its real panel/hardware suite.
"""
import hashlib
import json
import re
import unittest

from qseecom_test_support import KERNEL, NativeTest, production_function, without_includes
from liuqin_mi_display_host_support import C_PREAMBLE, C_TYPES, C_CORE, C_EXECUTOR, C_CASES

DISPLAY = KERNEL.parent / "android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm"
REVIEW = KERNEL / "dist/host-radio-qca6490-review-20261123-01"
SOURCE_PATHS = {
    "mi_disp_feature.c": DISPLAY / "mi_disp/mi_disp_feature.c",
    "mi_disp_feature.h": DISPLAY / "mi_disp/mi_disp_feature.h",
    "mi_disp.h": DISPLAY.parent / "include/uapi/display/drm/mi_disp.h",
    "dsi_display_clone.c": DISPLAY / "dsi/dsi_display_clone.c",
    "dsi_display_clone.h": DISPLAY / "dsi/dsi_display_clone.h",
    "Kbuild": DISPLAY / "Kbuild",
    "lib/kstrtox.c": KERNEL / "lib/kstrtox.c",
    "lib/kstrtox.h": KERNEL / "lib/kstrtox.h",
    "linux/ctype.h": KERNEL / "include/linux/ctype.h",
    "stock-clone-abi.json": REVIEW / "v43-stock-clone-abi.json",
}
FUNCTIONS = {
    "lib/kstrtox.c": (
        "const char *_parse_integer_fixup_radix(", "unsigned int _parse_integer_limit(",
        "unsigned int _parse_integer(", "static int _kstrtoull(", "int kstrtoull("),
    "dsi_display_clone.c": (
        "int dsi_display_clone_set_brightness(", "static ssize_t brightness_clone_store("),
}
PROVENANCE = {}
NATIVE_RUNS = []
COMMAND_HEX = (
    "0x800c4400", "0xc0304401", "0x400c4402", "0x800c4403",
    "0xc0184404", "0xc0184405", "0x800c4406", "0x400c4407",
    "0x400c4408", "0x40284409", "0xc028440a", "0x8010440b",
    "0x00000000", "0xc030440d", "0x400c440e", "0xc030440f",
)


class LiuqinMiDisplayTests(NativeTest, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = {name: path.read_bytes() for name, path in SOURCE_PATHS.items()}
        cls.sources = s = {name: data.decode() for name, data in raw.items()}
        declarations = without_includes(s["mi_disp.h"])
        declarations += without_includes(s["mi_disp_feature.h"])
        declarations += without_includes(s["dsi_display_clone.h"])
        declarations += without_includes(s["lib/kstrtox.h"])
        declarations += production_function(s["linux/ctype.h"], "static inline char _tolower(")
        body = C_PREAMBLE + declarations + C_TYPES + C_CORE
        # Only preprocessor includes are stripped: no event functions, locking,
        # memory management, fops or create/destroy code is replaced or sliced.
        body += without_includes(s["mi_disp_feature.c"])
        body += C_EXECUTOR
        for name, signatures in FUNCTIONS.items():
            for signature in signatures:
                body += production_function(s[name], signature)
        body += C_CASES
        record = {
            "source_sha256": {str(SOURCE_PATHS[name]): hashlib.sha256(data).hexdigest() for name, data in raw.items()},
            "compiled_source_sha256": hashlib.sha256(body.encode()).hexdigest(),
            "whole_new_feature_translation_unit_compiled": True,
            "production_uapi_compiled": True,
            "char_events_implemented": True,
            "production_functions": {name: list(signatures) for name, signatures in FUNCTIONS.items()},
            "production_function_sha256": {
                name: {sig: hashlib.sha256(production_function(s[name], sig).encode()).hexdigest() for sig in signatures}
                for name, signatures in FUNCTIONS.items()},
            "stock_module_sha256": "d2ba07fc8231c546f4d75e846e5f14b898c784e5b9447db6e32efa56d512c13e",
            "stock_evidence_ids": ["ev_8998871b8cf919b7cfa166168befec9fcc82daa853b9dc7325d44790b6e88203"],
            "hardware_executor": "RAM faultable mi_disp_ioctl_execute stub, not production panel/hardware execution",
            "hardware_executed": False,
            "kernel_build": False,
            "driver_core_internals_observed": False,
            "concurrent_scheduling_observed": False,
            "compat_32bit_execution_observed": False,
            "live_device_or_hal_observed": False,
            "compile_extra_flags": ["-fno-pie", "-no-pie"],
            "fault_model": "prefix copy then uncopied-byte count at each request/event position",
        }
        PROVENANCE[cls.__name__] = record
        cls.compile(body, "liuqin-mi-display-production-c-", extra_flags=("-fno-pie", "-no-pie"))
        record["host_binary_sha256"] = hashlib.sha256(cls.binary.read_bytes()).hexdigest()

    def check(self, case):
        NATIVE_RUNS.append({"case": case, "expect": "ok"})
        return super().check(case)

    def test_shipped_16_slot_command_identity_is_not_feature_or_execution_claim(self):
        abi = json.loads(self.sources["stock-clone-abi.json"])
        self.assertEqual(abi["module_sha256"], PROVENANCE[type(self).__name__]["stock_module_sha256"])
        self.assertEqual(tuple(row["command_hex"] for row in abi["rows"]), COMMAND_HEX)
        self.assertIsNone(abi["rows"][12]["function"])
        self.assertFalse(abi["shipped_execution_observed"])
        self.check("wire-table-layout")

    def test_actual_translation_unit_lifetime_and_front_end_are_compiled(self):
        s = self.sources
        for token in ("cdev_device_add(", "cdev_device_del(", "get_device(&feature->dev)",
                      "put_device(&feature->dev)", "MI_DISP_IOCTL_REGISTER_EVENT",
                      "static ssize_t mi_disp_read(", "static __poll_t mi_disp_poll("):
            self.assertIn(token, s["mi_disp_feature.c"])
        for obj in ("mi_disp/mi_disp_feature.o", "mi_disp/mi_disp_ioctl.o"):
            self.assertEqual(s["Kbuild"].count(obj), 1)
        create = production_function(s["mi_disp_feature.c"], "struct device *mi_disp_feature_create(")
        self.assertRegex(create, r"struct class \*class,\s*struct dsi_display \*display, unsigned int id")
        self.assertLess(create.index("feature->display[id] = display;"), create.index("cdev_device_add("))
        self.assertLess(create.index("mi_disp_active = feature;"), create.index("cdev_device_add("))
        record = PROVENANCE[type(self).__name__]
        self.assertTrue(record["whole_new_feature_translation_unit_compiled"])
        self.assertTrue(record["char_events_implemented"])
        self.assertFalse(record["hardware_executed"])
        self.assertFalse(record["driver_core_internals_observed"])
        self.assertFalse(record["concurrent_scheduling_observed"])


def case_test(case):
    def test(self):
        self.check(case)
    return test


CASES = {
    "duplicate_subscriptions_and_display_specific_unsubscribe_preserve_only_old_events": "subscriptions-and-unsubscribe",
    "null_out_of_range_unattached_display_foreign_detach_and_device_errors": "invalid-and-detach",
    "fifo_with_three_clients_two_displays_and_four_supported_types": "fifo-multiple-clients-displays-types",
    "two_clients_256_event_bound_overflow_and_budget_only_after_whole_event": "bound-256-full-event-reservation",
    "producer_during_copy_cannot_reuse_reserved_event_budget": "copy-does-not-return-budget",
    "second_create_cannot_replace_or_expose_over_live_owner": "busy-create-preserves-owner",
    "destroy_drains_queued_data_then_overflow_then_eof_and_hup": "dead-overflow-drain-eof",
    "release_frees_partial_and_every_queued_event_without_affecting_other_client": "release-all-queued-events",
    "devnode_path_only_for_char_endpoint_no_mode_fabrication_and_allocation_error": "devnode-without-mode-fabrication",
    "zero_read_nonblocking_empty_interruptible_lock_wait_reacquire_and_stop": "empty-read-and-wait-hooks",
    "ioctl_executor_lock_boundary_and_detach_prevent_later_hardware_calls": "ioctl-lock-and-detach",
    "compat_fixture_routes_exact_same_wire_not_real_32bit_execution": "compat-same-wire",
    "event_producer_may_hold_panel_lock_without_taking_display_mutex": "producer-under-panel-lock",
}
for name, case in CASES.items():
    setattr(LiuqinMiDisplayTests, "test_" + name, case_test(case))
for display in (0, 1):
    for event in (0, 1, 4, 5):
        setattr(LiuqinMiDisplayTests, f"test_whole_16byte_header_u32_payload_display_{display}_type_{event}",
                case_test(f"payload-{display}-{event}"))
    for first in range(1, 16):
        setattr(LiuqinMiDisplayTests, f"test_partial_read_{first}_of_16_retains_budget_display_{display}",
                case_test(f"partial-{display}-{first}"))
    setattr(LiuqinMiDisplayTests, f"test_open_and_subscribe_during_cdev_add_sees_live_display_{display}",
            case_test(f"publication-open-{display}"))
    setattr(LiuqinMiDisplayTests, f"test_open_during_failed_add_survives_stop_and_reprobe_until_close_display_{display}",
            case_test(f"failed-add-open-{display}"))
    for android in (0, 1):
        setattr(LiuqinMiDisplayTests, f"test_real_clone_setter_store_effective_type5_display_{display}_android_{android}",
                case_test(f"clone-effective-{display}-{android}"))
    for sysfs in (0, 1):
        setattr(LiuqinMiDisplayTests, f"test_real_clone_enospc_not_swallowed_display_{display}_sysfs_{sysfs}",
                case_test(f"clone-overflow-{display}-{sysfs}"))
        setattr(LiuqinMiDisplayTests, f"test_real_clone_enomem_not_swallowed_display_{display}_sysfs_{sysfs}",
                case_test(f"clone-allocation-{display}-{sysfs}"))
for event in (2, 3, 6, 7, 8, 9, 10, 11, 12):
    setattr(LiuqinMiDisplayTests, f"test_unsupported_real_event_errors_without_subscription_{event}",
            case_test(f"unsupported-{event}"))
for position in range(16):
    for following in (0, 1):
        setattr(LiuqinMiDisplayTests, f"test_copy_fault_byte_{position}_retains_event_following_{following}",
                case_test(f"copy-fault-{position}-{following}"))
for first in range(1, 16):
    setattr(LiuqinMiDisplayTests, f"test_copy_fault_at_every_remaining_byte_after_partial_{first}",
            case_test(f"copy-after-partial-{first}"))
for first in range(16):
    setattr(LiuqinMiDisplayTests, f"test_destroy_old_client_refs_drain_partial_{first}_eof_no_rebind_on_reprobe",
            case_test(f"destroy-drain-reprobe-{first}"))
for client in (0, 1):
    setattr(LiuqinMiDisplayTests, f"test_event_allocation_failure_propagates_overflow_independent_client_{client}",
            case_test(f"event-allocation-{client}"))
for stage in range(1, 5):
    setattr(LiuqinMiDisplayTests, f"test_create_allocation_region_name_add_failure_unwinds_and_retries_{stage}",
            case_test(f"create-failure-{stage}"))
for stage in range(3):
    setattr(LiuqinMiDisplayTests, f"test_open_allocation_stream_or_dead_error_returns_device_reference_{stage}",
            case_test(f"open-failure-{stage}"))
for nr in range(16):
    if nr == 12:
        continue
    for display in (0, 1):
        setattr(LiuqinMiDisplayTests, f"test_exact_ioctl_input_selector_including_ior_nr_{nr}_display_{display}",
                case_test(f"ioctl-success-{nr}-{display}"))
    setattr(LiuqinMiDisplayTests, f"test_ioctl_rejects_wrong_direction_type_size_number_and_empty_slot_nr_{nr}",
            case_test(f"ioctl-malformed-{nr}"))
    setattr(LiuqinMiDisplayTests, f"test_ioctl_invalid_flags_id_unattached_and_interrupt_no_executor_nr_{nr}",
            case_test(f"ioctl-selector-{nr}"))
    setattr(LiuqinMiDisplayTests, f"test_ioctl_copy_from_fault_every_request_byte_no_side_effect_nr_{nr}",
            case_test(f"ioctl-copy-in-{nr}"))
    if nr not in (0, 7, 8):
        setattr(LiuqinMiDisplayTests, f"test_ioctl_hardware_stub_error_propagates_without_output_copy_nr_{nr}",
                case_test(f"ioctl-executor-error-{nr}"))
    if nr in (0, 1, 3, 4, 5, 6, 10, 11, 13, 15):
        setattr(LiuqinMiDisplayTests, f"test_ioctl_copy_to_fault_every_response_byte_lock_released_nr_{nr}",
                case_test(f"ioctl-copy-out-{nr}"))


if __name__ == "__main__":
    unittest.main()
