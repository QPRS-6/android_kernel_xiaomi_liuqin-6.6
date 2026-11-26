#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fresh, bounded real-carrier guards for the two EVA ICC routes."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest

import libfdt

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
from add_camera_gpio_binding import dtb_members
from add_eva_interconnects import (BUSES, ROOT, add_eva_interconnects,
    add_single_eva_icc, expected_bindings, replace_vendor_eva_icc,
    verify_only_eva_icc_changed)
from add_simplefb import apply_overlay, select_overlay, tree_snapshot

BASE = KERNEL / "dist/bringup-normal-qseecom-fs-release-v67-20261126-camera-ubsan/vendor_boot.selfdt.img"
STOCK = KERNEL.parent / "incoming/liuqin/dtbo.img"
LIVE = KERNEL / "dist/host-v68-eva-review-20261126-01/device-baseline/fdt.dtb"
PROVENANCE = {}


def sections(raw):
    align = lambda n: (n + 4095) // 4096 * 4096
    ramdisk = struct.unpack_from("<I", raw, 24)[0]
    dtb = struct.unpack_from("<I", raw, 2100)[0]
    table, _, _, config = struct.unpack_from("<4I", raw, 2112)
    ds = 4096 + align(ramdisk)
    ts = ds + align(dtb)
    cs = ts + align(table)
    header = bytearray(raw[:4096])
    struct.pack_into("<I", header, 2100, 0)
    return {"header": bytes(header), "ramdisk": raw[4096:4096 + ramdisk],
            "dtb": raw[ds:ds + dtb], "table": raw[ts:ts + table],
            "bootconfig": raw[cs:cs + config]}


def changed(blob, path, name, raw):
    dt = libfdt.Fdt(blob)
    dt.resize(dt.totalsize() + 512)
    dt.setprop(dt.path_offset(path), name, raw)
    dt.pack()
    return bytes(dt.as_bytearray())


class EvaIccTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = BASE.read_bytes()
        cls.carrier = sections(cls.image)["dtb"]
        cls.index, cls.overlay = select_overlay(STOCK.read_bytes())
        cls.output = add_eva_interconnects(cls.carrier, cls.overlay)
        cls.before, cls.after = dtb_members(cls.carrier), dtb_members(cls.output)
        cls.new_image = replace_vendor_eva_icc(cls.image, cls.output, cls.overlay)
        inputs = (BASE, STOCK, LIVE, Path(__file__).resolve(),
                  KERNEL / "tools/liuqin/add_eva_interconnects.py")
        PROVENANCE[cls.__name__] = {"source_sha256": {
            str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
            "test_file_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "hardware_executed": False, "real_overlay_applied_before_and_after": True,
            "full_carrier_members": 14, "device_operations": False,
            "limitations": ["Host FDT/property witnesses, not an actual ICC vote or EVA frame"]}

    def test_fourteen_members_and_order(self):
        self.assertEqual(len(self.after), 14)
        self.assertEqual(self.before[3:], self.after[3:])

    def test_exact_six_property_additions(self):
        changes = []
        for index, (a, b) in enumerate(zip(self.before, self.after)):
            old, _ = tree_snapshot(a)
            new, _ = tree_snapshot(b)
            for path in old:
                for name in old[path].keys() | new[path].keys():
                    if old[path].get(name) != new[path].get(name):
                        changes.append((index, path, name))
        self.assertEqual(set(changes), {(i, p, "interconnects") for i in (0, 1, 2) for p in BUSES})

    def test_real_overlay_binding_and_all_other_properties(self):
        for a, b in zip(self.before[:3], self.after[:3]):
            verify_only_eva_icc_changed(apply_overlay(a, self.overlay), apply_overlay(b, self.overlay))

    def test_fixed_board_overlay_identity(self):
        self.assertEqual(self.index, 15)
        self.assertEqual(hashlib.sha256(STOCK.read_bytes()).hexdigest(),
                         "21376daf2630560a1b791b639703b4c9614b19ead265a3ab2e6866858dd5e2c0")

    def test_live_route_ids_match_platform(self):
        live, _ = tree_snapshot(LIVE.read_bytes())
        for p, (master, slave, _, _) in BUSES.items():
            self.assertEqual(struct.unpack(">I", live[p]["qcom,bus-master"])[0], master)
            self.assertEqual(struct.unpack(">I", live[p]["qcom,bus-slave"])[0], slave)
        self.assertEqual(struct.unpack(">I", live[ROOT]["pas-id"])[0], 26)

    def test_vendor_non_dtb_sections_exact(self):
        a, b = sections(self.image), sections(self.new_image)
        for name in ("header", "ramdisk", "table", "bootconfig"):
            self.assertEqual(a[name], b[name])
        self.assertEqual(b["dtb"], self.output)

    def test_refuse_replay(self):
        with self.assertRaises(ValueError):
            add_eva_interconnects(self.output, self.overlay)

    def test_refuse_truncated_carrier(self):
        with self.assertRaises(ValueError):
            add_eva_interconnects(self.carrier[:-1], self.overlay)

    def test_refuse_missing_member(self):
        with self.assertRaises(ValueError):
            replace_vendor_eva_icc(self.image, b"".join(self.after[:-1]), self.overlay)

    def test_refuse_reordered_member(self):
        rows = list(self.after)
        rows[3], rows[4] = rows[4], rows[3]
        with self.assertRaises(ValueError):
            replace_vendor_eva_icc(self.image, b"".join(rows), self.overlay)

    def test_refuse_wrong_provider_id(self):
        path = ROOT + "/cvp_bus_ddr"
        nodes, _ = tree_snapshot(self.after[0])
        route = bytearray(nodes[path]["interconnects"])
        struct.pack_into(">I", route, 4, 36)
        with self.assertRaises(ValueError):
            verify_only_eva_icc_changed(self.before[0], changed(self.after[0], path, "interconnects", bytes(route)))

    def test_refuse_existing_standard_route(self):
        path = ROOT + "/cvp_cnoc"
        with self.assertRaises(ValueError):
            add_single_eva_icc(changed(self.before[0], path, "interconnects", b""))

    def test_refuse_unrelated_camera_change(self):
        with self.assertRaises(ValueError):
            verify_only_eva_icc_changed(self.before[0], changed(self.after[0], ROOT, "pas-id", struct.pack(">I", 9)))

    def test_refuse_unrelated_display_change(self):
        with self.assertRaises(ValueError):
            verify_only_eva_icc_changed(self.before[0], changed(self.after[0], "/", "model", b"unapproved\0"))

    def test_refuse_malformed_legacy_route(self):
        with self.assertRaises(ValueError):
            add_single_eva_icc(changed(self.before[0], ROOT + "/cvp_cnoc", "qcom,bus-master", b"\0"))

    def test_refuse_disabled_cvp(self):
        with self.assertRaises(ValueError):
            add_single_eva_icc(changed(self.before[0], ROOT, "status", b"disabled\0"))

    def test_refuse_vendor_footer(self):
        with self.assertRaises(ValueError):
            replace_vendor_eva_icc(self.image + b"footer", self.output, self.overlay)

    def test_refuse_nonzero_vendor_padding(self):
        raw = bytearray(self.image)
        raw[2128] = 1
        with self.assertRaises(ValueError):
            replace_vendor_eva_icc(bytes(raw), self.output, self.overlay)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EvaIccTests))
    print("PROVENANCE=" + json.dumps(PROVENANCE, ensure_ascii=False, sort_keys=True))
    raise SystemExit(0 if result.wasSuccessful() else 1)
