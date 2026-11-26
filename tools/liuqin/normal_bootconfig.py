#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Add the standard normal-boot flag without replacing vendor bootconfig data."""
import argparse
import os
from pathlib import Path
import re
import tempfile

KEY = "androidboot.force_normal_boot"


def enable_normal_boot(data):
    text = data.decode("utf-8")
    if "\0" in text:
        raise ValueError("embedded NUL in bootconfig")
    existing = 0
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if "force_normal_boot" not in line:
            continue
        if not re.fullmatch(r'androidboot\.force_normal_boot\s*=\s*(?:1|"1")\s*;?', line):
            raise ValueError("refusing to override conflicting/nested normal-boot flag")
        existing += 1
    if existing > 1:
        raise ValueError("duplicate normal-boot flag")
    if existing:
        return data
    separator = b"" if not data or data.endswith(b"\n") else b"\n"
    return data + separator + b"androidboot.force_normal_boot=1\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error("input/output must differ")
    try:
        data = enable_normal_boot(args.input.read_bytes())
        with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as temp:
            temp.write(data)
            name = temp.name
        try:
            os.replace(name, args.output)
        finally:
            if os.path.exists(name):
                os.unlink(name)
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(1, f"normal bootconfig: {error}\n")


if __name__ == "__main__":
    main()
