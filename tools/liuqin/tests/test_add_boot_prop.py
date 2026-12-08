#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Host tests for the boot-ramdisk property helper."""
import stat
import sys
import tempfile
import unittest
from pathlib import Path

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import add_boot_prop
import add_debug_ramdisk
from test_debug_ramdisk import entry, newc


class BootPropTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="liuqin-boot-prop-test-", dir="/tmp/opencode")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "ramdisk"
        self.output = self.root / "ramdisk.out"
        entries = [entry("system", stat.S_IFDIR | 0o755),
                   entry("system/etc", stat.S_IFDIR | 0o755),
                   entry("system/etc/ramdisk", stat.S_IFDIR | 0o755),
                   entry("system/etc/ramdisk/build.prop", stat.S_IFREG | 0o644,
                         b"ro.product.bootimage.device=generic_arm64\n"
                         b"persist.sys.usb.config=none\n")]
        self.source.write_bytes(newc(entries))

    def test_adds_property_and_preserves_every_other_record(self):
        add_boot_prop.add_property(self.source, self.output,
                                   "ro.hw_timeout_multiplier", "10")
        before = add_debug_ramdisk.read_newc(self.source.read_bytes())
        after = add_debug_ramdisk.read_newc(self.output.read_bytes())
        old = {member.path: member for member in before.members}
        new = {member.path: member for member in after.members}
        self.assertEqual(set(old), set(new))
        for path, member in old.items():
            if path != "system/etc/ramdisk/build.prop":
                self.assertEqual(member.raw, new[path].raw, path)
        prop = new["system/etc/ramdisk/build.prop"].data
        self.assertIn(b"ro.hw_timeout_multiplier=10\n", prop)
        self.assertIn(b"ro.product.bootimage.device=generic_arm64", prop)

    def test_replaces_existing_value_once(self):
        self.source.write_bytes(newc([
            entry("system", stat.S_IFDIR | 0o755),
            entry("system/etc", stat.S_IFDIR | 0o755),
            entry("system/etc/ramdisk", stat.S_IFDIR | 0o755),
            entry("system/etc/ramdisk/build.prop", stat.S_IFREG | 0o644,
                  b"ro.hw_timeout_multiplier=1\nro.hw_timeout_multiplier=2\n"),
        ]))
        add_boot_prop.add_property(self.source, self.output,
                                   "ro.hw_timeout_multiplier", "10")
        prop = add_debug_ramdisk.read_newc(self.output.read_bytes()).members[-1].data
        self.assertEqual(prop, b"ro.hw_timeout_multiplier=10\nro.hw_timeout_multiplier=10\n")

    def test_rejects_unsafe_inputs(self):
        for assignment in ("ro.hw_timeout_multiplier", "=10", "bad key=1", "ro.x="):
            with self.subTest(assignment=assignment), self.assertRaises(ValueError):
                add_boot_prop.parse_assignment(assignment)
        with self.assertRaises(ValueError):
            add_boot_prop.add_property(self.source, self.source,
                                       "ro.hw_timeout_multiplier", "10")

    def test_missing_build_prop_is_refused(self):
        self.source.write_bytes(newc([entry("system", stat.S_IFDIR | 0o755)]))
        with self.assertRaises(ValueError):
            add_boot_prop.add_property(self.source, self.output,
                                       "ro.hw_timeout_multiplier", "10")


if __name__ == "__main__":
    unittest.main()
