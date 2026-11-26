#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded read-only display state using the existing #176 console transport.

No login/escalation, service-specific dumpsys, lazy HAL lookup, brightness or
property writes, firmware/key reads, filesystem release, reboot or flash.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import time
from types import SimpleNamespace

# An isolated transport instance leaves the original fs-query profile untouched.
source = Path(__file__).with_name("query_fs_preflight.py")
spec = importlib.util.spec_from_loader("display_state_transport", loader=None, origin=str(source))
transport = importlib.util.module_from_spec(spec)
transport.__file__ = str(source)
code = globals().get("FROZEN_TRANSPORT_CODE")
if code is None:
    code = compile(source.read_bytes(), str(source), "exec")
exec(code, transport.__dict__)

PROPERTIES = ("sys.boot_completed", "init.svc.surfaceflinger", "init.svc.bootanim",
              "init.svc.zygote", "init.svc.zygote_secondary", "init.svc.adbd",
              "init.svc.hwservicemanager", "init.svc.servicemanager")
POWER_STATE = r"""count=0
for d in /sys/class/backlight/* /sys/class/leds/lcd-backlight /sys/class/leds/lcd_backlight /sys/class/drm/card*-* /sys/class/graphics/fb*; do
    if [ ! -d "$d" ]; then continue; fi
    count=$((count + 1))
    if [ "$count" -gt 16 ]; then printf '%s\n' 'DISPLAY_PATH_LIMIT coverage=partial'; break; fi
    printf 'DISPLAY_CLASS_PATH=%s\n' "$d"
    ls -ldZ "$d" || exit $?
    for name in brightness actual_brightness max_brightness bl_power type status enabled dpms modes blank; do
        p="$d/$name"
        if [ ! -f "$p" ]; then continue; fi
        printf 'DISPLAY_STATUS_FILE=%s\n' "$p"
        cat "$p" || exit $?
    done
done
printf 'DISPLAY_CLASS_PATHS=%s visibility=bounded_no_match_does_not_establish_absence\n' "$count"
"""
QUERIES = (
    ("display_identity", "id && getenforce && cat /proc/uptime && cat /proc/sys/kernel/random/boot_id"),
    ("display_properties", "\n".join(f"printf '{p}=%s\\n' \"$(getprop {p})\"" for p in PROPERTIES)),
    ("display_thread_waits", "ps -AT -o PID,TID,PPID,USER,STAT,WCHAN,NAME,ARGS"),
    ("display_registry_list", "/system/bin/timeout -s TERM -k 2 8 /system/bin/dumpsys -l"),
    ("display_logs", "/system/bin/timeout -s TERM -k 2 8 /system/bin/logcat -b all -d -t 2000 -v threadtime -s "
     "SurfaceFlinger:V BootAnimation:V HWC2:V HWCSession:V SDM:V SDMDisplay:V "
     "DisplayManagerService:I DisplayDeviceRepository:I HWComposer:V EGL:V Adreno:V "
     "AdrenoGLES-0:V libEGL:V gralloc:V Gralloc4:V BufferQueueProducer:W "
     "hwservicemanager:I servicemanager:I ServiceManagement:I init:W"),
    ("display_power_status", POWER_STATE),
)
transport.QUERIES = QUERIES
framing = SimpleNamespace(**vars(transport.framing))
series = transport.series


def console_prompt(text):
    """Keep CR boundaries: printk can split a real shell prompt into a log line."""
    return re.search(r"(?:^|[\r\n])(?:[0-9]+\|)?console:/ [#$] ", text) is not None


def read_until(fd, predicate, raw, seconds):
    start = len(raw)
    deadline = time.monotonic() + seconds
    while (remaining := deadline - time.monotonic()) > 0:
        if len(raw) >= framing.MAX_BYTES:
            raise ValueError("serial query capture exceeded its byte limit")
        ready, _, _ = select.select([fd], [], [], min(remaining, 1.0))
        if not ready:
            continue
        try:
            data = os.read(fd, min(65536, framing.MAX_BYTES - len(raw)))
        except BlockingIOError:
            continue
        if not data:
            raise OSError("USB console disconnected")
        raw.extend(data)
        # Do not remove CR before testing the prompt. Nonce/status framing still
        # does its own exact CR normalization through the original section().
        text = bytes(raw[start:]).decode(errors="replace")
        if predicate(text):
            return text
    raise TimeoutError("console did not return the expected prompt/completion marker")


framing.console_prompt = console_prompt
framing.read_until = read_until
transport.framing = framing
QUERY_LOCK = transport.QUERY_LOCK
EXPECTED_BUILD = transport.EXPECTED_BUILD
original_other_readers = transport.other_readers


def other_readers(node):
    found = original_other_readers(node)
    for process in Path("/proc").glob("[0-9]*"):
        if int(process.name) == os.getpid():
            continue
        try:
            args = (process / "cmdline").read_bytes().split(b"\0")
            if args and Path(os.fsdecode(args[0])).name.startswith("python") and any(
                    Path(os.fsdecode(arg)).name in {"query_display_state.py", "run-frozen-display-state.py"}
                    for arg in args[1:] if arg):
                found.append({"pid": int(process.name), "display_query_process": True})
        except OSError:
            pass
    return found


transport.other_readers = other_readers


def run(output):
    return transport.run(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    result = run(parser.parse_args().output)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "completed" else 1)
