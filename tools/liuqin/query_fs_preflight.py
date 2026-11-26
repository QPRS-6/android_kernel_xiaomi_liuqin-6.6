#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Fixed read-only protected-view evidence before the approved #176 fs trial.

No fs release, key read, mount, HAL call, protected vendor property/firmware
reread or arbitrary command argument. Existing prompt and identity are required.
"""
import argparse
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import termios
import time

import query_qseecom_registry as registry

framing, series = registry.framing, registry.series
EXPECTED_BUILD = 176
MAX_SECONDS = 150
PER_SECTION_SECONDS = 20
QUERY_LOCK = registry.QUERY_LOCK
QUERIES = (
    ("fs_enforcing", "id && getenforce"),
    ("fs_mount_views", "printf 'FS_VIEW=shell\\n' && cat /proc/self/mountinfo && "
     "printf 'FS_VIEW=init\\n' && cat /proc/1/mountinfo"),
    ("fs_protected_fstab", "sha256sum /vendor/etc/fstab.qcom && wc -c /vendor/etc/fstab.qcom && cat /vendor/etc/fstab.qcom"),
    ("fs_protected_wrapper", "sha256sum /dev/liuqin-module-handoff/init.rc && "
     "wc -c /dev/liuqin-module-handoff/init.rc && cat /dev/liuqin-module-handoff/init.rc"),
    ("fs_view_labels", "ls -ldZ /vendor /vendor_dlkm /vendor_dlkm/lib/modules /dev/liuqin-module-handoff && "
     "ls -lZ /vendor/etc/fstab.qcom /dev/liuqin-module-handoff/init.rc"),
)


def remaining(deadline, seconds):
    value = min(seconds, deadline - time.monotonic())
    if value <= 0:
        raise TimeoutError("fixed fs-preflight deadline expired")
    return value


def other_readers(node):
    found = registry.other_readers(node)
    for process in Path("/proc").glob("[0-9]*"):
        if int(process.name) == os.getpid():
            continue
        try:
            args = (process / "cmdline").read_bytes().split(b"\0")
            if args and Path(os.fsdecode(args[0])).name.startswith("python") and any(
                    Path(os.fsdecode(arg)).name in {"query_fs_preflight.py", "run-frozen-fs-preflight.py"}
                    for arg in args[1:] if arg):
                found.append({"pid": int(process.name), "fs_preflight_process": True})
        except OSError:
            pass
    return found


def publish(output):
    uid, gid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
    if os.geteuid() != 0 or not uid.isdigit() or not gid.isdigit() or int(uid) == 0:
        return
    for name in ("session.log", "query.json", *(name + ".txt" for name, _ in QUERIES)):
        path = output / name
        if not path.exists():
            continue
        if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("nonordinary owned fs-preflight output")
        path.chmod(0o600)
        os.chown(path, int(uid), int(gid), follow_symlinks=False)
    output.chmod(0o700)
    os.chown(output, int(uid), int(gid), follow_symlinks=False)


def run(output):
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = bytearray()
    report = {"started_at": series.timestamp(), "expected_build": EXPECTED_BUILD,
              "status": "not_opened", "host_euid": os.geteuid(), "bytes_sent": 0,
              "sections": {}, "section_returncodes": {}, "attempted_sections": [],
              "commands_read_only": True, "privilege_escalation": False,
              "total_seconds_limit": MAX_SECONDS, "byte_limit": framing.MAX_BYTES,
              "fs_release_performed": False, "mount_or_service_change": False,
              "keys_or_vendor_protected_properties_or_firmware_read": False, "no_retry": True}
    deadline = time.monotonic() + MAX_SECONDS
    fd, original = None, None
    locks = ExitStack()
    try:
        for address in (QUERY_LOCK, series.LOCK_ADDRESS):
            lock = locks.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
            lock.bind(address)
        consoles = framing.find_consoles(usb_port="6-1")
        if len(consoles) != 1:
            raise ValueError("unique approved existing console absent")
        console = consoles[0]
        instance = series.snapshot(console)
        node = Path("/dev") / console.tty
        if other_readers(node):
            raise ValueError("another reader/query/tty holder exists")
        report["console_instance"] = asdict(instance)
        fd = os.open(node, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
        original = framing.make_raw(fd)
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino, opened.st_rdev) != (
                instance.node_device, instance.node_inode, instance.node_rdev):
            raise ValueError("opened tty generation differs from verified instance")
        if series.snapshot(console) != instance or other_readers(node):
            raise ValueError("console generation/reader changed before prompt")
        framing.write_all(fd, b"\x15\n", report)
        framing.read_until(fd, framing.console_prompt, raw, remaining(deadline, 8))
        import secrets
        nonce = secrets.token_hex(8)
        guard = ("printf 'uid=%s\\n' \"$(id -u)\"\n"
                 "printf 'device=%s\\n' \"$(getprop ro.product.device)\"\n"
                 "printf 'slot=%s\\n' \"$(getprop ro.boot.slot_suffix)\"\n"
                 "printf 'kernel=%s\\n' \"$(uname -a)\"")
        if series.snapshot(console) != instance or other_readers(node):
            raise ValueError("console generation/reader changed before identity")
        framing.write_all(fd, framing.wrapped(nonce, "guard", guard), report)
        text = framing.read_until(fd, lambda value: framing.section(value, nonce, "guard") is not None,
                                  raw, remaining(deadline, 20))
        report["identity"] = framing.validate_identity(framing.section(text, nonce, "guard"), EXPECTED_BUILD)
        for name, command in QUERIES:
            remaining(deadline, PER_SECTION_SECONDS)
            if series.snapshot(console) != instance or other_readers(node):
                raise ValueError("console generation/reader changed; no next query")
            report["attempted_sections"].append(name)
            framing.write_all(fd, registry.wrapped_status(nonce, name, command), report)
            text = framing.read_until(fd, lambda value: framing.section(value, nonce, name) is not None,
                                      raw, remaining(deadline, PER_SECTION_SECONDS))
            content = framing.section(text, nonce, name)
            with (output / (name + ".txt")).open("x") as stream:
                stream.write(content + "\n")
            report["sections"][name] = name + ".txt"
            code = registry.command_status(content, nonce, name)
            report["section_returncodes"][name] = code
            if code:
                raise ValueError(f"{name} exited {code}; stop without retry or next command")
        report["status"] = "completed"
    except (OSError, ValueError, TimeoutError, termios.error, KeyboardInterrupt) as error:
        report.update(status="query_error" if fd is not None else "not_opened", error=str(error))
    finally:
        try:
            if fd is not None:
                if original is not None:
                    try:
                        framing.restore_without_echo(fd, original)
                    except (OSError, termios.error) as error:
                        report["host_tty_restore_error"] = str(error)
                os.close(fd)
        finally:
            locks.close()
        report.update(ended_at=series.timestamp(), received_bytes=len(raw),
                      session_sha256=hashlib.sha256(raw).hexdigest(), host_echo_reenabled=False)
        with (output / "session.log").open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        with (output / "query.json").open("x") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        publish(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.output)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
