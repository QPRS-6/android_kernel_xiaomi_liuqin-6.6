#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Event-driven, user-directed audio boot capture. Never reboot or play sound.

Subscribe to the existing local ADB server's track-devices stream, rather than
polling devices or retrying commands. Begin on the user's next USB boot. Keep
pre-root logs; immediately reopen logcat on the one expected adbd-root return
event so retained device logs cover that transition. Root, identity and stack
commands each run once, with bounded deadlines and explicit failure stops.

Periodic snapshots are requested by an external scheduler over a local Unix
socket. A user stop cancels all owned host readers, never tablet services.
"""
import argparse
from dataclasses import dataclass, field
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import signal
import socket
import subprocess
import sys
import time

SERIAL = "2e5e4cfd"
PRODUCT = "liuqin"
SLOT = "_a"
BOOT_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
ADB_PREFIX = ["adb", "-s", SERIAL]
LOGCAT = ["logcat", "-b", "main", "-b", "system", "-b", "crash", "-b", "events", "-b", "kernel", "-v", "threadtime"]
IDENTITY = r'''id
printf 'device=%s\nslot=%s\nboot=%s\n' "$(getprop ro.product.device)" "$(getprop ro.boot.slot_suffix)" "$(getprop sys.boot_completed)"
cat /proc/uptime /proc/sys/kernel/random/boot_id
'''
STACKS = r'''[ "$(id -u)" = 0 ] || exit 90
[ "$(getprop ro.product.device)" = liuqin ] || exit 91
[ "$(getprop ro.boot.slot_suffix)" = _a ] || exit 92
printf 'device=%s\nslot=%s\nboot=%s\n' "$(getprop ro.product.device)" "$(getprop ro.boot.slot_suffix)" "$(getprop sys.boot_completed)"
cat /proc/uptime /proc/sys/kernel/random/boot_id
getprop | grep -iE 'init.svc.*(audio|agm)|ro.boottime.*(audio|agm)|vendor.audio.hw.state|vendor.audio.mic.status'
for name in android.hardware.audio.service_64 vendor.qti.hardware.AGMIPC@1.0-service audioserver mediaserver; do
  for p in $(pidof "$name"); do
    echo "process=$p name=$name"
    readlink /proc/"$p"/exe
    for t in /proc/"$p"/task/*; do
      [ -d "$t" ] || continue
      echo "thread=$t"
      echo fields=comm,stat,wchan,syscall,stack
      cat "$t/comm" "$t/stat" "$t/wchan" "$t/syscall" "$t/stack"
    done
  done
done
echo snapshot-end
exit 0
'''


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_new(path, value):
    with Path(path).open("x") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


class CaptureError(ValueError):
    pass


class TrackFrames:
    """ADB smart-socket OKAY + hex-length frames, preserving fragmented input."""
    def __init__(self):
        self.buffer = bytearray()
        self.header = True

    def feed(self, data):
        self.buffer.extend(data)
        frames = []
        if self.header:
            if len(self.buffer) < 4:
                return frames
            if self.buffer[:4] != b"OKAY":
                raise CaptureError("ADB track subscription rejected; no reconnect")
            del self.buffer[:4]
            self.header = False
        while len(self.buffer) >= 4:
            prefix = bytes(self.buffer[:4])
            if not re.fullmatch(rb"[0-9a-fA-F]{4}", prefix):
                raise CaptureError("malformed ADB track frame")
            length = int(prefix, 16)
            if len(self.buffer) < 4 + length:
                break
            payload = bytes(self.buffer[4:4 + length])
            del self.buffer[:4 + length]
            frames.append(payload.decode("utf-8", "strict"))
        return frames


def target_transport(text):
    selected = []
    for line in text.splitlines():
        fields = line.split()
        if not fields or fields[0] != SERIAL:
            continue
        if len(fields) < 2:
            raise CaptureError("malformed target transport row")
        selected.append(fields)
    if len(selected) > 1:
        raise CaptureError("duplicate target serial; no target selection guess")
    if not selected or selected[0][1] != "device":
        return None
    fields = selected[0]
    metadata = {}
    for token in fields[2:]:
        if ":" in token:
            key, value = token.split(":", 1)
            if key in metadata:
                raise CaptureError("duplicate target transport metadata")
            metadata[key] = value
    if not metadata.get("usb") or metadata.get("product") != PRODUCT or metadata.get("device") != PRODUCT:
        raise CaptureError("target must be exact liuqin USB transport")
    transport = metadata.get("transport_id", "")
    if not re.fullmatch(r"[1-9][0-9]*", transport):
        raise CaptureError("unresolved target transport ID")
    return transport


def identity(raw):
    text = raw.decode("utf-8", "strict")
    values = {}
    for line in text.splitlines():
        if line.startswith(("device=", "slot=", "boot=")):
            key, value = line.split("=", 1)
            if key in values:
                raise CaptureError("duplicate live identity field")
            values[key] = value
    ids = [line for line in text.splitlines() if BOOT_ID.fullmatch(line)]
    if values.get("device") != PRODUCT or values.get("slot") != SLOT or len(ids) != 1:
        raise CaptureError("live product/slot/boot ID mismatch")
    roots = re.findall(r"\buid=([0-9]+)\(", text)
    if len(roots) != 1 or roots[0] not in ("0", "2000"):
        raise CaptureError("unresolved live adbd identity")
    return {"product": values["device"], "slot": values["slot"], "boot_completed": values.get("boot", ""),
            "boot_id": ids[0], "root": roots[0] == "0"}


def root_response(stdout, stderr, returncode):
    if returncode or stderr.strip():
        raise CaptureError("adbd root failed or uncertain")
    response = stdout.decode("utf-8", "strict").strip()
    if response == "restarting adbd as root":
        return "restart"
    if response == "adbd is already running as root":
        return "already"
    raise CaptureError("unexpected adbd root response")


@dataclass
class State:
    baseline_boot_id: str
    phase: str = "armed"
    initial_frame: bool = True
    saw_absence: bool = False
    transport: str | None = None
    last_transport: str | None = None
    boot_id: str | None = None
    root_calls: int = 0
    root_result: str | None = None
    expected_root_disconnected: bool = False
    root_return_seen: bool = False
    snapshot_busy: bool = False

    def transport_event(self, current):
        self.last_transport = current
        if self.phase in ("stopping", "stopped"):
            return []
        if self.phase == "armed":
            if current is None:
                self.saw_absence = True
            elif self.saw_absence:
                self.transport = current
                self.phase = "pre_root"
                self.initial_frame = False
                return ["start_pre_root_logs", "read_identity"]
            self.initial_frame = False
            return []
        if self.phase in ("root_request", "root_wait"):
            if current is None:
                self.expected_root_disconnected = True
            elif current != self.transport or self.expected_root_disconnected:
                self.root_return_seen = True
            if self.root_result == "restart" and self.root_return_seen and current is not None:
                self.transport = current
                self.phase = "root_verify"
                return ["start_post_root_logs", "verify_root_identity"]
            return []
        if current != self.transport:
            raise CaptureError("unexpected transport loss/change; no retry")
        return []

    def initial_identity(self, observed):
        if self.phase != "pre_root" or self.boot_id is not None:
            raise CaptureError("identity completion out of order")
        if observed["boot_id"] == self.baseline_boot_id:
            raise CaptureError("transport returned to old boot; no replay")
        self.boot_id = observed["boot_id"]
        if observed["root"]:
            self.phase = "recording"
            return ["read_initial_stacks", "read_boot_dmesg"]
        self.root_calls += 1
        if self.root_calls != 1:
            raise CaptureError("adbd root must be called once")
        self.phase = "root_request"
        return ["request_authorized_root"]

    def root_completed(self, result):
        if self.phase != "root_request" or self.root_result is not None:
            raise CaptureError("root completion out of order")
        self.root_result = result
        if result == "already":
            self.phase = "root_verify"
            return ["verify_root_identity"]
        self.phase = "root_wait"
        actions = ["close_pre_root_logs"]
        actions.extend(self.transport_event(self.last_transport))
        return actions

    def verified_root(self, observed):
        if self.phase != "root_verify" or not observed["root"] or observed["boot_id"] != self.boot_id:
            raise CaptureError("post-root identity is not same-boot root")
        self.phase = "recording"
        return ["read_initial_stacks", "read_boot_dmesg"]

    def snapshot_request(self):
        if self.phase != "recording" or self.snapshot_busy:
            return []
        self.snapshot_busy = True
        return ["read_scheduled_stacks"]

    def stream_exit_allowed(self, expected_host_stop=False):
        return expected_host_stop or self.phase in ("root_request", "root_wait", "stopping", "stopped")

    def stop(self):
        self.phase = "stopping"
        return ["stop_all_host_readers"]


def load_plan(path):
    supplied = Path(path)
    if supplied.is_symlink():
        raise CaptureError("ordinary capture plan required")
    path = supplied.resolve(strict=True)
    raw = path.read_bytes()
    plan = json.loads(raw)
    required = {"serial", "product", "slot", "candidate", "baseline_boot_id", "collector", "collector_sha256",
                "runtime_dir", "capture_dir", "snapshot_seconds", "command_deadline_seconds", "root_return_deadline_seconds",
                "max_wait_seconds", "max_record_seconds", "max_output_bytes", "user_reboots", "root_adbd_authorized",
                "no_reconnect_retry_flash_mixer_playback", "stop_on_user_sound_report"}
    if set(plan) != required:
        raise CaptureError("capture plan field scope changed")
    if (plan["serial"], plan["product"], plan["slot"], plan["candidate"]) != (SERIAL, PRODUCT, SLOT, "v58"):
        raise CaptureError("capture plan target mismatch")
    for key in ("user_reboots", "root_adbd_authorized", "no_reconnect_retry_flash_mixer_playback", "stop_on_user_sound_report"):
        if plan[key] is not True:
            raise CaptureError("capture plan authorization/stop boundary changed")
    if not BOOT_ID.fullmatch(plan["baseline_boot_id"]):
        raise CaptureError("baseline boot ID malformed")
    collector = Path(plan["collector"])
    if collector.resolve() != Path(__file__).resolve() or digest(collector) != plan["collector_sha256"]:
        raise CaptureError("tested capture collector changed")
    runtime = Path(plan["runtime_dir"])
    capture = Path(plan["capture_dir"])
    if runtime.parent != Path("/tmp/opencode") or not runtime.name.startswith("audio-boot-") or runtime.is_symlink():
        raise CaptureError("owned runtime directory invalid")
    if not capture.is_absolute() or capture.is_symlink():
        raise CaptureError("absolute ordinary capture directory required")
    if capture.exists():
        # A stopped/running plan is still readable by the local stop/tick CLI.
        if not capture.is_dir() or capture.is_symlink() or not (capture / "started.json").is_file():
            raise CaptureError("fresh or owned capture directory required")
    if (plan["snapshot_seconds"] != 60 or plan["command_deadline_seconds"] != 8 or
            plan["root_return_deadline_seconds"] != 20 or plan["max_wait_seconds"] != 900 or
            plan["max_record_seconds"] != 600 or plan["max_output_bytes"] != 512 * 1024 * 1024):
        raise CaptureError("validated recording/deadline bounds changed")
    return path, raw, plan


@dataclass
class Job:
    sequence: int
    role: str
    command: list
    process: subprocess.Popen
    stdout_path: Path
    stderr_path: Path
    stdout_file: object
    stderr_file: object
    deadline: float | None
    pidfd: int
    buffers_open: set = field(default_factory=lambda: {"stdout", "stderr"})
    exited: bool = False
    returncode: int | None = None
    expected_host_stop: bool = False
    data_bytes: int = 0


class Supervisor:
    def __init__(self, path, plan, ready_fd=None):
        self.path = path
        self.plan = plan
        self.capture = Path(plan["capture_dir"])
        self.runtime = Path(plan["runtime_dir"])
        self.selector = selectors.DefaultSelector()
        self.state = State(plan["baseline_boot_id"])
        self.jobs = {}
        self.sequence = 0
        self.bytes_written = 0
        self.started = time.monotonic()
        self.recording_started = None
        self.root_wait_deadline = None
        self.done = False
        self.reason = None
        self.ready_fd = ready_fd
        self.capture_created = False
        self.subscription_accepted = False
        self.track_ack_deadline = None
        self.track = None
        self.control = None
        self.frames = TrackFrames()
        self.events = None
        self.commands = []
        self.completed = []
        self.stop_signal = False
        self.wake_r, self.wake_w = socket.socketpair()
        self.wake_r.setblocking(False)
        self.selector.register(self.wake_r, selectors.EVENT_READ, ("wake", None))

    def event(self, kind, **fields):
        self.events.write(json.dumps({"at": now(), "monotonic": time.monotonic(), "event": kind, **fields}, ensure_ascii=False) + "\n")
        self.events.flush()

    def signal_stop(self, signum, frame):
        self.stop_signal = True
        try:
            self.wake_w.send(b"s")
        except OSError:
            pass

    def setup(self):
        if self.capture.exists() or self.runtime.exists():
            raise CaptureError("arm is single-use; runtime/capture already exists")
        self.capture.mkdir(parents=True, mode=0o700)
        self.capture_created = True
        self.runtime.mkdir(mode=0o700)
        self.events = (self.capture / "events.jsonl").open("x")
        write_new(self.capture / "started.json", {"at": now(), "supervisor_pid": os.getpid(), "plan": str(self.path),
            "plan_sha256": digest(self.path), "collector_sha256": digest(__file__), "device_commands_before_new_boot": False})
        self.control = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.control.bind(str(self.runtime / "control.sock"))
        os.chmod(self.runtime / "control.sock", 0o600)
        self.control.listen(4)
        self.control.setblocking(False)
        self.selector.register(self.control, selectors.EVENT_READ, ("control", None))
        # No adb start-server or device query: this is one subscription to the
        # existing local server. EOF/rejection stops, never reconnects.
        self.track = socket.create_connection(("127.0.0.1", 5037), timeout=3)
        request = b"host:track-devices-l"
        self.track.sendall(f"{len(request):04x}".encode() + request)
        self.track_ack_deadline = time.monotonic() + 3
        self.track.setblocking(False)
        self.selector.register(self.track, selectors.EVENT_READ, ("track", None))
        signal.signal(signal.SIGTERM, self.signal_stop)
        signal.signal(signal.SIGINT, self.signal_stop)
        self.event("subscribing", baseline_boot_id=self.state.baseline_boot_id)

    def accepted(self, current):
        if self.subscription_accepted:
            return
        self.subscription_accepted = True
        self.track_ack_deadline = None
        record = {"status": "armed", "at": now(), "capture_dir": str(self.capture),
                  "control_socket": str(self.runtime / "control.sock"), "native_adb_track_subscription": True,
                  "waiting_for_user_next_boot": True, "no_device_commands_sent": True,
                  "current_transport": current}
        self.event("armed", **{k: v for k, v in record.items() if k != "at"})
        write_new(self.capture / "armed.json", record)
        encoded = (json.dumps(record) + "\n").encode()
        if self.ready_fd is not None:
            os.write(self.ready_fd, encoded)
            os.close(self.ready_fd)
            self.ready_fd = None
        print(encoded.decode().strip(), flush=True)

    def launch(self, role, args, streaming=False):
        if self.done or self.state.phase in ("stopping", "stopped"):
            return
        command = ADB_PREFIX + args
        self.sequence += 1
        name = f"{self.sequence:03d}-{role}"
        stdout_path, stderr_path = self.capture / (name + ".stdout"), self.capture / (name + ".stderr")
        out, err = stdout_path.open("xb"), stderr_path.open("xb")
        process = None
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                       start_new_session=True)
            pidfd = os.pidfd_open(process.pid)
        except BaseException:
            if process is not None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=2)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=2)
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        pass
            out.close()
            err.close()
            raise
        job = Job(self.sequence, role, command, process, stdout_path, stderr_path, out, err,
                  None if streaming else time.monotonic() + self.plan["command_deadline_seconds"], pidfd)
        self.jobs[job.sequence] = job
        for key, pipe in (("stdout", process.stdout), ("stderr", process.stderr)):
            os.set_blocking(pipe.fileno(), False)
            self.selector.register(pipe, selectors.EVENT_READ, ("pipe", (job.sequence, key)))
        self.selector.register(pidfd, selectors.EVENT_READ, ("exit", job.sequence))
        row = {"sequence": job.sequence, "role": role, "command": command, "pid": process.pid, "issued_at": now()}
        self.commands.append(row)
        self.event("command_started", **row)

    def apply(self, actions):
        for action in actions:
            if self.done:
                return
            self.event("action", name=action, phase=self.state.phase)
            if action == "start_pre_root_logs":
                self.launch("pre-root-logcat", LOGCAT, streaming=True)
            elif action == "read_identity":
                self.launch("initial-identity", ["shell", IDENTITY])
            elif action == "request_authorized_root":
                self.launch("authorized-adbd-root", ["root"])
            elif action == "close_pre_root_logs":
                for job in self.jobs.values():
                    if job.role == "pre-root-logcat" and not job.exited:
                        job.expected_host_stop = True
                        try:
                            os.killpg(job.process.pid, signal.SIGTERM)
                        except ProcessLookupError:
                            # Root can close the old reader before its pidfd
                            # event is dispatched. Preserve its pending EOF.
                            pass
            elif action == "start_post_root_logs":
                self.launch("post-root-logcat", LOGCAT, streaming=True)
            elif action == "verify_root_identity":
                self.root_wait_deadline = None
                self.launch("post-root-identity", ["shell", IDENTITY])
            elif action == "read_initial_stacks":
                self.recording_started = self.recording_started or time.monotonic()
                if not self.state.snapshot_busy:
                    self.state.snapshot_busy = True
                    self.launch("initial-wait-stacks", ["shell", STACKS])
            elif action == "read_scheduled_stacks":
                self.launch("wait-stacks", ["shell", STACKS])
            elif action == "read_boot_dmesg":
                self.launch("boot-dmesg", ["exec-out", "dmesg"])
            elif action == "stop_all_host_readers":
                self.stop("requested")
            else:
                raise CaptureError("unapproved capture action")

    def pipe(self, sequence, key):
        job = self.jobs[sequence]
        pipe = getattr(job.process, key)
        try:
            data = os.read(pipe.fileno(), 65536)
        except BlockingIOError:
            return
        if data:
            room = self.plan["max_output_bytes"] - self.bytes_written
            if room < len(data):
                if room > 0:
                    getattr(job, key + "_file").write(data[:room])
                    self.bytes_written += room
                raise CaptureError("host output budget reached; recording stopped, no deletion")
            getattr(job, key + "_file").write(data)
            self.bytes_written += len(data)
            job.data_bytes += len(data)
        else:
            self.selector.unregister(pipe)
            pipe.close()
            getattr(job, key + "_file").close()
            job.buffers_open.discard(key)
            self.maybe_complete(job)

    def process_exit(self, sequence):
        job = self.jobs[sequence]
        self.selector.unregister(job.pidfd)
        os.close(job.pidfd)
        job.pidfd = -1
        job.returncode = job.process.wait()
        job.exited = True
        self.maybe_complete(job)

    def maybe_complete(self, job):
        if not job.exited or job.buffers_open:
            return
        self.jobs.pop(job.sequence)
        row = {"sequence": job.sequence, "role": job.role, "returncode": job.returncode, "completed_at": now(),
               "stdout": {"path": str(job.stdout_path), "bytes": job.stdout_path.stat().st_size, "sha256": digest(job.stdout_path)},
               "stderr": {"path": str(job.stderr_path), "bytes": job.stderr_path.stat().st_size, "sha256": digest(job.stderr_path)}}
        self.completed.append(row)
        self.event("command_completed", **row)
        if self.done:
            return
        if job.role.endswith("logcat"):
            expected_root_exit = (job.role == "pre-root-logcat" and self.state.root_calls == 1 and
                                  self.state.root_result == "restart")
            if not self.state.stream_exit_allowed(job.expected_host_stop or expected_root_exit):
                raise CaptureError("logcat ended unexpectedly; no restart/retry")
            return
        if job.returncode:
            raise CaptureError("capture command failed: " + job.role)
        if job.role in ("initial-identity", "post-root-identity", "authorized-adbd-root"):
            if job.stdout_path.stat().st_size > 65536 or job.stderr_path.stat().st_size > 65536:
                raise CaptureError("identity/root output exceeds bound")
            raw = job.stdout_path.read_bytes()
            if job.role == "initial-identity":
                observed = identity(raw)
                self.event("identity", **observed)
                self.apply(self.state.initial_identity(observed))
            elif job.role == "post-root-identity":
                observed = identity(raw)
                self.event("root_identity", **observed)
                self.apply(self.state.verified_root(observed))
            else:
                result = root_response(raw, job.stderr_path.read_bytes(), job.returncode)
                self.event("authorized_root_complete", result=result)
                self.root_wait_deadline = time.monotonic() + self.plan["root_return_deadline_seconds"]
                self.apply(self.state.root_completed(result))
        elif job.role.endswith("wait-stacks"):
            self.state.snapshot_busy = False
            raw = job.stdout_path.read_bytes()
            if (not raw.endswith(b"snapshot-end\n") or self.state.boot_id.encode() not in raw or
                    b"device=liuqin\nslot=_a\n" not in raw):
                raise CaptureError("stack snapshot incomplete or boot identity changed")

    def local_control(self):
        conn, _ = self.control.accept()
        with conn:
            conn.settimeout(0.5)
            raw = bytearray()
            while b"\n" not in raw and len(raw) < 256:
                part = conn.recv(256 - len(raw))
                if not part:
                    break
                raw.extend(part)
            request = json.loads(bytes(raw))
            if request == {"op": "stop"}:
                self.event("user_stop")
                self.stop("user_sound_report_or_stop")
                response = {"status": "stopped", "new_device_commands_allowed": False}
            elif request == {"op": "snapshot"}:
                actions = self.state.snapshot_request()
                self.apply(actions)
                response = {"status": "snapshot_started" if actions else "no_op", "phase": self.state.phase}
            elif request == {"op": "status"}:
                # Local preparation/witness only; not a device/progress poll.
                response = {"status": "ready" if self.subscription_accepted else "subscribing",
                            "phase": self.state.phase, "device_commands": len(self.commands)}
            else:
                raise CaptureError("local control operation not allowlisted")
            conn.sendall((json.dumps(response) + "\n").encode())

    def stop(self, reason):
        if self.done:
            return
        self.done = True
        self.reason = reason
        self.state.stop()
        self.event("stopping", reason=reason, no_retry=True)
        # Only PIDs created by launch are signalled; no tablet-service kill.
        for job in list(self.jobs.values()):
            if not job.exited:
                job.expected_host_stop = True
                try:
                    os.killpg(job.process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass

    def deadlines(self):
        instant = time.monotonic()
        if self.track_ack_deadline and instant > self.track_ack_deadline:
            raise CaptureError("ADB event subscription acceptance deadline; no retry")
        if self.state.phase == "armed" and instant - self.started > self.plan["max_wait_seconds"]:
            raise CaptureError("user boot/ADB event wait deadline; no retry")
        if self.recording_started and instant - self.recording_started > self.plan["max_record_seconds"]:
            raise CaptureError("recording safety duration reached")
        if self.root_wait_deadline and instant > self.root_wait_deadline:
            raise CaptureError("expected adbd-root return deadline; no retry")
        for job in self.jobs.values():
            if job.deadline and instant > job.deadline:
                raise CaptureError("command deadline reached: " + job.role)

    def cleanup(self):
        cleanup = []
        for job in list(self.jobs.values()):
            if not job.exited:
                try:
                    job.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    # Host-owned read process only. No repeated ADB operation.
                    try:
                        os.killpg(job.process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    try:
                        job.process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        cleanup.append({"role": job.role, "host_cleanup": "incomplete"})
            for key in tuple(job.buffers_open):
                pipe = getattr(job.process, key)
                while True:
                    try:
                        raw = os.read(pipe.fileno(), 65536)
                    except BlockingIOError:
                        break
                    if not raw:
                        break
                    room = self.plan["max_output_bytes"] - self.bytes_written
                    if room <= 0:
                        break
                    saved = raw[:room]
                    getattr(job, key + "_file").write(saved)
                    self.bytes_written += len(saved)
                pipe.close()
                getattr(job, key + "_file").close()
            if job.pidfd >= 0:
                os.close(job.pidfd)
            self.completed.append({"sequence": job.sequence, "role": job.role,
                "returncode": job.process.returncode, "stopped_by_host_supervisor": True,
                "stdout": {"path": str(job.stdout_path), "bytes": job.stdout_path.stat().st_size, "sha256": digest(job.stdout_path)},
                "stderr": {"path": str(job.stderr_path), "bytes": job.stderr_path.stat().st_size, "sha256": digest(job.stderr_path)}})
        self.jobs.clear()
        self.state.phase = "stopped"
        if self.events:
            self.event("stopped", reason=self.reason, cleanup=cleanup)
        if self.capture_created and not (self.capture / "result.json").exists():
            write_new(self.capture / "result.json", {"status": "stopped", "reason": self.reason, "at": now(),
                "boot_id": self.state.boot_id, "root_calls": self.state.root_calls, "commands": self.commands,
                "completed": self.completed, "host_cleanup": cleanup, "no_retry_reconnect_reboot_flash": True,
                "agent_playback_mixer_or_recording_samples": False})
        if self.ready_fd is not None:
            try:
                os.write(self.ready_fd, (json.dumps({"status": "stopped", "reason": self.reason}) + "\n").encode())
            except OSError:
                pass
            os.close(self.ready_fd)
            self.ready_fd = None
        for item in (self.track, self.control, self.wake_r, self.wake_w):
            if item:
                item.close()
        self.selector.close()
        if self.events:
            self.events.close()

    def run(self):
        try:
            self.setup()
            while not self.done:
                # Readiness/EOF notifications, not device polling. The timeout
                # only enforces owned command and safety deadlines.
                limits = [self.started + self.plan["max_wait_seconds"]] if self.state.phase == "armed" else []
                if self.recording_started:
                    limits.append(self.recording_started + self.plan["max_record_seconds"])
                if self.root_wait_deadline:
                    limits.append(self.root_wait_deadline)
                if self.track_ack_deadline:
                    limits.append(self.track_ack_deadline)
                limits.extend(job.deadline for job in self.jobs.values() if job.deadline)
                timeout = max(0, min(limits) - time.monotonic()) if limits else None
                ready = self.selector.select(timeout)
                # Stop signals/control are dispatched ahead of log floods.
                ready.sort(key=lambda item: 0 if item[0].data[0] in ("wake", "control") else 1)
                for key, _ in ready:
                    if self.done:
                        break
                    kind, data = key.data
                    if kind == "wake":
                        self.wake_r.recv(64)
                        if self.stop_signal:
                            self.stop("host_stop_signal")
                    elif kind == "control":
                        self.local_control()
                    elif kind == "track":
                        raw = self.track.recv(65536)
                        if not raw:
                            raise CaptureError("ADB event subscription ended; no reconnect")
                        for frame in self.frames.feed(raw):
                            current = target_transport(frame)
                            self.accepted(current)
                            self.event("transport_event", transport_id=current)
                            self.apply(self.state.transport_event(current))
                    elif kind == "pipe":
                        self.pipe(*data)
                    elif kind == "exit":
                        self.process_exit(data)
                if not self.done:
                    self.deadlines()
        except BaseException as error:
            if self.events:
                self.stop("error: " + repr(error))
            else:
                self.reason = "setup_error: " + repr(error)
            print("STOP (no retry/reconnect/device reset): " + repr(error), file=sys.stderr, flush=True)
        finally:
            self.cleanup()
        print(json.dumps({"status": "stopped", "reason": self.reason, "capture_dir": str(self.capture)}), flush=True)
        return 0 if self.reason in ("user_sound_report_or_stop", "host_stop_signal") else 2


def control(plan, operation):
    root = Path(plan["capture_dir"])
    if (root / "result.json").is_file():
        return {"status": "already_stopped", "device_commands_sent": False}
    endpoint = Path(plan["runtime_dir"]) / "control.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(3)
        conn.connect(str(endpoint))
        conn.sendall((json.dumps({"op": operation}) + "\n").encode())
        raw = bytearray()
        while b"\n" not in raw and len(raw) < 4096:
            part = conn.recv(4096 - len(raw))
            if not part:
                break
            raw.extend(part)
    return json.loads(bytes(raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--ready-fd", type=int, help="owned launcher pipe; only for --arm")
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--arm", action="store_true")
    operation.add_argument("--snapshot", action="store_true")
    operation.add_argument("--stop", action="store_true")
    operation.add_argument("--status", action="store_true")
    args = parser.parse_args()
    path, _, plan = load_plan(args.plan)
    if args.arm:
        return Supervisor(path, plan, args.ready_fd).run()
    if args.ready_fd is not None:
        raise CaptureError("launcher readiness pipe is arm-only")
    reply = control(plan, "stop" if args.stop else "snapshot" if args.snapshot else "status")
    if not args.snapshot:
        print(json.dumps(reply, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
