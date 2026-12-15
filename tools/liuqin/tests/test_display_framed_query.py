#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""No tty/USB I/O: only complete current checksummed guards unlock reads."""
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import query_display_framed as query
from test_qseecom_contract_query import FakeLock

BOOT = "12345678-1234-4234-8234-123456789abc"
NONCE = "0123456789abcdef0123456789abcdef"


class DisplayFramedQueryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="liuqin-framed-query-test-", dir="/tmp/opencode")
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "query"
        self.console = query.series.Console("ttyACM0", "6-1", "2e5e4cfd", "0525", "a4a7")
        self.instance = query.series.Instance(self.console, "/fake/usb6/6-1", "6", "18", 9, 1378, 42496)
        self.active, self.sent, self.closed = set(), [], []
        self.uid, self.device, self.slot, self.build, self.enforcing = "2000", "liuqin", "_a", 176, "Enforcing"
        self.calls, self.codes = [], {}

    def write(self, fd, data, report):
        self.assertEqual(self.active, {query.QUERY_LOCK, query.series.LOCK_ADDRESS})
        self.sent.append(data)
        report["bytes_sent"] += len(data)

    def close(self, fd):
        self.assertEqual(self.active, {query.QUERY_LOCK, query.series.LOCK_ADDRESS})
        self.closed.append(fd)

    def read(self, fd, raw, seconds, nonce=None, name=None, boot_id=None):
        self.calls.append(name)
        raw.extend(b"synthetic independently checksummed result\n")
        if nonce is None:
            return None
        self.assertEqual(nonce, NONCE)
        if name == "guard":
            self.assertIsNone(boot_id)
            payload = (f"uid={self.uid}\ndevice={self.device}\nslot={self.slot}\n"
                       f"kernel=Linux localhost 6.6.144-android15-QPRS-4k #{self.build} SMP PREEMPT timestamp aarch64\n"
                       f"enforcing={self.enforcing}").encode()
        else:
            self.assertEqual(boot_id, BOOT)
            payload = b"synthetic readonly display state"
        return {"payload": payload, "boot_id": BOOT, "returncode": self.codes.get(name, 0),
                "frame_count": 1, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}

    def fixtures(self):
        stack = ExitStack()
        stack.enter_context(patch.object(query.socket, "socket", side_effect=lambda *_: FakeLock(self.active)))
        stack.enter_context(patch.object(query.framing, "find_consoles", return_value=[self.console]))
        stack.enter_context(patch.object(query.series, "snapshot", return_value=self.instance))
        stack.enter_context(patch.object(query, "other_readers", return_value=[]))
        stack.enter_context(patch.object(query.os, "open", return_value=42))
        stack.enter_context(patch.object(query.os, "fstat", return_value=SimpleNamespace(st_dev=9, st_ino=1378, st_rdev=42496)))
        stack.enter_context(patch.object(query.os, "close", side_effect=self.close))
        stack.enter_context(patch.object(query.framing, "make_raw", return_value=[]))
        stack.enter_context(patch.object(query.framing, "restore_without_echo"))
        stack.enter_context(patch.object(query.framing, "write_all", side_effect=self.write))
        stack.enter_context(patch.object(query, "read_response", side_effect=self.read))
        stack.enter_context(patch.object(query.secrets, "token_hex", return_value=NONCE))
        stack.enter_context(patch.object(query, "_publish"))
        return stack

    def test_current_guard_then_fixed_queries_exactly_once(self):
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(self.calls, [None, "guard"] + [name for name, _ in query.QUERIES])
        self.assertEqual(result["identity"]["boot_id"], BOOT)
        self.assertEqual(len(self.sent), len(query.QUERIES) + 2)
        self.assertEqual(result["section_returncodes"], {name: 0 for name, _ in query.QUERIES})
        self.assertFalse(result["brightness_service_property_partition_changes"])

    def test_missing_prompt_stops_after_probe(self):
        with self.fixtures(), patch.object(query, "read_response", side_effect=TimeoutError("no prompt")):
            result = query.run(self.output)
        self.assertEqual(self.sent, [b"\x15\n"])
        self.assertEqual(result["attempted_sections"], [])

    def test_incomplete_or_corrupt_guard_never_unlocks_queries(self):
        def bad(*args, **kwargs):
            if len(args) > 3:
                raise ValueError("frame checksum mismatch")
            return self.read(*args, **kwargs)
        with self.fixtures(), patch.object(query, "read_response", side_effect=bad):
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertEqual(result["attempted_sections"], [])

    def test_wrong_uid_does_not_escalate(self):
        self.uid = "1000"
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["attempted_sections"], [])
        self.assertFalse(result["privilege_escalation"])

    def test_wrong_product_stops(self):
        self.device = "other"
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(len(self.sent), 2)
        self.assertNotIn("identity", result)

    def test_wrong_slot_stops(self):
        self.slot = "_b"
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["attempted_sections"], [])

    def test_wrong_kernel_stops(self):
        self.build = 175
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["attempted_sections"], [])

    def test_permissive_not_accepted(self):
        self.enforcing = "Permissive"
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["attempted_sections"], [])

    def test_guard_command_failure_stops(self):
        self.codes["guard"] = 1
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["attempted_sections"], [])

    def test_section_failure_stops_before_next_command(self):
        self.codes["display_properties"] = 1
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["attempted_sections"], ["display_properties"])
        self.assertEqual(result["section_returncodes"], {"display_properties": 1})

    def test_competing_reader_prevents_open(self):
        with self.fixtures(), patch.object(query, "other_readers", return_value=[{"pid": 10}]), \
                patch.object(query.os, "open") as opened:
            result = query.run(self.output)
        opened.assert_not_called()
        self.assertEqual(self.sent, [])

    def test_opened_generation_change_prevents_probe(self):
        with self.fixtures(), patch.object(query.os, "fstat", return_value=SimpleNamespace(st_dev=9, st_ino=999, st_rdev=42496)):
            result = query.run(self.output)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.closed, [42])

    def test_reused_stage_never_replays(self):
        self.output.mkdir()
        with self.fixtures(), self.assertRaises(FileExistsError):
            query.run(self.output)
        self.assertEqual(self.sent, [])

    def test_guard_and_queries_are_fixed_safe_reads(self):
        for _, command in (("guard", query.GUARD), *query.QUERIES):
            for forbidden in ("setprop", "setenforce", "nsenter", "su ", "reboot", "erase", "format ",
                              "/metadata", "/data/", "/vendor/firmware", "vendor.sys.listeners", "lshal", "service call"):
                self.assertNotIn(forbidden, command)
            result = subprocess.run(["bash", "-n"], input=query.frames.command(NONCE, "fixture", command),
                                    capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_log_sample_is_bounded_unfiltered_and_non_kernel(self):
        command = dict(query.QUERIES)["display_logs"]
        self.assertIn("-b main -b system -b crash", command)
        self.assertIn("-d -t 400 -v threadtime '*:V'", command)
        self.assertNotIn("-b all", command)
        self.assertNotIn("-b kernel", command)
        self.assertNotIn(" -s ", command.split("logcat", 1)[1])
        self.assertIn("crtc_event|crtc_commit", dict(query.QUERIES)["display_threads"])

    def test_empty_logs_never_claim_an_error_free_window(self):
        coverage = query.log_coverage(b"")
        self.assertTrue(coverage["empty"])
        self.assertEqual(coverage["verified_payload_bytes"], 0)
        self.assertFalse(coverage["complete_buffer_or_boot_coverage"])
        self.assertFalse(coverage["zero_graphics_markers_prove_no_errors"])

    def test_nonempty_logs_keep_observed_timestamp_bounds_only(self):
        coverage = query.log_coverage(b"11-22 17:20:00.001 100 100 E SDM : actual error\n"
                                      b"11-22 17:20:00.012 100 100 W HWC : failed\n")
        self.assertEqual(coverage["first_record_timestamp"], "11-22 17:20:00.001")
        self.assertEqual(coverage["last_record_timestamp"], "11-22 17:20:00.012")
        self.assertFalse(coverage["complete_buffer_or_boot_coverage"])

    def test_failed_log_sample_stops_without_thread_query(self):
        self.codes["display_logs"] = 1
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["status"], "query_error")
        self.assertEqual(result["attempted_sections"][-1], "display_logs")
        self.assertNotIn("display_threads", result["attempted_sections"])
        self.assertNotIn("graphics_log_coverage", result)

    def test_raw_and_results_hashes_are_saved(self):
        with self.fixtures():
            result = query.run(self.output)
        self.assertEqual(result["session_sha256"], hashlib.sha256((self.output / "session.log").read_bytes()).hexdigest())
        self.assertEqual(json.loads((self.output / "query.json").read_text()), result)


if __name__ == "__main__":
    unittest.main()
