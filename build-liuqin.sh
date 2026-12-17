#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
#
# Build the GKI 6.6 kernel + device trees for the Xiaomi Pad 6 Pro
# (liuqin / SM8475 "cape" platform).
#
# The tree is a GKI (Android Common Kernel) tree: the in-tree part produces the
# kernel image, the in-tree modules and the device tree blobs, while the Qualcomm
# display / camera / WLAN / KGSL ... drivers are shipped as prebuilt vendor_dlkm
# modules by the vendor image.  Everything that is device specific lives in the
# devicetree overlay (arch/arm64/boot/dts/vendor/qcom/*-overlay.dts).
#
# Usage:
#   ./build-liuqin.sh              # config + Image + dtbs (+ dtbo.img when present)
#   JOBS=12 ./build-liuqin.sh      # limit parallelism
#   OUT_DIR=/ssd/out ./build-liuqin.sh
#   CONFIG_SEED=arch/arm64/configs/liuqin_clean3_defconfig ./build-liuqin.sh
#   LIUQIN_KERNELSU=1 ./build-liuqin.sh   # built-in KernelSU (GKI mode, default)
#   LIUQIN_KERNELSU=0 ./build-liuqin.sh   # clean kernel without KernelSU
#   LIUQIN_KERNELSU=lkm ./build-liuqin.sh # separate kernelsu.ko module (LKM)
#   LIUQIN_DROIDSPACES=1 ./build-liuqin.sh # enable container support
#   ./build-liuqin.sh config       # only (re)generate the config
#   ./build-liuqin.sh dtbs         # only device trees
#   ./build-liuqin.sh clean        # remove out/ and dist/
#
set -euo pipefail

KERNEL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${KERNEL_DIR}"

# Release name is fixed by CONFIG_LOCALVERSION and an explicitly empty
# LOCALVERSION, which suppresses scripts/setlocalversion's trailing "+".
export LOCALVERSION=

DEVICE="${DEVICE:-liuqin}"
JOBS="${JOBS:-$(nproc)}"
OUT_DIR="${OUT_DIR:-${KERNEL_DIR}/out}"
DIST_DIR="${DIST_DIR:-${KERNEL_DIR}/dist}"

# AOSP prebuilt clang matching build.config.constants (CLANG_VERSION=r510928).
CLANG_VERSION="${CLANG_VERSION:-r510928}"
CLANG_TAG="${CLANG_TAG:-android-15.0.0_r1}"
if [ -z "${TOOLCHAIN_ROOT:-}" ]; then
	if [ -x "${KERNEL_DIR}/../toolchains/clang-${CLANG_VERSION}/bin/clang" ]; then
		TOOLCHAIN_ROOT="${KERNEL_DIR}/../toolchains"
	elif [ -x "${KERNEL_DIR}/../../toolchains/clang-${CLANG_VERSION}/bin/clang" ]; then
		TOOLCHAIN_ROOT="${KERNEL_DIR}/../../toolchains"
	else
		TOOLCHAIN_ROOT="${KERNEL_DIR}/../toolchains"
	fi
fi
CLANG_DIR="${CLANG_DIR:-${TOOLCHAIN_ROOT}/clang-${CLANG_VERSION}}"
CLANG_URL="${CLANG_URL:-https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+archive/refs/tags/${CLANG_TAG}/clang-${CLANG_VERSION}.tar.gz}"
# Locally built host helpers (bc, ...) so the build does not depend on the host
# distribution (Arch dropped `ed`/`bc` from a default install).
LOCAL_BIN="${TOOLCHAIN_ROOT}/local/bin"

CONFIG_DIR="arch/arm64/configs"
BASE_DEFCONFIG="gki_defconfig"
# Release builds must reproduce the frozen #176 config (the stock config has
# QSEECOM/audio/NVT touch enabled, which the fragments alone do not select).
# Point CONFIG_SEED at the checked-in clean3 config to feed it through
# olddefconfig instead of regenerating from gki_defconfig.
CONFIG_SEED="${CONFIG_SEED:-}"
LIUQIN_KERNELSU="${LIUQIN_KERNELSU:-1}"
LIUQIN_DROIDSPACES="${LIUQIN_DROIDSPACES:-0}"
# The preserve module's first-stage guard checks the exact "#176" build id.
KBUILD_BUILD_VERSION="${KBUILD_BUILD_VERSION:-176}"
# Order matters: platform first, xiaomi common second, device last.
FRAGMENTS=(
	"${CONFIG_DIR}/vendor/waipio_perf.config"
	"${CONFIG_DIR}/vendor/xiaomi_GKI.config"
	"${CONFIG_DIR}/vendor/${DEVICE}_GKI.config"
)

MAKE_ARGS=(O="${OUT_DIR}" ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION="${KBUILD_BUILD_VERSION}" LOCALVERSION=)

# Base device trees of the SM8475 platform (dtbo overlays are applied on these).
BASE_DTBS=(
	vendor/qcom/cape.dtb
	vendor/qcom/cape-v2.dtb
	vendor/qcom/capep.dtb
)
DEVICE_OVERLAY="vendor/qcom/${DEVICE}-sm8475-pm8008-overlay.dtbo"
MKDTBOIMG="${KERNEL_DIR}/tools/liuqin/mkdtboimg.py"

msg() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!!\033[0m %s\n' "$*" >&2; exit 1; }

prepare_toolchain() {
	if [ ! -x "${CLANG_DIR}/bin/clang" ]; then
		msg "AOSP clang ${CLANG_VERSION} not found, downloading to ${CLANG_DIR}"
		mkdir -p "${CLANG_DIR}"
		curl -L --fail -o "${CLANG_DIR}.tar.gz" "${CLANG_URL}" ||
			die "failed to download ${CLANG_URL}"
		tar -C "${CLANG_DIR}" -xf "${CLANG_DIR}.tar.gz"
		rm -f "${CLANG_DIR}.tar.gz"
		[ -x "${CLANG_DIR}/bin/clang" ] || die "unpacking clang failed"
	fi
	export PATH="${CLANG_DIR}/bin:${LOCAL_BIN}:${PATH}"
}

check_tools() {
	local missing=()
	for t in bison flex ccache python3 gzip lz4; do
		command -v "${t}" >/dev/null || missing+=("${t}")
	done
	if [ "${#missing[@]}" -gt 0 ]; then
		msg "warning: missing host tools: ${missing[*]} (install with: sudo pacman -S ${missing[*]})"
	fi
}

do_config() {
	local -a droidspaces_options=(SYSVIPC POSIX_MQUEUE IPC_NS PID_NS DEVTMPFS NETFILTER_XT_MATCH_ADDRTYPE USER_NS)
	local option flag
	case "${LIUQIN_KERNELSU}" in
		0|1|lkm) ;;
		*) die "LIUQIN_KERNELSU must be 0, 1 or lkm" ;;
	esac
	case "${LIUQIN_DROIDSPACES}" in
		0|1) ;;
		*) die "LIUQIN_DROIDSPACES must be 0 or 1" ;;
	esac
	mkdir -p "${OUT_DIR}"
	if [ -n "${CONFIG_SEED}" ]; then
		[ -f "${CONFIG_SEED}" ] || die "CONFIG_SEED is not a file: ${CONFIG_SEED}"
		msg "seeding .config from ${CONFIG_SEED}"
		cp "${CONFIG_SEED}" "${OUT_DIR}/.config"
	else
		msg "generating .config (${BASE_DEFCONFIG} + ${FRAGMENTS[*]##*/})"
		make "${MAKE_ARGS[@]}" "${BASE_DEFCONFIG}"

		local frags=()
		for f in "${FRAGMENTS[@]}"; do
			[ -f "${f}" ] && frags+=("${f}")
		done
		if [ "${#frags[@]}" -gt 0 ]; then
			# -m: merge only, -r: report redundant, -y: built-in wins over module
			KCONFIG_CONFIG="${OUT_DIR}/.config" \
				scripts/kconfig/merge_config.sh -m -r -y "${OUT_DIR}/.config" "${frags[@]}"
		fi
	fi
	case "${LIUQIN_KERNELSU}" in
		0) scripts/config --file "${OUT_DIR}/.config" -d KSU ;;
		1) scripts/config --file "${OUT_DIR}/.config" -e KSU ;;
		lkm) scripts/config --file "${OUT_DIR}/.config" -m KSU ;;
	esac
	if [[ "${LIUQIN_DROIDSPACES}" == 1 ]]; then
		local -a overrides=()
		for option in "${droidspaces_options[@]}"; do overrides+=(-e "${option}"); done
		scripts/config --file "${OUT_DIR}/.config" "${overrides[@]}"
	fi
	make "${MAKE_ARGS[@]}" olddefconfig
	if [[ "${LIUQIN_DROIDSPACES}" == 1 ]]; then
		for option in "${droidspaces_options[@]}"; do
			grep -qx "CONFIG_${option}=y" "${OUT_DIR}/.config" ||
				die "DroidSpaces requires CONFIG_${option}=y"
		done
	fi
	case "${LIUQIN_KERNELSU}" in
		0)
			if grep -qE '^CONFIG_KSU=[ym]' "${OUT_DIR}/.config"; then
				die "KernelSU is still enabled; expected a clean (CONFIG_KSU=n) kernel"
			fi
			;;
		1)
			grep -qx 'CONFIG_KSU=y' "${OUT_DIR}/.config" ||
				die "KernelSU dependencies are missing from the selected configuration"
			;;
		lkm)
			grep -qx 'CONFIG_KSU=m' "${OUT_DIR}/.config" ||
				die "KernelSU LKM dependencies are missing from the selected configuration"
			;;
	esac

	# Non fatal sanity checks: the device overlay cannot be built without cape.
	grep -q '^CONFIG_ARCH_CAPE=y' "${OUT_DIR}/.config" ||
		die "CONFIG_ARCH_CAPE is not enabled, the SM8475 platform would not be built"
}

build_image() {
	msg "building kernel image + in-tree modules (-j${JOBS})"
	# The panel shows the build time from this file, so force it to rebuild:
	# otherwise a config-only change leaves a stale stamp on screen and it
	# looks as if the previous image is still running.
	touch init/liuqin_fbtext.c
	make "${MAKE_ARGS[@]}" -j"${JOBS}" Image modules
	if [[ "${LIUQIN_KERNELSU}" == lkm ]]; then
		[ -f "${OUT_DIR}/drivers/kernelsu/kernelsu.ko" ] ||
			die "CONFIG_KSU=m did not produce drivers/kernelsu/kernelsu.ko"
		mkdir -p "${DIST_DIR}"
		cp "${OUT_DIR}/drivers/kernelsu/kernelsu.ko" "${DIST_DIR}/kernelsu.ko"
		msg "staged KernelSU LKM: ${DIST_DIR}/kernelsu.ko"
	fi
}

build_dtbs() {
	msg "building device trees"
	local targets=("${BASE_DTBS[@]}")
	if [ -f "arch/arm64/boot/dts/${DEVICE_OVERLAY}" ]; then
		targets+=("${DEVICE_OVERLAY}")
	else
		msg "note: arch/arm64/boot/dts/${DEVICE_OVERLAY} does not exist yet, building platform dtbs only"
	fi
	make "${MAKE_ARGS[@]}" -j"${JOBS}" "${targets[@]}"
}

collect() {
	mkdir -p "${DIST_DIR}"
	msg "staging artifacts in ${DIST_DIR}"
	cp -v "${OUT_DIR}/arch/arm64/boot/Image" "${DIST_DIR}/" 2>/dev/null || true
	local dtb
	for dtb in "${BASE_DTBS[@]}" ${DEVICE_OVERLAY}; do
		[ -f "${OUT_DIR}/arch/arm64/boot/dts/${dtb}" ] &&
			cp "${OUT_DIR}/arch/arm64/boot/dts/${dtb}" "${DIST_DIR}/"
	done
	if [ -f "${OUT_DIR}/arch/arm64/boot/dts/${DEVICE_OVERLAY}" ]; then
		msg "packing dtbo.img"
		python3 "${MKDTBOIMG}" create "${DIST_DIR}/dtbo.img" \
			--page_size=4096 \
			"${DIST_DIR}"/cape.dtb "${DIST_DIR}"/cape-v2.dtb "${DIST_DIR}"/capep.dtb \
			"${DIST_DIR}/${DEVICE_OVERLAY##*/}"
	fi
	cp "${OUT_DIR}/.config" "${DIST_DIR}/kernel.config"
	ls -l "${DIST_DIR}"
}

case "${1:-all}" in
clean)
	rm -rf "${OUT_DIR}" "${DIST_DIR}"
	;;
config)
	prepare_toolchain
	do_config
	;;
dtbs)
	prepare_toolchain
	build_dtbs
	collect
	;;
all)
	prepare_toolchain
	check_tools
	do_config
	# Drop the previous artifact first: an interrupted build must never leave a
	# stale dist/Image that pack-liuqin.sh would silently package again.
	rm -f "${DIST_DIR}/Image"
	build_image
	build_dtbs
	collect
	;;
*)
	die "usage: $0 [all|config|dtbs|clean]"
	;;
esac
