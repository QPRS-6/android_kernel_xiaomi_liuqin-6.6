#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only fixed-query safety tests; all tty, USB and shell work is mocked."""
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
import query_qseecom_contract as query


class FakeLock:
    def __init__(self, active):
        self.active = active
        self.address = None

    def __enter__(self):
        return self

    def bind(self, address):
        self.address = address
        self.active.add(address)

    def __exit__(self, *_):
        self.active.discard(self.address)


class QseecomContractQueryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="liuqin-contract-query-test-", dir="/tmp/opencode")
        self.addCleanup(temporary.cleanup)
        self.output = Path(temporary.name) / "query"
        self.console = query.series.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        self.instance = query.series.Instance(self.console, "/fake/usb6/6-1/6-1:2.0", "6", "10", 9, 1255, 42496)
        self.active = set()
        self.sent = []
        self.closed = []
        self.read_count = 0

    def guard(self, build=176, uid="2000"):
        return (f"uid={uid}\ndevice=liuqin\nslot=_a\n"
                f"kernel=Linux localhost 6.6.144-android15-QPRS-4k #{build} SMP PREEMPT timestamp aarch64")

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
        self.assertEqual(fd, 42)
        self.assertGreater(seconds, 0)
        self.read_count += 1
        if self.read_count == 1:
            text = "console:/ $ "
        else:
            name = "guard" if self.read_count == 2 else query.QUERIES[self.read_count - 3][0]
            content = self.guard() if name == "guard" else "synthetic read-only evidence"
            text = (query.framing.marker("nonce", name + "_BEGIN") + "\n" + content + "\n" +
                    query.framing.marker("nonce", name + "_END") + "\nconsole:/ $ ")
        raw.extend(text.encode())
        self.assertTrue(predicate(text))
        return text

    def mocks(self, *, consoles=None, snapshot=None, readers=None, read=None, restore=None, fstat=None):
        stack = ExitStack()
        stack.enter_context(patch.object(query.socket, "socket", side_effect=lambda *_: FakeLock(self.active)))
        stack.enter_context(patch.object(query.framing, "find_consoles", return_value=self.console_list if consoles is None else consoles))
        stack.enter_context(patch.object(query.series, "snapshot", side_effect=snapshot) if snapshot is not None
                            else patch.object(query.series, "snapshot", return_value=self.instance))
        stack.enter_context(patch.object(query, "other_readers", side_effect=readers) if readers is not None
                            else patch.object(query, "other_readers", return_value=[]))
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

    @property
    def console_list(self):
        return [self.console]

    def test_no_prompt_sends_only_two_probe_bytes_and_saves_partial_log(self):
        def no_prompt(fd, predicate, raw, seconds):
            raw.extend(b"synthetic queued kernel messages\n")
            self.assertLessEqual(seconds, 8)
            raise TimeoutError("no existing prompt")
        with self.mocks(read=no_prompt):
            result = query.run(self.output)
        self.assertEqual(self.sent, [b"\x15\n"])
        self.assertEqual(result["bytes_sent"], 2)
        self.assertEqual(result["sections"], {})
        self.assertNotIn("identity", result)
        self.assertEqual(result["error"], "no existing prompt")
        self.assertEqual(result["session_sha256"], hashlib.sha256((self.output / "session.log").read_bytes()).hexdigest())
        self.assertEqual(self.closed, [42])
        self.assertEqual(self.active, set())

    def test_wrong_build_stops_before_contract_query_list(self):
        def wrong_build(fd, predicate, raw, seconds):
            if not self.read_count:
                self.read_count += 1
                text = "console:/ $ "
                raw.extend(text.encode())
                self.assertTrue(predicate(text))
                return text
            text = (query.framing.marker("nonce", "guard_BEGIN") + "\n" + self.guard(build=175) + "\n" +
                    query.framing.marker("nonce", "guard_END") + "\n")
            raw.extend(text.encode())
            return text
        with self.mocks(read=wrong_build):
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(result["sections"], {})
        self.assertIn("build differs", result["error"])
        self.assertFalse(any(b"contract_" in message for message in self.sent))

    def test_success_runs_only_fixed_list_after_valid_guard(self):
        with self.mocks():
            result = query.run(self.output)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["identity"]["uid"], "2000")
        self.assertEqual(len(self.sent), 2 + len(query.QUERIES))
        for actual, (name, command) in zip(self.sent[2:], query.QUERIES):
            self.assertEqual(actual, query.framing.wrapped("nonce", name, command))
        self.assertEqual(set(result["sections"]), {name for name, _ in query.QUERIES})
        self.assertEqual(json.loads((self.output / "query.json").read_text()), result)

    def test_absent_console_never_opens_or_probes(self):
        with self.mocks(consoles=[]), patch.object(query.os, "open") as opened:
            result = query.run(self.output)
        opened.assert_not_called()
        self.assertEqual(result["status"], "not_opened")
        self.assertEqual(self.sent, [])
        self.assertEqual(self.active, set())

    def test_competing_reader_never_opens_tty(self):
        with self.mocks(readers=[[{"pid": 12}]]), patch.object(query.os, "open") as opened:
            result = query.run(self.output)
        opened.assert_not_called()
        self.assertIn("holder exists", result["error"])
        self.assertEqual(self.sent, [])

    def test_usb_generation_change_prevents_prompt_probe(self):
        changed = self.instance.__class__(self.console, self.instance.sysfs_device_path, "6", "11", 9, 1256, 42496)
        with self.mocks(snapshot=[self.instance, changed]):
            result = query.run(self.output)
        self.assertEqual(result["status"], "query_error")
        self.assertIn("changed before prompt", result["error"])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.closed, [42])

    def test_generation_change_after_guard_stops_before_queries(self):
        changed = self.instance.__class__(self.console, self.instance.sysfs_device_path, "6", "11", 9, 1256, 42496)
        with self.mocks(snapshot=[self.instance, self.instance, changed]):
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(result["sections"], {})
        self.assertIn("stop without more", result["error"])

    def test_open_uses_exact_node_and_nofollow_nonblocking_flags(self):
        with self.mocks(), patch.object(query.os, "open", return_value=42) as opened:
            query.run(self.output)
        opened.assert_called_once_with(Path("/dev/ttyACM0"), query.os.O_RDWR | query.os.O_NOCTTY |
                                       query.os.O_NONBLOCK | query.os.O_CLOEXEC | query.os.O_NOFOLLOW)

    def test_opened_inode_mismatch_closes_before_send(self):
        with self.mocks(fstat=SimpleNamespace(st_dev=9, st_ino=777, st_rdev=42496)):
            result = query.run(self.output)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.closed, [42])
        self.assertIn("identity differs", result["error"])

    def test_locks_remain_held_during_termios_restore_and_tty_close(self):
        def restore(fd, original):
            self.assertEqual(self.active, {query.QUERY_LOCK, query.series.LOCK_ADDRESS})
        with self.mocks(restore=restore):
            query.run(self.output)
        self.assertEqual(self.active, set())

    def test_restore_error_does_not_erase_primary_error_or_raw(self):
        with self.mocks(read=TimeoutError("no prompt"), restore=query.termios.error(errno.EIO, "gone")):
            result = query.run(self.output)
        self.assertEqual(result["error"], "no prompt")
        self.assertIn("gone", result["host_tty_restore_error"])
        self.assertEqual(self.closed, [42])
        self.assertTrue((self.output / "session.log").is_file())

    def test_reused_output_is_refused_without_device_work(self):
        self.output.mkdir()
        with self.mocks(), self.assertRaises(FileExistsError):
            query.run(self.output)
        self.assertEqual(self.sent, [])

    def test_fixed_shell_lists_are_syntax_valid_and_non_mutating(self):
        for _, command in query.QUERIES:
            result = subprocess.run(["bash", "-n"], input=command, text=True, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(">", command)
            self.assertNotIn("/metadata", command)
            self.assertNotIn("/data/", command)
            self.assertNotIn("/proc/1/root", command)
            self.assertIsNone(re.search(r"(?:^|\n|[;|])\s*(?:setprop|setenforce|mount|umount|reboot|su|nsenter|dd|rm|chmod|chown|start|stop|insmod|modprobe)\b", command))
        firmware = query.FIRMWARE_QUERIES
        self.assertIn("names_sizes_only_no_content", firmware)
        self.assertNotIn("cat ", firmware)
        self.assertNotIn("sha256sum", firmware)
        self.assertIn("-maxdepth 2", firmware)
        self.assertIn("head -n 160", firmware)
        for command in (query.RC_QUERIES, query.VINTF_QUERIES):
            self.assertIn("coverage=partial", command)
            self.assertIn("sed -n '1,320p'", command)

    def test_time_limits_and_fixed_kernel_identity(self):
        self.assertEqual(query.EXPECTED_BUILD, 176)
        self.assertEqual(query.MAX_SECONDS, 240)
        with patch.object(query.time, "monotonic", return_value=10):
            self.assertEqual(query.remaining(12, 8), 2)
            with self.assertRaises(TimeoutError):
                query.remaining(9, 25)

    def test_publish_touches_only_owned_named_outputs(self):
        self.output.mkdir()
        (self.output / "session.log").write_bytes(b"raw")
        (self.output / "contract_installed_rc.txt").write_text("rc")
        (self.output / "unrelated.txt").write_text("user work")
        with patch.object(query.os, "geteuid", return_value=0), \
                patch.dict(query.os.environ, {"SUDO_UID": "1000", "SUDO_GID": "1000"}), \
                patch.object(query.os, "chown") as chown:
            query.publish_result(self.output)
        self.assertEqual([call.args[0] for call in chown.call_args_list],
                         [self.output / "session.log", self.output / "contract_installed_rc.txt", self.output])
        self.assertEqual((self.output / "unrelated.txt").read_text(), "user work")


if __name__ == "__main__":
    unittest.main()
