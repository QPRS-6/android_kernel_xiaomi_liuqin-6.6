#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only registry-query guards/status tests; no actual USB/Binder/logcat."""
from contextlib import ExitStack
import errno
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

KERNEL = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(KERNEL / "tools/liuqin"))
import query_qseecom_registry as query
from test_qseecom_contract_query import FakeLock


class RegistryQueryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="liuqin-registry-query-test-", dir="/tmp/opencode")
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name) / "query"
        self.console = query.series.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        self.instance = query.series.Instance(self.console, "/fake/usb6/6-1/6-1:2.0", "6", "10", 9, 1255, 42496)
        self.active, self.sent, self.closed = set(), [], []
        self.read_count = 0
        self.guard_build, self.guard_uid = 176, "2000"
        self.codes = {}
        self.missing_status = set()

    def write(self, fd, data, report):
        self.assertEqual(fd, 42)
        self.assertEqual(self.active, {query.QUERY_LOCK, query.series.LOCK_ADDRESS})
        self.sent.append(data)
        report["bytes_sent"] += len(data)

    def close(self, fd):
        self.assertEqual(fd, 42)
        self.assertEqual(self.active, {query.QUERY_LOCK, query.series.LOCK_ADDRESS})
        self.closed.append(fd)

    def read(self, fd, predicate, raw, seconds):
        self.assertGreater(seconds, 0)
        self.read_count += 1
        if self.read_count == 1:
            text = "console:/ $ "
        else:
            name = "guard" if self.read_count == 2 else query.QUERIES[self.read_count - 3][0]
            if name == "guard":
                content = (f"uid={self.guard_uid}\ndevice=liuqin\nslot=_a\n"
                           f"kernel=Linux localhost 6.6.144-android15-QPRS-4k #{self.guard_build} SMP PREEMPT timestamp aarch64")
            else:
                content = "synthetic registry/log metadata"
                if name not in self.missing_status:
                    content += "\n" + query.framing.marker("nonce", name + "_STATUS") + "=" + str(self.codes.get(name, 0))
            text = query.framing.marker("nonce", name + "_BEGIN") + "\n" + content + "\n" + query.framing.marker("nonce", name + "_END") + "\nconsole:/ $ "
        raw.extend(text.encode())
        self.assertTrue(predicate(text))
        return text

    def mocks(self, *, consoles=None, snapshots=None, readers=None, read=None, restore=None, fstat=None):
        stack = ExitStack()
        stack.enter_context(patch.object(query.socket, "socket", side_effect=lambda *_: FakeLock(self.active)))
        stack.enter_context(patch.object(query.framing, "find_consoles", return_value=[self.console] if consoles is None else consoles))
        stack.enter_context(patch.object(query.series, "snapshot", side_effect=snapshots) if snapshots is not None else patch.object(query.series, "snapshot", return_value=self.instance))
        stack.enter_context(patch.object(query, "other_readers", side_effect=readers) if readers is not None else patch.object(query, "other_readers", return_value=[]))
        stack.enter_context(patch.object(query.os, "open", return_value=42))
        stack.enter_context(patch.object(query.os, "fstat", return_value=fstat or SimpleNamespace(st_dev=9, st_ino=1255, st_rdev=42496)))
        stack.enter_context(patch.object(query.framing, "make_raw", return_value=[]))
        stack.enter_context(patch.object(query.framing, "restore_without_echo", side_effect=restore))
        stack.enter_context(patch.object(query.os, "close", side_effect=self.close))
        stack.enter_context(patch.object(query.framing, "write_all", side_effect=self.write))
        stack.enter_context(patch.object(query.framing, "read_until", side_effect=read or self.read))
        stack.enter_context(patch.object(query.secrets, "token_hex", return_value="nonce"))
        stack.enter_context(patch.object(query, "publish_result"))
        return stack

    def test_valid_identity_runs_only_the_fixed_list_with_status_framing(self):
        with self.mocks():
            result = query.run(self.output)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["identity"]["uid"], "2000")
        self.assertEqual(len(self.sent), 2 + len(query.QUERIES))
        self.assertEqual(result["section_returncodes"], {name: 0 for name, _ in query.QUERIES})
        for actual, (name, command) in zip(self.sent[2:], query.QUERIES):
            self.assertEqual(actual, query.wrapped_status("nonce", name, command))

    def test_no_prompt_only_sends_probe_and_preserves_raw(self):
        def no_prompt(fd, predicate, raw, seconds):
            raw.extend(b"synthetic queued data\n")
            self.assertLessEqual(seconds, 8)
            raise TimeoutError("no existing prompt")
        with self.mocks(read=no_prompt):
            result = query.run(self.output)
        self.assertEqual(self.sent, [b"\x15\n"])
        self.assertEqual(result["sections"], {})
        self.assertEqual(result["session_sha256"], hashlib.sha256((self.output / "session.log").read_bytes()).hexdigest())
        self.assertEqual(self.closed, [42])

    def test_wrong_kernel_or_uid_stops_before_registry_operations(self):
        self.guard_build = 175
        with self.mocks():
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertIn("build differs", result["error"])
        self.assertEqual(result["attempted_sections"], [])

    def test_disallowed_existing_uid_is_not_escalated(self):
        self.guard_uid = "1000"
        with self.mocks():
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertIn("unexpected", result["error"])
        self.assertEqual(result["attempted_sections"], [])

    def test_absent_console_does_not_open_or_change_mode(self):
        with self.mocks(consoles=[]), patch.object(query.os, "open") as opened:
            result = query.run(self.output)
        opened.assert_not_called()
        self.assertEqual(result["status"], "not_opened")
        self.assertEqual(self.sent, [])

    def test_competing_reader_stops_before_open(self):
        with self.mocks(readers=[[{"pid": 20}]]), patch.object(query.os, "open") as opened:
            result = query.run(self.output)
        opened.assert_not_called()
        self.assertEqual(self.sent, [])
        self.assertIn("holder exists", result["error"])

    def test_open_nofollow_and_exact_inode_guard(self):
        with self.mocks(fstat=SimpleNamespace(st_dev=9, st_ino=777, st_rdev=42496)), patch.object(query.os, "open", return_value=42) as opened:
            result = query.run(self.output)
        opened.assert_called_once_with(Path("/dev/ttyACM0"), query.os.O_RDWR | query.os.O_NOCTTY | query.os.O_NONBLOCK | query.os.O_CLOEXEC | query.os.O_NOFOLLOW)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.closed, [42])
        self.assertIn("mismatch", result["error"])

    def test_generation_change_before_identity_prevents_guard_send(self):
        changed = self.instance.__class__(self.console, self.instance.sysfs_device_path, "6", "11", 9, 1256, 42496)
        with self.mocks(snapshots=[self.instance, self.instance, changed]):
            result = query.run(self.output)
        self.assertEqual(self.sent, [b"\x15\n"])
        self.assertIn("before identity", result["error"])

    def test_command_failure_preserves_that_section_and_stops_without_logcat(self):
        self.codes["registry_aidl_list"] = 1
        with self.mocks():
            result = query.run(self.output)
        self.assertEqual(result["status"], "query_error")
        self.assertEqual(result["section_returncodes"]["registry_aidl_list"], 1)
        self.assertIn("registry_aidl_list", result["sections"])
        self.assertNotIn("registry_startup_logs", result["attempted_sections"])
        self.assertEqual(sum(b"/system/bin/dumpsys -l" in command for command in self.sent), 1)

    def test_helper_timeout_is_failure_not_missing_service_or_a_retry(self):
        self.codes["registry_aidl_list"] = 124
        with self.mocks():
            result = query.run(self.output)
        self.assertIn("exited 124", result["error"])
        self.assertNotIn("registry_startup_logs", result["attempted_sections"])
        self.assertTrue(result["no_retry"])

    def test_missing_executed_return_status_is_not_success(self):
        self.missing_status.add("registry_thread_waits")
        with self.mocks():
            result = query.run(self.output)
        self.assertIn("missing/duplicate", result["error"])
        self.assertNotIn("registry_aidl_list", result["attempted_sections"])

    def test_command_echo_or_duplicate_status_cannot_be_completion(self):
        status = query.framing.marker("nonce", "registry_aidl_list_STATUS")
        for text in (f"printf '{status}=%s' 0", f"{status}=0\n{status}=0", f"{status}=-1"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                query.command_status(text, "nonce", "registry_aidl_list")
        self.assertEqual(query.command_status(status + "=124\r\n", "nonce", "registry_aidl_list"), 124)

    def test_cleanup_lock_is_held_until_close_and_primary_error_survives_restore(self):
        with self.mocks(read=TimeoutError("no prompt"), restore=query.termios.error(errno.EIO, "gone")):
            result = query.run(self.output)
        self.assertEqual(result["error"], "no prompt")
        self.assertIn("gone", result["host_tty_restore_error"])
        self.assertEqual(self.active, set())
        self.assertEqual(self.closed, [42])
        self.assertEqual(json.loads((self.output / "query.json").read_text()), result)

    def test_output_reuse_is_refused_before_target_io(self):
        self.output.mkdir()
        with self.mocks(), self.assertRaises(FileExistsError):
            query.run(self.output)
        self.assertEqual(self.sent, [])

    def test_fixed_commands_use_single_bounded_list_and_nonclearing_filtered_logs(self):
        commands = "\n".join(command for _, command in query.QUERIES)
        self.assertEqual(commands.count("/system/bin/dumpsys -l"), 1)
        self.assertIn("timeout -s TERM -k 2 8 /system/bin/dumpsys -l", commands)
        self.assertIn("logcat -b all -d -t 1600", commands)
        self.assertNotIn("logcat -c", commands)
        for forbidden in ("lshal", "getService", "service call", "cmd -w", "setprop", "setenforce", "nsenter", "su ", "mount ", "reboot", "firmware", "vendor.sys.listeners", "/metadata", "/data/", "/proc/1/root"):
            self.assertNotIn(forbidden, commands)
        for _, command in query.QUERIES:
            self.assertNotIn(">", command)
            self.assertIsNone(re.search(r"(?:^|\n|[;|])\s*(?:rm|chmod|chown|dd|insmod|modprobe|start|stop)\b", command))
            result = subprocess.run(["bash", "-n"], input=query.wrapped_status("nonce", "fixture", command).decode(), text=True, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_total_and_per_stage_deadlines_are_finite(self):
        self.assertEqual(query.EXPECTED_BUILD, 176)
        self.assertEqual(query.MAX_SECONDS, 150)
        with patch.object(query.time, "monotonic", return_value=10):
            self.assertEqual(query.remaining(12, 20), 2)
            with self.assertRaises(TimeoutError):
                query.remaining(9, 8)


if __name__ == "__main__":
    unittest.main()
