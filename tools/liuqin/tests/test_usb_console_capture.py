#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Synthetic sysfs/TTY tests; no real device, privileges or USB writes."""
import argparse
import errno
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import capture_usb_console as reader


class UsbConsoleCaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="liuqin-usb-reader-", dir="/tmp/opencode")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sys = self.root / "class/tty"
        self.sys.mkdir(parents=True)
        self.usb = self.root / "devices/6-1"
        self.interface = self.usb / "6-1:2.0/tty"
        self.interface.mkdir(parents=True)
        for key, value in {"serial": "2e5e4cfd", "idVendor": "0525", "idProduct": "a4a7"}.items():
            (self.usb / key).write_text(value + "\n")
        self.tty = self.sys / "ttyACM0"
        self.tty.mkdir()
        (self.tty / "device").symlink_to(self.interface)

    def test_exact_device_and_ancestor_match(self):
        consoles = reader.find_consoles(self.sys, usb_port="6-1")
        self.assertEqual(len(consoles), 1)
        self.assertEqual((consoles[0].tty, consoles[0].serial), ("ttyACM0", "2e5e4cfd"))

    def test_other_serial_vid_pid_and_physical_port_rejected(self):
        for key, value in (("serial", "other"), ("idVendor", "18d1"), ("idProduct", "4ee7")):
            original = (self.usb / key).read_text()
            (self.usb / key).write_text(value)
            with self.subTest(key=key):
                self.assertEqual(reader.find_consoles(self.sys), [])
            (self.usb / key).write_text(original)
        self.assertEqual(reader.find_consoles(self.sys, usb_port="6-2"), [])

    def test_missing_identity_and_broken_symlink_rejected(self):
        (self.usb / "serial").unlink()
        self.assertEqual(reader.find_consoles(self.sys), [])
        (self.tty / "device").unlink()
        (self.tty / "device").symlink_to(self.root / "missing")
        self.assertEqual(reader.find_consoles(self.sys), [])

    def test_event_log_is_scoped_to_verified_port(self):
        for path, expected in (("/devices/usb6/6-1", True),
                               ("/devices/usb6/6-1/6-1:2.0/tty/ttyACM0", True),
                               ("/devices/usb6/6-10", False),
                               ("/devices/usb6/6-2", False)):
            with self.subTest(path=path):
                self.assertEqual(reader.event_is_target({"SUBSYSTEM": "usb", "DEVPATH": path}, "6-1"), expected)
        self.assertFalse(reader.event_is_target({"SUBSYSTEM": "block", "DEVPATH": "/devices/6-1"}, "6-1"))

    def test_descriptor_event_fallback_does_not_match_adb(self):
        self.assertTrue(reader.event_is_target({"SUBSYSTEM": "usb", "PRODUCT": "525/a4a7/2400"}, None))
        self.assertFalse(reader.event_is_target({"SUBSYSTEM": "usb", "PRODUCT": "18d1/4ee7/0"}, None))
        self.assertFalse(reader.event_is_target({"SUBSYSTEM": "usb", "PRODUCT": "invalid"}, None))

    def test_raw_mode_does_not_flush_or_mutate_original_attributes(self):
        attrs = [1, 2, 3, 4, 5, 6, [b"\0"] * 32]
        before = list(attrs[6])
        with patch.object(reader.termios, "tcgetattr", return_value=attrs), \
                patch.object(reader.termios, "tcsetattr") as setter:
            saved = reader.make_raw(42)
        self.assertIs(saved, attrs)
        self.assertEqual(attrs[6], before)
        self.assertEqual(setter.call_args.args[1], reader.termios.TCSANOW)
        self.assertEqual(setter.call_args.args[2][0:2], [0, 0])

    def test_restore_never_echoes_device_output_back_to_console(self):
        original = [1, 2, 3, reader.termios.ECHO | reader.termios.ECHONL | reader.termios.ICANON, 5, 6, [b"\0"] * 32]
        flags = original[3]
        with patch.object(reader.termios, "tcsetattr") as setter:
            reader.restore_without_echo(42, original)
        restored = setter.call_args.args[2]
        self.assertEqual(original[3], flags)
        self.assertFalse(restored[3] & (reader.termios.ECHO | reader.termios.ECHONL))
        self.assertTrue(restored[3] & reader.termios.ICANON)
        self.assertEqual(setter.call_args.args[1], reader.termios.TCSANOW)

    def capture(self, chunks, limit=1000, original=None, restore_error=None):
        console = reader.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        destination = self.root / "console.log"
        with patch.object(reader.os, "open", return_value=42) as opener, \
                patch.object(reader, "make_raw", return_value=original), \
                patch.object(reader, "restore_without_echo", side_effect=restore_error), \
                patch.object(reader.os, "close") as closer, \
                patch.object(reader.select, "select", return_value=([42], [], [])), \
                patch.object(reader.os, "read", side_effect=chunks), \
                patch.object(reader.os, "write") as writer:
            result = reader.capture_tty(console, destination, 1, limit, sys_tty=self.sys)
        flags = opener.call_args.args[1]
        self.assertEqual(flags & reader.os.O_ACCMODE, reader.os.O_RDONLY)
        closer.assert_called_once_with(42)
        writer.assert_not_called()
        return result, destination

    def test_exact_capture_bytes_and_readonly_open(self):
        result, destination = self.capture([b"init: first stage\r\n", b"SELinux: compile failed\n", b""])
        data = b"init: first stage\r\nSELinux: compile failed\n"
        self.assertEqual(destination.read_bytes(), data)
        self.assertEqual(result["bytes"], len(data))
        self.assertEqual(result["sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(result["bytes_sent_to_tty"], 0)
        self.assertEqual(result["status"], "disconnected")

    def test_capture_byte_limit(self):
        result, destination = self.capture([b"12345"], limit=5)
        self.assertEqual(destination.read_bytes(), b"12345")
        self.assertEqual(result["status"], "byte_limit")

    def test_disconnect_error_preserves_log(self):
        result, destination = self.capture([b"panic log\n", OSError(errno.EIO, "disconnected")])
        self.assertEqual(destination.read_bytes(), b"panic log\n")
        self.assertEqual(result["status"], "disconnected")

    def test_termios_cleanup_error_retains_capture_hash_and_closes_fd(self):
        error = reader.termios.error(errno.EIO, "disconnected tty")
        result, destination = self.capture([b"second-stage log\n", b""], original=[], restore_error=error)
        self.assertEqual(destination.read_bytes(), b"second-stage log\n")
        self.assertEqual(result["sha256"], hashlib.sha256(destination.read_bytes()).hexdigest())
        self.assertEqual(result["status"], "disconnected")
        self.assertEqual(result["host_tty_restore_error"], str(error))
        self.assertFalse(result["host_echo_reenabled"])

    def test_oserror_cleanup_error_retains_capture_hash_and_closes_fd(self):
        error = OSError(errno.ENODEV, "removed tty")
        result, destination = self.capture([b"retained\n", b""], original=[], restore_error=error)
        self.assertEqual(result["bytes"], len(destination.read_bytes()))
        self.assertEqual(result["status"], "disconnected")
        self.assertEqual(result["host_tty_restore_error"], str(error))

    def test_termios_setup_failure_closes_fd_without_read_or_write(self):
        console = reader.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        with patch.object(reader.os, "open", return_value=42), \
                patch.object(reader, "make_raw", side_effect=reader.termios.error(errno.EIO, "setup failed")), \
                patch.object(reader.os, "close") as closer, \
                patch.object(reader.os, "read") as read, \
                patch.object(reader.os, "write") as write, \
                self.assertRaises(reader.termios.error):
            reader.capture_tty(console, self.root / "log", 1, 100, sys_tty=self.sys)
        closer.assert_called_once_with(42)
        read.assert_not_called()
        write.assert_not_called()

    def test_main_publishes_termios_setup_error_instead_of_traceback(self):
        output = self.root / "main-error"
        with patch.object(sys, "argv", [
                    "capture_usb_console.py", "--output", str(output), "--usb-port", "6-1"]), \
                patch.object(reader, "monitor", side_effect=reader.termios.error(errno.EIO, "setup failed")), \
                patch.object(reader, "publish_to_invoking_user"), \
                patch("builtins.print"):
            self.assertEqual(reader.main(), 1)
        report = json.loads((output / "capture.json").read_text())
        self.assertEqual(report["status"], "capture_error")
        self.assertEqual(report["bytes_sent_to_tty"], 0)
        self.assertFalse(report["boot_success_claimed"])

    def test_wrong_device_or_path_refused_before_open(self):
        bad = (reader.Console("ttyACM0", "6-1", "other", "0525", "a4a7"),
               reader.Console("../sda", "6-1", "2e5e4cfd", "0525", "a4a7"))
        with patch.object(reader.os, "open") as opener:
            for console in bad:
                with self.subTest(console=console), self.assertRaises(ValueError):
                    reader.capture_tty(console, self.root / "log", 1, 100)
        opener.assert_not_called()

    def test_changed_usb_identity_refused_before_open(self):
        console = reader.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        (self.usb / "serial").write_text("other")
        with patch.object(reader.os, "open") as opener, self.assertRaisesRegex(ValueError, "identity"):
            reader.capture_tty(console, self.root / "log", 1, 100, sys_tty=self.sys)
        opener.assert_not_called()

    def test_invalid_wait_duration_rejected(self):
        for value in ("0", "-1", "601", "nan", "inf"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                reader.duration(value)

    def test_sudo_logs_published_only_for_fixed_own_outputs(self):
        output = self.root / "capture"
        output.mkdir()
        for name in ("console.log", "usb-events.jsonl", "capture.json", "unrelated"):
            (output / name).write_text("test")
        with patch.object(reader.os, "geteuid", return_value=0), \
                patch.dict(reader.os.environ, {"SUDO_UID": "1000", "SUDO_GID": "1000"}), \
                patch.object(reader.os, "chown") as chown:
            reader.publish_to_invoking_user(output)
        self.assertEqual({call.args[0] for call in chown.call_args_list},
                         {output, output / "console.log", output / "usb-events.jsonl", output / "capture.json"})
        self.assertEqual((output / "console.log").stat().st_mode & 0o777, 0o600)
        self.assertEqual(output.stat().st_mode & 0o777, 0o700)

    def test_nonroot_invocation_never_changes_ownership(self):
        with patch.object(reader.os, "geteuid", return_value=1000), \
                patch.object(reader.os, "chown") as chown:
            reader.publish_to_invoking_user(self.root)
        chown.assert_not_called()


if __name__ == "__main__":
    unittest.main()
