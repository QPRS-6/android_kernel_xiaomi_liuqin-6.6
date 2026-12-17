#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
#
# Reproduce the liuqin 6.6 release images (boot.img + vendor_boot.img) from a
# clean clone. Inputs that must be supplied by the caller:
#   STOCK_DIR  - stock OS3.0.7.0.VMYCNXM boot.img, vendor_boot.img and dtbo.img
#                (optionally vbmeta-stock.img/vbmeta.img for the vbmeta copy)
#   TOOLCHAIN  - AOSP clang-r510928/bin (see BUILD-LIUQIN.md; auto-detected in
#                ../toolchains or ../../toolchains when not set)
#   MODULES_DIR- android_kernel_xiaomi_liuqin-modules checkout
#   STOCK_VBMETA - optional exact stock vbmeta path (default: STOCK_DIR/vbmeta-stock.img
#                or STOCK_DIR/vbmeta.img)
#
# The kernel source, all patches, the ramdisk overlay/scripts and the packing
# logic live in git. Stock images and the compiler are deliberately not
# committed (too large and not ours to redistribute).
#
# The platform DTB carrier is reproduced from the stock OS3.0.7.0 vendor_boot
# DTB (285dcdb0...) by applying the camera GPIO binding and EVA ICC bindings,
# and checked against the release DTB hash (ce0b99d0...) before packing.
#
# Usage:
#   STOCK_DIR=../incoming/liuqin MODULES_DIR=../android_kernel_xiaomi_liuqin-modules \
#     ./release/build-release.sh [--clean] [--allow-prepared]
#
set -euo pipefail

RELEASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
KERNEL_DIR="$(dirname "${RELEASE_DIR}")"
ROOT_DIR="$(dirname "${KERNEL_DIR}")"
cd "${KERNEL_DIR}"

msg() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!!\033[0m %s\n' "$*" >&2; exit 1; }

CLEAN=0
ALLOW_BOOTSTRAP_RELEASE="${ALLOW_BOOTSTRAP_RELEASE:-0}"
while [ "$#" -gt 0 ]; do
	case "$1" in
		--clean) CLEAN=1 ;;
		--allow-prepared) ALLOW_BOOTSTRAP_RELEASE=1 ;;
		-h|--help)
			awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next }
			     NR > 1 { exit }' "${BASH_SOURCE[0]}"
			exit 0
			;;
		*) die "unknown option: $1" ;;
	esac
	shift
done

STOCK_DIR="${STOCK_DIR:-${ROOT_DIR}/incoming/liuqin}"
MODULES_DIR="${MODULES_DIR:-${ROOT_DIR}/android_kernel_xiaomi_liuqin-modules}"
OUT_DIR="${OUT_DIR:-${KERNEL_DIR}/out}"
DIST_DIR="${DIST_DIR:-${KERNEL_DIR}/dist}"
JOBS="${JOBS:-$(nproc)}"

if [ -z "${TOOLCHAIN:-}" ]; then
	for candidate in \
		"${ROOT_DIR}/toolchains/clang-r510928/bin" \
		"${ROOT_DIR}/../toolchains/clang-r510928/bin" \
		"${KERNEL_DIR}/../toolchains/clang-r510928/bin"; do
		if [ -x "${candidate}/clang" ]; then
			TOOLCHAIN="${candidate}"
			break
		fi
	done
fi
[ -n "${TOOLCHAIN:-}" ] && [ -x "${TOOLCHAIN}/clang" ] ||
	die "clang not found; set TOOLCHAIN=/path/to/clang-r510928/bin"
CLANG_DIR="$(dirname -- "${TOOLCHAIN}")"
TOOLCHAIN_ROOT="$(dirname -- "${CLANG_DIR}")"
# Match the release kernel name and suppress the trailing "+".
export LOCALVERSION=
export CLANG_DIR TOOLCHAIN_ROOT TOOLCHAIN LIUQIN_TOOLCHAIN="${TOOLCHAIN}"
export OUT_DIR DIST_DIR
export PATH="${TOOLCHAIN}:${TOOLCHAIN_ROOT}/local/bin:${PATH}"

# Keep the verified production module inventory in vendor_boot.  The current
# clean3 defconfig also builds KUnit/unit-test and debug-only modules; they
# are compiled and validated by the kernel build but were never shipped in the
# validated release ramdisk, so leave them out of the first-stage module set.
PRODUCTION_EXCLUDE="synaptics_tcm_reflash.ko clk-gate_test.ko clk_test.ko debugcc-waipio.ko dev_addr_lists_test.ko ext4-inode-test.ko fat_test.ko f_fs_ipc_log.ko hid-uclogic-test.ko iio-test-format.ko input_test.ko kunit-example-test.ko kunit.ko kunit-test.ko lib_test.ko msm_show_epoch.ko msm_show_resume_irq.ko pstore_blk.ko pstore_zone.ko qcom_iommu_debug.ko rdbg.ko regmap-kunit.ko soc-topology-test.ko soc-utils-test.ko time_test.ko"

STOCK_BOOT_SHA="9dd14961ae15aa10d162711d57972c5c62e7af23f2dabc22bac57b24bc185e4b"
STOCK_VENDOR_BOOT_SHA="752b75972f50a71b58ea0da2f227525f4eb16982fba1ea60449c5f63a8bc1b40"
STOCK_DTBO_SHA="21376daf2630560a1b791b639703b4c9614b19ead265a3ab2e6866858dd5e2c0"

[ -f "${STOCK_DIR}/boot.img" ] || die "stock boot.img not found: ${STOCK_DIR}"
[ -f "${STOCK_DIR}/vendor_boot.img" ] || die "stock vendor_boot.img not found: ${STOCK_DIR}"
[ -f "${STOCK_DIR}/dtbo.img" ] || die "stock dtbo.img not found: ${STOCK_DIR}"
[ -d "${MODULES_DIR}/qcom/opensource" ] || die "modules tree not found: ${MODULES_DIR}"

verify_hash() {
	local label="$1" file="$2" expected="$3" allow="$4" actual
	actual=$(sha256sum "${file}" | awk '{print $1}')
	if [ "${actual}" = "${expected}" ]; then
		msg "${label}: ${actual}"
	elif [ "${allow}" = 1 ]; then
		msg "warning: ${label} ${actual} != stock OS3.0.7.0 ${expected}; continuing for bootstrap"
	else
		die "${label} ${actual} does not match stock OS3.0.7.0 ${expected} (use --allow-prepared only with a prior release image)"
	fi
}
verify_hash "stock boot.img" "${STOCK_DIR}/boot.img" "${STOCK_BOOT_SHA}" "${ALLOW_BOOTSTRAP_RELEASE}"
verify_hash "stock vendor_boot.img" "${STOCK_DIR}/vendor_boot.img" "${STOCK_VENDOR_BOOT_SHA}" "${ALLOW_BOOTSTRAP_RELEASE}"
verify_hash "stock dtbo.img" "${STOCK_DIR}/dtbo.img" "${STOCK_DTBO_SHA}" 0

if [ "${CLEAN}" = 1 ]; then
	msg "clean build: removing generated out/dist/inputs and stub artifacts"
	rm -rf "${OUT_DIR}" "${DIST_DIR}" "${RELEASE_DIR}/inputs"
	find "${RELEASE_DIR}/stub_sla" -maxdepth 1 -type f \
		\( -name '*.ko' -o -name '*.o' -o -name '*.mod' -o -name '*.mod.c' \
		   -o -name 'Module.symvers' -o -name 'modules.order' -o -name '.*.cmd' \) \
		-delete
fi

mkdir -p "${DIST_DIR}" "${RELEASE_DIR}/inputs"
# Never let an interrupted/earlier build supply any final artifact or input.
rm -f "${DIST_DIR}/Image" "${DIST_DIR}/boot.img" "${DIST_DIR}/vendor_boot.img" \
	"${DIST_DIR}/vendor_boot.selfdt.img" "${DIST_DIR}/dtbo.img" \
	"${DIST_DIR}/platform.dtb" "${DIST_DIR}/vendor_ramdisk.lz4" \
	"${DIST_DIR}/vendor-rebuilt.cpio" "${DIST_DIR}/vbmeta-stock.img" \
	"${DIST_DIR}/SHA256SUMS.release" "${RELEASE_DIR}/inputs/reference-vendor.cpio"
# Older builds left a stub_sla module under OUT_DIR; it must never be picked up
# by build-vendor.sh ramdisk as a redundant lib/modules/sla.ko.
rm -rf "${OUT_DIR}/release/stub_sla"

# Always seed from the tracked #176 release config, not from whatever an
# earlier development build left in out/.config. The seed enables QSEECOM,
# the Qualcomm audio stack, NT36532, TMPFS_XATTR and built-in KernelSU
# (LIUQIN_KERNELSU=0 builds a clean kernel, =lkm builds kernelsu.ko).
export CONFIG_SEED="${CONFIG_SEED:-${KERNEL_DIR}/arch/arm64/configs/liuqin_clean3_defconfig}"
msg "seeding the release configuration from ${CONFIG_SEED}"
"${KERNEL_DIR}/build-liuqin.sh" config

msg "release config: drop runtime debug options, keep SCHED_DEBUG for WALT"
for opt in KASAN KFENCE UBSAN SLUB_DEBUG SLUB_DEBUG_ON INIT_ON_ALLOC_DEFAULT_ON \
           INIT_ON_FREE_DEFAULT_ON PM_DEBUG; do
	scripts/config --file "${OUT_DIR}/.config" -d "${opt}" || true
done
scripts/config --file "${OUT_DIR}/.config" -e SCHED_DEBUG
scripts/config --file "${OUT_DIR}/.config" -e BTFM_SLIM
make O="${OUT_DIR}" ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=176 LOCALVERSION= olddefconfig

msg "building Image + in-tree modules"
make O="${OUT_DIR}" ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=176 LOCALVERSION= \
     Image modules -j"${JOBS}"
cp "${OUT_DIR}/arch/arm64/boot/Image" "${DIST_DIR}/Image"
if [ "${LIUQIN_KERNELSU:-0}" = lkm ] &&
   [ -f "${OUT_DIR}/drivers/kernelsu/kernelsu.ko" ]; then
	cp "${OUT_DIR}/drivers/kernelsu/kernelsu.ko" "${DIST_DIR}/kernelsu.ko"
fi

msg "building vendor modules"
MODULES_DIR="${MODULES_DIR}" OUT_DIR="${OUT_DIR}" DIST_DIR="${DIST_DIR}" \
	JOBS="${JOBS}" COLLECT=0 "${KERNEL_DIR}/build-vendor.sh"

msg "building wlan.ko and lb.ko"
# QCA6490 is the WCN6856 PCIe id (0x1103) on liuqin; kiwi_v2 targets a
# different id and is rejected by the firmware.  CONFIG_QCA_CLD_WLAN=m is
# needed by qcacld's Kbuild so the external module actually emits wlan.ko.
make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 LOCALVERSION= KCFLAGS=-Wno-error \
     -j"${JOBS}" M="${MODULES_DIR}/qcom/opensource/wlan/qcacld-3.0" \
     MODNAME=wlan WLAN_ROOT="${MODULES_DIR}/qcom/opensource/wlan/qcacld-3.0" \
     WLAN_PROFILE=default CONFIG_CNSS_QCA6490=y CONFIG_QCA_CLD_WLAN=m modules
[ -f "${MODULES_DIR}/qcom/opensource/wlan/qcacld-3.0/wlan.ko" ] ||
	die "wlan.ko was not produced (check CONFIG_QCA_CLD_WLAN=m)"
make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 LOCALVERSION= \
     KBUILD_BUILD_VERSION=176 -j"${JOBS}" \
     M="${MODULES_DIR}/qcom/opensource/launch-boost" modules

msg "staging the normal vendor ramdisk (stock fstab/AVB + all 6.6 modules)"
# msm_drm/msm_kgsl/msm-mmrm are ABI-verified and required by the release.
STOCK_DIR="${STOCK_DIR}" MODULES_DIR="${MODULES_DIR}" OUT_DIR="${OUT_DIR}" \
	DIST_DIR="${DIST_DIR}" EXCLUDE="${PRODUCTION_EXCLUDE}" \
	"${KERNEL_DIR}/build-vendor.sh" ramdisk

msg "adding the fixed handoff metadata and adb key to the base ramdisk"
python3 "${RELEASE_DIR}/prepare-base.py" \
	--ramdisk "${DIST_DIR}/vendor_ramdisk.lz4" \
	--output "${RELEASE_DIR}/inputs/reference-vendor.cpio"

msg "rebuilding the release vendor ramdisk (preserve module + init.rc)"
export LIUQIN_IMAGE_DIST="${DIST_DIR}"
export LIUQIN_RELEASE_INPUTS="${RELEASE_DIR}/inputs"
export LIUQIN_MODULE_STAGE="${DIST_DIR}/stage"
export LIUQIN_EXTERNAL_MODULES="${MODULES_DIR}"
export LIUQIN_TOOLCHAIN="${TOOLCHAIN}"
msg "building no-op sla placeholder module"
make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=176 LOCALVERSION= \
	M="${RELEASE_DIR}/stub_sla" clean >/dev/null 2>&1 || true
make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=176 LOCALVERSION= \
	-j"${JOBS}" M="${RELEASE_DIR}/stub_sla" modules
export LIUQIN_HANDOFF_INIT_RC="${RELEASE_DIR}/boot-final.rc"
export LIUQIN_FIRST_STAGE_LOAD="${RELEASE_DIR}/first-stage.load"
export LIUQIN_HANDOFF_SCRIPTS="${RELEASE_DIR}/WCNSS_qcom_cfg.ini:${RELEASE_DIR}/vendor-overlay/audio_policy_configuration.xml:${RELEASE_DIR}/stub_sla/sla.ko:${RELEASE_DIR}/millet_block:${RELEASE_DIR}/millet_mask.sh:${RELEASE_DIR}/crash_dump.rule"
export LIUQIN_ENABLE_SMCINVOKE=1 LIUQIN_ENABLE_LAUNCH_BOOST=1
export LIUQIN_FIRST_STAGE_DROP=camera.ko
export LIUQIN_EXTRA_MODULES="nanosic_driver.ko:ispv3_cam_dev.ko:ispv3_mfd_dev.ko:cnss_prealloc.ko"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="${KERNEL_DIR}/tools/liuqin"
rm -rf "${LIUQIN_MODULE_STAGE}"
python3 -u "${RELEASE_DIR}/rebuild-ramdisk.py" | tee "${DIST_DIR}/release-ramdisk.log"

msg "patching stock dtbo: disable absent PMR735B PMIC node"
python3 "${KERNEL_DIR}/tools/liuqin/patch_dtbo_pmr735b.py" \
	"${STOCK_DIR}/dtbo.img" "${DIST_DIR}/dtbo.img"

msg "reproducing the OS3.0.7.0 platform DTB (camera GPIO + EVA ICC)"
DTB_FLAGS=()
if [ "${ALLOW_BOOTSTRAP_RELEASE}" = 1 ]; then
	DTB_FLAGS+=(--allow-prepared)
fi
python3 "${RELEASE_DIR}/rebuild-platform-dtb.py" \
	--stock-vendor-boot "${STOCK_DIR}/vendor_boot.img" \
	--stock-dtbo "${STOCK_DIR}/dtbo.img" \
	--output "${DIST_DIR}/platform.dtb" "${DTB_FLAGS[@]}"

msg "packing boot.img / vendor_boot.img / dtbo.img"
PLATFORM_DTB="${DIST_DIR}/platform.dtb" VENDOR_BOOT_OUT="${DIST_DIR}/vendor_boot.img" \
	STOCK_DIR="${STOCK_DIR}" DIST_DIR="${DIST_DIR}" MODULES_DIR="${MODULES_DIR}" \
	DTBO_FROM_SOURCE=1 "${KERNEL_DIR}/pack-liuqin.sh" --no-vendor-dlkm
python3 "${RELEASE_DIR}/rebuild-platform-dtb.py" \
	--verify-vendor-boot "${DIST_DIR}/vendor_boot.img" --output "${DIST_DIR}/platform.dtb"

msg "staging stock vbmeta (never ship the generated empty vbmeta.img)"
VBMETA_SOURCE="${STOCK_VBMETA:-}"
if [ -z "${VBMETA_SOURCE}" ]; then
	for candidate in "${STOCK_DIR}/vbmeta-stock.img" "${STOCK_DIR}/vbmeta.img"; do
		if [ -f "${candidate}" ]; then
			VBMETA_SOURCE="${candidate}"
			break
		fi
	done
fi
rm -f "${DIST_DIR}/vbmeta.img"
ARTIFACTS=(boot.img vendor_boot.img dtbo.img platform.dtb)
if [ -n "${VBMETA_SOURCE}" ] && [ -f "${VBMETA_SOURCE}" ]; then
	cp -f "${VBMETA_SOURCE}" "${DIST_DIR}/vbmeta-stock.img"
	ARTIFACTS+=(vbmeta-stock.img)
else
	msg "warning: no stock vbmeta found in ${STOCK_DIR} (or STOCK_VBMETA); no vbmeta image emitted"
fi
( cd "${DIST_DIR}" && sha256sum "${ARTIFACTS[@]}" > SHA256SUMS.release )
msg "artifacts in ${DIST_DIR}"
cat "${DIST_DIR}/SHA256SUMS.release"
