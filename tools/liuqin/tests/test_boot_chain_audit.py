#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic image/log route audit: no device, target code or key operations."""
import hashlib
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_boot_chain as audit
from test_debug_ramdisk import entry, newc
from unittest.mock import patch


def boot_fixture(records):
    ramdisk = newc(records)
    header = bytearray(4096)
    header[:8] = b"ANDROID!"
    struct.pack_into("<II", header, 8, 32, len(ramdisk))
    struct.pack_into("<I", header, 20, 1584)
    struct.pack_into("<I", header, 40, 4)
    return bytes(header) + b"K" * 32 + b"\0" * (4096 - 32) + ramdisk


def vendor_fixture(records, kind=1):
    ramdisk = newc(records)
    page = 4096
    header = bytearray(page)
    header[:8] = b"VNDRBOOT"
    struct.pack_into("<I", header, 8, 4)
    struct.pack_into("<I", header, 12, page)
    struct.pack_into("<I", header, 24, len(ramdisk))
    struct.pack_into("<II", header, 2096, 2128, 32)
    config = b"androidboot.hardware=qcom\n"
    struct.pack_into("<4I", header, 2112, 108, 1, 108, len(config))
    table = bytearray(page)
    struct.pack_into("<III", table, 0, len(ramdisk), 0, kind)
    return (bytes(header) + ramdisk + b"\0" * (-len(ramdisk) % page) +
            b"D" * 32 + b"\0" * (page - 32) + bytes(table) + config)


RECOVERY_LOG = b"""[0.0] Linux version 6.6.144-android15-QPRS-4k #175
[1.0] Freeing initrd memory: 82576K
[32.0] init: DM_DEV_STATUS failed for system_ext_a: No such device or address
[33.0] init: init second stage started!
[34.0] audit: path="/system/bin/logd" dev="rootfs" scontext=u:r:logd:s0 permissive=1
[34.1] audit: comm="hwservicemanage" scontext=u:r:recovery:s0 permissive=1
[35.0] liuqin-module-handoff: INTENTIONAL fs safety stop before installed mount_all
"""


class BootChainAuditTests(unittest.TestCase):
    def test_explicit_archive_budget_is_exact_and_default_is_not_raised(self):
        raw = newc([entry('test', data=b'payload')])
        with patch.object(audit, 'MAX_ARCHIVE_BYTES', 1):
            # Default was frozen when function was defined, so exercise an
            # explicit low bound separately without a 96 MiB allocation.
            with self.assertRaises(ValueError):
                audit.archive_records(raw, max_archive_bytes=len(raw) - 1)
            records, _ = audit.archive_records(raw, max_archive_bytes=len(raw))
            self.assertEqual(records['test'].data, b'payload')

    def test_invalid_explicit_archive_budgets_are_refused(self):
        for budget in (0, -1, True, audit.MAX_IMAGE_BYTES + 1, 'unlimited'):
            with self.subTest(budget=budget), self.assertRaises(ValueError):
                audit.archive_records(b'invalid', max_archive_bytes=budget)

    def test_second_stage_alone_does_not_identify_normal_android(self):
        result = audit.analyze_console(b"[33] init: init second stage started!\n")
        self.assertEqual(result["route_assessment"], "unresolved")
        self.assertIsNone(result["runtime_policy_init_matches_collected_installed"])
        self.assertFalse(result["full_android_boot_confirmed"])

    def test_recovery_requires_both_rootfs_executable_and_service_context(self):
        result = audit.analyze_console(RECOVERY_LOG)
        self.assertEqual(result["route_assessment"], "recovery_userspace_observed")
        self.assertTrue(result["fs_guard_closed_observed"])
        self.assertEqual(result["initrd_freed"][0]["kib"], 82576)
        self.assertEqual(result["dm_status_failures"][0]["name"], "system_ext_a")
        for missing in (b'path="/system/bin/logd"', b"scontext=u:r:recovery:s0"):
            with self.subTest(missing=missing):
                self.assertEqual(audit.analyze_console(RECOVERY_LOG.replace(missing, b"absent"))
                                 ["route_assessment"], "unresolved")

    def test_dm_enxio_does_not_infer_corrupt_super_or_crypto_failure(self):
        result = audit.analyze_console(b"init: DM_DEV_STATUS failed for product_a: No such device or address\n")
        self.assertEqual(len(result["dm_status_failures"]), 1)
        self.assertEqual(result["route_assessment"], "unresolved")
        self.assertTrue(any("not corrupt super metadata" in text for text in result["limitations"]))

    def test_normal_mount_path_requires_successful_mounts_and_enforcing(self):
        log = b"""init: [libfs_mgr]__mount(source=/dev/block/dm-4,target=/system_ext,type=erofs)=0: Success
init: [libfs_mgr]__mount(source=/dev/block/dm-1,target=/product,type=erofs)=0: Success
audit: enforcing=1 old_enforcing=0
"""
        self.assertEqual(audit.analyze_console(log)["route_assessment"], "normal_mount_path_observed")
        self.assertEqual(audit.analyze_console(log.replace(b"=0: Success", b"=-1: Invalid argument"))
                         ["route_assessment"], "unresolved")
        self.assertEqual(audit.analyze_console(log.replace(b"enforcing=1 old_enforcing=0", b""))
                         ["route_assessment"], "unresolved")

    def test_mount_success_with_during_time_is_positive_and_data_target_detected(self):
        log = b"vold: [libfs_mgr] __mount(source=/dev/block/mapper/userdata,target=/data,type=f2fs)=0,during time: 242 ms: Success\n"
        result = audit.analyze_console(log)
        self.assertEqual(len(result["successful_mounts_observed"]), 1)
        mount = result["successful_mounts_observed"][0]
        self.assertEqual(mount["source"], "/dev/block/mapper/userdata")
        self.assertEqual(mount["target"], "/data")
        self.assertEqual(mount["filesystem"], "f2fs")

    def test_mount_failure_with_during_time_is_not_positive(self):
        log = b"vold: [libfs_mgr] __mount(source=/dev/block/mapper/userdata,target=/data,type=f2fs)=-1,during time: 10 ms: Invalid argument\n"
        result = audit.analyze_console(log)
        self.assertEqual(result["successful_mounts_observed"], [])

    def test_both_recovery_observations_outweigh_mounted_data_partition_names(self):
        log = RECOVERY_LOG + b"""init: __mount(source=/dev/block/dm-4,target=/system_ext,type=erofs)=0: Success
init: __mount(source=/dev/block/dm-1,target=/product,type=erofs)=0: Success
audit: enforcing=1 old_enforcing=0
"""
        self.assertEqual(audit.analyze_console(log)["route_assessment"], "recovery_userspace_observed")

    def test_initial_hash_does_not_masquerade_as_policy_or_second_stage_identity(self):
        log = ("liuqin-boot-route: stage=first-stage path=/init sha256=" +
               audit.GENERIC_INIT_SHA256 + " bytes=2523864\n" +
               "liuqin-boot-route: stage=first-stage path=/system/bin/init sha256=" +
               audit.INSTALLED_INIT_SHA256 + " bytes=2888936\n").encode()
        result = audit.analyze_console(log)
        self.assertTrue(result["runtime_init_matches_packaged_generic"])
        self.assertIsNone(result["runtime_policy_init_matches_collected_installed"])
        self.assertFalse(result["runtime_policy_init_path_matches_exe_inode"])
        log += ("liuqin-boot-route: stage=policy-stage path=/system/bin/init state=present mode=0100750 sb_magic=0xe0f5e1e2 bytes=2888936 exe_match=1\n" +
                "liuqin-boot-route: stage=policy-stage path=/system/bin/init sha256=" +
                audit.INSTALLED_INIT_SHA256 + " bytes=2888936\n").encode()
        result = audit.analyze_console(log)
        self.assertTrue(result["runtime_policy_init_matches_collected_installed"])
        self.assertTrue(result["runtime_policy_init_path_matches_exe_inode"])
        self.assertTrue(result["policy_stage_path_hash_is_not_second_stage_exec_proof"])

    def test_read_denial_is_unknown_not_absent_or_recovery_mode(self):
        result = audit.analyze_console(b"liuqin-boot-route: stage=policy-stage path=/system/bin/init state=lookup-error errno=-13\n")
        self.assertEqual(len(result["runtime_path_observations"]), 1)
        self.assertEqual(result["route_assessment"], "unresolved")
        self.assertIsNone(result["runtime_policy_init_matches_collected_installed"])

    def test_output_suppression_preserves_negative_search_limitations(self):
        result = audit.analyze_console(b"printk: init: 706 output lines suppressed due to ratelimiting\n")
        self.assertTrue(result["userspace_logs_ratelimited"])
        self.assertEqual(len(result["suppressed_records"]), 1)
        self.assertEqual(result["successful_mounts_observed"], [])

    def test_closed_fs_gate_is_not_inferred_after_explicit_pass(self):
        result = audit.analyze_console(RECOVERY_LOG + b"liuqin-module-handoff: fs gate passed\n")
        self.assertFalse(result["fs_guard_closed_observed"])
        self.assertFalse(result["data_decryption_confirmed"])

    def test_multiple_boots_do_not_merge_route_and_executable_hash_evidence(self):
        log = RECOVERY_LOG + b"[0.0] Linux version 6.6.144-android15-QPRS-4k #175\n"
        log += ("liuqin-boot-route: stage=policy-stage path=/system/bin/init sha256=" +
                audit.INSTALLED_INIT_SHA256 + " bytes=2888936\n").encode()
        result = audit.analyze_console(log)
        self.assertEqual(result["route_assessment"], "multiple_boots_unresolved")
        self.assertIsNone(result["runtime_policy_init_matches_collected_installed"])

    def test_packaged_generic_ramdisk_not_bootloader_runtime_selection(self):
        image = boot_fixture([entry("init", data=b"synthetic init", mode=stat.S_IFREG | 0o750)])
        result = audit.inspect_boot_image(image)
        self.assertFalse(result["recovery_executable_packaged"])
        self.assertTrue(result["does_not_identify_bootloader_appended_resources"])
        self.assertFalse(result["init_matches_collected_generic"])
        self.assertEqual(result["selected_records"]["init"]["sha256"],
                         hashlib.sha256(b"synthetic init").hexdigest())

    def test_packaged_recovery_path_is_inventory_not_execution(self):
        image = boot_fixture([entry("init", data=b"synthetic init"),
                              entry("system/bin/recovery", data=b"recovery")])
        result = audit.inspect_boot_image(image)
        self.assertTrue(result["recovery_executable_packaged"])
        self.assertNotIn("route_assessment", result)

    def test_vendor_fstab_retains_both_filesystem_candidates_and_no_format(self):
        fstab = b"""system_ext /system_ext ext4 ro wait,slotselect,logical,first_stage_mount
system_ext /system_ext erofs ro wait,slotselect,logical,first_stage_mount
/dev/block/by-name/userdata /data f2fs noatime latemount,fileencryption=wrappedkey_v0
"""
        image = vendor_fixture([entry("first_stage_ramdisk/fstab.qcom", data=fstab)])
        result = audit.inspect_vendor_image(image)
        entries = result["fragments"][0]["fstabs"]["first_stage_ramdisk/fstab.qcom"]["first_stage_entries"]
        self.assertEqual([item["filesystem"] for item in entries], ["ext4", "erofs"])
        self.assertTrue(all(item["logical"] and item["slotselect"] for item in entries))
        self.assertTrue(all(not item["formattable"] for item in entries))
        self.assertFalse(result["recovery_fragment_packaged"])
        self.assertEqual(result["fragments"][0]["type"], 1)

    def test_vendor_recovery_type_recorded_not_used_to_select_boot(self):
        result = audit.inspect_vendor_image(vendor_fixture([entry("system/bin/recovery", data=b"r")], kind=2))
        self.assertTrue(result["recovery_fragment_packaged"])
        self.assertTrue(result["fragments"][0]["recovery_executable_packaged"])

    def test_truncated_and_malformed_headers_are_refused(self):
        boot = boot_fixture([entry("init", data=b"init")])
        vendor = vendor_fixture([entry("first_stage_ramdisk/fstab.qcom", data=b"# empty\n")])
        for image, inspect in ((boot, audit.inspect_boot_image), (vendor, audit.inspect_vendor_image)):
            with self.subTest(image=image[:8]), self.assertRaises(ValueError):
                inspect(image[:4096])
        mutated = bytearray(vendor)
        struct.pack_into("<I", mutated, 2112, 107)
        with self.assertRaises(ValueError):
            audit.inspect_vendor_image(bytes(mutated))
        mutated = bytearray(boot)
        struct.pack_into("<I", mutated, 40, 3)
        with self.assertRaises(ValueError):
            audit.inspect_boot_image(bytes(mutated))

    def test_host_input_symlink_and_oversize_are_refused(self):
        with tempfile.TemporaryDirectory(prefix="liuqin-boot-audit-", dir="/tmp/opencode") as tmp:
            file = Path(tmp) / "data"
            file.write_bytes(b"abc")
            link = Path(tmp) / "link"
            link.symlink_to(file)
            self.assertEqual(audit.ordinary_input(file, 3), b"abc")
            for path, limit in ((link, 3), (file, 2)):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    audit.ordinary_input(path, limit)

    def test_full_host_audit_retains_exact_input_digests(self):
        with tempfile.TemporaryDirectory(prefix="liuqin-boot-audit-", dir="/tmp/opencode") as tmp:
            root = Path(tmp)
            inputs = {"boot": boot_fixture([entry("init", data=b"init")]),
                      "vendor": vendor_fixture([entry("first_stage_ramdisk/fstab.qcom", data=b"# fstab\n")]),
                      "log": RECOVERY_LOG}
            for name, data in inputs.items():
                (root / name).write_bytes(data)
            result = audit.audit(root / "boot", root / "vendor", root / "log")
            self.assertTrue(result["host_only"] and result["no_device_operations"])
            self.assertEqual(result["inputs"]["console"]["sha256"], hashlib.sha256(RECOVERY_LOG).hexdigest())
            self.assertEqual(result["console"]["route_assessment"], "recovery_userspace_observed")


if __name__ == "__main__":
    unittest.main()
