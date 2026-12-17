#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
#
# One-shot liuqin build: kernel Image/DTBs + vendor modules/vendor_boot.
# Packaging boot.img/vendor_boot.img needs the stock images; run with PACK=1
# once ../incoming/liuqin/{boot.img,vendor_boot.img,dtbo.img} are present.
#
set -euo pipefail

KERNEL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -z "${MODULES_DIR:-}" ]; then
	for candidate in \
		"${KERNEL_DIR}/../android_kernel_xiaomi_liuqin-modules" \
		"${KERNEL_DIR}/../android_kernel_xiaomi_sm8450-modules-6.6"; do
		if [ -d "${candidate}/qcom/opensource" ]; then
			MODULES_DIR="${candidate}"
			break
		fi
	done
fi
MODULES_DIR="${MODULES_DIR:-${KERNEL_DIR}/../android_kernel_xiaomi_liuqin-modules}"
JOBS="${JOBS:-$(nproc)}"
export JOBS

msg() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!!\033[0m %s\n' "$*" >&2; exit 1; }

[ -d "${MODULES_DIR}/qcom/opensource" ] ||
	die "vendor modules tree not found: ${MODULES_DIR} (set MODULES_DIR)"
[ -x "${KERNEL_DIR}/build-liuqin.sh" ] ||
	die "build-liuqin.sh missing"
[ -x "${KERNEL_DIR}/build-vendor.sh" ] ||
	die "build-vendor.sh missing"

cd "${KERNEL_DIR}"

msg "kernel: Image, in-tree modules, DTBs (-j${JOBS})"
./build-liuqin.sh

msg "vendor: modules and vendor_boot ramdisk (-j${JOBS})"
MODULES_DIR="${MODULES_DIR}" ./build-vendor.sh

if [ "${PACK:-0}" = 1 ]; then
	msg "packaging boot.img / vendor_boot.img"
	./pack-liuqin.sh
else
	msg "skipping boot/vendor_boot packaging (PACK=1 to enable)"
fi

msg "done; see dist/ and FLASH-LIUQIN.md"
