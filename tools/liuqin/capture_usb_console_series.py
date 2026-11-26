#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Bounded passive liuqin console segments with concurrent USB event recording.

No writes, arbitrary commands, reboot, flash, device privilege changes, host
udev/ACL changes or USB replug are supported. An explicitly sudo-started reader
can open newly recreated target nodes without waiting for interactive ACLs.
Every open rechecks serial, port, descriptor and the USB/node generation.
"""
import argparse
from dataclasses import asdict, dataclass
import datetime
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import select
import socket
import stat
import termios
import time

from capture_usb_console import (Console, PID, SERIAL, VID, duration, event_is_target,
                                 find_consoles, make_raw, restore_without_echo, usb_identity)


MAX_BYTES = 16 * 1024 * 1024
MAX_SEGMENTS = 8
LOCK_ADDRESS = "\0liuqin-passive-console-series-" + SERIAL
DISCONNECT_ERRORS = {errno.EIO, errno.ENODEV, errno.ENOENT}
MAX_EVENTS_PER_DRAIN = 64
RETRY_OPEN_ERRORS = {errno.EACCES, errno.EPERM, errno.ENOENT, errno.ENODEV,
                     errno.EIO, errno.ESTALE, errno.ENXIO, errno.EAGAIN}
READER_NAMES = {"capture_usb_console.py", "query_usb_console.py", "capture_usb_console_series.py"}
MAX_TTY_READS_PER_WAKE = 16


class GenerationChanged(OSError):
    """A transient USB/node lifecycle change, not authorization to open it."""

    def __init__(self, message):
        super().__init__(errno.ESTALE, message)


def timestamp():
    return datetime.datetime.now().isoformat()


def record_event(log, kind, **fields):
    log.write(json.dumps({"host_timestamp": timestamp(), "host_monotonic_seconds": time.monotonic(),
                          "kind": kind, **fields}, ensure_ascii=False) + "\n")
    log.flush()


@dataclass(frozen=True)
class Instance:
    console: Console
    sysfs_device_path: str
    usb_busnum: str
    usb_devnum: str
    node_device: int
    node_inode: int
    node_rdev: int


def snapshot(console, sys_tty=Path("/sys/class/tty"), dev_root=Path("/dev")):
    if (console.serial, console.vid, console.pid) != (SERIAL, VID, PID):
        raise ValueError("unapproved console identity")
    if not re.fullmatch(r"ttyACM[0-9]+", console.tty):
        raise ValueError("invalid target tty name")
    if console not in find_consoles(sys_tty, console.usb_port):
        raise GenerationChanged("console identity changed before generation snapshot")
    node = dev_root / console.tty
    metadata = node.lstat()
    if not stat.S_ISCHR(metadata.st_mode):
        raise ValueError("target tty must be an ordinary character device, not a symlink")
    device = (sys_tty / console.tty / "device").resolve(strict=True)
    for ancestor in (device, *device.parents):
        identity = usb_identity(ancestor)
        if identity is None:
            continue
        if ancestor.name != console.usb_port or identity != {"serial": SERIAL, "idVendor": VID, "idProduct": PID}:
            raise GenerationChanged("USB generation no longer belongs to approved target")
        busnum = (ancestor / "busnum").read_text().strip()
        devnum = (ancestor / "devnum").read_text().strip()
        if not busnum.isdigit() or not devnum.isdigit() or not 1 <= int(devnum) <= 127:
            raise ValueError("invalid USB generation numbers")
        return Instance(console, str(device), busnum, devnum,
                        metadata.st_dev, metadata.st_ino, metadata.st_rdev)
    raise ValueError("missing USB generation identity")


def discover(usb_port):
    consoles = find_consoles(usb_port=usb_port)
    if len(consoles) > 1:
        raise ValueError("ambiguous approved console")
    return snapshot(consoles[0]) if consoles else None


def competing_readers(node, proc_root=Path("/proc")):
    result = []
    for process in proc_root.glob("[0-9]*"):
        if int(process.name) == os.getpid():
            continue
        try:
            argv = (process / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
            if argv and Path(os.fsdecode(argv[0])).name.startswith("python") and any(
                    Path(os.fsdecode(arg)).name in READER_NAMES for arg in argv):
                result.append({"pid": int(process.name), "reader_process": True})
                continue
        except OSError:
            pass
        try:
            for fd in (process / "fd").iterdir():
                try:
                    if os.readlink(fd) == str(node):
                        result.append({"pid": int(process.name), "fd": fd.name})
                except OSError:
                    pass
        except OSError:
            pass
    return result


def open_instance(instance, sys_tty=Path("/sys/class/tty"), dev_root=Path("/dev")):
    node = dev_root / instance.console.tty
    if competing_readers(node):
        raise ValueError("another process has the target tty open; refusing a second reader")
    if snapshot(instance.console, sys_tty, dev_root) != instance:
        raise GenerationChanged("USB or tty generation changed before open")
    fd = os.open(node, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
    original = None
    try:
        # Disable host echo immediately; do not flush the first-stage backlog.
        original = make_raw(fd)
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino, opened.st_rdev) != (
                instance.node_device, instance.node_inode, instance.node_rdev):
            raise GenerationChanged("opened tty node differs from the selected generation")
        if snapshot(instance.console, sys_tty, dev_root) != instance:
            raise GenerationChanged("USB or tty generation changed during open")
        return fd, original
    except BaseException:
        if original is not None:
            try:
                restore_without_echo(fd, original)
            except (OSError, termios.error):
                pass
        os.close(fd)
        raise


def drain_events(events, log, usb_port):
    # Bound a single drain so a flood cannot starve tty reads or the deadline.
    for _ in range(MAX_EVENTS_PER_DRAIN):
        try:
            data = events.recv(65536)
        except BlockingIOError:
            return
        except OSError as exc:
            if exc.errno == errno.ENOBUFS:
                record_event(log, "uevent_loss", error=str(exc), coverage_complete=False)
                return
            raise
        if not data:
            return
        fields = data.decode(errors="replace").split("\0")
        values = dict(field.split("=", 1) for field in fields if "=" in field)
        if event_is_target(values, usb_port):
            record_event(log, "usb_uevent", event=values)


def read_ready(fd, destination, sha, max_bytes, hangup=False):
    """One nonblocking read. A zero read without a hangup is not a disconnect."""
    if max_bytes <= 0:
        raise ValueError("read budget exhausted; do not issue a zero-length tty read")
    try:
        data = os.read(fd, min(65536, max_bytes))
    except BlockingIOError:
        return 0, "tty_hangup" if hangup else None
    except OSError as exc:
        if exc.errno in DISCONNECT_ERRORS:
            return 0, "tty_read_error:" + str(exc)
        raise
    if not data:
        return 0, "tty_hangup" if hangup else None
    destination.write(data)
    destination.flush()
    sha.update(data)
    return len(data), None


def monitor(output, usb_port, wait_seconds, capture_seconds, max_segments=4, max_bytes=MAX_BYTES):
    wait_seconds, capture_seconds = duration(wait_seconds), duration(capture_seconds)
    if type(max_segments) is not int or not 1 <= max_segments <= MAX_SEGMENTS:
        raise ValueError("invalid segment limit")
    if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BYTES:
        raise ValueError("invalid byte limit")
    report = {"status": "no_console", "started_at": timestamp(), "expected_serial": SERIAL,
              "expected_vid": VID, "expected_pid": PID, "usb_port": usb_port,
              "wait_seconds": wait_seconds, "capture_seconds": capture_seconds,
              "max_segments": max_segments, "max_bytes": max_bytes, "bytes": 0, "segments": [],
              "open_errors": [], "host_euid": os.geteuid(), "bytes_sent_to_tty": 0,
              "host_echo_reenabled": False, "boot_success_claimed": False,
              "USB_reconnect_is_not_proof_of_kernel_reboot": True,
              "USB_event_stream_coverage": "best_effort; receive losses are recorded, absence is not proof",
              "tty_open_performs_normal_CDC_line_control_not_shell_writes": True,
              "host_ACL_or_udev_changes": False, "generation_identity_verified_on_every_open": True}
    start = time.monotonic()
    wait_deadline = start + wait_seconds
    capture_deadline = None
    active = None
    closed_instance = None
    announced_errors = set()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as lock:
        try:
            lock.bind(LOCK_ADDRESS)
        except OSError as exc:
            if exc.errno == errno.EADDRINUSE:
                return {**report, "status": "another_series_reader_active", "ended_at": timestamp()}
            raise
        with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as events, \
                (output / "usb-events.jsonl").open("x") as usb_log, \
                (output / "capture-events.jsonl").open("x") as capture_log:
            events.bind((os.getpid(), 1))
            events.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
            events.setblocking(False)
            poll = select.poll()
            poll.register(events.fileno(), select.POLLIN)
            record_event(capture_log, "reader_ready", serial=SERIAL, usb_port=usb_port,
                         host_euid=os.geteuid(), maximum_total_seconds=wait_seconds + capture_seconds)

            def finish(reason):
                nonlocal active, closed_instance
                fd, original, destination, sha, segment, instance = active
                segment.update({"status": reason, "closed_at": timestamp(),
                                "closed_monotonic_seconds": time.monotonic(), "sha256": sha.hexdigest()})
                try:
                    destination.flush()
                    os.fsync(destination.fileno())
                finally:
                    try:
                        destination.close()
                    finally:
                        try:
                            poll.unregister(fd)
                        finally:
                            try:
                                if original is not None:
                                    try:
                                        restore_without_echo(fd, original)
                                    except (OSError, termios.error) as exc:
                                        segment["host_tty_restore_error"] = str(exc)
                            finally:
                                os.close(fd)
                                closed_instance = instance
                                active = None
                                report["segments"].append(segment)
                                record_event(capture_log, "segment_closed", segment=segment)

            try:
                while True:
                    now = time.monotonic()
                    deadline = capture_deadline if capture_deadline is not None else wait_deadline
                    if now >= deadline:
                        if active is not None:
                            finish("capture_timeout")
                        report["status"] = "capture_timeout" if report["segments"] else (
                            "console_open_failed" if report["open_errors"] else "no_console")
                        break
                    if report["bytes"] >= max_bytes:
                        if active is not None:
                            finish("byte_limit")
                        report["status"] = "byte_limit"
                        break
                    if active is None:
                        if len(report["segments"]) >= max_segments:
                            report["status"] = "segment_limit"
                            break
                        try:
                            instance = discover(usb_port)
                            # A hung-up node may linger in sysfs. Do not burn
                            # the segment budget reopening that same instance.
                            if instance is not None and instance != closed_instance:
                                fd, original = open_instance(instance)
                                name = f"console-{len(report['segments']) + 1:02d}.log"
                                try:
                                    destination = (output / name).open("xb")
                                except BaseException as exc:
                                    if original is not None:
                                        try:
                                            restore_without_echo(fd, original)
                                        except (OSError, termios.error):
                                            pass
                                    os.close(fd)
                                    # Output-file failures are not tty permission
                                    # races and must not cause repeated opens.
                                    raise ValueError("cannot create new segment file: " + str(exc)) from exc
                                opened = time.monotonic()
                                if capture_deadline is None:
                                    capture_deadline = opened + capture_seconds
                                segment = {"file": name, "instance": asdict(instance), "bytes": 0,
                                           "opened_at": timestamp(), "opened_monotonic_seconds": opened,
                                           "first_data_at": None, "first_data_monotonic_seconds": None,
                                           "bytes_sent_to_tty": 0, "host_echo_reenabled": False}
                                active = (fd, original, destination, hashlib.sha256(), segment, instance)
                                poll.register(fd, select.POLLIN | select.POLLHUP | select.POLLERR | select.POLLNVAL)
                                record_event(capture_log, "segment_opened", file=name, instance=asdict(instance))
                                print(f"Passive segment {name}: /dev/{instance.console.tty}, USB generation {instance.usb_devnum}", flush=True)
                        except (OSError, termios.error) as exc:
                            number = getattr(exc, "errno", exc.args[0] if exc.args else None)
                            if number not in RETRY_OPEN_ERRORS:
                                raise
                            error = str(exc)
                            if error not in announced_errors:
                                announced_errors.add(error)
                                report["open_errors"].append(error)
                                record_event(capture_log, "open_error", error=error)
                        except ValueError as exc:
                            report["status"] = "identity_or_reader_guard_failed"
                            report["error"] = str(exc)
                            record_event(capture_log, "guard_failed", error=str(exc))
                            break
                    remaining = (capture_deadline if capture_deadline is not None else wait_deadline) - time.monotonic()
                    ready = poll.poll(max(1, min(1000, int(max(0, remaining) * 1000))))
                    # Drain uevents during tty reads too, not just before open.
                    drain_events(events, usb_log, usb_port)
                    if active is None:
                        continue
                    fd, original, destination, sha, segment, instance = active
                    masks = dict(ready)
                    mask = masks.get(fd, 0)
                    if mask & select.POLLNVAL:
                        finish("invalid_fd")
                        continue
                    hangup = bool(mask & (select.POLLHUP | select.POLLERR))
                    if mask & select.POLLIN or hangup:
                        # Drain the hangup tail without starving the global
                        # deadline or concurrent USB event recording.
                        for _ in range(MAX_TTY_READS_PER_WAKE):
                            if time.monotonic() >= capture_deadline:
                                finish("capture_timeout")
                                break
                            count, reason = read_ready(fd, destination, sha, max_bytes - report["bytes"], hangup)
                            if count:
                                if segment["first_data_at"] is None:
                                    segment["first_data_at"] = timestamp()
                                    segment["first_data_monotonic_seconds"] = time.monotonic()
                                    record_event(capture_log, "first_data", file=segment["file"])
                                segment["bytes"] += count
                                report["bytes"] += count
                            if report["bytes"] >= max_bytes:
                                finish("byte_limit")
                                break
                            if reason:
                                finish(reason)
                                break
                            if not hangup or not count:
                                break
                    if active is not None:
                        try:
                            current = discover(usb_port)
                        except (OSError, ValueError):
                            current = None
                        if current != instance:
                            finish("USB_or_tty_generation_changed")
            except (OSError, ValueError, termios.error) as exc:
                report["status"] = "capture_error"
                report["error"] = str(exc)
                record_event(capture_log, "reader_error", error=str(exc))
            except KeyboardInterrupt:
                report["status"] = "interrupted"
                record_event(capture_log, "reader_interrupted")
            finally:
                if active is not None:
                    finish("reader_exception")
                drain_events(events, usb_log, usb_port)
                for log in (usb_log, capture_log):
                    log.flush()
                    os.fsync(log.fileno())
    report["ended_at"] = timestamp()
    report["elapsed_seconds"] = round(time.monotonic() - start, 3)
    return report


def publish(output):
    uid, gid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
    if os.geteuid() != 0 or not uid.isdigit() or not gid.isdigit() or int(uid) == 0:
        return
    names = ("capture.json", "usb-events.jsonl", "capture-events.jsonl",
             *(f"console-{number:02d}.log" for number in range(1, MAX_SEGMENTS + 1)))
    for name in names:
        path = output / name
        if path.is_file() and not path.is_symlink():
            path.chmod(0o600)
            os.chown(path, int(uid), int(gid), follow_symlinks=False)
    output.chmod(0o700)
    os.chown(output, int(uid), int(gid), follow_symlinks=False)


def segment_count(value):
    value = int(value)
    if not 1 <= value <= MAX_SEGMENTS:
        raise argparse.ArgumentTypeError(f"segments must be 1..{MAX_SEGMENTS}")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new private host directory; never overwritten")
    parser.add_argument("--usb-port", required=True, help="identity-verified physical target port, e.g. 6-1")
    parser.add_argument("--wait-seconds", type=duration, default=180)
    parser.add_argument("--capture-seconds", type=duration, default=180, help="total read/reconnect window after first successful open")
    parser.add_argument("--max-segments", type=segment_count, default=4)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+-[0-9]+(?:\.[0-9]+)*", args.usb_port):
        parser.error("invalid physical USB port")
    mask = os.umask(0o077)
    try:
        args.output.mkdir(parents=True, exist_ok=False)
        print(f"Bounded passive reader armed for {SERIAL} ({VID}:{PID}), no target commands", flush=True)
        try:
            report = monitor(args.output, args.usb_port, args.wait_seconds,
                             args.capture_seconds, args.max_segments)
        except (OSError, ValueError, termios.error) as exc:
            report = {"status": "capture_error", "error": str(exc), "bytes_sent_to_tty": 0,
                      "boot_success_claimed": False, "partial_segment_logs_retained": True}
        with (args.output / "capture.json").open("x") as log:
            json.dump(report, log, indent=2)
            log.write("\n")
            log.flush()
            os.fsync(log.fileno())
        publish(args.output)
        print(json.dumps(report, indent=2), flush=True)
        return 0 if report.get("bytes", 0) > 0 else 1
    finally:
        os.umask(mask)


if __name__ == "__main__":
    raise SystemExit(main())
