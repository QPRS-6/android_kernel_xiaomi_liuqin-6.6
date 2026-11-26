#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Whole 14-DTB carrier and real stock-overlay camera-only binding guards."""
import hashlib
import importlib.util
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

import libfdt

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
from add_camera_gpio_binding import (PROPERTY, RESOURCE, TLMM, add_camera_gpio_binding,
                                    dtb_members, verify_camera_carrier)
from add_simplefb import apply_overlay, select_overlay, tree_snapshot
from replace_vendor_camera_dtb import replace_vendor_camera_dtb

BASE = KERNEL / "dist/bringup-normal-qseecom-fs-release-v61-20261125-reboot-gem-lifecycle/vendor_boot.selfdt.img"
STOCK = KERNEL.parent / "incoming/liuqin/dtbo.img"
READER = KERNEL / "dist/host-v61-reboot-gem-review-20261125-01/verify-v61.py"
PROVENANCE = {}


class CameraDtbBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("camera_dtb_fixture_reader", READER)
        cls.reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.reader)
        cls.image = BASE.read_bytes()
        cls.original = cls.reader.old.vendor_sections(cls.image)["dtb"]
        cls.index, cls.overlay = select_overlay(STOCK.read_bytes())
        cls.current = add_camera_gpio_binding(cls.original, cls.overlay)
        cls.before, cls.after = dtb_members(cls.original), dtb_members(cls.current)
        cls.changed_image = replace_vendor_camera_dtb(cls.image, cls.current, cls.overlay)
        paths = [BASE, STOCK, KERNEL / "tools/liuqin/add_camera_gpio_binding.py", KERNEL / "tools/liuqin/replace_vendor_camera_dtb.py"]
        PROVENANCE[cls.__name__] = {"source_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
            "full_14_member_carrier_tested": True, "real_stock_overlay_applied_before_and_after": True,
            "only_shared_camera_gpio_binding_changes": True, "hardware_executed": False,
            "limitations": ["Host libfdt overlay application is not bootloader execution", "No sensor power or imaging observed"]}

    def test_all_fourteen_members_retained(self):
        self.assertEqual(len(self.after), 14)
        self.assertEqual(verify_camera_carrier(self.original, self.current, self.overlay), [0, 1, 2])

    def test_other_eleven_dtb_bytes_exact(self):
        self.assertEqual(self.before[3:], self.after[3:])

    def test_stock_overlay_board_unchanged(self):
        self.assertEqual(self.index, 15)
        self.assertEqual(hashlib.sha256(STOCK.read_bytes()).hexdigest(), "21376daf2630560a1b791b639703b4c9614b19ead265a3ab2e6866858dd5e2c0")

    def test_all_merged_properties_except_one_exact(self):
        for a, b in zip(self.before[:3], self.after[:3]):
            old, reserves = tree_snapshot(apply_overlay(a, self.overlay))
            new, current_reserves = tree_snapshot(apply_overlay(b, self.overlay))
            self.assertEqual(reserves, current_reserves)
            self.assertEqual(set(old), set(new))
            for path in old:
                expected = dict(new[path])
                if path == RESOURCE:
                    binding = struct.unpack(">6I", expected.pop(PROPERTY))
                    self.assertEqual(binding[1::3], (126, 102))
                    self.assertEqual(binding[2::3], (0, 0))
                self.assertEqual(old[path], expected)

    def test_vendor_fixed_sections_retained_except_dtb_size(self):
        old = self.reader.old.vendor_sections(self.image)
        new = self.reader.old.vendor_sections(self.changed_image)
        a, b = bytearray(old["header"]), bytearray(new["header"])
        struct.pack_into("<I", a, 2100, 0)
        struct.pack_into("<I", b, 2100, 0)
        self.assertEqual(a, b)
        self.assertEqual(old["ramdisk"], new["ramdisk"])
        self.assertEqual(old["table"], new["table"])
        self.assertEqual(old["bootconfig"], new["bootconfig"])
        self.assertEqual(new["dtb"], self.current)

    def test_truncated_carrier_refused(self):
        with self.assertRaises(ValueError):
            dtb_members(self.original[:-1])

    def test_dtb_member_removal_refused(self):
        with self.assertRaises(ValueError):
            verify_camera_carrier(self.original, b"".join(self.after[:-1]), self.overlay)

    def test_only_first_dtb_repacking_refused(self):
        with self.assertRaises(ValueError):
            replace_vendor_camera_dtb(self.image, self.after[0], self.overlay)

    def test_member_order_change_refused(self):
        changed = list(self.after)
        changed[3], changed[4] = changed[4], changed[3]
        with self.assertRaises(ValueError):
            verify_camera_carrier(self.original, b"".join(changed), self.overlay)

    def test_binding_replay_refused(self):
        with self.assertRaises(ValueError):
            add_camera_gpio_binding(self.current, self.overlay)

    def mutate(self, index, path, name, raw):
        rows = list(self.after)
        dt = libfdt.Fdt(rows[index])
        dt.resize(dt.totalsize() + 128)
        dt.setprop(dt.path_offset(path), name, raw)
        dt.pack()
        rows[index] = bytes(dt.as_bytearray())
        return b"".join(rows)

    def test_wrong_shared_pin_refused(self):
        nodes, _ = tree_snapshot(self.after[0])
        raw = bytearray(nodes[RESOURCE][PROPERTY])
        struct.pack_into(">I", raw, 4, 125)
        with self.assertRaises(ValueError):
            verify_camera_carrier(self.original, self.mutate(0, RESOURCE, PROPERTY, bytes(raw)), self.overlay)

    def test_gpio_global_number_instead_of_offset_refused(self):
        nodes, _ = tree_snapshot(self.after[0])
        raw = bytearray(nodes[RESOURCE][PROPERTY])
        struct.pack_into(">I", raw, 4, 427)
        with self.assertRaises(ValueError):
            verify_camera_carrier(self.original, self.mutate(0, RESOURCE, PROPERTY, bytes(raw)), self.overlay)

    def test_unrelated_display_property_refused(self):
        with self.assertRaises(ValueError):
            verify_camera_carrier(self.original, self.mutate(0, "/", "model", b"wrong model\0"), self.overlay)

    def test_gpio_provider_phandle_change_refused(self):
        with self.assertRaises(ValueError):
            verify_camera_carrier(self.original, self.mutate(0, TLMM, "phandle", struct.pack(">I", 1)), self.overlay)

    def test_dtb_footer_refused(self):
        with self.assertRaises(ValueError):
            dtb_members(self.current+b"unreviewed")

    def test_vendor_footer_refused(self):
        with self.assertRaises(ValueError):
            replace_vendor_camera_dtb(self.image+b"footer", self.current, self.overlay)

    def test_vendor_padding_not_discarded(self):
        image = bytearray(self.image)
        image[2128] = 1
        with self.assertRaises(ValueError):
            replace_vendor_camera_dtb(bytes(image), self.current, self.overlay)

    def test_vendor_header_variant_refused(self):
        image = bytearray(self.image)
        struct.pack_into("<I", image, 8, 3)
        with self.assertRaises(ValueError):
            replace_vendor_camera_dtb(bytes(image), self.current, self.overlay)


if __name__ == "__main__":
    unittest.main()
