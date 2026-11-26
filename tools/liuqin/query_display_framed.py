#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One fixed, checksummed display query using an existing #176 Android shell."""
import argparse
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import termios
import time

import capture_usb_console_series as series
import query_usb_console as framing
import display_console_frames as frames

EXPECTED_BUILD = 176
MAX_SECONDS = 150
PER_SECTION_SECONDS = 20
QUERY_LOCK = "\0liuqin-fixed-console-query-" + series.SERIAL
PROPERTIES = ("sys.boot_completed", "init.svc.surfaceflinger", "init.svc.bootanim", "init.svc.zygote",
              "init.svc.zygote_secondary", "init.svc.adbd", "init.svc.hwservicemanager", "init.svc.servicemanager")
GUARD = (
    "_lq_uid=$(id -u) && _lq_device=$(getprop ro.product.device) && "
    "_lq_slot=$(getprop ro.boot.slot_suffix) && _lq_kernel=$(uname -a) && _lq_enforcing=$(getenforce) && "
    "printf 'uid=%s\\ndevice=%s\\nslot=%s\\nkernel=%s\\nenforcing=%s\\n' "
    '"$_lq_uid" "$_lq_device" "$_lq_slot" "$_lq_kernel" "$_lq_enforcing"'
)
POWER = (
    "_lq_paths=0; for d in /sys/class/backlight/* /sys/class/leds/lcd-backlight /sys/class/leds/lcd_backlight "
    "/sys/class/drm/card*-* /sys/class/graphics/fb*; do "
    'if [ ! -d "$d" ]; then continue; fi; _lq_paths=$(( _lq_paths + 1 )); '
    'if [ "$_lq_paths" -gt 16 ]; then printf "%s\\n" "DISPLAY_PATH_LIMIT coverage=partial"; break; fi; '
    'printf "DISPLAY_CLASS_PATH=%s\\n" "$d"; ls -ldZ "$d" || exit $?; '
    "for n in brightness actual_brightness max_brightness bl_power type status enabled dpms modes blank; do "
    'p="$d/$n"; if [ ! -f "$p" ]; then continue; fi; '
    'printf "DISPLAY_STATUS_FILE=%s\\n" "$p"; cat "$p" || exit $?; done; done; '
    'printf "DISPLAY_CLASS_PATHS=%s visibility=bounded_no_match_is_not_absence\\n" "$_lq_paths"'
)
QUERIES = (
    ("display_properties", " && ".join(f"printf '{p}=%s\\n' \"$(getprop {p})\"" for p in PROPERTIES)),
    ("display_uptime", "cat /proc/uptime"),
    ("display_registry", "/system/bin/timeout -s TERM -k 2 8 /system/bin/dumpsys -l"),
    # Keep one bounded unfiltered sample of non-kernel buffers. The old tag
    # filter returned a valid empty payload; it did not prove graphics quiet.
    ("display_logs", "/system/bin/timeout -s TERM -k 2 8 /system/bin/logcat -b main -b system -b crash -d -t 400 -v threadtime '*:V'"),
    ("display_threads", "ps -AT -o PID,TID,PPID,USER,STAT,WCHAN,NAME,ARGS | "
     "grep -Ei 'PID|surfaceflinger|composer|bootanim|allocator|RenderEngine|hwservicemanager|crtc_event|crtc_commit|dsi_err_workq'"),
)


def remaining(deadline, seconds):
    value = min(seconds, deadline - time.monotonic())
    if value <= 0:
        raise TimeoutError("display-query total deadline expired")
    return value


def log_coverage(payload):
    text = payload.decode("utf-8", errors="replace")
    timestamps = re.findall(r"^(\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+)\s", text, re.M)
    return {"buffers": ["main", "system", "crash"], "tag_filter": False,
            "sample_limit": 400, "verified_payload_bytes": len(payload),
            "lines": len(text.splitlines()), "empty": not text.strip(),
            "first_record_timestamp": timestamps[0] if timestamps else None,
            "last_record_timestamp": timestamps[-1] if timestamps else None,
            "complete_buffer_or_boot_coverage": False,
            "zero_graphics_markers_prove_no_errors": False}


def console_prompt(text):
    return re.search(r"(?:^|[\r\n])(?:[0-9]+\|)?console:/ [#$] ", text) is not None


def read_response(fd, raw, seconds, nonce=None, name=None, boot_id=None):
    start, deadline = len(raw), time.monotonic() + seconds
    while (left := deadline - time.monotonic()) > 0:
        if len(raw) >= framing.MAX_BYTES:
            raise ValueError("console-query total byte bound exceeded")
        ready, _, _ = select.select([fd], [], [], min(left, 1))
        if not ready:
            continue
        try:
            data = os.read(fd, min(65536, framing.MAX_BYTES - len(raw)))
        except BlockingIOError:
            continue
        if not data:
            raise OSError("console disconnected; do not replay")
        raw.extend(data)
        text = bytes(raw[start:])
        if nonce is None:
            if console_prompt(text.decode(errors="replace")):
                return None
        else:
            result = frames.decode(text, nonce, name, boot_id)
            if result is not None:
                return result
    raise TimeoutError("no complete untouched prompt/checksummed response before deadline")


def validate_guard(response):
    if response["returncode"] != 0:
        raise ValueError("fresh identity command failed")
    text = response["payload"].decode("utf-8", errors="strict")
    lines = text.splitlines()
    if len(lines) != 5 or not lines[-1].startswith("enforcing="):
        raise ValueError("fresh checksummed identity fields incomplete or extra")
    identity = framing.validate_identity("\n".join(lines[:4]), EXPECTED_BUILD)
    if lines[-1] != "enforcing=Enforcing":
        raise ValueError("runtime SELinux Enforcing not established")
    return {**identity, "enforcing": "Enforcing", "boot_id": response["boot_id"]}


def other_readers(node):
    found = series.competing_readers(node)
    for process in Path("/proc").glob("[0-9]*"):
        if int(process.name) == os.getpid():
            continue
        try:
            args = (process / "cmdline").read_bytes().split(b"\0")
            if args and Path(os.fsdecode(args[0])).name.startswith("python") and any(
                    Path(os.fsdecode(arg)).name.startswith(("flash-fs-", "query_", "run-frozen-", "observe-existing-"))
                    for arg in args[1:] if arg):
                found.append({"pid": int(process.name), "console_operation_process": True})
        except OSError:
            pass
    return found


def _publish(output):
    uid, gid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
    if os.geteuid() != 0 or not uid.isdigit() or not gid.isdigit() or int(uid) == 0:
        return
    for p in output.iterdir():
        if p.is_file() and not p.is_symlink():
            p.chmod(0o600)
            os.chown(p, int(uid), int(gid), follow_symlinks=False)
    os.chown(output, int(uid), int(gid), follow_symlinks=False)


def run(output):
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = bytearray()
    report = {"started_at": series.timestamp(), "status": "not_opened", "host_euid": os.geteuid(),
              "expected_build": EXPECTED_BUILD, "bytes_sent": 0, "sections": {}, "section_returncodes": {},
              "attempted_sections": [], "checksummed_frames": {}, "commands_read_only": True,
              "privilege_escalation": False, "total_seconds_limit": MAX_SECONDS, "byte_limit": framing.MAX_BYTES,
              "no_retry": True, "keys_firmware_protected_vendor_properties_read": False,
              "brightness_service_property_partition_changes": False, "trailing_command_output_newlines_removed_by_shell": True}
    deadline, fd, original = time.monotonic() + MAX_SECONDS, None, None
    locks = ExitStack()
    try:
        for address in (QUERY_LOCK, series.LOCK_ADDRESS):
            lock = locks.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
            lock.bind(address)
        consoles = framing.find_consoles(usb_port="6-1")
        if len(consoles) != 1:
            raise ValueError("unique approved existing console absent")
        instance = series.snapshot(consoles[0])
        node = Path("/dev") / consoles[0].tty
        if other_readers(node):
            raise ValueError("competing reader/query/tty holder")
        report["console_instance"] = asdict(instance)
        fd = os.open(node, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
        original = framing.make_raw(fd)
        metadata = os.fstat(fd)
        if (metadata.st_dev, metadata.st_ino, metadata.st_rdev) != (instance.node_device, instance.node_inode, instance.node_rdev):
            raise ValueError("opened console generation changed")
        if series.snapshot(consoles[0]) != instance or other_readers(node):
            raise ValueError("console generation or reader changed before prompt")
        framing.write_all(fd, b"\x15\n", report)
        read_response(fd, raw, remaining(deadline, 8))
        nonce = secrets.token_hex(16)
        report["nonce"] = nonce
        if series.snapshot(consoles[0]) != instance or other_readers(node):
            raise ValueError("console generation or reader changed before fresh identity")
        framing.write_all(fd, frames.command(nonce, "guard", GUARD), report)
        result = read_response(fd, raw, remaining(deadline, 20), nonce, "guard")
        report["identity"] = validate_guard(result)
        report["checksummed_frames"]["guard"] = {k:v for k,v in result.items() if k != "payload"}
        with (output / "guard.txt").open("xb") as f:
            f.write(result["payload"])
        for name, query in QUERIES:
            if series.snapshot(consoles[0]) != instance or other_readers(node):
                raise ValueError("console generation/reader changed; no next section")
            seconds = remaining(deadline, PER_SECTION_SECONDS)
            report["attempted_sections"].append(name)
            framing.write_all(fd, frames.command(nonce, name, query), report)
            result = read_response(fd, raw, seconds, nonce, name, report["identity"]["boot_id"])
            with (output / (name + ".txt")).open("xb") as f:
                f.write(result["payload"])
            report["sections"][name] = name + ".txt"
            report["section_returncodes"][name] = result["returncode"]
            report["checksummed_frames"][name] = {k:v for k,v in result.items() if k != "payload"}
            if result["returncode"]:
                raise ValueError(f"{name} failed: {result['returncode']}; no retry or next query")
            if name == "display_logs":
                report["graphics_log_coverage"] = log_coverage(result["payload"])
        report["status"] = "completed"
    except (OSError, ValueError, TimeoutError, termios.error, KeyboardInterrupt) as exc:
        report.update(status="query_error" if fd is not None else "not_opened", error=str(exc))
    finally:
        if fd is not None:
            if original is not None:
                try:
                    framing.restore_without_echo(fd, original)
                except (OSError, termios.error) as exc:
                    report["host_tty_restore_error"] = str(exc)
            os.close(fd)
        locks.close()
        report.update(ended_at=series.timestamp(), received_bytes=len(raw),
                      session_sha256=hashlib.sha256(raw).hexdigest(), host_echo_reenabled=False)
        with (output / "session.log").open("xb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        with (output / "query.json").open("x") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        _publish(output)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    result = run(parser.parse_args().output)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "completed" else 1)
