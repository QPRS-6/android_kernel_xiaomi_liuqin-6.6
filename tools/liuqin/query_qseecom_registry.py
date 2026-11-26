#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One authorized, bounded #176 registry/log query of an existing console.

Only list-only dumpsys, an existing logcat window and process wait metadata.
No lshal/getService, HAL business methods, protected-property retry, firmware
read, login/escalation, service write, filesystem release, reboot or flash.
"""
import argparse
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import termios
import time

import query_qseecom_contract as contract

framing = contract.framing
series = contract.series
EXPECTED_BUILD = 176
MAX_SECONDS = 150
PER_SECTION_SECONDS = 20
QUERY_LOCK = contract.QUERY_LOCK
QUERIES = (
    ("registry_tool_metadata", "ls -lZ /system/bin/dumpsys /system/bin/logcat /system/bin/timeout"),
    ("registry_thread_waits", "ps -AT -o PID,TID,PPID,USER,STAT,WCHAN,NAME,ARGS"),
    ("registry_aidl_list", "/system/bin/timeout -s TERM -k 2 8 /system/bin/dumpsys -l"),
    ("registry_startup_logs", "/system/bin/timeout -s TERM -k 2 8 /system/bin/logcat -b all -d -t 1600 -v threadtime -s "
     "hwservicemanager:I servicemanager:I ServiceManagement:I QSEECOM:E QSEEComAPI:I qseecomd:I "
     "Keymaster:I QTIKeymaster:I KeyMint:I QTIKeyMint:I keymaster:I keymint:I "
     "android.hardware.keymaster@4.1-service-qti:I android.hardware.security.keymint-service-qti:I "
     "vold:I init:W"),
)


def wrapped_status(nonce, name, command):
    status = framing.marker(nonce, name + "_STATUS")
    commands = command + "\nreadonly_registry_rc=$?\n" + f"printf '{status}=%s\\n' \"$readonly_registry_rc\""
    return framing.wrapped(nonce, name, commands)


def command_status(text, nonce, name):
    matches = re.findall(r"^" + re.escape(framing.marker(nonce, name + "_STATUS")) + r"=([0-9]+)$",
                         text.replace("\r", ""), re.M)
    if len(matches) != 1:
        raise ValueError("missing/duplicate executed command return status; stop")
    return int(matches[0])


def remaining(deadline, maximum):
    seconds = min(maximum, deadline - time.monotonic())
    if seconds <= 0:
        raise TimeoutError("fixed registry-query deadline expired")
    return seconds


def other_readers(node):
    found = contract.other_readers(node)
    for process in Path("/proc").glob("[0-9]*"):
        if int(process.name) == os.getpid():
            continue
        try:
            args = (process / "cmdline").read_bytes().split(b"\0")
            if args and Path(os.fsdecode(args[0])).name.startswith("python") and any(
                    Path(os.fsdecode(arg)).name == "query_qseecom_registry.py" for arg in args[1:] if arg):
                found.append({"pid": int(process.name), "registry_query_process": True})
        except OSError:
            pass
    return found


def publish_result(output):
    uid, gid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
    if os.geteuid() != 0 or not uid.isdigit() or not gid.isdigit() or int(uid) == 0:
        return
    for name in ("session.log", "query.json", *(name + ".txt" for name, _ in QUERIES)):
        path = output / name
        try:
            metadata = path.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("registry-query output is not an owned regular file")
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
              "single_dumpsys_list_only": True, "no_retry": True, "fs_gate": "closed",
              "protected_properties_or_firmware_read": False,
              "binder_references_may_produce_onclients_audit_logs": True}
    deadline = time.monotonic() + MAX_SECONDS
    fd, original = None, None
    locks = ExitStack()
    try:
        for address in (QUERY_LOCK, series.LOCK_ADDRESS):
            lock = locks.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
            lock.bind(address)
        consoles = framing.find_consoles(usb_port="6-1")
        if len(consoles) != 1:
            raise ValueError("unique approved existing console unavailable; no mode change")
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
            raise ValueError("opened tty generation identity mismatch")
        if series.snapshot(console) != instance or other_readers(node):
            raise ValueError("USB generation or reader changed before prompt probe")
        report["status"] = "awaiting_existing_prompt"
        framing.write_all(fd, b"\x15\n", report)
        framing.read_until(fd, framing.console_prompt, raw, remaining(deadline, 8))
        nonce = secrets.token_hex(8)
        guard = ("printf 'uid=%s\\n' \"$(id -u)\"\n"
                 "printf 'device=%s\\n' \"$(getprop ro.product.device)\"\n"
                 "printf 'slot=%s\\n' \"$(getprop ro.boot.slot_suffix)\"\n"
                 "printf 'kernel=%s\\n' \"$(uname -a)\"")
        if series.snapshot(console) != instance or other_readers(node):
            raise ValueError("USB generation or reader changed before identity guard")
        framing.write_all(fd, framing.wrapped(nonce, "guard", guard), report)
        text = framing.read_until(fd, lambda value: framing.section(value, nonce, "guard") is not None,
                                  raw, remaining(deadline, 20))
        report["identity"] = framing.validate_identity(framing.section(text, nonce, "guard"), EXPECTED_BUILD)
        for name, command in QUERIES:
            remaining(deadline, PER_SECTION_SECONDS)
            if series.snapshot(console) != instance or other_readers(node):
                raise ValueError("USB generation or reader changed before next query; stop")
            report["attempted_sections"].append(name)
            framing.write_all(fd, wrapped_status(nonce, name, command), report)
            text = framing.read_until(fd, lambda value: framing.section(value, nonce, name) is not None,
                                      raw, remaining(deadline, PER_SECTION_SECONDS))
            content = framing.section(text, nonce, name)
            with (output / (name + ".txt")).open("x") as stream:
                stream.write(content + "\n")
            report["sections"][name] = name + ".txt"
            code = command_status(content, nonce, name)
            report["section_returncodes"][name] = code
            if code != 0:
                raise ValueError(f"{name} exited {code}; no next command or retry")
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
        publish_result(output)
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
