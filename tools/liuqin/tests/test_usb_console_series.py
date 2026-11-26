#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Synthetic segmented reader tests; no target, device node or privileges."""
from collections import deque
from dataclasses import replace
import errno
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import capture_usb_console_series as series


class Clock:
    def __init__(self):
        self.value = 0.0

    def monotonic(self):
        return self.value


class Socket:
    def __init__(self, number=11, bind_error=None):
        self.number = number
        self.bind_error = bind_error
        self.messages = deque()
        self.closed = False

    def __enter__(self): return self
    def __exit__(self, *args): self.closed = True

    def bind(self, address):
        if self.bind_error:
            raise self.bind_error

    def setsockopt(self, *args): pass
    def setblocking(self, *args): pass
    def fileno(self): return self.number

    def recv(self, size):
        if not self.messages:
            raise BlockingIOError()
        value = self.messages.popleft()
        if isinstance(value, BaseException):
            raise value
        return value


class Poll:
    def __init__(self, clock, events, state, steps):
        self.clock, self.events, self.state = clock, events, state
        self.steps = deque(steps)
        self.registered = {}
        self.removed = []

    def register(self, fd, mask): self.registered[fd] = mask
    def unregister(self, fd):
        del self.registered[fd]
        self.removed.append(fd)

    def poll(self, milliseconds):
        if not self.steps:
            self.clock.value += milliseconds / 1000
            return []
        step = self.steps.popleft()
        if isinstance(step, BaseException):
            raise step
        self.clock.value += step.get("seconds", 0.1)
        if "instance" in step:
            self.state["instance"] = step["instance"]
        self.events.messages.extend(step.get("events", []))
        return step.get("ready", [])


def uevent(action="add", port="6-1"):
    return (f"{action}@/devices/usb6/{port}\0ACTION={action}\0SUBSYSTEM=usb\0"
            f"DEVPATH=/devices/usb6/{port}\0PRODUCT=525/a4a7/606\0").encode()


class ConsoleSeriesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="liuqin-series-tests-", dir="/tmp/opencode")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.console = series.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        self.instance = series.Instance(self.console, "/synthetic/6-1/tty", "6", "60", 1, 100, 42)
        self.next_instance = replace(self.instance, usb_devnum="61", node_inode=101)

    def simulation(self, steps, reads=(), initial=True, opens=None, wait=1, capture=2,
                   limit=series.MAX_BYTES, segments=4, restore_error=None):
        output = self.root / "capture"
        output.mkdir()
        clock, lock, events = Clock(), Socket(10), Socket(11)
        state = {"instance": self.instance if initial else None}
        poll = Poll(clock, events, state, steps)
        open_results = opens if opens is not None else [(42, []), (43, [])]
        with patch.object(series.socket, "socket", side_effect=[lock, events]), \
                patch.object(series.select, "poll", return_value=poll), \
                patch.object(series.time, "monotonic", side_effect=clock.monotonic), \
                patch.object(series, "discover", side_effect=lambda port: state["instance"]), \
                patch.object(series, "open_instance", side_effect=open_results) as opener, \
                patch.object(series.os, "read", side_effect=reads) as reader, \
                patch.object(series.os, "write") as writer, \
                patch.object(series.os, "close") as closer, \
                patch.object(series.os, "fsync"), \
                patch.object(series, "restore_without_echo", side_effect=restore_error), \
                patch("builtins.print"):
            report = series.monitor(output, "6-1", wait, capture, segments, limit)
        writer.assert_not_called()
        self.assertTrue(lock.closed and events.closed)
        self.assertEqual(report["bytes_sent_to_tty"], 0)
        self.assertFalse(report["host_echo_reenabled"])
        self.assertFalse(report["boot_success_claimed"])
        self.assertTrue(report["USB_reconnect_is_not_proof_of_kernel_reboot"])
        for segment in report["segments"]:
            raw = (output / segment["file"]).read_bytes()
            self.assertEqual(len(raw), segment["bytes"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), segment["sha256"])
        return report, output, opener, reader, closer, poll

    def test_read_only_segment_retains_bytes_hash_and_deadline(self):
        report, output, opener, reader, closer, poll = self.simulation(
            [{"ready": [(42, series.select.POLLIN)]}], [b"init: genuine log\n"])
        self.assertEqual(report["status"], "capture_timeout")
        self.assertEqual(report["elapsed_seconds"], 2)
        self.assertEqual((output / "console-01.log").read_bytes(), b"init: genuine log\n")
        self.assertEqual(report["segments"][0]["first_data_monotonic_seconds"], 0.1)
        opener.assert_called_once_with(self.instance)
        closer.assert_called_once_with(42)
        self.assertIn(42, poll.removed)

    def test_zero_read_without_hangup_does_not_end_live_segment(self):
        report, _, opener, _, _, _ = self.simulation([
            {"ready": [(42, series.select.POLLIN)]},
            {"ready": [(42, series.select.POLLIN)]}], [b"", b"later log\n"])
        self.assertEqual(len(report["segments"]), 1)
        self.assertEqual(report["segments"][0]["bytes"], len(b"later log\n"))
        opener.assert_called_once()

    def test_hangup_tail_and_new_generation_saved_in_separate_segments(self):
        report, output, opener, _, closer, _ = self.simulation([
            {"ready": [(42, series.select.POLLIN)], "events": [uevent()]},
            {"ready": [(42, series.select.POLLHUP | series.select.POLLIN)],
             "instance": None, "events": [uevent("remove")]},
            {"instance": self.next_instance, "events": [uevent()]},
            {"ready": [(43, series.select.POLLIN)]}],
            [b"first boot\n", b"shutdown tail\n", b"", b"next generation\n"])
        self.assertEqual(report["bytes"], len(b"first boot\nshutdown tail\nnext generation\n"))
        self.assertEqual((output / "console-01.log").read_bytes(), b"first boot\nshutdown tail\n")
        self.assertEqual((output / "console-02.log").read_bytes(), b"next generation\n")
        self.assertEqual(report["segments"][0]["status"], "tty_hangup")
        self.assertEqual(report["elapsed_seconds"], 2)
        self.assertEqual([call.args[0] for call in opener.call_args_list], [self.instance, self.next_instance])
        self.assertEqual([call.args[0] for call in closer.call_args_list], [42, 43])
        logs = [json.loads(line) for line in (output / "usb-events.jsonl").read_text().splitlines()]
        self.assertEqual([event["event"]["ACTION"] for event in logs], ["add", "remove", "add"])

    def test_stale_hungup_instance_is_not_reopened_until_generation_changes(self):
        report, _, opener, _, _, _ = self.simulation([
            {"ready": [(42, series.select.POLLHUP)]}], [b""])
        self.assertEqual(len(report["segments"]), 1)
        self.assertEqual(report["segments"][0]["status"], "tty_hangup")
        opener.assert_called_once()
        self.assertEqual(report["elapsed_seconds"], 2)

    def test_hangup_tail_read_batch_is_bounded_before_next_poll(self):
        chunks = [b"x"] * series.MAX_TTY_READS_PER_WAKE
        report, _, _, reader, _, _ = self.simulation([
            {"ready": [(42, series.select.POLLHUP | series.select.POLLIN)]},
            KeyboardInterrupt()], chunks)
        self.assertEqual(reader.call_count, series.MAX_TTY_READS_PER_WAKE)
        self.assertEqual(report["bytes"], series.MAX_TTY_READS_PER_WAKE)
        self.assertEqual(report["status"], "interrupted")

    def test_generation_change_without_hangup_rechecks_identity_before_next_open(self):
        report, _, opener, _, _, _ = self.simulation([
            {"ready": [(42, series.select.POLLIN)], "instance": self.next_instance},
            {"ready": [(43, series.select.POLLIN)]}], [b"first\n", b"second\n"])
        self.assertEqual(report["segments"][0]["status"], "USB_or_tty_generation_changed")
        self.assertEqual(len(report["segments"]), 2)
        self.assertEqual(opener.call_args_list[1].args[0], self.next_instance)

    def test_global_byte_budget_not_reset_for_reconnects(self):
        report, _, _, reader, _, _ = self.simulation([
            {"ready": [(42, series.select.POLLIN)]},
            {"ready": [(42, series.select.POLLHUP)], "instance": self.next_instance},
            {"ready": [(43, series.select.POLLIN)]}], [b"abc", b"", b"de"], limit=5)
        self.assertEqual(report["status"], "byte_limit")
        self.assertEqual(report["bytes"], 5)
        self.assertEqual(reader.call_args.args, (43, 2))

    def test_segment_budget_stops_after_first_disconnect_when_requested(self):
        report, _, opener, _, _, _ = self.simulation([
            {"ready": [(42, series.select.POLLHUP)]}], [b""], segments=1)
        self.assertEqual(report["status"], "segment_limit")
        opener.assert_called_once()

    def test_no_console_wait_window_is_bounded_and_opens_nothing(self):
        report, _, opener, reader, closer, _ = self.simulation([], initial=False, wait=2, capture=9)
        self.assertEqual(report["status"], "no_console")
        self.assertEqual(report["elapsed_seconds"], 2)
        opener.assert_not_called()
        reader.assert_not_called()
        closer.assert_not_called()

    def test_repeated_permission_errors_do_not_spam_and_read_window_starts_on_open(self):
        denied = PermissionError(errno.EACCES, "temporary tty ACL missing")
        report, output, opener, _, _, _ = self.simulation([
            {}, {}, {"ready": [(42, series.select.POLLIN)]}], [b"retained\n"],
            opens=[denied, denied, (42, [])], wait=3, capture=2)
        self.assertEqual(len(report["open_errors"]), 1)
        self.assertEqual(opener.call_count, 3)
        self.assertEqual(report["elapsed_seconds"], 2.2)
        self.assertEqual(report["segments"][0]["opened_monotonic_seconds"], 0.2)
        events = [json.loads(line) for line in (output / "capture-events.jsonl").read_text().splitlines()]
        self.assertEqual(events[0]["kind"], "reader_ready")

    def test_cleanup_termios_failure_preserves_segment_and_original_reason(self):
        report, _, _, _, closer, _ = self.simulation([
            {"ready": [(42, series.select.POLLHUP)]}], [b""],
            restore_error=series.termios.error(errno.EIO, "gone tty"))
        self.assertEqual(report["segments"][0]["status"], "tty_hangup")
        self.assertIn("gone tty", report["segments"][0]["host_tty_restore_error"])
        closer.assert_called_once_with(42)

    def test_guard_failure_does_not_open_a_second_reader(self):
        report, _, opener, reader, closer, _ = self.simulation([], opens=[ValueError("another reader active")])
        self.assertEqual(report["status"], "identity_or_reader_guard_failed")
        self.assertIn("another reader", report["error"])
        opener.assert_called_once()
        reader.assert_not_called()
        closer.assert_not_called()

    def test_interrupt_saves_completed_bytes_hash_and_closes_fd(self):
        report, _, _, _, closer, _ = self.simulation([
            {"ready": [(42, series.select.POLLIN)]}, KeyboardInterrupt()], [b"partial log\n"])
        self.assertEqual(report["status"], "interrupted")
        self.assertEqual(report["segments"][0]["bytes"], len(b"partial log\n"))
        closer.assert_called_once_with(42)

    def test_unexpected_read_error_retains_partial_segment_and_error_report(self):
        report, _, _, _, closer, _ = self.simulation([
            {"ready": [(42, series.select.POLLIN)]},
            {"ready": [(42, series.select.POLLIN)]}], [b"partial\n", OSError(errno.EFAULT, "read failed")])
        self.assertEqual(report["status"], "capture_error")
        self.assertIn("read failed", report["error"])
        self.assertEqual(report["segments"][0]["bytes"], len(b"partial\n"))
        closer.assert_called_once_with(42)

    def test_lock_refuses_another_series_reader_without_opening_target(self):
        lock = Socket(bind_error=OSError(errno.EADDRINUSE, "reader running"))
        with patch.object(series.socket, "socket", return_value=lock), \
                patch.object(series, "open_instance") as opener:
            report = series.monitor(self.root, "6-1", 1, 1)
        self.assertEqual(report["status"], "another_series_reader_active")
        opener.assert_not_called()

    def test_read_ready_eagain_and_zero_without_hangup_are_not_failure(self):
        output, sha = io.BytesIO(), hashlib.sha256()
        for effect in (BlockingIOError(), b""):
            with self.subTest(effect=effect), patch.object(series.os, "read", side_effect=[effect]):
                self.assertEqual(series.read_ready(42, output, sha, 100), (0, None))

    def test_read_ready_does_not_read_with_exhausted_budget(self):
        with patch.object(series.os, "read") as reader, self.assertRaises(ValueError):
            series.read_ready(42, io.BytesIO(), hashlib.sha256(), 0)
        reader.assert_not_called()

    def test_event_loss_and_unrelated_port_remain_explicit(self):
        events, log = Socket(), io.StringIO()
        events.messages.extend([uevent(port="6-10"), uevent("remove"), OSError(errno.ENOBUFS, "lost events")])
        series.drain_events(events, log, "6-1")
        records = [json.loads(line) for line in log.getvalue().splitlines()]
        self.assertEqual([record["kind"] for record in records], ["usb_uevent", "uevent_loss"])
        self.assertFalse(records[1]["coverage_complete"])
        self.assertIn("host_monotonic_seconds", records[0])

    def test_event_flood_drain_bound_does_not_consume_unlimited_events(self):
        events = Socket()
        events.messages.extend([uevent()] * (series.MAX_EVENTS_PER_DRAIN + 1))
        series.drain_events(events, io.StringIO(), "6-1")
        self.assertEqual(len(events.messages), 1)

    def test_invalid_limits_refused_before_sockets_or_device_access(self):
        for options in ({"max_segments": 0}, {"max_segments": 9}, {"max_bytes": 0},
                        {"max_bytes": series.MAX_BYTES + 1}):
            with self.subTest(options=options), patch.object(series.socket, "socket") as socket, self.assertRaises(ValueError):
                series.monitor(self.root, "6-1", 1, 1, **options)
            socket.assert_not_called()


class SeriesIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="liuqin-series-identity-", dir="/tmp/opencode")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sys = self.root / "class/tty"
        self.sys.mkdir(parents=True)
        self.usb = self.root / "devices/6-1"
        device = self.usb / "6-1:2.0/tty"
        device.mkdir(parents=True)
        for key, value in {"serial": "2e5e4cfd", "idVendor": "0525", "idProduct": "a4a7",
                           "busnum": "6", "devnum": "60"}.items():
            (self.usb / key).write_text(value)
        tty = self.sys / "ttyACM0"
        tty.mkdir()
        (tty / "device").symlink_to(device)
        self.dev = self.root / "dev"
        self.dev.mkdir()
        self.node = self.dev / "ttyACM0"
        self.node.write_bytes(b"ordinary fixture, not a device")
        self.console = series.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        self.instance = series.Instance(self.console, str(device), "6", "60", 1, 100, 42)

    def test_sysfs_descriptor_usb_generation_and_node_identity_bound(self):
        with patch.object(Path, "lstat", return_value=SimpleNamespace(
                st_mode=series.stat.S_IFCHR | 0o600, st_dev=1, st_ino=100, st_rdev=42)):
            instance = series.snapshot(self.console, self.sys, self.dev)
        self.assertEqual(instance, self.instance)

    def test_regular_file_or_symlink_tty_node_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "character device"):
            series.snapshot(self.console, self.sys, self.dev)

    def test_wrong_console_serial_or_traversing_name_rejected(self):
        for console in (replace(self.console, serial="other"), replace(self.console, tty="../sda")):
            with self.subTest(console=console), self.assertRaises(ValueError):
                series.snapshot(console, self.sys, self.dev)

    def test_missing_generation_data_is_not_guessed(self):
        (self.usb / "devnum").unlink()
        with patch.object(Path, "lstat", return_value=SimpleNamespace(
                st_mode=series.stat.S_IFCHR, st_dev=1, st_ino=100, st_rdev=42)), self.assertRaises(FileNotFoundError):
            series.snapshot(self.console, self.sys, self.dev)

    def test_open_instance_readonly_nofollow_and_no_target_writes(self):
        with patch.object(series, "competing_readers", return_value=[]), \
                patch.object(series, "snapshot", return_value=self.instance), \
                patch.object(series.os, "open", return_value=42) as opener, \
                patch.object(series, "make_raw", return_value=[]), \
                patch.object(series.os, "fstat", return_value=SimpleNamespace(st_dev=1, st_ino=100, st_rdev=42)), \
                patch.object(series.os, "write") as writer:
            fd, _ = series.open_instance(self.instance)
        self.assertEqual(fd, 42)
        flags = opener.call_args.args[1]
        self.assertEqual(flags & series.os.O_ACCMODE, series.os.O_RDONLY)
        self.assertTrue(flags & series.os.O_NOFOLLOW)
        writer.assert_not_called()

    def test_generation_race_after_open_closes_fd_and_preserves_primary_error(self):
        with patch.object(series, "competing_readers", return_value=[]), \
                patch.object(series, "snapshot", side_effect=[self.instance, replace(self.instance, usb_devnum="61")]), \
                patch.object(series.os, "open", return_value=42), \
                patch.object(series, "make_raw", return_value=[]), \
                patch.object(series.os, "fstat", return_value=SimpleNamespace(st_dev=1, st_ino=100, st_rdev=42)), \
                patch.object(series, "restore_without_echo", side_effect=series.termios.error(errno.EIO, "gone")), \
                patch.object(series.os, "close") as closer, self.assertRaises(series.GenerationChanged):
            series.open_instance(self.instance)
        closer.assert_called_once_with(42)

    def test_open_guard_refuses_existing_reader_before_open(self):
        with patch.object(series, "competing_readers", return_value=[{"pid": 12}]), \
                patch.object(series.os, "open") as opener, self.assertRaisesRegex(ValueError, "another process"):
            series.open_instance(self.instance)
        opener.assert_not_called()

    def test_competing_reader_check_includes_waiting_python_readers(self):
        proc = self.root / "proc/123"
        (proc / "fd").mkdir(parents=True)
        (proc / "cmdline").write_bytes(b"python3\0tools/liuqin/capture_usb_console.py\0--output\0fixture\0")
        readers = series.competing_readers(Path("/dev/ttyACM0"), proc.parent)
        self.assertEqual(readers, [{"pid": 123, "reader_process": True}])

    def test_publish_only_own_fixed_outputs_not_unrelated_files(self):
        for name in ("capture.json", "console-01.log", "unrelated"):
            (self.root / name).write_bytes(b"private")
        with patch.object(series.os, "geteuid", return_value=0), \
                patch.dict(series.os.environ, {"SUDO_UID": "1000", "SUDO_GID": "1000"}), \
                patch.object(series.os, "chown") as chown:
            series.publish(self.root)
        self.assertEqual({call.args[0] for call in chown.call_args_list},
                         {self.root, self.root / "capture.json", self.root / "console-01.log"})
        self.assertEqual((self.root / "console-01.log").stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
