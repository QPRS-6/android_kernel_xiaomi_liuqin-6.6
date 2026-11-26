#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Ensure stock mount assets survive without copying old modules or escaping."""
from pathlib import Path
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from restore_vendor_ramdisk import Member, disable_format_flags, read_newc, restore_members


def newc(entries):
    data = bytearray()
    for index, entry in enumerate(entries + [Member("TRAILER!!!", 0, 1, b"")]):
        name = entry.name.encode() + b"\0"
        fields = [index + 1, entry.mode, 0, 0, entry.nlink, 0, len(entry.data),
                  0, 0, 0, 0, len(name), 0]
        data.extend(b"070701" + "".join(f"{value:08x}" for value in fields).encode())
        data.extend(name)
        data.extend(b"\0" * (-len(data) % 4))
        data.extend(entry.data)
        data.extend(b"\0" * (-len(data) % 4))
    return bytes(data)


class VendorRamdiskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="liuqin-ramdisk-test-")
        self.addCleanup(self.tmp.cleanup)
        self.stage = Path(self.tmp.name) / "stage"

    def test_restore_mount_assets_not_modules(self):
        entries = [Member("./first_stage_ramdisk", stat.S_IFDIR | 0o755, 2, b""),
                   Member("first_stage_ramdisk/fstab.qcom", stat.S_IFREG | 0o640, 1,
                          b"system /system erofs ro wait,logical,first_stage_mount\n"),
                   Member("avb/q-gsi.avbpubkey", stat.S_IFREG | 0o644, 1, b"stock key"),
                   Member("lib/modules/old.ko", stat.S_IFREG | 0o644, 1, b"5.10"),
                   Member("lib/modules/modules.load", stat.S_IFREG | 0o644, 1, b"old.ko"),
                   Member("first_stage_ramdisk/lib/modules/old.ko", stat.S_IFREG | 0o644, 1, b"5.10")]
        self.assertEqual(restore_members(read_newc(newc(entries)), self.stage), 2)
        self.assertEqual((self.stage / "first_stage_ramdisk/fstab.qcom").read_bytes(), entries[1].data)
        self.assertEqual(stat.S_IMODE((self.stage / "first_stage_ramdisk/fstab.qcom").stat().st_mode), 0o640)
        self.assertEqual((self.stage / "avb/q-gsi.avbpubkey").read_bytes(), b"stock key")
        self.assertFalse((self.stage / "lib/modules/old.ko").exists())
        self.assertFalse((self.stage / "lib/modules/modules.load").exists())
        self.assertFalse((self.stage / "first_stage_ramdisk/lib/modules/old.ko").exists())

    def test_relative_symlink_preserved(self):
        restore_members([Member("avb/current", stat.S_IFLNK | 0o777, 1, b"q-gsi.avbpubkey")], self.stage)
        self.assertEqual((self.stage / "avb/current").readlink(), Path("q-gsi.avbpubkey"))

    def test_archive_path_traversal_rejected(self):
        for name in ("../escape", "first_stage_ramdisk/../../escape", "/absolute"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                restore_members([Member(name, stat.S_IFREG | 0o644, 1, b"bad")], self.stage)
        self.assertFalse((Path(self.tmp.name) / "escape").exists())

    def test_symlink_parent_rejected(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        entries = [Member("link", stat.S_IFLNK | 0o777, 1, str(outside).encode()),
                   Member("link/escape", stat.S_IFREG | 0o644, 1, b"bad")]
        with self.assertRaises(ValueError):
            restore_members(entries, self.stage)
        self.assertFalse((outside / "escape").exists())

    def test_existing_file_not_overwritten(self):
        self.stage.mkdir()
        target = self.stage / "fstab.qcom"
        target.write_bytes(b"user work")
        with self.assertRaises(FileExistsError):
            restore_members([Member("fstab.qcom", stat.S_IFREG | 0o644, 1, b"new")], self.stage)
        self.assertEqual(target.read_bytes(), b"user work")

    def test_truncated_archive_rejected(self):
        data = newc([Member("file", stat.S_IFREG | 0o644, 1, b"payload")])
        for truncated in (data[:60], data[:115], data[:-20]):
            with self.subTest(size=len(truncated)), self.assertRaises(ValueError):
                read_newc(truncated)

    def test_missing_trailer_rejected(self):
        with self.assertRaises(ValueError):
            read_newc(b"")

    def test_special_files_rejected(self):
        for kind in (stat.S_IFCHR, stat.S_IFBLK, stat.S_IFIFO):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                restore_members([Member("special", kind | 0o600, 1, b"")], self.stage)

    def test_hard_links_not_silently_truncated(self):
        with self.assertRaises(ValueError):
            restore_members([Member("fstab.qcom", stat.S_IFREG | 0o644, 2, b"")], self.stage)

    def test_format_flags_removed_without_changing_crypto_or_spacing(self):
        original = (b"# keep formattable in comments\n"
                    b"metadata  /metadata ext4 noatime wait,check,formattable,first_stage_mount\r\n"
                    b"userdata\t/data f2fs inlinecrypt latemount,formattable,"
                    b"fileencryption=aes-256-xts,keydirectory=/metadata/vold/key\n")
        expected = original.replace(b"check,formattable,first_stage_mount", b"check,first_stage_mount")
        expected = expected.replace(b"latemount,formattable,fileencryption", b"latemount,fileencryption")
        actual, count = disable_format_flags(original)
        self.assertEqual(actual, expected)
        self.assertEqual(count, 2)

    def test_fstab_without_format_flag_unchanged(self):
        original = b"system /system erofs ro wait,logical,first_stage_mount\n"
        self.assertEqual(disable_format_flags(original), (original, 0))


if __name__ == "__main__":
    unittest.main()
