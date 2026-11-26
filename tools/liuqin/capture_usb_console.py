#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Read liuqin's temporary CDC ACM console, without sending commands or data."""
import argparse
from dataclasses import asdict, dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import select
import socket
import termios
import time


SERIAL = "2e5e4cfd"
VID, PID = "0525", "a4a7"


@dataclass(frozen=True)
class Console:
    tty: str
    usb_port: str
    serial: str
    vid: str
    pid: str


def usb_identity(device):
    try:
        return {key: (device / key).read_text().strip()
                for key in ("serial", "idVendor", "idProduct")}
    except OSError:
        return None


def find_consoles(sys_tty=Path("/sys/class/tty"), usb_port=None):
    consoles = []
    for tty in sorted(sys_tty.glob("ttyACM*")):
        if not re.fullmatch(r"ttyACM[0-9]+", tty.name):
            continue
        try:
            device = (tty / "device").resolve(strict=True)
        except OSError:
            continue
        for ancestor in (device, *device.parents):
            identity = usb_identity(ancestor)
            if identity is None:
                continue
            if (identity == {"serial": SERIAL, "idVendor": VID, "idProduct": PID}
                    and (usb_port is None or ancestor.name == usb_port)):
                consoles.append(Console(tty.name, ancestor.name, SERIAL, VID, PID))
            break
    return consoles


def make_raw(fd):
    original = termios.tcgetattr(fd)
    attrs = list(original)
    attrs[6] = list(original[6])
    attrs[0] = 0
    attrs[1] = 0
    attrs[2] &= ~(termios.CSIZE | termios.PARENB | termios.CSTOPB
                  | getattr(termios, "CRTSCTS", 0))
    attrs[2] |= termios.CS8 | termios.CREAD | termios.CLOCAL
    attrs[3] = 0
    attrs[4] = attrs[5] = termios.B115200
    attrs[6][termios.VMIN] = attrs[6][termios.VTIME] = 0
    # TCSANOW, not TCSAFLUSH: never discard the first-stage log backlog.
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    return original


def restore_without_echo(fd, original):
    """Restore other tty settings without reflecting device logs back to it."""
    attrs = list(original)
    attrs[6] = list(original[6])
    # Re-enabling host echo on this bidirectional USB console can turn
    # incoming kernel messages into input to the device's console shell.
    attrs[3] &= ~(termios.ECHO | termios.ECHONL)
    termios.tcsetattr(fd, termios.TCSANOW, attrs)


def event_is_target(values, usb_port):
    if values.get("SUBSYSTEM") not in ("usb", "tty"):
        return False
    if usb_port:
        return re.search(r"/" + re.escape(usb_port) + r"(?:/|:|$)",
                         values.get("DEVPATH", "")) is not None
    # A supplied, verified port is preferable: this fallback records only
    # serial-gadget descriptor events, never opens a device by VID/PID alone.
    product = values.get("PRODUCT", "").split("/")
    try:
        return len(product) == 3 and (int(product[0], 16), int(product[1], 16)) == (0x0525, 0xa4a7)
    except ValueError:
        return False


def capture_tty(console, destination, seconds, max_bytes, dev_root=Path("/dev"),
                sys_tty=Path("/sys/class/tty")):
    if (console.serial, console.vid, console.pid) != (SERIAL, VID, PID):
        raise ValueError("refusing an unapproved USB console")
    if not re.fullmatch(r"ttyACM[0-9]+", console.tty):
        raise ValueError("invalid CDC ACM device name")
    if console not in find_consoles(sys_tty, console.usb_port):
        raise ValueError("USB console identity changed before opening")
    node = dev_root / console.tty
    # The only target I/O is read(). Opening CDC ACM performs the normal host
    # line-control handshake; no login, shell, replug or device-side writes.
    fd = os.open(node, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
    original = None
    count = 0
    digest = hashlib.sha256()
    status = "capture_timeout"
    restore_error = None
    try:
        original = make_raw(fd)
        if console not in find_consoles(sys_tty, console.usb_port):
            raise ValueError("USB console identity changed during opening")
        deadline = time.monotonic() + seconds
        with destination.open("xb") as output:
            while (remaining := deadline - time.monotonic()) > 0:
                ready, _, _ = select.select([fd], [], [], min(remaining, 1.0))
                if not ready:
                    continue
                try:
                    data = os.read(fd, min(65536, max_bytes - count))
                except BlockingIOError:
                    continue
                except OSError as exc:
                    if exc.errno not in (errno.EIO, errno.ENODEV):
                        raise
                    status = "disconnected"
                    break
                if not data:
                    status = "disconnected"
                    break
                output.write(data)
                output.flush()
                digest.update(data)
                count += len(data)
                if count == max_bytes:
                    status = "byte_limit"
                    break
            os.fsync(output.fileno())
    finally:
        if original is not None:
            try:
                restore_without_echo(fd, original)
            except (OSError, termios.error) as exc:
                # termios.error is not an OSError on every Python version.
                # A disappearing USB tty must not hide an fsynced capture.
                restore_error = str(exc)
        os.close(fd)
    report = {"status": status, "bytes": count, "sha256": digest.hexdigest(),
              "console": asdict(console), "bytes_sent_to_tty": 0,
              "host_echo_reenabled": False}
    if restore_error is not None:
        report["host_tty_restore_error"] = restore_error
    return report


def monitor(output, usb_port, wait_seconds, capture_seconds, max_bytes):
    report = {"status": "no_console", "expected_serial": SERIAL,
              "expected_vid": VID, "expected_pid": PID, "usb_port": usb_port,
              "wait_seconds": wait_seconds, "capture_seconds": capture_seconds,
              "bytes_sent_to_tty": 0, "open_errors": [], "boot_success_claimed": False}
    seen_errors = set()
    announced = set()
    with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as events:
        events.bind((os.getpid(), 1))  # NETLINK_KOBJECT_UEVENT, multicast group 1.
        events.setblocking(False)
        deadline = time.monotonic() + wait_seconds
        with (output / "usb-events.jsonl").open("x") as log:
            while (remaining := deadline - time.monotonic()) > 0:
                consoles = find_consoles(usb_port=usb_port)
                if len(consoles) > 1:
                    report["status"] = "ambiguous_console"
                    break
                if consoles:
                    console = consoles[0]
                    try:
                        if console not in announced:
                            announced.add(console)
                            print(f"Found /dev/{console.tty}, USB {console.usb_port}, serial {SERIAL}", flush=True)
                        report.update(capture_tty(console, output / "console.log",
                                                  capture_seconds, max_bytes))
                        break
                    except OSError as exc:
                        if exc.errno not in (errno.EACCES, errno.EPERM, errno.ENOENT, errno.ENODEV):
                            raise
                        error = f"/dev/{console.tty}: {exc}"
                        if error not in seen_errors:
                            seen_errors.add(error)
                            report["open_errors"].append(error)
                            print(error, flush=True)
                ready, _, _ = select.select([events], [], [], min(remaining, 1.0))
                if not ready:
                    continue  # Also allow the device node/udev ACL to become ready.
                fields = events.recv(65536).decode(errors="replace").split("\0")
                values = dict(field.split("=", 1) for field in fields if "=" in field)
                if event_is_target(values, usb_port):
                    log.write(json.dumps(values) + "\n")
                    log.flush()
    if report["status"] == "no_console" and report["open_errors"]:
        report["status"] = "console_open_failed"
    return report


def duration(value):
    value = float(value)
    if not 0 < value <= 600:
        raise argparse.ArgumentTypeError("duration must be >0 and <=600 seconds")
    return value


def publish_to_invoking_user(output):
    """Keep sudo-created logs private but readable by the invoking host user."""
    uid, gid = os.environ.get("SUDO_UID", ""), os.environ.get("SUDO_GID", "")
    if os.geteuid() != 0 or not uid.isdigit() or not gid.isdigit() or int(uid) == 0:
        return
    # Only this run's fixed output files, never a recursive ownership change.
    for name in ("console.log", "usb-events.jsonl", "capture.json"):
        path = output / name
        if path.is_file():
            path.chmod(0o600)
            os.chown(path, int(uid), int(gid), follow_symlinks=False)
    output.chmod(0o700)
    os.chown(output, int(uid), int(gid), follow_symlinks=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new host directory; never overwritten")
    parser.add_argument("--usb-port", help="optional previously verified physical USB port, e.g. 6-1")
    parser.add_argument("--wait-seconds", type=duration, default=180)
    parser.add_argument("--capture-seconds", type=duration, default=120)
    args = parser.parse_args()
    if args.usb_port and not re.fullmatch(r"[0-9]+-[0-9]+(?:\.[0-9]+)*", args.usb_port):
        parser.error("invalid physical USB port")
    args.output.mkdir(parents=True, exist_ok=False)
    print(f"USB console reader armed for {SERIAL} ({VID}:{PID}); no device commands", flush=True)
    try:
        report = monitor(args.output, args.usb_port, args.wait_seconds,
                         args.capture_seconds, 16 * 1024 * 1024)
    except (OSError, termios.error, ValueError) as exc:
        report = {"status": "capture_error", "error": str(exc), "bytes_sent_to_tty": 0,
                  "boot_success_claimed": False}
    (args.output / "capture.json").write_text(json.dumps(report, indent=2) + "\n")
    publish_to_invoking_user(args.output)
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report.get("bytes", 0) > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
