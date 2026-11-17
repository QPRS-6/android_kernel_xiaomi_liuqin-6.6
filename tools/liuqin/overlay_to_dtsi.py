#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Convert a decompiled stock dtbo overlay back into a label based dtsi.

`dump_dt.py` gives us the stock device tree as it is stored in dtbo.img:

    / {
        fragment@0 {
            target = <0xffffffff>;
            __overlay__ { ... };
        };
        __symbols__ { label = "/fragment@0/__overlay__/node"; };
        __fixups__ { label = "/fragment@0:target:0"; };
    };

This tool rewrites it into the form used by the kernel devicetree sources:

    &label { ... };

so it can be compiled against the 6.6 base devicetree.  Numeric phandles are
translated back to &label references (via __symbols__), phandle properties are
dropped, and fragments whose target label is missing in the base tree are
skipped and reported.

Usage:
  overlay_to_dtsi.py --overlay dt-dump/liuqin-stock.dts \
                     --base-out out/arch/arm64/boot/dts/vendor/qcom/cape.dtb \
                     -o arch/arm64/boot/dts/vendor/qcom/liuqin-sm8475.dtsi
"""

import argparse
import re
import subprocess

TARGET_RE = re.compile(r"^target\s*=\s*<(0x[0-9a-fA-F]+)>;\s*$")
PHANDLE_PROP_RE = re.compile(r"^\s*phandle\s*=\s*<0x[0-9a-fA-F]+>;\s*$")


def read_lines(path):
    with open(path) as f:
        return f.read().splitlines()


def parse_symbols(lines):
    """label -> node path"""
    out = {}
    inside = False
    indent = 0
    for line in lines:
        if not inside:
            if line.strip().startswith("__symbols__"):
                inside = True
                indent = len(line) - len(line.lstrip("\t"))
            continue
        if line.strip() == "};" and len(line) - len(line.lstrip("\t")) == indent:
            break
        m = re.match(r'^\s*"?([A-Za-z0-9_,.+-]+)"?\s*=\s*"([^"]+)";', line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def parse_fixups(lines):
    """Returns (target_fixups, prop_fixups).

    target_fixups: fragment index -> label of the node it extends
    prop_fixups:   (fragment index, property name) -> [labels] in value order
    """
    target_fixups = {}
    prop_fixups = {}
    inside = False
    for line in lines:
        if not inside:
            if line.strip().startswith("__fixups__"):
                inside = True
            continue
        if line.strip() == "};":
            break
        m = re.match(r'^\s*([A-Za-z0-9_,.+-]+)\s*=\s*"(.*)";', line)
        if not m:
            continue
        label, value = m.group(1), m.group(2)
        tm = re.match(r"^/fragment@(\d+):target:0$", value)
        if tm:
            target_fixups[int(tm.group(1))] = label
            continue
        pm = re.match(r"^/fragment@(\d+)/__overlay__/.*:([A-Za-z0-9,._+-]+):(\d+)$",
                      value)
        if pm:
            key = (int(pm.group(1)), pm.group(2))
            prop_fixups.setdefault(key, []).append(label)
    return target_fixups, prop_fixups


def node_phandles(lines):
    """node path -> phandle value"""
    out = {}
    stack = []
    for line in lines:
        stripped = line.strip()
        m = re.match(r"^([A-Za-z0-9_,.@+-]+)\s*\{", stripped)
        if m:
            stack.append(m.group(1))
            continue
        if stripped == "};":
            if stack:
                stack.pop()
            continue
        m = re.match(r"^phandle\s*=\s*<(0x[0-9a-fA-F]+)>;", stripped)
        if m and stack:
            out.setdefault("/" + "/".join(stack), int(m.group(1), 16))
    return out


def base_phandles(dtc, dtb):
    """phandle value -> label, taken from the base devicetree."""
    dts = subprocess.run([dtc, "-I", "dtb", "-O", "dts", dtb],
                         capture_output=True, text=True).stdout
    lines = dts.splitlines()
    symbols = parse_symbols(lines)
    by_path = node_phandles(lines)
    out = {}
    for label, path in symbols.items():
        if path in by_path:
            out[by_path[path]] = label
    return out


def base_labels(dtc, dtb):
    """Set of labels exported by the base devicetree (its __symbols__)."""
    dts = subprocess.run([dtc, "-I", "dtb", "-O", "dts", dtb],
                         capture_output=True, text=True).stdout
    return set(parse_symbols(dts.splitlines()).keys())


def resolve_placeholders(text, labels):
    """Replace 0xffffffff placeholders by &label, in order."""
    for label in labels:
        text = text.replace("0xffffffff", "&%s" % label, 1)
    return text


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--overlay", required=True, help="decompiled stock overlay dts")
    ap.add_argument("--base-out", help="DTB the result is compiled against: used "
                                       "to report targets that the base does not "
                                       "provide")
    ap.add_argument("--dtc", default="dtc")
    ap.add_argument("--skip", default="",
                    help="comma separated list of labels to drop on purpose")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()

    lines = read_lines(args.overlay)
    target_fixups, prop_fixups = parse_fixups(lines)
    skip = {s for s in args.skip.split(",") if s}

    base = base_labels(args.dtc, args.base_out) if args.base_out else set()
    missing = sorted(l for l in set(target_fixups.values())
                     if args.base_out and l not in base and l not in skip)

    out = [
        "/* SPDX-License-Identifier: GPL-2.0 */",
        "/*",
        " * GENERATED by tools/liuqin/overlay_to_dtsi.py from the stock dtbo",
        " * overlay of this device - do not edit by hand, regenerate instead.",
        " */",
    ]

    n_frag = 0
    skipped = []
    i = 0
    while i < len(lines):
        m = re.match(r"^(\t*)fragment@(\d+)\s*\{\s*$", lines[i])
        if not m:
            i += 1
            continue
        indent = m.group(1)
        idx = int(m.group(2))
        j = i + 1
        body = []
        while j < len(lines):
            cur = lines[j]
            if cur == indent + "};":
                break
            if cur.strip() == "__overlay__ {":
                body_indent = cur[:len(cur) - len(cur.lstrip("\t"))]
                k = j + 1
                while k < len(lines) and lines[k] != body_indent + "};":
                    body.append(lines[k])
                    k += 1
                j = k
            j += 1
        i = j + 1

        label = target_fixups.get(idx)
        if label is None:
            skipped.append("fragment@%d (targets a node inside the overlay)" % idx)
            continue
        if label in skip or label in missing:
            skipped.append("%s (not in the 6.6 base tree)" % label)
            continue
        n_frag += 1
        out.append("")
        out.append("/* fragment@%d */" % idx)
        out.append("&%s {" % label)
        for bline in body:
            if PHANDLE_PROP_RE.match(bline):
                continue
            pm = re.match(r"^\s*([A-Za-z0-9,._+-]+)\s*=\s*<([^>]*)>;\s*$", bline)
            if pm and (idx, pm.group(1)) in prop_fixups:
                bline = bline.replace(
                    "<%s>" % pm.group(2),
                    "<%s>" % resolve_placeholders(
                        pm.group(2), prop_fixups[(idx, pm.group(1))]))
            out.append(bline)
        out.append("};")

    out.append("")
    with open(args.output, "w") as f:
        f.write("\n".join(out))
    print("%s: %d fragment(s) written, %d skipped" %
          (args.output, n_frag, len(skipped)))
    for s in skipped:
        print("   skipped: %s" % s)


if __name__ == "__main__":
    main()
