#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Policy bytes satisfy the copy interface, not a claim of boot/policy validity."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_debug_ramdisk import newc, editor, KERNEL

POLICY = b"; Mechanical test CIL fragment, not a usable device policy.\n(type test_policy)\n"


class DebugPolicyRamdiskTests(unittest.TestCase):
    def test_early_adb_properties_are_explicit_and_originals_preserved(self):
        original = newc()
        edited = editor.build_debug_ramdisk(original, POLICY, early_adb=True)
        editor.verify_only_debug_entries_added(original, edited, POLICY, early_adb=True)
        records = editor.read_newc(edited).members
        for record in records[20:]:
            if record.path.endswith("adb_debug.prop"):
                self.assertIn(b"sys.usb.config=adb\n", record.data)
                self.assertIn(b"sys.usb.configfs=1\n", record.data)
                self.assertIn(b"sys.usb.controller=a600000.dwc3\n", record.data)
        self.assertEqual([record.raw for record in editor.read_newc(original).members],
                         [record.raw for record in records[:20]])

    def test_early_adb_requires_matching_policy_input(self):
        with self.assertRaisesRegex(ValueError, "genuine matching policy"):
            editor.build_debug_ramdisk(newc(), early_adb=True)

    def test_early_adb_is_opt_in(self):
        edited = editor.build_debug_ramdisk(newc(), POLICY)
        for record in editor.read_newc(edited).members:
            if record.path.endswith("adb_debug.prop"):
                self.assertNotIn(b"sys.usb.config=adb", record.data.splitlines())

    def test_original_records_unchanged_and_fifth_policy_exact(self):
        original = newc()
        edited = editor.build_debug_ramdisk(original, POLICY)
        editor.verify_only_debug_entries_added(original, edited, POLICY)
        before, after = editor.read_newc(original), editor.read_newc(edited)
        self.assertEqual(len(after.members), 25)
        self.assertEqual([record.raw for record in before.members],
                         [record.raw for record in after.members[:20]])
        record = after.members[-1]
        self.assertEqual(record.path, "userdebug_plat_sepolicy.cil")
        self.assertEqual(record.data, POLICY)
        self.assertEqual((record.header.uid, record.header.gid, record.header.mode), (0, 0, 0o100644))

    def test_empty_binary_or_noncil_policy_rejected(self):
        for policy in (b"", b" \n", b"\0compiled", b"not a policy", b"\xff\xfe"):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                editor.build_debug_ramdisk(newc(), policy)

    def test_policy_mismatch_rejected(self):
        original = newc()
        edited = editor.build_debug_ramdisk(original, POLICY)
        with self.assertRaisesRegex(ValueError, "policy|record"):
            editor.verify_only_debug_entries_added(original, edited, POLICY + b"(type changed)\n")

    def test_policy_source_not_modified(self):
        with tempfile.TemporaryDirectory(prefix="liuqin-debug-policy-", dir="/tmp/opencode") as temp:
            temp = Path(temp)
            source, policy, output = temp / "source", temp / "policy.cil", temp / "output"
            original = newc()
            source.write_bytes(original)
            policy.write_bytes(POLICY)
            editor.add_debug_ramdisk(source, output, policy)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(policy.read_bytes(), POLICY)
            editor.verify_only_debug_entries_added(original, output.read_bytes(), POLICY)

    def test_policy_change_blocks_publication(self):
        with tempfile.TemporaryDirectory(prefix="liuqin-policy-race-", dir="/tmp/opencode") as temp:
            temp = Path(temp)
            source, policy, output = temp / "source", temp / "policy", temp / "output"
            source.write_bytes(newc()); policy.write_bytes(POLICY)
            original_encoder = editor.encode_ramdisk
            def changed(data, kind):
                result = original_encoder(data, kind)
                policy.write_bytes(POLICY + b"; changed\n")
                return result
            with patch.object(editor, "encode_ramdisk", changed), self.assertRaisesRegex(ValueError, "policy changed"):
                editor.add_debug_ramdisk(source, output, policy)
            self.assertFalse(output.exists())

    def test_actual_system_policy_preserved_when_local_reference_available(self):
        original_path = KERNEL / "dist/bringup-normal-init-20261119/boot.ramdisk.original"
        policy_path = KERNEL / "dist/bringup-normal-no-bars-20261119/connected-rec-policy-20261119-193512/normal-system-files/plat_sepolicy.cil"
        if not original_path.is_file() or not policy_path.is_file():
            self.skipTest("local exact init/system policy references absent")
        original, _ = editor.decode_ramdisk(original_path.read_bytes())
        policy = policy_path.read_bytes()
        edited = editor.build_debug_ramdisk(original, policy)
        editor.verify_only_debug_entries_added(original, edited, policy)
        self.assertEqual(editor.read_newc(edited).members[-1].data, policy)
