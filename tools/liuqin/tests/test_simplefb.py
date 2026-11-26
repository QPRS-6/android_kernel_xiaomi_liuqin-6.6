#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Validate binary-only framebuffer DT edits, stock overlays and refusals."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

import libfdt

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
from add_simplefb import (FB_PATH, FB_PROPERTIES, FB_SIZE, apply_overlay, build_simplefb,
                          normalize_overlay_for_host, patch_simplefb, select_overlay, tree_snapshot,
                          validate_framebuffer_and_reservation,
                          verify_only_framebuffer_changed)

BASE = """/dts-v1/;
/memreserve/ 0xde000000 0x1000;
/ {
    #address-cells = <2>;
    #size-cells = <2>;
    compatible = "qcom,capep";
    chosen: chosen {
        bootargs = "preserve all boot arguments";
        rng-seed = [01 02 03 04 05 06 07 08];
        bootconfig { data = [09 08 07]; };
        FRAMEBUFFER
    };
    reserved: reserved-memory {
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        SPLASH
    };
    soc: soc {
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        clock: clock-controller { #clock-cells = <1>; };
        device: device@1000 {
            compatible = "test,device";
            reg = <0 0x1000 0 0x1000>;
            clocks = <&clock 17>;
        };
    };
};
"""
OLD_FB = """framebuffer@b8000000 {
    compatible = "simple-framebuffer";
    reg = <0 0xb8000000 0 0x13c6800>;
    width = <2880>;
    height = <1800>;
    stride = <11520>;
    format = "a8r8g8b8";
};"""
SPLASH = """splash_region {
    label = "cont_splash_region";
    reg = <0 0xb8000000 0 0x2b00000>;
};"""
OVERLAY = """/dts-v1/;
/plugin/;
/ {
    xiaomi,miboard-id = <0x10 0>;
    fragment@0 {
        target = <&device>;
        __overlay__ { test,from-overlay = [00 ff 05]; };
    };
    fragment@1 {
        target = <&reserved>;
        __overlay__ { SPLASH };
    };
    EXTRA
};"""


def compile_dt(text):
    result = subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb"],
                            input=text.encode(), capture_output=True, check=True)
    return result.stdout


def base(framebuffer=True, splash=True):
    return compile_dt(BASE.replace("FRAMEBUFFER", OLD_FB if framebuffer else "")
                      .replace("SPLASH", SPLASH if splash else ""))


def overlay(extra=""):
    return compile_dt(OVERLAY.replace("SPLASH", SPLASH).replace("EXTRA", extra))


def edit(blob, path, prop, value):
    fdt = libfdt.Fdt(blob)
    fdt.resize(fdt.totalsize() + 4096)
    fdt.setprop(fdt.path_offset(path), prop, value)
    fdt.pack()
    return bytes(fdt.as_bytearray())


def dtbo(*entries):
    offset = 32 + len(entries) * 32
    table = []
    for entry in entries:
        table.append(struct.pack(">8I", len(entry), offset, 0, 0, 0, 0, 0, 0))
        offset += len(entry)
    return struct.pack(">8I", 0xd7b7ab1e, offset, 32, 32, len(entries), 32, 4096, 0) + \
        b"".join(table) + b"".join(entries)


class SimpleFbTests(unittest.TestCase):
    def test_repair_native_geometry_and_identity_bus(self):
        original = base()
        result = build_simplefb(original, repair=True)
        validate_framebuffer_and_reservation(result)
        old, reserves = tree_snapshot(original)
        new, new_reserves = tree_snapshot(result)
        self.assertEqual(reserves, new_reserves)
        self.assertEqual(new[FB_PATH], FB_PROPERTIES)
        self.assertEqual(new["/chosen"]["ranges"], b"")
        self.assertEqual(new["/chosen"]["#address-cells"], struct.pack(">I", 2))
        self.assertEqual(new["/chosen"]["#size-cells"], struct.pack(">I", 2))
        for path in ("/__symbols__", "/reserved-memory/splash_region", "/soc/device@1000"):
            self.assertEqual(old[path], new[path])
        for name in ("bootargs", "rng-seed"):
            self.assertEqual(old["/chosen"][name], new["/chosen"][name])
        self.assertEqual(tree_snapshot(original)[0][FB_PATH]["width"], struct.pack(">I", 2880))

    def test_add_framebuffer(self):
        original = base(framebuffer=False)
        result = build_simplefb(original)
        self.assertEqual(tree_snapshot(result)[0][FB_PATH], FB_PROPERTIES)
        verify_only_framebuffer_changed(original, result)

    def test_existing_framebuffer_requires_explicit_repair(self):
        with self.assertRaisesRegex(ValueError, "use --repair"):
            build_simplefb(base())

    def test_repair_requires_existing_framebuffer(self):
        with self.assertRaisesRegex(ValueError, "absent"):
            build_simplefb(base(framebuffer=False), repair=True)

    def test_missing_reservation_is_not_created(self):
        with self.assertRaisesRegex(ValueError, "splash reservation"):
            build_simplefb(base(splash=False), repair=True)

    def test_refuse_non_identity_chosen_bus(self):
        original = base()
        for prop, value in (("#address-cells", struct.pack(">I", 1)),
                            ("#size-cells", struct.pack(">I", 1)), ("ranges", b"\0" * 16)):
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, "non-identity"):
                patch_simplefb(edit(original, "/chosen", prop, value), repair=True)

    def test_refuse_unfamiliar_framebuffer_mapping(self):
        original = base()
        for prop, value in (("reg", struct.pack(">4I", 0, 0xba000000, 0, FB_SIZE)),
                            ("format", b"r5g6b5\0"), ("memory-region", struct.pack(">I", 123)),
                            ("status", b"disabled\0")):
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, "unfamiliar"):
                patch_simplefb(edit(original, FB_PATH, prop, value), repair=True)

    def test_refuse_other_addressed_chosen_child(self):
        text = BASE.replace("FRAMEBUFFER", OLD_FB + "another@1000 { reg = <0 0x1000 0 4>; };")
        with self.assertRaisesRegex(ValueError, "another /chosen child"):
            patch_simplefb(compile_dt(text.replace("SPLASH", SPLASH)), repair=True)

    def test_refuse_unsupported_root_cells(self):
        with self.assertRaisesRegex(ValueError, "root #address-cells"):
            patch_simplefb(edit(base(), "/", "#address-cells", struct.pack(">I", 1)), repair=True)

    def test_refuse_no_map_or_reusable_reservation(self):
        for prop in ("no-map", "reusable"):
            with self.subTest(prop=prop), self.assertRaisesRegex(ValueError, "reservation"):
                build_simplefb(edit(base(), "/reserved-memory/splash_region", prop, b""), repair=True)

    def test_refuse_short_or_malformed_reservation(self):
        for raw in (struct.pack(">4I", 0, 0xb8000000, 0, FB_SIZE - 1), b"\0" * 12):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                build_simplefb(edit(base(), "/reserved-memory/splash_region", "reg", raw), repair=True)

    def test_refuse_duplicate_overlap_reservation(self):
        duplicate = "duplicate { reg = <0 0xb8001000 0 0x1000>; };"
        text = BASE.replace("FRAMEBUFFER", OLD_FB).replace("SPLASH", SPLASH + duplicate)
        with self.assertRaisesRegex(ValueError, "overlapping"):
            build_simplefb(compile_dt(text), repair=True)

    def test_overlay_merge_keeps_hardware_and_reserves_splash(self):
        original = base(splash=False)
        vendor = overlay()
        result = build_simplefb(original, repair=True, overlay=vendor)
        before = apply_overlay(original, vendor)
        after = apply_overlay(result, vendor)
        verify_only_framebuffer_changed(before, after)
        validate_framebuffer_and_reservation(after)
        self.assertEqual(tree_snapshot(after)[0]["/soc/device@1000"]["test,from-overlay"], b"\0\xff\x05")
        self.assertNotIn("/reserved-memory/splash_region", tree_snapshot(result)[0])

    def test_overlay_cannot_undo_the_geometry(self):
        vendor = overlay('''fragment@2 {
            target-path = "/chosen/framebuffer@b8000000";
            __overlay__ { stride = <1>; };
        };''')
        with self.assertRaisesRegex(ValueError, "stride"):
            build_simplefb(base(splash=False), repair=True, overlay=vendor)

    def test_missing_overlay_symbol_fails(self):
        vendor = overlay().replace(b"device\0", b"absent\0")
        with self.assertRaises((ValueError, libfdt.FdtException)):
            build_simplefb(base(splash=False), repair=True, overlay=vendor)

    def test_two_cell_miboard_selects_the_stock_encoding(self):
        entry = overlay()
        index, selected = select_overlay(dtbo(entry))
        self.assertEqual(index, 0)
        self.assertEqual(selected, entry)

    def test_ambiguous_miboard_is_not_guessed(self):
        with self.assertRaisesRegex(ValueError, "got 2"):
            select_overlay(dtbo(overlay(), overlay()))

    def test_missing_miboard_fails(self):
        with self.assertRaisesRegex(ValueError, "got 0"):
            select_overlay(dtbo(overlay()), miboard=123)

    def test_malformed_dtbo_is_rejected(self):
        good = dtbo(overlay())
        bad_offset = bytearray(good)
        struct.pack_into(">I", bad_offset, 36, len(good) + 1)
        for bad in (b"invalid", good[:40], bytes(bad_offset)):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                select_overlay(bad)

    def test_unrelated_changes_are_detected(self):
        original = base()
        result = edit(patch_simplefb(original, repair=True), "/chosen", "bootargs", b"changed\0")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            verify_only_framebuffer_changed(original, result)

    def test_unknown_multi_path_symbol_is_not_normalized(self):
        vendor = overlay('__symbols__ { unknown = "/one", "/two"; };')
        with self.assertRaisesRegex(ValueError, "unfamiliar multi-path"):
            normalize_overlay_for_host(vendor)

    def test_failure_does_not_publish_an_output(self):
        with tempfile.TemporaryDirectory(prefix="liuqin-simplefb-cli-") as temp:
            temp = Path(temp)
            source, destination = temp / "input.dtb", temp / "output.dtb"
            source.write_bytes(base(splash=False))
            destination.write_bytes(b"previous user output")
            result = subprocess.run([sys.executable, str(KERNEL / "tools/liuqin/add_simplefb.py"),
                                     str(source), str(destination), "--repair"],
                                    capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(destination.read_bytes(), b"previous user output")

    def test_actual_stock_platform_and_overlay(self):
        platform = KERNEL / "dist/bringup-qmp-seq-20261119/platform.dtb"
        stock = KERNEL.parent / "incoming/liuqin/dtbo.img"
        if not platform.is_file() or not stock.is_file():
            self.skipTest("local stock platform/overlay references not available")
        index, vendor = select_overlay(stock.read_bytes())
        self.assertEqual(index, 15)
        normalized = normalize_overlay_for_host(vendor)
        old, old_reserves = tree_snapshot(vendor)
        host, host_reserves = tree_snapshot(normalized)
        self.assertEqual(old_reserves, host_reserves)
        self.assertEqual({path: props for path, props in old.items() if path != "/__symbols__"},
                         {path: props for path, props in host.items() if path != "/__symbols__"})
        differences = {name for name, value in old["/__symbols__"].items()
                       if host["/__symbols__"][name] != value}
        self.assertEqual(differences, {f"cirrus_{kind}_default_{number}"
                                      for kind in ("reset", "irq") for number in (0, 3)})
        result = build_simplefb(platform.read_bytes(), repair=True, overlay=vendor)
        validate_framebuffer_and_reservation(apply_overlay(result, vendor))
        self.assertEqual(tree_snapshot(platform.read_bytes())[0]["/__symbols__"],
                         tree_snapshot(result)[0]["/__symbols__"])

    def test_actual_live_fdt_with_nops(self):
        live = KERNEL / "dist/bringup-qmp-seq-20261119/runtime-20261119-124219/booted.fdt"
        if not live.is_file():
            self.skipTest("local live FDT reference not available")
        result = build_simplefb(live.read_bytes(), repair=True)
        verify_only_framebuffer_changed(live.read_bytes(), result)
        validate_framebuffer_and_reservation(result)


if __name__ == "__main__":
    unittest.main()
