#!/usr/bin/env python3
"""Find devicetree compatibles that no driver in the tree matches.

The liuqin devicetree comes from the 5.10 vendor tree, which names SM8450
"waipio" (qcom,waipio-gcc, qcom,waipio-aggre2_noc, qcom,waipio-rpmh-clk, ...).
Upstream 6.6 names the same silicon "sm8450", so a vendor compatible silently
matches nothing and the device simply never probes. That is very hard to spot
from a log: there is no error, only consumers of the missing provider deferring
for ever.

Usage: tools/liuqin/check_waipio_compat.py <decompiled.dts> [pattern]

Only compatibles matching the pattern (default: qcom,waipio) are checked.
Prints one "NO DRIVER: <compatible>" line per unmatched compatible and exits
non-zero when anything is missing, so it can be wired into CI.
"""
import os
import re
import subprocess
import sys

# Directories that can hold a driver for a Qualcomm platform compatible.
SEARCH_DIRS = ["drivers", "sound", "net", "arch/arm64"]


def compatibles_from_dts(path, pattern):
    with open(path, errors="replace") as fh:
        text = fh.read()
    found = set()
    for group in re.findall(r'compatible = "([^"]+)"', text):
        for compat in group.split("\x00"):
            if re.search(pattern, compat):
                found.add(compat)
    return sorted(found)


def driver_exists(compat):
    """True when some C source contains the compatible in a string literal."""
    needle = '"%s"' % compat
    for directory in SEARCH_DIRS:
        if not os.path.isdir(directory):
            continue
        proc = subprocess.run(
            ["grep", "-rl", "--include=*.c", "-F", needle, directory],
            capture_output=True, text=True)
        if proc.stdout.strip():
            return proc.stdout.splitlines()[0]
    return None


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)

    dts = sys.argv[1]
    pattern = sys.argv[2] if len(sys.argv) > 2 else r"qcom,waipio"

    compatibles = compatibles_from_dts(dts, pattern)
    print("%d compatible(s) matching %r in %s" % (len(compatibles), pattern, dts))

    missing = 0
    for compat in compatibles:
        where = driver_exists(compat)
        if where is None:
            print("NO DRIVER: %s" % compat)
            missing += 1
        else:
            print("ok        %-40s %s" % (compat, where))

    print("%d without a driver" % missing)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
