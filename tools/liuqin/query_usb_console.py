#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Fixed read-only Android console queries, after USB and shell identity guards.

Unlike capture_usb_console.py, this explicitly sends read-only shell commands.
It has no arbitrary-command option, does not escalate privileges, and never
changes properties, mounts, files, partitions, services, or device mode.
"""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select
import termios
import time

from capture_usb_console import find_consoles, make_raw, restore_without_echo


MAX_BYTES = 4 * 1024 * 1024
PROPERTIES = (
    "ro.build.fingerprint", "ro.product.device", "ro.boot.slot_suffix",
    "ro.boot.verifiedbootstate", "ro.bootmode", "ro.debuggable", "ro.force.debuggable",
    "ro.adb.secure", "ro.boot.init_rc", "sys.boot_completed", "apexd.status",
    "sys.usb.config", "sys.usb.state", "sys.usb.configfs", "sys.usb.controller",
    "init.svc.recovery", "init.svc.adbd", "init.svc.apexd", "init.svc.vold",
    "init.svc.zygote", "init.svc.zygote_secondary", "init.svc.surfaceflinger",
    "init.svc.boringssl_self_test32_vendor", "init.svc.boringssl_self_test64_vendor",
    "vendor.sys.listeners.registered", "init.svc.vendor.keymaster-4-1",
)
QUERIES = (
    ("properties", "\n".join(f"printf '{prop}=%s\\n' \"$(getprop {prop})\"" for prop in PROPERTIES)),
    ("identity", "id\nuname -a\nreadlink /proc/1/exe\ngetenforce"),
    ("processes", "ps -A -o PID,PPID,NAME,ARGS"),
    ("mounts", "cat /proc/mounts"),
    ("init_status", "cat /proc/1/status\ncat /proc/1/wchan"),
    ("module_paths", "ls -ld /lib/modules /debug_ramdisk/lib/modules /vendor/lib/modules /vendor_dlkm/lib/modules"),
    ("devices", "ls -l /dev/qseecom /dev/kgsl-3d0 /dev/dri /dev/block/mapper\ncat /sys/class/udc/a600000.dwc3/state"),
    ("selftest_rc", "cat /vendor/etc/init/boringssl_self_test.rc"),
    ("recent_logcat", "logcat -b all -d -t 800"),
)
STARTUP_PROPERTIES = (
    "ro.hardware", "ro.boot.hardware", "ro.bootmode", "ro.boot.mode",
    "ro.boot.force_normal_boot", "ro.boot.bootreason", "ro.boot.fstab_suffix",
    "ro.cold_boot_done", "ro.zygote", "ro.virtual_ab.enabled",
    "ro.virtual_ab.userspace.snapshots.enabled", "sys.boot_from_charger_mode",
    "init.svc.ueventd", "init.svc.vold", "init.svc.bpfloader", "init.svc.apexd",
    "init.svc.vendor.qseecomd", "init.svc.vendor.keymaster-4-1",
)
STARTUP_QUERIES = (
    ("startup_properties", "\n".join(f"printf '{prop}=%s\\n' \"$(getprop {prop})\"" for prop in STARTUP_PROPERTIES)),
    ("boot_markers", "ls -l /dev/.coldboot_done /dev/.booting /dev/kmsg /dev/console\ncat /proc/uptime"),
    ("init_inventory", "ls -l /system/etc/init/hw /vendor/etc/init /vendor/etc/init/hw"),
    ("startup_gates", "grep -R -n -E 'wait_for_prop|on late-init|on init|on early-fs|on fs|on late-fs|mount_all|sys.usb.configfs|coldboot' /system/etc/init/hw /vendor/etc/init /system_ext/etc/init | head -n 220"),
    ("kernel_init_log", "logcat -b kernel -d -t 2000 -s init:V ueventd:V apexd:V vold:V"),
    ("mount_namespaces", "readlink /proc/self/ns/mnt\nreadlink /proc/1/ns/mnt"),
    ("init_threads", "ps -AT -o PID,TID,PPID,STAT,WCHAN,NAME,ARGS"),
)
MODULE_QUERIES = (
    ("module_ready_properties", "printf 'vendor.all.modules.ready=%s\\n' \"$(getprop vendor.all.modules.ready)\"\nprintf 'init.svc.vendor.modprobe=%s\\n' \"$(getprop init.svc.vendor.modprobe)\""),
    ("kernel_rc", "cat /vendor/etc/init/hw/init.qti.kernel.rc"),
    ("loader_script_header", "ls -l /vendor/bin/vendor_modprobe.sh\nhead -n 5 /vendor/bin/vendor_modprobe.sh"),
    ("loader_script", "cat /vendor/bin/vendor_modprobe.sh"),
    ("loaded_modules", "cat /proc/modules"),
    ("vendor_module_load_list", "cat /vendor_dlkm/lib/modules/modules.load"),
    ("vendor_mdt_loader_version", "strings /vendor_dlkm/lib/modules/mdt_loader.ko | grep '^vermagic='"),
    ("critical_module_states", "ls -ld /sys/module/mdt_loader /sys/module/msm_sysstats\ncat /sys/module/mdt_loader/initstate /sys/module/msm_sysstats/initstate"),
    ("root_tool_metadata", "ls -l /system/bin/su /system/xbin/su /system/bin/run-as"),
)
HANDOFF_PROPERTIES = (
    "ro.boot.init_rc", "init.svc.vendor.modprobe", "vendor.all.modules.ready",
    "init.svc.vold", "sys.liuqin.fs_guard_release", "sys.boot_completed",
    "init.svc.zygote", "init.svc.adbd",
)
HANDOFF_QUERIES = (
    ("handoff_properties", "\n".join(f"printf '{prop}=%s\\n' \"$(getprop {prop})\"" for prop in HANDOFF_PROPERTIES)),
    ("handoff_identity", "id\nuname -a\ngetenforce\ncat /proc/uptime"),
    ("handoff_mounts", "cat /proc/mounts\ncat /proc/self/mountinfo\ncat /proc/1/mountinfo"),
    ("handoff_paths_labels", "ls -ldZ /dev/liuqin-module-handoff /dev/liuqin-module-handoff/modules /vendor /vendor/etc /vendor/lib/modules /vendor_dlkm/lib/modules\nls -lZ /vendor/etc/fstab.qcom /dev/liuqin-module-handoff/init.rc"),
    ("handoff_fstab_view", "cat /vendor/etc/fstab.qcom\nsha256sum /vendor/etc/fstab.qcom"),
    ("handoff_module_view", "cat /vendor_dlkm/lib/modules/modules.load\nhead -n 6 /vendor_dlkm/lib/modules/modules.dep\nstrings /vendor_dlkm/lib/modules/msm_sysstats.ko | grep '^vermagic='\ncat /proc/modules"),
    ("handoff_processes", "ps -A -o PID,PPID,NAME,ARGS"),
    ("handoff_boot_log", "logcat -b kernel -d -t 5000 -s init:V modprobe:V vold:V"),
    ("handoff_namespaces", "readlink /proc/self/ns/mnt\nreadlink /proc/1/ns/mnt\nls -ld /data /apex/com.android.adbd /dev/qseecom /dev/kgsl-3d0"),
)
STABILITY_QUERIES = (
    ("boot_sample", "cat /proc/sys/kernel/random/boot_id\ncat /proc/uptime\nid\ngetenforce"),
    ("boot_state", "printf 'ro.boot.init_rc=%s\\n' \"$(getprop ro.boot.init_rc)\"\nprintf 'init.svc.console=%s\\n' \"$(getprop init.svc.console)\"\nprintf 'sys.boot_completed=%s\\n' \"$(getprop sys.boot_completed)\"\nps -A -o PID,PPID,NAME,ARGS"),
    ("pstore_inventory", "ls -la /sys/fs/pstore"),
    ("startup_kernel_log", "logcat -b kernel -d -t 1200 -s init:V modprobe:V ueventd:V"),
)
VENDOR_ACCESS_QUERIES = (
    ("vendor_access_identity", "id\nuname -a\ngetenforce\ncat /proc/uptime"),
    ("vendor_access_labels", "ls -ldZ /vendor /vendor/etc /vendor/apex\nls -lZ /vendor/etc/ueventd.rc /vendor/etc/fstab.qcom /vendor/bin/vendor_modprobe.sh"),
    ("vendor_access_readcheck", "sha256sum /vendor/etc/ueventd.rc /vendor/etc/fstab.qcom /vendor/bin/vendor_modprobe.sh\nls -la /vendor/apex"),
    ("vendor_access_kernel_log", "logcat -b kernel -d -t 1500 -s init:V ueventd:V apexd:V"),
    ("vendor_access_mounts", "cat /proc/self/mountinfo\ncat /proc/1/mountinfo"),
    ("vendor_access_bootstrap_rc", "cat /system/etc/init/apexd.rc\nhead -n 150 /system/etc/init/hw/init.rc"),
)
BOOT_ROUTE_PROPERTIES = (
    "ro.build.fingerprint", "ro.build.version.sdk", "ro.bootimage.build.fingerprint",
    "ro.bootmode", "ro.boot.mode", "ro.boot.bootreason", "ro.boot.force_normal_boot",
    "ro.boot.init_rc", "ro.boot.slot_suffix", "init.svc.recovery",
    "sys.liuqin.fs_guard_release", "vendor.sys.listeners.registered",
    "init.svc.vendor.qseecomd", "init.svc.vendor.keymaster-4-1",
)
BOOT_ROUTE_QUERIES = (
    ("boot_route_properties", "\n".join(f"printf '{prop}=%s\\n' \"$(getprop {prop})\"" for prop in BOOT_ROUTE_PROPERTIES)),
    ("boot_route_identity", "id\nuname -a\ngetenforce\ncat /proc/uptime\nreadlink /proc/1/exe"),
    ("boot_route_mounts", "cat /proc/self/mountinfo\ncat /proc/1/mountinfo\nreadlink /proc/self/ns/mnt\nreadlink /proc/1/ns/mnt"),
    ("boot_route_image_paths", "ls -lZ /init /system/bin/init /system/bin/recovery /system/bin/logd\nsha256sum /init /system/bin/init /system/bin/logd"),
    ("boot_route_config_paths", "ls -ldZ /system/etc/init /system_ext/etc/init /vendor/etc/init /product/etc/init\nls -l /etc/recovery.fstab /first_stage_ramdisk/fstab.qcom\nsha256sum /etc/recovery.fstab /first_stage_ramdisk/fstab.qcom"),
    ("boot_route_processes", "ps -A -o PID,PPID,NAME,ARGS\nls -l /dev/block/mapper /dev/qseecom"),
    ("boot_route_bootconfig", "cat /proc/bootconfig\ncat /proc/cmdline"),
    ("boot_route_hal_rc", "grep -R -n -E 'service .*keymaster|interface .*IKeymaster|service .*qseecom|listeners.registered' /vendor/etc/init /odm/etc/init /system/etc/init | head -n 120"),
)
PROFILES = {"basic": QUERIES, "startup": STARTUP_QUERIES, "modules": MODULE_QUERIES,
            "handoff": HANDOFF_QUERIES, "stability": STABILITY_QUERIES,
            "vendor_access": VENDOR_ACCESS_QUERIES, "boot_route": BOOT_ROUTE_QUERIES}


def marker(nonce, name):
    return f"__LIUQIN_RO_{nonce}_{name}__"


def wrapped(nonce, name, commands):
    return (f"printf '{marker(nonce, name + '_BEGIN')}\\n'\n{commands}\n"
            f"printf '{marker(nonce, name + '_END')}\\n'\n").encode()


def section(text, nonce, name):
    # A command echo containing a marker is not an executed completion marker.
    pattern = (r"(?:^|\n)" + re.escape(marker(nonce, name + "_BEGIN")) + r"\n(.*?)\n"
               + re.escape(marker(nonce, name + "_END")) + r"(?:\n|$)")
    match = re.search(pattern, text.replace("\r", ""), re.S)
    return match.group(1) if match else None


def validate_identity(text, expected_build):
    entries = re.findall(r"^(uid|device|slot|kernel)=(.*)$", text, re.M)
    fields = dict(entries)
    if len(entries) != 4 or len(fields) != 4:
        raise ValueError("incomplete or duplicate shell identity fields")
    if fields.get("device") != "liuqin" or fields.get("slot") != "_a":
        raise ValueError("shell product/slot identity does not match liuqin slot a")
    if fields.get("uid") not in ("0", "2000"):
        raise ValueError("unexpected Android console user; no escalation attempted")
    if not re.search(r"\b6\.6\.144-android15-QPRS-4k\s+#" + str(expected_build) + r"\b", fields.get("kernel", "")):
        raise ValueError("shell kernel build differs from the approved diagnostic kernel")
    return fields


def console_prompt(text):
    # Android mksh prefixes a failed command's status, e.g. "2|console:/ $".
    return re.search(r"(?:^|\n)(?:[0-9]+\|)?console:/ [#$] ",
                     text.replace("\r", "")) is not None


def read_until(fd, predicate, raw, seconds):
    start = len(raw)
    deadline = time.monotonic() + seconds
    while (remaining := deadline - time.monotonic()) > 0:
        if len(raw) >= MAX_BYTES:
            raise ValueError("serial query capture exceeded its byte limit")
        ready, _, _ = select.select([fd], [], [], min(remaining, 1.0))
        if not ready:
            continue
        try:
            data = os.read(fd, min(65536, MAX_BYTES - len(raw)))
        except BlockingIOError:
            continue
        if not data:
            raise OSError("USB console disconnected")
        raw.extend(data)
        text = bytes(raw[start:]).decode(errors="replace").replace("\r", "")
        if predicate(text):
            return text
    raise TimeoutError("console did not return the expected prompt/completion marker")


def write_all(fd, data, report):
    sent = 0
    deadline = time.monotonic() + 10
    while sent < len(data):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("USB console write timed out")
        _, ready, _ = select.select([], [fd], [], min(remaining, 1.0))
        if not ready:
            continue
        try:
            size = os.write(fd, data[sent:])
        except BlockingIOError:
            continue
        if size <= 0:
            raise OSError("USB console write made no progress")
        sent += size
        report["bytes_sent"] += size
    return sent


def run(output, usb_port, expected_build, profile="basic"):
    if profile not in PROFILES:
        raise ValueError("unknown read-only query profile")
    consoles = find_consoles(usb_port=usb_port)
    if len(consoles) != 1:
        raise ValueError("expected exactly one approved liuqin CDC ACM console")
    console = consoles[0]
    report = {"console": asdict(console), "expected_build": expected_build, "profile": profile,
              "status": "started", "commands_read_only": True, "privilege_escalation": False,
              "bytes_sent": 0, "sections": {}}
    raw = bytearray()
    original = None
    fd = os.open(Path("/dev") / console.tty, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        # Disable echo immediately after opening, before further sysfs reads.
        original = make_raw(fd)
        if console not in find_consoles(usb_port=usb_port):
            raise ValueError("USB identity changed while opening")
        # Ctrl-U clears any stale console editing line without executing it;
        # the following blank line elicits the existing shell prompt. No login,
        # password, signal-generating Ctrl-C, or arbitrary command is sent.
        write_all(fd, b"\x15\n", report)
        read_until(fd, console_prompt, raw, 8)
        nonce = secrets.token_hex(8)
        identity = ("printf 'uid=%s\\n' \"$(id -u)\"\n"
                    "printf 'device=%s\\n' \"$(getprop ro.product.device)\"\n"
                    "printf 'slot=%s\\n' \"$(getprop ro.boot.slot_suffix)\"\n"
                    "printf 'kernel=%s\\n' \"$(uname -a)\"")
        write_all(fd, wrapped(nonce, "guard", identity), report)
        text = read_until(fd, lambda text: section(text, nonce, "guard") is not None, raw, 20)
        report["identity"] = validate_identity(section(text, nonce, "guard"), expected_build)
        for name, commands in PROFILES[profile]:
            write_all(fd, wrapped(nonce, name, commands), report)
            text = read_until(fd, lambda text: section(text, nonce, name) is not None, raw, 25)
            content = section(text, nonce, name)
            (output / (name + ".txt")).write_text(content + "\n")
            report["sections"][name] = name + ".txt"
        report["status"] = "completed"
    except (OSError, termios.error, ValueError, TimeoutError) as exc:
        report.update({"status": "query_error", "error": str(exc)})
    finally:
        if original is not None:
            try:
                restore_without_echo(fd, original)
            except (OSError, termios.error) as exc:
                report["host_tty_restore_error"] = str(exc)
        os.close(fd)
        (output / "session.log").write_bytes(raw)
        report["received_bytes"] = len(raw)
        report["host_echo_reenabled"] = False
        report["session_sha256"] = hashlib.sha256(raw).hexdigest()
        (output / "query.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new host output directory")
    parser.add_argument("--usb-port", default="6-1")
    parser.add_argument("--expected-build", type=int, default=164)
    parser.add_argument("--profile", choices=tuple(PROFILES), default="basic")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+-[0-9]+(?:\.[0-9]+)*", args.usb_port) or args.expected_build < 1:
        parser.error("invalid port/build guard")
    args.output.mkdir(parents=True, exist_ok=False)
    try:
        report = run(args.output, args.usb_port, args.expected_build, args.profile)
    except (OSError, termios.error, ValueError) as exc:
        report = {"status": "not_opened", "error": str(exc), "bytes_sent": 0}
        (args.output / "query.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
