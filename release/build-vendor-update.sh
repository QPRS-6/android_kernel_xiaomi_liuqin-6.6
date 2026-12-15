#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
#
# One-command incremental rebuild of the liuqin vendor_boot ramdisk modules.
#
# Rebuilds nt36532.ko and msm_drm.ko from the current kernel/modules sources,
# replaces them in a previously built 6.6 release ramdisk, regenerates the
# fixed handoff manifest, rebuilds liuqin_ramdisk_preserve.ko, and writes a new
# vendor_boot.img.  boot.img, DTB, bootconfig and every unrelated module are
# left byte-for-byte untouched.
#
# Required:
#   BASE_VENDOR_BOOT  previous 6.6 release vendor_boot.img containing the full
#                     liuqin_module_handoff manifest and modules
# Optional (defaults match release/build-release.sh):
#   MODULES_DIR       ../android_kernel_xiaomi_liuqin-modules
#   TOOLCHAIN         ../toolchains/clang-r510928/bin
#   OUT_DIR           ./out (must be an already built #176 kernel tree)
#   DIST_DIR          ./dist
#
# Usage:
#   BASE_VENDOR_BOOT=/path/to/previous/vendor_boot.img \
#     ./release/build-vendor-update.sh
#
set -euo pipefail

RELEASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
KERNEL_DIR="$(dirname "${RELEASE_DIR}")"
ROOT_DIR="$(dirname "${KERNEL_DIR}")"
cd "${KERNEL_DIR}"

MODULES_DIR="${MODULES_DIR:-${ROOT_DIR}/android_kernel_xiaomi_liuqin-modules}"
TOOLCHAIN="${TOOLCHAIN:-${ROOT_DIR}/toolchains/clang-r510928/bin}"
if [ ! -x "${TOOLCHAIN}/clang" ] && [ -x "${ROOT_DIR}/../toolchains/clang-r510928/bin/clang" ]; then
	TOOLCHAIN="${ROOT_DIR}/../toolchains/clang-r510928/bin"
fi
OUT_DIR="${OUT_DIR:-${KERNEL_DIR}/out}"
DIST_DIR="${DIST_DIR:-${KERNEL_DIR}/dist}"
BASE_VENDOR_BOOT="${BASE_VENDOR_BOOT:-${ROOT_DIR}/incoming/liuqin/vendor_boot.img}"
MSM_DIR="${MODULES_DIR}/qcom/opensource/display-drivers/msm"

msg() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!!\033[0m %s\n' "$*" >&2; exit 1; }

[ -f "${BASE_VENDOR_BOOT}" ] || die "BASE_VENDOR_BOOT not found: ${BASE_VENDOR_BOOT}"
[ -x "${TOOLCHAIN}/clang" ] || die "clang not found: ${TOOLCHAIN}/clang"
[ -d "${MSM_DIR}" ] || die "modules tree not found: ${MODULES_DIR}"
[ -f "${OUT_DIR}/.config" ] || die "kernel out/.config missing; build the release first"
[ -x "${TOOLCHAIN}/llvm-strip" ] || die "llvm-strip not found: ${TOOLCHAIN}/llvm-strip"
command -v lz4 >/dev/null || die "lz4 not found"
command -v modprobe >/dev/null || die "modprobe not found"

export PATH="${TOOLCHAIN}:${PATH}"
export PYTHONPATH="${KERNEL_DIR}/tools/liuqin${PYTHONPATH:+:${PYTHONPATH}}"
export OUT_DIR

WORK="${DIST_DIR}/update-work"
rm -rf "${WORK}"
mkdir -p "${WORK}/vb" "${WORK}/base-modules" "${WORK}/preserve" "${WORK}/new" "${DIST_DIR}"

msg "extracting base vendor ramdisk from ${BASE_VENDOR_BOOT}"
python3 "${KERNEL_DIR}/tools/liuqin/unpack_bootimg.py" \
	--boot_img "${BASE_VENDOR_BOOT}" --out "${WORK}/vb" --format mkbootimg >/dev/null
[ -f "${WORK}/vb/vendor_ramdisk00" ] || die "base vendor ramdisk not found in image"
lz4 -d -q -c "${WORK}/vb/vendor_ramdisk00" > "${WORK}/base.cpio"

msg "collecting module CRCs for an incremental build"
python3 - "${WORK}" "${OUT_DIR}/Module.symvers" <<'PY'
import os
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.environ["PYTHONPATH"])
from prepare_module_handoff import read_vendor_newc

work = Path(sys.argv[1])
out_symvers = Path(sys.argv[2])
arc = read_vendor_newc((work / "base.cpio").read_bytes())
known = set()
if out_symvers.is_file():
    for line in out_symvers.read_text(errors="replace").splitlines():
        fields = line.split("\t")
        if len(fields) >= 4 and fields[0].startswith("0x"):
            known.add(fields[1])

extra = {}
base_dir = work / "base-modules"
for rec in arc.members:
    if not stat.S_ISREG(rec.header.mode) or not rec.path.startswith("lib/modules/") or not rec.path.endswith(".ko"):
        continue
    name = Path(rec.path).name
    if name == "liuqin_ramdisk_preserve.ko":
        continue
    mod = base_dir / name
    mod.write_bytes(rec.data)
    for mode, kind in (("--show-modversions", "vmlinux"), ("--show-exports", name)):
        result = subprocess.run(["modprobe", mode, str(mod)], text=True, capture_output=True)
        if result.returncode:
            continue
        for line in result.stdout.splitlines():
            crc, symbol = line.split()
            if symbol not in known:
                extra.setdefault(symbol, (crc, kind, "EXPORT_SYMBOL", ""))

with (work / "derived.symvers").open("w") as stream:
    for symbol, (crc, provider, export, namespace) in sorted(extra.items(), key=lambda item: item[0]):
        stream.write(f"{crc}\t{symbol}\t{provider}\t{export}\t{namespace}\n")
print(f"derived {len(extra)} additional symbol CRC entries")
PY

msg "building nt36532.ko from the kernel source"
make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=176 \
	M=drivers/input/touchscreen/nt36532 KBUILD_EXTRA_SYMBOLS="${WORK}/derived.symvers" \
	modules

msg "building msm_drm.ko from the modules source"
mkdir -p "${WORK}/extra/obj/sm8450-modules/qcom/opensource/display-drivers/hdcp" \
	"${WORK}/extra/obj/sm8450-modules/qcom/opensource/display-drivers/msm"
: > "${WORK}/extra/obj/sm8450-modules/qcom/opensource/display-drivers/hdcp/Module.symvers"
: > "${WORK}/extra/obj/sm8450-modules/qcom/opensource/display-drivers/msm/Module.symvers"
make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 \
	DISPLAY_ROOT="${MODULES_DIR}/qcom/opensource/display-drivers" \
	KERNEL_SRC="${KERNEL_DIR}" KERNEL_ROOT="${KERNEL_DIR}" MODNAME=msm_drm \
	OUT="${WORK}/extra" M="${MSM_DIR}" \
	KBUILD_EXTRA_SYMBOLS="${WORK}/derived.symvers" modules

"${TOOLCHAIN}/llvm-strip" --strip-debug \
	-o "${WORK}/new/nt36532.ko" \
	"${OUT_DIR}/drivers/input/touchscreen/nt36532/nt36532.ko"
"${TOOLCHAIN}/llvm-strip" --strip-debug \
	-o "${WORK}/new/msm_drm.ko" \
	"${MSM_DIR}/msm_drm.ko"

msg "replacing modules and regenerating the fixed handoff manifest"
python3 - "${WORK}" "${WORK}/base.cpio" "${WORK}/step1.cpio" <<'PY'
import hashlib
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, os.environ["PYTHONPATH"])
from prepare_module_handoff import (
    CONFIG_LABEL, PREFIX, VENDOR_LABEL, File, manifest_header,
    raw_record, read_vendor_newc,
)

work = Path(sys.argv[1])
src = Path(sys.argv[2]).read_bytes()
out = Path(sys.argv[3])
archive = read_vendor_newc(src)
repls = {
    "lib/modules/nt36532.ko": (work / "new/nt36532.ko").read_bytes(),
    "lib/modules/msm_drm.ko": (work / "new/msm_drm.ko").read_bytes(),
}
seen = set()
rebuilt = bytearray()
for rec in archive.members:
    if rec.path in repls:
        rebuilt.extend(raw_record(rec.name, repls[rec.path], rec.header.ino,
                                  rec.header.mode, rec.magic, rec.header))
        seen.add(rec.path)
    else:
        rebuilt.extend(rec.raw)
if seen != set(repls):
    raise SystemExit(f"missing ramdisk members: {sorted(set(repls) - seen)}")
rebuilt.extend(src[archive.trailer.offset:])
out.write_bytes(bytes(rebuilt))
check = read_vendor_newc(bytes(rebuilt))
records = {r.path: r for r in check.members}
if set(records) != {r.path for r in archive.members}:
    raise SystemExit("ramdisk member set changed")

# Build the same fixed manifest as release/rebuild-ramdisk.py: module entries
# sorted by source path, then the managed handoff resources in fixed order.
mods = sorted(p for p, r in records.items()
              if stat.S_ISREG(r.header.mode) and p.startswith("lib/modules/") and
              p.endswith(".ko") and p != "lib/modules/liuqin_ramdisk_preserve.ko")
files = [File("/" + p, "modules/" + Path(p).name, records[p].data, VENDOR_LABEL)
         for p in mods]
managed = [
    ("modules.load", "modules/modules.load", VENDOR_LABEL),
    ("modules.blocklist", "modules/modules.blocklist", VENDOR_LABEL),
    ("modules.dep", "modules/modules.dep", VENDOR_LABEL),
    ("modules.alias", "modules/modules.alias", VENDOR_LABEL),
    ("modules.softdep", "modules/modules.softdep", VENDOR_LABEL),
    ("modules.options", "modules/modules.options", VENDOR_LABEL),
    ("init.rc", "init.rc", CONFIG_LABEL),
    ("fstab.qcom", "vendor-lower/etc/fstab.qcom", CONFIG_LABEL),
    ("adb_keys", "adb_keys", VENDOR_LABEL),
    ("WCNSS_qcom_cfg.ini", "vendor-lower/etc/wifi/WCNSS_qcom_cfg.ini", VENDOR_LABEL),
    ("audio_policy_configuration.xml",
     "vendor-lower/etc/audio/sku_cape_qssi/audio_policy_configuration.xml", CONFIG_LABEL),
    ("millet_block", "millet_block", VENDOR_LABEL),
    ("millet_mask.sh", "millet_mask.sh", VENDOR_LABEL),
    ("crash_dump.rule", "crash_dump.rule", VENDOR_LABEL),
]
for name, dest, label in managed:
    path = f"{PREFIX}/{name}"
    if path not in records:
        raise SystemExit(f"base ramdisk missing {path}")
    files.append(File("/" + path, dest, records[path].data, label))
release = (Path(os.environ["OUT_DIR"]) / "include/config/kernel.release").read_text().strip()
# The kernel build version is part of the handoff guard (#176).
(work / "preserve/manifest.h").write_bytes(manifest_header(files, release=release, build=176))
print(f"replaced {sorted(seen)}; generated manifest for {len(files)} files")
PY

cp "${KERNEL_DIR}/tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c" "${WORK}/preserve/"
cp "${KERNEL_DIR}/tools/liuqin/module_handoff/kernel/Makefile" "${WORK}/preserve/"

msg "rebuilding liuqin_ramdisk_preserve.ko with the updated manifest"
OUT_DIR="${OUT_DIR}" make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 \
	KBUILD_BUILD_VERSION=176 LOCALVERSION=+ M="${WORK}/preserve" \
	KBUILD_EXTRA_SYMBOLS="${WORK}/derived.symvers" modules
"${TOOLCHAIN}/llvm-strip" --strip-debug \
	-o "${WORK}/new/liuqin_ramdisk_preserve.ko" \
	"${WORK}/preserve/liuqin_ramdisk_preserve.ko"

msg "repacking the vendor ramdisk and vendor_boot image"
python3 - "${WORK}" "${WORK}/step1.cpio" "${WORK}/step2.cpio" <<'PY'
import os
import sys
from pathlib import Path

sys.path.insert(0, os.environ["PYTHONPATH"])
from prepare_module_handoff import raw_record, read_vendor_newc

work = Path(sys.argv[1])
src = Path(sys.argv[2]).read_bytes()
archive = read_vendor_newc(src)
data = (work / "new/liuqin_ramdisk_preserve.ko").read_bytes()
seen = False
rebuilt = bytearray()
for rec in archive.members:
    if rec.path == "lib/modules/liuqin_ramdisk_preserve.ko":
        rebuilt.extend(raw_record(rec.name, data, rec.header.ino,
                                  rec.header.mode, rec.magic, rec.header))
        seen = True
    else:
        rebuilt.extend(rec.raw)
if not seen:
    raise SystemExit("liuqin_ramdisk_preserve.ko missing from ramdisk")
rebuilt.extend(src[archive.trailer.offset:])
check = read_vendor_newc(bytes(rebuilt))
if len(check.members) != len(archive.members):
    raise SystemExit("ramdisk member count changed")
Path(sys.argv[3]).write_bytes(bytes(rebuilt))
PY
lz4 -f -l -12 -q "${WORK}/step2.cpio" "${DIST_DIR}/vendor_ramdisk.lz4"
rm -f "${WORK}/vendor_boot.img"
python3 "${KERNEL_DIR}/tools/liuqin/replace_vendor_ramdisk.py" \
	--image "${BASE_VENDOR_BOOT}" \
	--ramdisk "${DIST_DIR}/vendor_ramdisk.lz4" \
	--output "${WORK}/vendor_boot.img"
mv -f "${WORK}/vendor_boot.img" "${DIST_DIR}/vendor_boot.img"

{
	cd "${DIST_DIR}"
	sha256sum vendor_boot.img vendor_ramdisk.lz4
	sha256sum "${WORK}/new/nt36532.ko" "${WORK}/new/msm_drm.ko" "${WORK}/new/liuqin_ramdisk_preserve.ko"
} > "${DIST_DIR}/SHA256SUMS.update"
msg "done; outputs in ${DIST_DIR}"
cat "${DIST_DIR}/SHA256SUMS.update"
