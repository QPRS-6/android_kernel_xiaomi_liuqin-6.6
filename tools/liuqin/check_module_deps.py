#!/usr/bin/env python3
"""Find staged modules whose dependencies are not satisfied at load time.

An in-tree module build links against every symbol of the tree, including ones
that are only exported by *other* modules. At runtime the loader needs the
providing module to be present and loaded, which is not the case when the
vendor_boot ramdisk only carries a subset. Such a module fails with
"Unknown symbol <name> (err -2)" and finit_module returns -ENOENT, which is
exactly how first-stage init died on liuqin.

Usage: tools/liuqin/check_module_deps.py out/Module.symvers <module dir>
"""
import os
import subprocess
import sys


def read_symvers(path):
    """symbol -> provider ("vmlinux" for built-in)."""
    providers = {}
    try:
        with open(path) as fh:
            for line in fh:
                parts = line.split()
                if len(parts) >= 3:
                    providers[parts[1]] = parts[2]
    except FileNotFoundError:
        raise SystemExit("%s not found; build the kernel first" % path)
    return providers


def undefined_symbols(ko):
    try:
        out = subprocess.run(["nm", "-u", ko], capture_output=True,
                             text=True).stdout
    except FileNotFoundError:
        raise SystemExit("nm not found")
    syms = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2:
            syms.append(parts[1])
    return syms


def own_module_name(ko):
    return os.path.basename(ko)[:-3].replace("-", "_")


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    providers = read_symvers(sys.argv[1])
    moddirs = sys.argv[2:]

    staged = {}
    for d in moddirs:
        for name in os.listdir(d):
            if name.endswith(".ko"):
                staged[name[:-3].replace("-", "_")] = os.path.join(d, name)

    problems = 0
    for name, path in sorted(staged.items()):
        missing = set()
        for sym in undefined_symbols(path):
            owner = providers.get(sym)
            if owner is None:
                missing.add("%s (not exported at all)" % sym)
                continue
            if owner == "vmlinux":
                continue
            # Module.symvers names the provider by path (mm/zsmalloc).
            base = owner.rsplit("/", 1)[-1].replace("-", "_")
            if base != name and base not in staged:
                missing.add("%s (needs %s.ko)" % (sym, base))
        if missing:
            problems += 1
            print("%-28s %d unresolved" % (name + ".ko", len(missing)))
            for m in sorted(missing):
                print("    %s" % m)

    print("\n%d of %d staged modules have unmet dependencies" %
          (problems, len(staged)))
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
