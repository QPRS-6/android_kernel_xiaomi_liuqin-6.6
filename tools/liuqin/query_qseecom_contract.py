#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One fixed, bounded #176 installed QSEECom/HAL read-only console query.

Requires a separately authorized existing console, not login/escalation. No
arbitrary command option, device mode change, property/service write, key read,
mount, fs release or firmware contents. Capture/queries are mutually excluded.
"""
import argparse
from contextlib import ExitStack
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import stat
import termios
import time

import capture_usb_console_series as series
import query_usb_console as framing

EXPECTED_BUILD = 176
MAX_SECONDS = 240
QUERY_LOCK = "\0liuqin-fixed-console-query-" + series.SERIAL
PROPERTIES = (
    "ro.build.fingerprint", "ro.build.version.sdk", "ro.product.device",
    "ro.boot.slot_suffix", "ro.boot.init_rc", "init.svc.recovery",
    "sys.liuqin.fs_guard_release", "vendor.sys.listeners.registered",
    "init.svc.vendor.qseecomd", "init.svc.vendor.keymaster-4-1",
    "init.svc.vold", "init.svc.hwservicemanager",
)
RC_QUERIES = r"""count=0
for p in /vendor/etc/init/*.rc /vendor/etc/init/hw/*.rc /odm/etc/init/*.rc /odm/etc/init/hw/*.rc /system/etc/init/*.rc /system/etc/init/hw/*.rc /system_ext/etc/init/*.rc /product/etc/init/*.rc; do
    if [ -f "$p" ] && grep -qiE 'qseecom|keymaster|keymint|smcinvoke|vendor[.]sys[.]listeners[.]registered' "$p"; then
        count=$((count + 1))
        if [ "$count" -gt 16 ]; then printf '%s\n' 'RC_MATCH_LIMIT_REACHED coverage=partial'; break; fi
        printf 'RC_PATH=%s\n' "$p"
        ls -lZ "$p"
        sha256sum "$p"
        wc -l "$p"
        sed -n '1,320p' "$p"
    fi
done
printf 'RC_MATCHES_SEEN=%s coverage=bounded_fixed_globs\n' "$count"
"""
VINTF_QUERIES = r"""count=0
for p in /vendor/etc/vintf/manifest.xml /vendor/etc/vintf/manifest/*.xml /odm/etc/vintf/manifest.xml /odm/etc/vintf/manifest/*.xml /system/etc/vintf/manifest.xml /system/etc/vintf/manifest/*.xml /system_ext/etc/vintf/manifest.xml /system_ext/etc/vintf/manifest/*.xml /product/etc/vintf/manifest.xml /product/etc/vintf/manifest/*.xml; do
    if [ -f "$p" ] && grep -qiE 'keymaster|keymint|qseecom|securemsm|smcinvoke' "$p"; then
        count=$((count + 1))
        if [ "$count" -gt 16 ]; then printf '%s\n' 'VINTF_MATCH_LIMIT_REACHED coverage=partial'; break; fi
        printf 'VINTF_PATH=%s\n' "$p"
        ls -lZ "$p"
        sha256sum "$p"
        wc -l "$p"
        sed -n '1,320p' "$p"
    fi
done
printf 'VINTF_MATCHES_SEEN=%s coverage=bounded_fixed_globs\n' "$count"
"""
FIRMWARE_QUERIES = r"""for d in /vendor/firmware /vendor/firmware_mnt/image /odm/firmware /lib/firmware; do
    printf 'FIRMWARE_DIRECTORY=%s\n' "$d"
    ls -ldZ "$d"
    if [ -d "$d" ]; then
        find "$d" -maxdepth 2 \( -type f -o -type l \) \( -iname '*keymas*' -o -iname '*keymint*' -o -iname '*cmnlib*' -o -iname '*qseecom*' \) -exec ls -lZ {} \; | head -n 160
    fi
done
printf '%s\n' 'FIRMWARE_INVENTORY coverage=bounded_names_sizes_only_no_content'"""
QUERIES = (
    ("contract_properties", "\n".join(f"printf '{p}=%s\\n' \"$(getprop {p})\"" for p in PROPERTIES) +
     "\ngetprop | grep -Ei '^\\[init[.]svc[.][^]]*(qseecom|keymaster|keymint|vold|hwservicemanager)' | head -n 40"),
    ("contract_threads", "ps -AT -o PID,TID,PPID,USER,NAME,ARGS | grep -Ei 'PID|qseecom|keymaster|keymint|keystore|vold|smcinvoke' | head -n 160\n"
     "for p in /proc/449 /proc/459; do\n    printf 'THREAD_PATH=%s\\n' \"$p\"\n"
     "    grep -E '^(Name|State|Tgid|Pid|PPid|Uid|Gid):' \"$p/status\"\n    readlink \"$p/exe\"\ndone"),
    ("contract_node_permissions", "ls -lZ /dev/qseecom /dev/dma_heap/qcom,qseecom /dev/dma_heap/qcom,qseecom-ta"),
    ("contract_namespace", "id\nuname -a\ngetenforce\ncat /proc/uptime\nreadlink /proc/1/exe\n"
     "readlink /proc/self/ns/mnt\nreadlink /proc/1/ns/mnt\n"
     "grep -E ' /(system|system_ext|vendor|odm|product|firmware)(/| )' /proc/self/mountinfo /proc/1/mountinfo | head -n 100"),
    ("contract_installed_rc", RC_QUERIES),
    ("contract_vintf", VINTF_QUERIES),
    ("contract_firmware_names_sizes", FIRMWARE_QUERIES),
)


def remaining(deadline, maximum):
    seconds = min(maximum, deadline - time.monotonic())
    if seconds <= 0:
        raise TimeoutError("fixed contract-query total deadline expired")
    return seconds


def other_readers(node):
    found = series.competing_readers(node)
    for process in Path("/proc").glob("[0-9]*"):
        if int(process.name) == os.getpid():
            continue
        try:
            args = (process / "cmdline").read_bytes().split(b"\0")
            if args and Path(os.fsdecode(args[0])).name.startswith("python") and any(
                    Path(os.fsdecode(arg)).name == "query_qseecom_contract.py" for arg in args[1:] if arg):
                found.append({"pid": int(process.name), "contract_query_process": True})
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
            raise ValueError("query output must be a regular file, not a symlink")
        path.chmod(0o600)
        os.chown(path, int(uid), int(gid), follow_symlinks=False)
    output.chmod(0o700)
    os.chown(output, int(uid), int(gid), follow_symlinks=False)


def run(output, usb_port="6-1"):
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = bytearray()
    report = {"started_at": series.timestamp(), "expected_build": EXPECTED_BUILD,
              "status": "not_opened", "host_euid": os.geteuid(), "bytes_sent": 0,
              "sections": {}, "commands_read_only": True, "privilege_escalation": False,
              "total_seconds_limit": MAX_SECONDS, "byte_limit": framing.MAX_BYTES,
              "prompt_probe_bytes": "Ctrl-U and newline only", "fs_gate": "closed"}
    deadline = time.monotonic() + MAX_SECONDS
    fd, original = None, None
    locks = ExitStack()
    try:
        for address in (QUERY_LOCK, series.LOCK_ADDRESS):
            lock = locks.enter_context(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
            lock.bind(address)
        consoles = framing.find_consoles(usb_port=usb_port)
        if len(consoles) != 1:
            raise ValueError("expected exactly one approved existing console; no mode change")
        console = consoles[0]
        instance = series.snapshot(console)
        node = Path("/dev") / console.tty
        if other_readers(node):
            raise ValueError("another reader/query or tty holder exists")
        report["console_instance"] = asdict(instance)
        fd = os.open(node, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino, opened.st_rdev) != (
                instance.node_device, instance.node_inode, instance.node_rdev):
            raise ValueError("opened tty identity differs from verified generation")
        original = framing.make_raw(fd)
        if series.snapshot(console) != instance or other_readers(node):
            raise ValueError("USB generation/reader identity changed before prompt probe")
        report["status"] = "awaiting_existing_prompt"
        framing.write_all(fd, b"\x15\n", report)
        framing.read_until(fd, framing.console_prompt, raw, remaining(deadline, 8))
        nonce = secrets.token_hex(8)
        guard = ("printf 'uid=%s\\n' \"$(id -u)\"\n"
                 "printf 'device=%s\\n' \"$(getprop ro.product.device)\"\n"
                 "printf 'slot=%s\\n' \"$(getprop ro.boot.slot_suffix)\"\n"
                 "printf 'kernel=%s\\n' \"$(uname -a)\"")
        framing.write_all(fd, framing.wrapped(nonce, "guard", guard), report)
        text = framing.read_until(fd, lambda text: framing.section(text, nonce, "guard") is not None,
                                  raw, remaining(deadline, 20))
        report["identity"] = framing.validate_identity(framing.section(text, nonce, "guard"), EXPECTED_BUILD)
        for name, commands in QUERIES:
            remaining(deadline, 25)
            if series.snapshot(console) != instance or other_readers(node):
                raise ValueError("USB generation/reader changed; stop without more commands")
            framing.write_all(fd, framing.wrapped(nonce, name, commands), report)
            text = framing.read_until(fd, lambda text: framing.section(text, nonce, name) is not None,
                                      raw, remaining(deadline, 25))
            content = framing.section(text, nonce, name)
            with (output / (name + ".txt")).open("x") as stream:
                stream.write(content + "\n")
            report["sections"][name] = name + ".txt"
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
