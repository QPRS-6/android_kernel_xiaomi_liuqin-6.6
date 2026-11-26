#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Back up misc and optionally clear ONLY the 2048-byte recovery BCB.

Writing requires --execute and separate user authorization. Never erases misc,
userdata, metadata, or slot-control data. This bring-up tool is restricted to
the approved liuqin device and slot; unknown boot commands are not overwritten.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

SERIAL = "2e5e4cfd"
DEVICE = "liuqin"
SLOT = "_a"
BCB_SIZE = 2048
SNAPSHOT_SIZE = 32768
READ_COMMAND = "dd if=/dev/block/by-name/misc bs=4096 count=8 status=none"
WRITE_COMMAND = ("dd if=/dev/zero of=/dev/block/by-name/misc bs=2048 count=1 "
                 "conv=notrunc,fsync status=none")


def recovery_clear_plan(before):
    if len(before) != SNAPSHOT_SIZE:
        raise ValueError("misc snapshot must be exactly 32768 bytes")
    command = before[:32].split(b"\0", 1)[0]
    if command not in (b"", b"boot-recovery"):
        raise ValueError(f"refusing to clear unfamiliar boot command {command!r}")
    return {
        "device": SERIAL, "expected_product": DEVICE, "expected_slot": SLOT,
        "partition": "misc", "offset": 0, "length": BCB_SIZE,
        "command_before": command.decode("ascii"),
        "needs_write": before[:BCB_SIZE] != bytes(BCB_SIZE),
        "snapshot_sha256": hashlib.sha256(before).hexdigest(),
        "retained_tail_sha256": hashlib.sha256(before[BCB_SIZE:]).hexdigest(),
        "userdata_touched": False, "metadata_touched": False,
    }


def verify_clear(before, after):
    recovery_clear_plan(before)
    if len(after) != SNAPSHOT_SIZE:
        raise ValueError("post-write misc snapshot is incomplete")
    if after[:BCB_SIZE] != bytes(BCB_SIZE):
        raise ValueError("recovery BCB was not completely cleared")
    if after[BCB_SIZE:] != before[BCB_SIZE:]:
        raise ValueError("misc outside the BCB changed; stop before reboot")


def checked(argv):
    result = subprocess.run(argv, capture_output=True, check=False, timeout=20)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace") or
                           result.stdout.decode(errors="replace"))
    return result.stdout


def shell(command):
    return checked(["adb", "-s", SERIAL, "shell", command]).decode().strip()


def check_identity():
    if shell("getprop ro.product.device") != DEVICE:
        raise ValueError("adb product does not match the approved liuqin")
    if shell("getprop ro.boot.slot_suffix") != SLOT:
        raise ValueError("adb slot changed; do not clear or switch slots")
    if shell("id -u") != "0":
        raise ValueError("existing recovery shell is not root; no adb root attempted")


def snapshot():
    data = checked(["adb", "-s", SERIAL, "exec-out", READ_COMMAND])
    if len(data) != SNAPSHOT_SIZE:
        raise ValueError(f"short misc read: {len(data)} bytes")
    return data


def save_new(path, data):
    with path.open("xb") as output:
        output.write(data)
    path.chmod(0o600)


def run(backup, execute=False):
    check_identity()
    before = snapshot()
    backup = Path(backup)
    backup.mkdir(parents=True, exist_ok=False)
    save_new(backup / "misc-before-32k.bin", before)
    plan = recovery_clear_plan(before)
    save_new(backup / "plan.json", (json.dumps(plan, indent=2) + "\n").encode())
    if not execute:
        return {**plan, "executed": False, "backup": str(backup)}

    # A new owner command or identity change after the backup must stop us.
    check_identity()
    if snapshot() != before:
        raise ValueError("misc changed since backup; no write performed")
    if plan["needs_write"]:
        checked(["adb", "-s", SERIAL, "shell", WRITE_COMMAND])
    after = snapshot()
    save_new(backup / "misc-after-32k.bin", after)
    verify_clear(before, after)
    return {**plan, "executed": plan["needs_write"], "verified": True,
            "backup": str(backup)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path, required=True,
                        help="new directory for full before/after snapshots")
    parser.add_argument("--execute", action="store_true",
                        help="perform the separately authorized BCB-only write")
    args = parser.parse_args()
    try:
        result = run(args.backup, args.execute)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"BCB: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
