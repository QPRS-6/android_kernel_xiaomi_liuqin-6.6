#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fixed protected-view query fixtures; all tty/USB functions mocked."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import query_fs_preflight as query
from test_qseecom_contract_query import FakeLock


class FsPreflightQueryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="liuqin-fs-query-test-", dir="/tmp/opencode")
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "query"
        self.console = query.series.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        self.instance = query.series.Instance(self.console, "/fake/usb6/6-1", "6", "6", 9, 1182, 42496)
        self.active, self.sent, self.closed = set(), [], []
        self.count, self.build, self.uid = 0, 176, "2000"
        self.codes = {}

    def write(self, fd, data, report):
        self.assertEqual(self.active, {query.QUERY_LOCK, query.series.LOCK_ADDRESS})
        self.sent.append(data)
        report["bytes_sent"] += len(data)

    def close(self, fd):
        self.assertEqual(self.active, {query.QUERY_LOCK, query.series.LOCK_ADDRESS})
        self.closed.append(fd)

    def read(self, fd, predicate, raw, seconds):
        self.count += 1
        if self.count == 1:
            text = "console:/ $ "
        else:
            name = "guard" if self.count == 2 else query.QUERIES[self.count - 3][0]
            if name == "guard":
                content = (f"uid={self.uid}\ndevice=liuqin\nslot=_a\n"
                           f"kernel=Linux localhost 6.6.144-android15-QPRS-4k #{self.build} SMP PREEMPT timestamp aarch64")
            else:
                content = "synthetic read-only output\n" + query.framing.marker("nonce", name + "_STATUS") + "=" + str(self.codes.get(name, 0))
            text = query.framing.marker("nonce", name + "_BEGIN") + "\n" + content + "\n" + query.framing.marker("nonce", name + "_END") + "\n"
        raw.extend(text.encode())
        self.assertTrue(predicate(text))
        return text

    def fixtures(self):
        stack = ExitStack()
        stack.enter_context(patch.object(query.socket, "socket", side_effect=lambda *_: FakeLock(self.active)))
        stack.enter_context(patch.object(query.framing, "find_consoles", return_value=[self.console]))
        stack.enter_context(patch.object(query.series, "snapshot", return_value=self.instance))
        stack.enter_context(patch.object(query, "other_readers", return_value=[]))
        stack.enter_context(patch.object(query.os, "open", return_value=42))
        stack.enter_context(patch.object(query.os, "fstat", return_value=SimpleNamespace(st_dev=9, st_ino=1182, st_rdev=42496)))
        stack.enter_context(patch.object(query.os, "close", side_effect=self.close))
        stack.enter_context(patch.object(query.framing, "make_raw", return_value=[]))
        stack.enter_context(patch.object(query.framing, "restore_without_echo"))
        stack.enter_context(patch.object(query.framing, "write_all", side_effect=self.write))
        stack.enter_context(patch.object(query.framing, "read_until", side_effect=self.read))
        stack.enter_context(patch("secrets.token_hex", return_value="nonce"))
        stack.enter_context(patch.object(query, "publish"))
        return stack

    def test_valid_guard_runs_only_fixed_protected_view_commands(self):
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(self.sent), 2 + len(query.QUERIES))
        self.assertEqual(result["section_returncodes"], {name: 0 for name, _ in query.QUERIES})
        self.assertFalse(result["fs_release_performed"])
        self.assertEqual(json.loads((self.output / "query.json").read_text()), result)

    def test_denied_fstab_stops_before_wrapper_and_labels(self):
        self.codes["fs_protected_fstab"] = 1
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["status"], "query_error")
        self.assertNotIn("fs_protected_wrapper", result["attempted_sections"])
        self.assertNotIn("fs_view_labels", result["attempted_sections"])
        self.assertTrue((self.output / "fs_protected_fstab.txt").is_file())

    def test_no_prompt_sends_only_probe_and_saves_raw(self):
        with self.fixtures(), patch.object(query.framing, "read_until", side_effect=TimeoutError("no prompt")):
            result = query.run(self.output)
        self.assertEqual(self.sent, [b"\x15\n"])
        self.assertEqual(result["sections"], {})
        self.assertEqual(result["session_sha256"], hashlib.sha256((self.output / "session.log").read_bytes()).hexdigest())

    def test_wrong_build_cannot_read_protected_files(self):
        self.build = 175
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(result["attempted_sections"], [])

    def test_unapproved_existing_uid_not_escalated(self):
        self.uid = "1000"
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertFalse(result["privilege_escalation"])

    def test_no_console_or_competing_reader_never_opens_tty(self):
        with self.fixtures(), patch.object(query.framing, "find_consoles", return_value=[]), \
                patch.object(query.os, "open") as opened:
            result = query.run(self.output)
        opened.assert_not_called()
        self.assertEqual(result["status"], "not_opened")

    def test_competing_reader_prevents_target_io(self):
        with self.fixtures(), patch.object(query, "other_readers", return_value=[{"pid": 10}]), \
                patch.object(query.os, "open") as opened:
            query.run(self.output)
        opened.assert_not_called()
        self.assertEqual(self.sent, [])

    def test_opened_inode_mismatch_closes_before_probe(self):
        with self.fixtures(), patch.object(query.os, "fstat", return_value=SimpleNamespace(st_dev=9, st_ino=999, st_rdev=42496)):
            result = query.run(self.output)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.closed, [42])
        self.assertIn("generation differs", result["error"])

    def test_generation_change_before_identity_stops_after_probe(self):
        changed = query.series.Instance(self.console, "/fake/usb6/6-1", "6", "7", 9, 999, 42496)
        with self.fixtures(), patch.object(query.series, "snapshot", side_effect=[self.instance, self.instance, changed]):
            result = query.run(self.output)
        self.assertEqual(self.sent, [b"\x15\n"])
        self.assertIn("before identity", result["error"])

    def test_reused_output_cannot_replay_query(self):
        self.output.mkdir()
        with self.fixtures(), self.assertRaises(FileExistsError):
            query.run(self.output)
        self.assertEqual(self.sent, [])

    def test_commands_are_readonly_no_firmware_properties_key_or_hal_calls(self):
        for _, command in query.QUERIES:
            for forbidden in ("setprop", "getprop", "setenforce", "mount ", "umount", "nsenter", "su ", "reboot", "erase", "format", "/metadata", "/data/", "firmware", "dumpsys", "lshal", "service call", "modprobe"):
                self.assertNotIn(forbidden, command)
            self.assertNotIn(">", command)
            result = subprocess.run(["bash", "-n"], input=command, text=True, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("&&", dict(query.QUERIES)["fs_protected_fstab"])

    def test_deadline_and_missing_executed_status_stop_without_next_query(self):
        with patch.object(query.time, "monotonic", return_value=10), self.assertRaises(TimeoutError):
            query.remaining(9, 20)
        with self.fixtures(), patch.object(query.registry, "command_status", side_effect=ValueError("missing status")):
            result = query.run(self.output)
        self.assertEqual(result["attempted_sections"], ["fs_enforcing"])
        self.assertEqual(result["status"], "query_error")


if __name__ == "__main__":
    unittest.main()
