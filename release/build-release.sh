#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
#
# Reproduce the liuqin 6.6 release images (boot.img + vendor_boot.img) from a
# clean clone. Inputs that must be supplied by the caller:
#   STOCK_DIR  - stock boot.img, vendor_boot.img and dtbo.img for this device
#   TOOLCHAIN  - AOSP clang-r510928/bin (see BUILD-LIUQIN.md)
#   MODULES_DIR- android_kernel_xiaomi_liuqin-modules checkout
#
# The kernel source, all patches, the ramdisk overlay/scripts and the packing
# logic live in git. Stock images and the compiler are deliberately not
# committed (too large and not ours to redistribute).
#
# Usage:
#   STOCK_DIR=../incoming/liuqin MODULES_DIR=../android_kernel_xiaomi_liuqin-modules \
#     ./release/build-release.sh
#
set -euo pipefail

RELEASE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
KERNEL_DIR="$(dirname "${RELEASE_DIR}")"
ROOT_DIR="$(dirname "${KERNEL_DIR}")"
cd "${KERNEL_DIR}"

STOCK_DIR="${STOCK_DIR:-${ROOT_DIR}/incoming/liuqin}"
MODULES_DIR="${MODULES_DIR:-${ROOT_DIR}/android_kernel_xiaomi_liuqin-modules}"
TOOLCHAIN="${TOOLCHAIN:-${ROOT_DIR}/toolchains/clang-r510928/bin}"
OUT_DIR="${OUT_DIR:-${KERNEL_DIR}/out}"
DIST_DIR="${DIST_DIR:-${KERNEL_DIR}/dist}"
JOBS="${JOBS:-$(nproc)}"
# Match the release kernel name and suppress the trailing "+".
export LOCALVERSION=
export PATH="${TOOLCHAIN}:${ROOT_DIR}/toolchains/local/bin:${PATH}"

# Keep the verified production module inventory in vendor_boot.  The current
# clean3 defconfig also builds KUnit/unit-test and debug-only modules; they
# are compiled and validated by the kernel build but were never shipped in the
# validated release ramdisk, so leave them out of the first-stage module set.
PRODUCTION_EXCLUDE="synaptics_tcm_reflash.ko clk-gate_test.ko clk_test.ko debugcc-waipio.ko dev_addr_lists_test.ko ext4-inode-test.ko fat_test.ko f_fs_ipc_log.ko hid-uclogic-test.ko iio-test-format.ko input_test.ko kunit-example-test.ko kunit.ko kunit-test.ko lib_test.ko msm_show_epoch.ko msm_show_resume_irq.ko pstore_blk.ko pstore_zone.ko qcom_iommu_debug.ko rdbg.ko regmap-kunit.ko soc-topology-test.ko soc-utils-test.ko time_test.ko"

msg() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!!\033[0m %s\n' "$*" >&2; exit 1; }

[ -x "${TOOLCHAIN}/clang" ] || die "clang not found: ${TOOLCHAIN}/clang"
[ -f "${STOCK_DIR}/boot.img" ] || die "stock boot.img not found: ${STOCK_DIR}"
[ -f "${STOCK_DIR}/vendor_boot.img" ] || die "stock vendor_boot.img not found: ${STOCK_DIR}"
[ -d "${MODULES_DIR}/qcom/opensource" ] || die "modules tree not found: ${MODULES_DIR}"

mkdir -p "${DIST_DIR}" "${RELEASE_DIR}/inputs"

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
	JOBS="${JOBS}" "${KERNEL_DIR}/build-vendor.sh"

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
export LIUQIN_HANDOFF_INIT_RC="${RELEASE_DIR}/boot-final.rc"
export LIUQIN_FIRST_STAGE_LOAD="${RELEASE_DIR}/first-stage.load"
export LIUQIN_HANDOFF_SCRIPTS="${RELEASE_DIR}/WCNSS_qcom_cfg.ini:${RELEASE_DIR}/vendor-overlay/audio_policy_configuration.xml:${RELEASE_DIR}/millet_block:${RELEASE_DIR}/millet_mask.sh:${RELEASE_DIR}/crash_dump.rule"
export LIUQIN_ENABLE_SMCINVOKE=1 LIUQIN_ENABLE_LAUNCH_BOOST=1
export LIUQIN_FIRST_STAGE_DROP=camera.ko
export LIUQIN_EXTRA_MODULES="nanosic_driver.ko:ispv3_cam_dev.ko:ispv3_mfd_dev.ko:cnss_prealloc.ko"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="${KERNEL_DIR}/tools/liuqin"
rm -rf "${LIUQIN_MODULE_STAGE}"
python3 -u "${RELEASE_DIR}/rebuild-ramdisk.py" | tee "${DIST_DIR}/release-ramdisk.log"

msg "packing boot.img / vendor_boot.img / dtbo.img / vbmeta.img"
STOCK_DIR="${STOCK_DIR}" DIST_DIR="${DIST_DIR}" MODULES_DIR="${MODULES_DIR}" \
	"${KERNEL_DIR}/pack-liuqin.sh" --no-vendor-dlkm

( cd "${DIST_DIR}" && sha256sum boot.img vendor_boot.img dtbo.img vbmeta.img \
	> SHA256SUMS.release )
msg "artifacts in ${DIST_DIR}"
cat "${DIST_DIR}/SHA256SUMS.release"
