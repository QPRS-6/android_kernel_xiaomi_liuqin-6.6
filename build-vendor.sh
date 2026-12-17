#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
#
# Build the vendor modules (vendor_dlkm) for the Xiaomi Pad 6 Pro from
# android_kernel_xiaomi_sm8450-modules against our 6.6 kernel tree.
#
# These are the Qualcomm vendor drivers (display/camera/audio/video/wlan/...)
# ported from the 5.10 vendor kernel to 6.6 - they are what lets the *stock*
# vendor userspace (HALs, Adreno blob) keep working with a 6.6 kernel.
#
# Usage:
#   ./build-vendor.sh                # build everything that is wired up
#   ./build-vendor.sh display        # build/copy a single component
#   ./build-vendor.sh collect        # only refresh dist/vendor_dlkm
#
set -euo pipefail

KERNEL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${KERNEL_DIR}"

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
OUT_DIR="${OUT_DIR:-${KERNEL_DIR}/out}"
DIST_DIR="${DIST_DIR:-${KERNEL_DIR}/dist}"
STOCK_DIR="${STOCK_DIR:-${KERNEL_DIR}/../incoming/liuqin}"
QCOM="${MODULES_DIR}/qcom/opensource"
JOBS="${JOBS:-$(nproc)}"
KVER=$(cat "${OUT_DIR}/include/config/kernel.release" 2>/dev/null || echo unknown)
export LOCALVERSION=
STAGE="${DIST_DIR}/vendor_dlkm"

msg() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!!\033[0m %s\n' "$*" >&2; exit 1; }

[ -d "${QCOM}" ] || die "modules tree not found: ${QCOM}"
[ -f "${OUT_DIR}/.config" ] || die "kernel not configured, run ./build-liuqin.sh config"
if [ -z "${TOOLCHAIN_ROOT:-}" ]; then
	if [ -x "${KERNEL_DIR}/../toolchains/clang-r510928/bin/clang" ]; then
		TOOLCHAIN_ROOT="${KERNEL_DIR}/../toolchains"
	elif [ -x "${KERNEL_DIR}/../../toolchains/clang-r510928/bin/clang" ]; then
		TOOLCHAIN_ROOT="${KERNEL_DIR}/../../toolchains"
	else
		TOOLCHAIN_ROOT="${KERNEL_DIR}/../toolchains"
	fi
fi
TOOLCHAIN_BIN="${LIUQIN_TOOLCHAIN:-${TOOLCHAIN_ROOT}/clang-r510928/bin}"
export PATH="${TOOLCHAIN_BIN}:${TOOLCHAIN_ROOT}/local/bin:${PATH}"

# vendor code does not survive CONFIG_WERROR, and KBUILD_EXTRA_SYMBOLS wires the
# cross component symbol dependencies (camera/display/... need mmrm).
KMAKE=(make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 LOCALVERSION=
	KCFLAGS=-Wno-error -j"${JOBS}" modules)

build_mmrm() {
	msg "mmrm-driver"
	"${KMAKE[@]}" M="${QCOM}/mmrm-driver" MMRM_ROOT="${QCOM}/mmrm-driver"
}

build_display() {
	msg "display-drivers -> msm_drm.ko"
	# the vendor display code includes <clk-regmap.h>, which lives in the clock
	# driver's private include dir in 6.6
	"${KMAKE[@]}" M="${QCOM}/display-drivers" \
		DISPLAY_ROOT="${QCOM}/display-drivers" \
		KCFLAGS="-Wno-error -I${KERNEL_DIR}/drivers/clk/qcom -I${KERNEL_DIR}/include/linux" \
		KBUILD_EXTRA_SYMBOLS="${QCOM}/mmrm-driver/Module.symvers"
}

build_audio() {
	msg "audio-kernel -> audio_dlkm"
	"${KMAKE[@]}" M="${QCOM}/audio-kernel" \
		AUDIO_ROOT="${QCOM}/audio-kernel" MODNAME=audio_dlkm
}

build_video() {
	msg "video-driver"
	# Use real WAIPIO/IRIS2 configuration and retain compiler/modpost checks.
	make -C "${KERNEL_DIR}" O="${OUT_DIR}" ARCH=arm64 LLVM=1 LOCALVERSION= \
		M="${QCOM}/video-driver" VIDEO_ROOT="${QCOM}/video-driver" \
		KBUILD_EXTRA_SYMBOLS="${QCOM}/mmrm-driver/Module.symvers" \
		-j"${JOBS}" modules
}

build_camera() {
	msg "camera-kernel -> camera"
	"${KMAKE[@]}" M="${QCOM}/camera-kernel" \
		CAMERA_KERNEL_ROOT="${QCOM}/camera-kernel" \
		SYNX_ROOT="${QCOM}/synx-kernel" \
		KERNEL_ROOT="${KERNEL_DIR}" MODNAME=camera \
		KBUILD_EXTRA_SYMBOLS="${QCOM}/mmrm-driver/Module.symvers ${QCOM}/synx-kernel/Module.symvers"
}

build_cvp() {
	msg "cvp-kernel"
	"${KMAKE[@]}" M="${QCOM}/cvp-kernel" \
		KBUILD_EXTRA_SYMBOLS="${QCOM}/mmrm-driver/Module.symvers"
}

build_launch_boost() {
	msg "launch-boost"
	"${KMAKE[@]}" M="${QCOM}/launch-boost" KBUILD_EXTRA_SYMBOLS=
}

build_smcinvoke() {
	msg "smcinvoke"
	"${KMAKE[@]}" M="${QCOM}/smcinvoke" KBUILD_EXTRA_SYMBOLS=
}

build_synx() {
	msg "synx-kernel"
	"${KMAKE[@]}" M="${QCOM}/synx-kernel" KBUILD_EXTRA_SYMBOLS=
}

build_eva() {
	msg "eva-kernel"
	"${KMAKE[@]}" M="${QCOM}/eva-kernel" \
		EVA_ROOT="${QCOM}/eva-kernel" \
		SYNX_ROOT="${QCOM}/synx-kernel" \
		KBUILD_EXTRA_SYMBOLS="${QCOM}/mmrm-driver/Module.symvers ${QCOM}/synx-kernel/Module.symvers"
}

collect() {
	local moddir="${STAGE}/lib/modules/${KVER}"
	msg "staging modules into ${moddir}"
	rm -rf "${STAGE}"
	mkdir -p "${moddir}"
	# every .ko produced by the vendor module builds
	find "${QCOM}" -name '*.ko' -newer "${OUT_DIR}/.config" -print0 |
		while IFS= read -r -d '' ko; do
			cp "${ko}" "${moddir}/"
		done
	# the in-tree modules our kernel builds that belong on vendor_dlkm
	if [ -d "${OUT_DIR}" ]; then
		find "${OUT_DIR}" -name '*.ko' -print0 |
			while IFS= read -r -d '' ko; do
				cp -n "${ko}" "${moddir}/" 2>/dev/null || true
			done
	fi
	# never ship the mainline DRM driver, it fights with the vendor msm_drm
	rm -f "${moddir}/msm.ko"

	( cd "${moddir}" && ls *.ko 2>/dev/null | sort > modules.load )
	depmod -b "${STAGE}" "${KVER}" 2>/dev/null || true
	msg "$(ls "${moddir}"/*.ko 2>/dev/null | wc -l) module(s) staged"
}

################################################################################
## vendor_boot vendor ramdisk
#
# liuqin's vendor_dlkm partition is only 27 MiB, so the modules live in the
# vendor_boot vendor ramdisk instead - exactly like the stock image, whose
# ramdisk carries 352 modules (`lib/modules/*.ko` + modules.load).
RAMDISK_STAGE="${DIST_DIR}/vendor_ramdisk_stage"
STRIP="${TOOLCHAIN_BIN}/llvm-strip"

build_vendor_ramdisk() {
	msg "building the vendor_boot ramdisk"
	[ -f "${STOCK_DIR}/vendor_boot.img" ] ||
		die "stock vendor_boot not found: ${STOCK_DIR}/vendor_boot.img"
	rm -rf "${RAMDISK_STAGE}"
	mkdir -p "${RAMDISK_STAGE}/lib/modules"
	# Keep the ROM's first-stage fstab and AVB keys. A modules-only ramdisk
	# loses them and init exits before it can mount /system, even if every
	# module loads correctly. Never copy the stock 5.10 modules themselves.
	local restore_args=()
	# Keep the stock 5.10 formattable flags. fs_mgr only formats a partition
	# that has no usable filesystem; removing the flags makes a clean first
	# boot (erased metadata/userdata) fail instead. ALLOW_FORMAT=0 is a
	# bring-up-only opt-out that must not be used for release images.
	[ "${ALLOW_FORMAT:-1}" = 1 ] || restore_args+=(--no-format)
	python3 "${KERNEL_DIR}/tools/liuqin/restore_vendor_ramdisk.py" \
		"${restore_args[@]}" "${STOCK_DIR}/vendor_boot.img" "${RAMDISK_STAGE}"

	local staged=0
	# EXCLUDE: space separated module basenames to leave out of the ramdisk.
	# Default: the big vendor display/GPU drivers, because a probe failure in
	# them panics before we have any way to read a log on this device.
	local exclude="${EXCLUDE:-msm_drm.ko msm_kgsl.ko msm-mmrm.ko synaptics_tcm_reflash.ko}"
	add_module() {
		local ko="$1"
		[ -f "${ko}" ] || return 0
		local name
		name=$(basename "${ko}")
		[ "${name}" = "msm.ko" ] && return 0   # clashes with the vendor msm_drm
		case " ${exclude} " in *" ${name} "*) return 0 ;; esac
		"${STRIP}" --strip-debug -o "${RAMDISK_STAGE}/lib/modules/${name}" "${ko}"
		staged=$((staged + 1))
	}

	# 1. every module our kernel built (unless MODLIST narrows it down).
	#    The vendor kernel keeps its drivers as modules too (the stock ramdisk
	#    carries 352 of them), and a missing one (arm-smmu, qcom-scn, smem...)
	#    breaks first stage mount.
	if [ -z "${MODLIST:-}" ]; then
		while IFS= read -r -d '' ko; do
			add_module "${ko}"
		done < <(find "${OUT_DIR}" -name '*.ko' -print0 2>/dev/null)
	fi

	# MODLIST=<file>: only ship the modules named in that file (e.g. the stock
	# vendor_boot modules.load, the vendor list of first stage modules in
	# dependency order). Everything else stays out, so a crash cannot come from
	# a module we did not need.
	if [ -n "${MODLIST:-}" ] && [ -f "${MODLIST}" ]; then
		msg "restricting the module set to ${MODLIST}"
		while IFS= read -r name; do
			[ -n "${name}" ] || continue
			add_module "$(find "${OUT_DIR}" "${QCOM}" -name "${name}" -print -quit 2>/dev/null)"
		done < "${MODLIST}"
		# 5.10 -> 6.6 renames (the stock list says ufs_qcom.ko / msm-geni-se.ko,
		# this tree has ufs-qcom.ko and split geni drivers) plus the SM8450
		# platform plumbing without which UFS never probes: clock controller,
		# RPMh clocks/regulators/power domains and the UFS PHY. The stock
		# ramdisk has all of them; the first bring-up image did not, so
		# first-stage init could not mount /system. depmod sorts the load order
		# out through modules.dep.
		PLATFORM_MODULES="gcc-sm8450.ko clk-rpmh.ko rpmhpd.ko rpmh-regulator.ko
			icc-rpmh.ko icc-bcm-voter.ko phy-qcom-qmp-ufs.ko pinctrl-sm8450.ko
			pinctrl-msm.ko qcom-scm.ko ufs-qcom.ko spi-msm-geni.ko
			i2c-msm-geni.ko pstore_blk.ko"
		for name in ${EXTRA_MODULES:-${PLATFORM_MODULES}}; do
			add_module "$(find "${OUT_DIR}" "${QCOM}" -name "${name}" -print -quit 2>/dev/null)"
		done
	fi

	# 2. the vendor modules (display/GPU, audio/camera/wlan once ported)
	if [ -z "${MODLIST:-}" ]; then
		while IFS= read -r -d '' ko; do
			add_module "${ko}"
		done < <(find "${QCOM}" -name '*.ko' -print0 2>/dev/null)

		# 2b. the vendor drivers that live in the kernel tree (KGSL)
		add_module "${OUT_DIR}/drivers/gpu/msm/msm_kgsl.ko"
	fi

	# 3. dependency metadata + the load list
	( cd "${RAMDISK_STAGE}/lib/modules" && ls *.ko | sort > modules.load )
	if command -v depmod >/dev/null; then
		local tmp
		tmp=$(mktemp -d)
		mkdir -p "${tmp}/lib/modules/${KVER}"
		cp "${RAMDISK_STAGE}"/lib/modules/*.ko "${tmp}/lib/modules/${KVER}/"
		depmod -b "${tmp}" "${KVER}" 2>/dev/null || true
		cp "${tmp}/lib/modules/${KVER}"/modules.* "${RAMDISK_STAGE}/lib/modules/" 2>/dev/null || true
		rm -rf "${tmp}"
	fi
	msg "${staged} module(s) staged"

	( cd "${RAMDISK_STAGE}" && find . | cpio -o -H newc --owner=0:0 --quiet ) |
		lz4 -l -12 --quiet > "${DIST_DIR}/vendor_ramdisk.lz4"
	msg "vendor_ramdisk.lz4: $(du -h "${DIST_DIR}/vendor_ramdisk.lz4" | cut -f1)"

	# the same module set is what vendor_dlkm carries, so modprobe keeps working
	# after first stage (vendor_ramdisk_stage is reused by pack-liuqin.sh)
	msg "vendor_dlkm set: $(ls "${RAMDISK_STAGE}"/lib/modules/*.ko | wc -l) modules, "
}



case "${1:-all}" in
all)
	build_mmrm
	build_display
	build_audio
	build_video
	build_synx
	build_smcinvoke
	build_launch_boost
	build_camera
	build_eva
	if [ "${COLLECT:-1}" = 1 ]; then
		collect
	else
		msg "skipping vendor_dlkm staging (COLLECT=0)"
	fi
	;;
mmrm) build_mmrm ;;
display) build_display ;;
audio) build_audio ;;
video) build_video ;;
camera) build_synx; build_camera ;;
cvp) build_cvp ;;
synx) build_synx ;;
smcinvoke) build_smcinvoke ;;
launch-boost) build_launch_boost ;;
eva) build_eva ;;
collect) collect ;;
ramdisk) build_vendor_ramdisk ;;
*) die "usage: $0 [all|mmrm|display|audio|video|camera|cvp|synx|smcinvoke|launch-boost|eva|collect|ramdisk]" ;;
esac
