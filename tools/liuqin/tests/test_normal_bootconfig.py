#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Normal-init flag additions preserve all vendor input bytes and defaults."""
from pathlib import Path
import sys
import unittest

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
from normal_bootconfig import enable_normal_boot


class NormalBootconfigTests(unittest.TestCase):
    def test_preserve_original_prefix(self):
        before = b"androidboot.hardware=qcom\nandroidboot.selinux=permissive\n"
        after = enable_normal_boot(before)
        self.assertEqual(after, before + b"androidboot.force_normal_boot=1\n")

    def test_no_final_newline(self):
        self.assertEqual(enable_normal_boot(b"androidboot.hardware=qcom"),
                         b"androidboot.hardware=qcom\nandroidboot.force_normal_boot=1\n")

    def test_existing_normal_flag_unchanged(self):
        for data in (b'androidboot.force_normal_boot="1"\n',
                     b"androidboot.force_normal_boot = 1; # enabled\n"):
            self.assertEqual(enable_normal_boot(data), data)

    def test_conflicting_nested_or_duplicate_flags_rejected(self):
        for data in (b"androidboot.force_normal_boot=0\n",
                     b"androidboot { force_normal_boot=1 }\n",
                     b"androidboot.force_normal_boot=1\nandroidboot.force_normal_boot=1\n"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                enable_normal_boot(data)

    def test_nul_rejected(self):
        with self.assertRaises(ValueError):
            enable_normal_boot(b"foo=bar\0")

    def test_pack_override_and_normal_flags_are_opt_in(self):
        script = (KERNEL / "pack-liuqin.sh").read_text()
        self.assertIn('SELECTED_BOOT_RAMDISK="${BOOT_RAMDISK:-${WORK_DIR}/boot/ramdisk}"', script)
        self.assertIn('--ramdisk "${SELECTED_BOOT_RAMDISK}"', script)
        self.assertIn('"${FORCE_NORMAL_BOOT:-0}" = 1', script)
        self.assertIn('"${TOOLS}/normal_bootconfig.py"', script)
        self.assertIn('VB_CMDLINE="${VB_CMDLINE} androidboot.force_normal_boot=1"', script)
