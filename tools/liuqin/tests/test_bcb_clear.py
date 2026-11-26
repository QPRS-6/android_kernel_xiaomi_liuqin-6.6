#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""BCB-only write boundaries and guarded execution with a fake adb transport."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import bcb_clear


def recovery_snapshot():
    data = bytearray(b"\xa5" * bcb_clear.SNAPSHOT_SIZE)
    data[:bcb_clear.BCB_SIZE] = bytes(bcb_clear.BCB_SIZE)
    data[:13] = b"boot-recovery"
    data[64:73] = b"recovery\n"
    data[2048:2052] = b"_a\0\0"
    return bytes(data)


class FakeAdb:
    def __init__(self, data=None):
        self.data = data if data is not None else recovery_snapshot()
        self.commands = []
        self.product, self.slot, self.uid = "liuqin", "_a", "0"
        self.corrupt_tail = False
        self.short_read = False
        self.change_before_write = False
        self.reads = 0

    def __call__(self, argv, **kwargs):
        self.commands.append(argv)
        assert argv[:3] == ["adb", "-s", "2e5e4cfd"]
        command = argv[-1]
        if command == "getprop ro.product.device": output = self.product.encode() + b"\n"
        elif command == "getprop ro.boot.slot_suffix": output = self.slot.encode() + b"\n"
        elif command == "id -u": output = self.uid.encode() + b"\n"
        elif command == bcb_clear.READ_COMMAND:
            self.reads += 1
            if self.change_before_write and self.reads == 2:
                self.data = bytes([self.data[0] ^ 1]) + self.data[1:]
            output = self.data[:-1] if self.short_read else self.data
        elif command == bcb_clear.WRITE_COMMAND:
            self.data = bytes(2048) + self.data[2048:]
            if self.corrupt_tail:
                self.data = self.data[:-1] + bytes([self.data[-1] ^ 1])
            output = b""
        else: raise AssertionError(argv)
        return subprocess.CompletedProcess(argv, 0, output, b"")

    def writes(self):
        return [argv for argv in self.commands if argv[-1] == bcb_clear.WRITE_COMMAND]


class BcbClearTests(unittest.TestCase):
    def test_plan_clears_only_2048_bytes(self):
        before = recovery_snapshot()
        plan = bcb_clear.recovery_clear_plan(before)
        self.assertEqual((plan["partition"], plan["offset"], plan["length"]), ("misc", 0, 2048))
        self.assertFalse(plan["metadata_touched"] or plan["userdata_touched"])
        after = bytes(2048) + before[2048:]
        bcb_clear.verify_clear(before, after)
        self.assertEqual(after[2048:], before[2048:])

    def test_unknown_command_rejected(self):
        data = bytearray(recovery_snapshot())
        data[:32] = b"boot-update".ljust(32, b"\0")
        with self.assertRaisesRegex(ValueError, "unfamiliar"):
            bcb_clear.recovery_clear_plan(bytes(data))

    def test_incomplete_snapshot_rejected(self):
        with self.assertRaises(ValueError):
            bcb_clear.recovery_clear_plan(recovery_snapshot()[:-1])

    def test_tail_corruption_rejected(self):
        before = recovery_snapshot()
        after = bytearray(bytes(2048) + before[2048:])
        after[2050] ^= 1
        with self.assertRaisesRegex(ValueError, "outside"):
            bcb_clear.verify_clear(before, bytes(after))

    def test_incomplete_clear_rejected(self):
        before = recovery_snapshot()
        with self.assertRaisesRegex(ValueError, "completely"):
            bcb_clear.verify_clear(before, bytes(32) + before[32:])

    def run_fake(self, fake, execute):
        with tempfile.TemporaryDirectory(prefix="liuqin-bcb-test-") as temp:
            destination = Path(temp) / "new-backup"
            with patch("bcb_clear.subprocess.run", fake):
                result = bcb_clear.run(destination, execute)
            self.assertEqual((destination / "misc-before-32k.bin").read_bytes(), recovery_snapshot())
            return result

    def test_default_is_read_only(self):
        fake = FakeAdb()
        result = self.run_fake(fake, False)
        self.assertFalse(result["executed"])
        self.assertFalse(fake.writes())

    def test_explicit_execute_verified_and_synced(self):
        fake = FakeAdb()
        result = self.run_fake(fake, True)
        self.assertTrue(result["executed"] and result["verified"])
        self.assertEqual(len(fake.writes()), 1)
        self.assertIn("conv=notrunc,fsync", fake.writes()[0][-1])
        self.assertEqual(fake.data[2048:], recovery_snapshot()[2048:])

    def test_product_slot_or_nonroot_stops_writes(self):
        for field, value in (("product", "other"), ("slot", "_b"), ("uid", "2000")):
            fake = FakeAdb()
            setattr(fake, field, value)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.run_fake(fake, True)
            self.assertFalse(fake.writes())

    def test_changed_misc_stops_before_write(self):
        fake = FakeAdb()
        fake.change_before_write = True
        with self.assertRaisesRegex(ValueError, "changed"):
            self.run_fake(fake, True)
        self.assertFalse(fake.writes())

    def test_short_read_stops_before_write(self):
        fake = FakeAdb()
        fake.short_read = True
        with self.assertRaisesRegex(ValueError, "short"):
            self.run_fake(fake, True)
        self.assertFalse(fake.writes())

    def test_zero_bcb_requires_no_write(self):
        fake = FakeAdb(bytes(2048) + recovery_snapshot()[2048:])
        with tempfile.TemporaryDirectory(prefix="liuqin-bcb-zero-") as temp:
            with patch("bcb_clear.subprocess.run", fake):
                result = bcb_clear.run(Path(temp) / "backup", True)
        self.assertTrue(result["verified"])
        self.assertFalse(result["executed"] or fake.writes())
