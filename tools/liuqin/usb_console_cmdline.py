#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Opt-in kernel console parameters; no init, bootconfig or partition edits."""
import argparse
from pathlib import Path
import re


SERIAL = "2e5e4cfd"
BUILTINS = ("CONFIG_USB_GADGET", "CONFIG_USB_LIBCOMPOSITE",
            "CONFIG_USB_U_SERIAL", "CONFIG_USB_F_ACM",
            "CONFIG_U_SERIAL_CONSOLE", "CONFIG_USB_G_SERIAL")
PARAMETERS = ("console=ttyGS0", "g_serial.use_acm=1", "g_serial.n_ports=1",
              f"g_serial.iSerialNumber={SERIAL}", "ignore_loglevel")


def config_values(text):
    values = {}
    for line in text.splitlines():
        enabled = re.fullmatch(r"(CONFIG_[A-Z0-9_]+)=(.*)", line)
        disabled = re.fullmatch(r"# (CONFIG_[A-Z0-9_]+) is not set", line)
        if enabled:
            key, value = enabled.groups()
        elif disabled:
            key, value = disabled.group(1), "n"
        else:
            continue
        if key in values:
            raise ValueError(f"duplicate configuration entry: {key}")
        values[key] = value
    return values


def enable_usb_console(config, cmdline):
    values = config_values(config)
    for key in BUILTINS:
        if values.get(key) != "y":
            raise ValueError(f"temporary USB console requires built-in {key}=y")
    try:
        fifo = int(values["CONFIG_U_SERIAL_CONSOLE_BUF_SIZE"])
        log_shift = int(values["CONFIG_LOG_BUF_SHIFT"])
    except (KeyError, ValueError) as exc:
        raise ValueError("missing/invalid USB console or kernel log buffer size") from exc
    if fifo != 1048576 or not 20 <= log_shift <= 25:
        raise ValueError("diagnostic package requires a 1 MiB USB FIFO and >=1 MiB kernel log")
    if any(character in cmdline for character in "\0\r\n"):
        raise ValueError("invalid vendor command line")
    tokens = cmdline.split()
    if any(token.startswith(("g_serial.", "console=ttyGS")) for token in tokens):
        raise ValueError("existing serial-gadget options; refusing conflicting/duplicate parameters")
    additions = [token for token in PARAMETERS if token not in tokens]
    result = cmdline + (" " if cmdline else "") + " ".join(additions)
    if len(result.encode()) >= 2048:
        raise ValueError("vendor command line exceeds the boot header capacity")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel_config", type=Path)
    parser.add_argument("vendor_cmdline")
    args = parser.parse_args()
    try:
        print(enable_usb_console(args.kernel_config.read_text(), args.vendor_cmdline))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"USB console configuration refused: {exc}\n")


if __name__ == "__main__":
    main()
