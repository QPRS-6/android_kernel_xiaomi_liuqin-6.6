#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline capture state machine and real event-loop tests; no device access."""
import importlib.util
import json
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "tools/liuqin/audio_boot_capture.py"
SPEC = importlib.util.spec_from_file_location("audio_boot_capture_fixture", SOURCE)
capture = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = capture
SPEC.loader.exec_module(capture)

OLD = "2308d0d3-d350-45fd-80c9-2a40b484a4bc"
NEW = "11111111-2222-4333-8444-555555555555"
ROW = capture.SERIAL + "\tdevice usb:6-1 product:liuqin model:23046RP50C device:liuqin transport_id:16\n"


def frame(text):
    raw = text.encode()
    return f"{len(raw):04x}".encode() + raw


def live_identity(root=False, boot=NEW, completed="1"):
    return (f"uid={0 if root else 2000}({'root' if root else 'shell'})\n"
            f"device=liuqin\nslot=_a\nboot={completed}\n100.0 200.0\n{boot}\n").encode()


def plan(base, runtime=None):
    return {
        "serial": capture.SERIAL, "product": "liuqin", "slot": "_a", "candidate": "v58",
        "baseline_boot_id": OLD, "collector": str(SOURCE), "collector_sha256": capture.digest(SOURCE),
        "runtime_dir": str(runtime or base / "runtime"), "capture_dir": str(base / "capture"),
        "snapshot_seconds": 60, "command_deadline_seconds": 8, "root_return_deadline_seconds": 20,
        "max_wait_seconds": 900, "max_record_seconds": 600, "max_output_bytes": 512 * 1024 * 1024,
        "user_reboots": True, "root_adbd_authorized": True,
        "no_reconnect_retry_flash_mixer_playback": True, "stop_on_user_sound_report": True,
    }


class FramesAndIdentityTests(unittest.TestCase):
    def test_fragmented_subscription_and_multiple_packets(self):
        parser = capture.TrackFrames()
        message = b"OKAY" + frame(ROW) + frame("") + frame(ROW.replace(":16", ":17"))
        result = []
        for byte in message:
            result += parser.feed(bytes([byte]))
        self.assertEqual(result, [ROW, "", ROW.replace(":16", ":17")])
        self.assertFalse(parser.buffer)

    def test_rejected_subscription_is_not_reconnected(self):
        with self.assertRaises(capture.CaptureError):
            capture.TrackFrames().feed(b"FAIL0010not supported")

    def test_invalid_frame_length_is_rejected(self):
        with self.assertRaises(capture.CaptureError):
            capture.TrackFrames().feed(b"OKAYnope")

    def test_other_device_never_selects_a_target(self):
        self.assertIsNone(capture.target_transport(ROW.replace(capture.SERIAL, "other")))

    def test_exact_usb_target_returns_full_transport_id(self):
        self.assertEqual(capture.target_transport(ROW), "16")

    def test_duplicate_serial_is_rejected(self):
        with self.assertRaises(capture.CaptureError):
            capture.target_transport(ROW + ROW)

    def test_wrong_product_is_rejected(self):
        with self.assertRaises(capture.CaptureError):
            capture.target_transport(ROW.replace("product:liuqin", "product:pipa"))

    def test_tcp_transport_is_rejected(self):
        with self.assertRaises(capture.CaptureError):
            capture.target_transport(ROW.replace("usb:6-1 ", ""))

    def test_absent_or_offline_is_an_event_not_an_adb_retry(self):
        self.assertIsNone(capture.target_transport(""))
        self.assertIsNone(capture.target_transport(capture.SERIAL + "\toffline transport_id:16\n"))

    def test_initial_identity_does_not_require_boot_completed(self):
        value = capture.identity(live_identity(completed=""))
        self.assertEqual(value["boot_id"], NEW)
        self.assertFalse(value["root"])

    def test_wrong_slot_is_rejected(self):
        with self.assertRaises(capture.CaptureError):
            capture.identity(live_identity().replace(b"slot=_a", b"slot=_b"))

    def test_duplicate_boot_id_is_rejected(self):
        with self.assertRaises(capture.CaptureError):
            capture.identity(live_identity() + (NEW + "\n").encode())

    def test_root_failure_extra_output_and_nonzero_are_rejected(self):
        for stdout, stderr, status in ((b"cannot run as root", b"", 0),
                                       (b"restarting adbd as root", b"USB error", 0),
                                       (b"restarting adbd as root", b"", 1)):
            with self.subTest(stdout=stdout, stderr=stderr, status=status):
                with self.assertRaises(capture.CaptureError):
                    capture.root_response(stdout, stderr, status)

    def test_known_root_replies_are_accepted(self):
        self.assertEqual(capture.root_response(b"restarting adbd as root\n", b"", 0), "restart")
        self.assertEqual(capture.root_response(b"adbd is already running as root\n", b"", 0), "already")


class StateTests(unittest.TestCase):
    def start(self, root=False):
        state = capture.State(OLD)
        self.assertEqual(state.transport_event("16"), [])
        self.assertEqual(state.transport_event(None), [])
        self.assertEqual(state.transport_event("17"), ["start_pre_root_logs", "read_identity"])
        actions = state.initial_identity(capture.identity(live_identity(root=root)))
        return state, actions

    def test_armed_current_boot_sends_no_device_commands(self):
        state = capture.State(OLD)
        for _ in range(3):
            self.assertEqual(state.transport_event("16"), [])
        self.assertEqual(state.root_calls, 0)
        self.assertEqual(state.phase, "armed")

    def test_root_return_after_reply_immediately_opens_logs_then_identity(self):
        state, actions = self.start()
        self.assertEqual(actions, ["request_authorized_root"])
        self.assertEqual(state.root_completed("restart"), ["close_pre_root_logs"])
        self.assertEqual(state.transport_event(None), [])
        self.assertEqual(state.transport_event("18"), ["start_post_root_logs", "verify_root_identity"])
        self.assertEqual(state.verified_root(capture.identity(live_identity(root=True))), ["read_initial_stacks", "read_boot_dmesg"])
        self.assertEqual(state.phase, "recording")
        self.assertEqual(state.root_calls, 1)

    def test_root_return_before_reply_is_not_lost(self):
        state, _ = self.start()
        state.transport_event(None)
        state.transport_event("18")
        self.assertEqual(state.root_completed("restart"),
                         ["close_pre_root_logs", "start_post_root_logs", "verify_root_identity"])

    def test_no_absence_frame_but_changed_root_transport_is_accepted(self):
        state, _ = self.start()
        state.root_completed("restart")
        self.assertEqual(state.transport_event("18"), ["start_post_root_logs", "verify_root_identity"])

    def test_already_root_keeps_original_stream_without_root_call(self):
        state, actions = self.start(root=True)
        self.assertEqual(actions, ["read_initial_stacks", "read_boot_dmesg"])
        self.assertEqual(state.root_calls, 0)
        self.assertEqual(state.phase, "recording")

    def test_adbd_already_root_reply_does_not_drop_logs(self):
        state, _ = self.start()
        self.assertEqual(state.root_completed("already"), ["verify_root_identity"])
        self.assertEqual(state.verified_root(capture.identity(live_identity(root=True))), ["read_initial_stacks", "read_boot_dmesg"])

    def test_reconnect_to_old_boot_stops_before_root(self):
        state = capture.State(OLD)
        state.transport_event(None)
        state.transport_event("16")
        with self.assertRaises(capture.CaptureError):
            state.initial_identity(capture.identity(live_identity(boot=OLD)))
        self.assertEqual(state.root_calls, 0)

    def test_unexpected_recording_disconnect_stops(self):
        state, _ = self.start(root=True)
        with self.assertRaises(capture.CaptureError):
            state.transport_event(None)

    def test_wrong_postroot_boot_or_uid_stops(self):
        for value in (capture.identity(live_identity(root=True, boot=OLD)), capture.identity(live_identity(root=False))):
            state, _ = self.start()
            state.root_completed("restart")
            state.transport_event("18")
            with self.assertRaises(capture.CaptureError):
                state.verified_root(value)

    def test_snapshot_ticks_skip_overlap_and_do_not_queue_retry(self):
        state, _ = self.start(root=True)
        self.assertEqual(state.snapshot_request(), ["read_scheduled_stacks"])
        self.assertEqual(state.snapshot_request(), [])
        state.snapshot_busy = False
        self.assertEqual(state.snapshot_request(), ["read_scheduled_stacks"])

    def test_stop_before_adb_disallows_future_commands(self):
        state = capture.State(OLD)
        state.stop()
        self.assertEqual(state.transport_event("17"), [])
        self.assertEqual(state.snapshot_request(), [])

    def test_stop_during_root_return_disallows_postroot_launch(self):
        state, _ = self.start()
        state.stop()
        self.assertEqual(state.transport_event("18"), [])

    def test_unexpected_root_replay_completion_rejected(self):
        state, _ = self.start()
        state.root_completed("restart")
        with self.assertRaises(capture.CaptureError):
            state.root_completed("restart")


class PlanAndDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="audio-boot-plan-test-", dir="/tmp/opencode")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.plan = plan(self.base, runtime=self.base)
        self.file = self.base / "plan.json"

    def write(self):
        self.file.write_text(json.dumps(self.plan))

    def test_literal_plan_passes(self):
        self.write()
        self.assertEqual(capture.load_plan(self.file)[2], self.plan)

    def test_extra_target_or_mutation_field_rejected(self):
        self.plan["reboot_allowed"] = True
        self.write()
        with self.assertRaises(capture.CaptureError):
            capture.load_plan(self.file)

    def test_changed_collector_hash_rejected(self):
        self.plan["collector_sha256"] = "0" * 64
        self.write()
        with self.assertRaises(capture.CaptureError):
            capture.load_plan(self.file)

    def test_symlink_plan_rejected(self):
        target = self.base / "actual.json"
        target.write_text(json.dumps(self.plan))
        self.file.symlink_to(target)
        with self.assertRaises(capture.CaptureError):
            capture.load_plan(self.file)

    def test_disallowed_bound_change_rejected(self):
        self.plan["command_deadline_seconds"] = 0
        self.write()
        with self.assertRaises(capture.CaptureError):
            capture.load_plan(self.file)

    def test_root_return_deadline_stops_not_retries(self):
        supervisor = capture.Supervisor(self.file, self.plan)
        self.addCleanup(supervisor.cleanup)
        supervisor.state.phase = "root_wait"
        supervisor.root_wait_deadline = 5
        with patch.object(capture.time, "monotonic", return_value=6):
            with self.assertRaises(capture.CaptureError):
                supervisor.deadlines()

    def test_no_device_mutation_or_samples_in_read_scripts(self):
        for text in (capture.IDENTITY, capture.STACKS):
            for forbidden in ("tinymix", "tinyplay", "tinycap", "/dev/snd/pcm", "stop audioserver", "reboot", "setprop", "logcat -c"):
                self.assertNotIn(forbidden, text)


class ActualSupervisorTests(unittest.TestCase):
    """Real selector/pipes/pidfds/Unix control, with allowlisted host helpers."""
    def fixture(self, root_failure=False, root_initial=False):
        tmp = tempfile.TemporaryDirectory(prefix="audio-boot-event-test-", dir="/tmp/opencode")
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        active = plan(base)
        planfile = base / "plan.json"
        planfile.write_text(json.dumps(active))
        receiver, sender = socket.socketpair()
        self.addCleanup(sender.close)
        ready_r, ready_w = os.pipe()
        self.addCleanup(os.close, ready_r)
        seen_initial = threading.Event()
        stop_delivered = threading.Event()
        issues = []
        commands = []
        actual_popen = subprocess.Popen

        def fake_adb(command, **kwargs):
            commands.append(command)
            self.assertEqual(command[:3], ["adb", "-s", capture.SERIAL])
            args = command[3:]
            if args == capture.LOGCAT:
                body = "import os,signal; os.write(1,b'fixture-log-record\\n'); signal.pause()"
            elif args == ["root"]:
                body = "import os; os.write(1,b'%s'); raise SystemExit(%d)" % (
                    "cannot root\\n" if root_failure else "restarting adbd as root\\n", 1 if root_failure else 0)
                if not root_failure:
                    sender.sendall(frame("") + frame(ROW.replace(":16", ":18")))
            elif args == ["shell", capture.IDENTITY]:
                is_post = len([c for c in commands if c[3:] == ["shell", capture.IDENTITY]]) > 1
                raw = live_identity(root=root_initial or is_post)
                body = "import os; os.write(1," + repr(raw) + ")"
            elif args == ["shell", capture.STACKS]:
                body = "import os; os.write(1," + repr(live_identity(root=True) + b"process=1000 name=fixture\nthread=/proc/1000/task/1000\nfixture-wait-stack\nsnapshot-end\n") + ")"
                seen_initial.set()
            elif args == ["exec-out", "dmesg"]:
                body = "import os; os.write(1,b'fixture-kernel-record\\n')"
            else:
                raise AssertionError("unapproved command: " + repr(command))
            return actual_popen([sys.executable, "-c", body], **kwargs)

        def driver():
            try:
                sender.sendall(b"OKAY" + frame(ROW))
                readable, _, _ = select.select([ready_r], [], [], 5)
                if not readable:
                    raise AssertionError("fixture supervisor did not send ready event")
                event = json.loads(os.read(ready_r, 4096))
                if event["status"] != "armed":
                    raise AssertionError(event)
                sender.sendall(frame("") + frame(ROW.replace(":16", ":17")))
                if root_failure:
                    return
                if not seen_initial.wait(5):
                    raise AssertionError("initial stack capture did not immediately start after root")
                result = capture.control(active, "stop")
                if result["status"] != "stopped":
                    raise AssertionError(result)
                stop_delivered.set()
            except BaseException as error:
                issues.append(error)
                sender.close()

        thread = threading.Thread(target=driver)
        thread.start()
        supervisor = capture.Supervisor(planfile, active, ready_w)
        # create_connection is replaced with a host socketpair; every Popen
        # is replaced with a small local Python helper. No ADB call can escape.
        old_term, old_int = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
        try:
            with patch.object(capture.socket, "create_connection", return_value=receiver) as connection, \
                 patch.object(capture.subprocess, "Popen", side_effect=fake_adb):
                code = supervisor.run()
            connection.assert_called_once()
        finally:
            signal.signal(signal.SIGTERM, old_term)
            signal.signal(signal.SIGINT, old_int)
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive(), "fixture control driver did not exit")
        self.assertFalse(issues, repr(issues))
        report = json.loads((base / "capture/result.json").read_text())
        return code, commands, report, stop_delivered

    def test_real_event_loop_survives_root_transition_and_stops_owned_readers(self):
        code, commands, report, stop = self.fixture()
        self.assertEqual(code, 0)
        self.assertTrue(stop.is_set())
        self.assertEqual(report["reason"], "user_sound_report_or_stop")
        self.assertEqual(sum(c[3:] == ["root"] for c in commands), 1)
        self.assertEqual(sum(c[3:] == capture.LOGCAT for c in commands), 2)
        self.assertEqual(sum(c[3:] == ["shell", capture.STACKS] for c in commands), 1)
        self.assertFalse(report["host_cleanup"])
        self.assertTrue(report["no_retry_reconnect_reboot_flash"])

    def test_real_event_loop_root_failure_stops_without_reconnect(self):
        code, commands, report, _ = self.fixture(root_failure=True)
        self.assertEqual(code, 2)
        self.assertIn("capture command failed: authorized-adbd-root", report["reason"])
        self.assertEqual(sum(c[3:] == ["root"] for c in commands), 1)
        self.assertEqual(sum(c[3:] == capture.LOGCAT for c in commands), 1)
        self.assertFalse(any(c[3:] == ["shell", capture.STACKS] for c in commands))

    def test_real_event_loop_root_boot_needs_no_adbd_restart(self):
        code, commands, report, _ = self.fixture(root_initial=True)
        self.assertEqual(code, 0)
        self.assertFalse(any(c[3:] == ["root"] for c in commands))
        self.assertEqual(sum(c[3:] == capture.LOGCAT for c in commands), 1)
        self.assertEqual(report["root_calls"], 0)


if __name__ == "__main__":
    unittest.main()
