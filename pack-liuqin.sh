#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0
#
# Assemble flashable images for the Xiaomi Pad 6 Pro (liuqin) from a 6.6 build:
#
#   boot.img       : our Image + the stock ramdisk (boot header v4)
#   dtbo.img       : stock liuqin overlays (the vendor modules are 5.10 code, so
#                    the stock devicetree is what they expect)
#   vbmeta.img     : fresh vbmeta with AVB verification disabled
#   vendor_dlkm.img: (optional) ext4 image with the 6.6 vendor modules
#
# Usage:
#   ./pack-liuqin.sh                       # uses ../incoming/liuqin as stock dir
#   STOCK_DIR=/path ./pack-liuqin.sh
#   ./pack-liuqin.sh --no-vendor-dlkm
#   BOOT_RAMDISK=/path/to/test-ramdisk FORCE_NORMAL_BOOT=1 ./pack-liuqin.sh --no-vendor-dlkm
#
set -euo pipefail

KERNEL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${KERNEL_DIR}"

DIST_DIR="${DIST_DIR:-${KERNEL_DIR}/dist}"
STOCK_DIR="${STOCK_DIR:-${KERNEL_DIR}/../incoming/liuqin}"
WORK_DIR="${WORK_DIR:-${KERNEL_DIR}/out/pack}"
TOOLS="${KERNEL_DIR}/tools/liuqin"
IMAGE="${DIST_DIR}/Image"

# vendor_dlkm partition is 27 MiB on liuqin (fastboot getvar partition-size:vendor_dlkm)
VENDOR_DLKM_SIZE="${VENDOR_DLKM_SIZE:-28311552}"
# liuqin's vendor_dlkm is only 27 MiB: the modules are shipped in the
# vendor_boot vendor ramdisk instead. The command-line skip wins over the
# environment, so --no-vendor-dlkm cannot accidentally produce a flash target.
DO_VENDOR_DLKM="${VENDOR_DLKM:-1}"
[ "${1:-}" = "--no-vendor-dlkm" ] && DO_VENDOR_DLKM=0

# fw_devlink refuses to call ->probe() at all while any devicetree supplier of
# the node is still unbound, so every "missing resource" shows up as a silent
# -EPROBE_DEFER and the driver's own error path never runs (this is what hid
# the eUSB2 PHY problem for several rounds). Permissive mode lets the probe
# run and report what it actually could not find. Drop the switch once the
# devicetree is clean.
BOOT_CMDLINE="${BOOT_CMDLINE:-fw_devlink=permissive loglevel=3 quiet printk.devkmsg=on}"
# The first-stage init only imports the vendor-module handoff wrapper when this
# boot.img cmdline token is present.  Without it the stock init.rc path runs
# with incompatible 5.10 vendor modules and the device stops at the logo.
HANDOFF_INIT_RC="${HANDOFF_INIT_RC:-/dev/liuqin-module-handoff/init.rc}"
if ! printf '%s' "${BOOT_CMDLINE}" | grep -q 'androidboot.init_rc='; then
	BOOT_CMDLINE="${BOOT_CMDLINE} androidboot.init_rc=${HANDOFF_INIT_RC}"
fi
if [ "${FORCE_NORMAL_BOOT:-0}" = 1 ]; then
	case "${BOOT_CMDLINE}" in
		*androidboot.force_normal_boot=*) printf 'Conflicting BOOT_CMDLINE normal-boot flag\n' >&2; exit 1 ;;
	esac
	BOOT_CMDLINE="${BOOT_CMDLINE} androidboot.force_normal_boot=1"
fi

msg() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m!!!\033[0m %s\n' "$*" >&2; exit 1; }

[ -f "${IMAGE}" ] || die "${IMAGE} not found, run ./build-liuqin.sh first"
[ -f "${STOCK_DIR}/boot.img" ] || die "${STOCK_DIR}/boot.img not found"
mkdir -p "${DIST_DIR}" "${WORK_DIR}"

################################################################################
## boot.img
msg "unpacking the stock boot image for its ramdisk and header arguments"
rm -rf "${WORK_DIR}/boot"
BOOT_ARGS=$(python3 "${TOOLS}/unpack_bootimg.py" \
	--boot_img "${STOCK_DIR}/boot.img" --out "${WORK_DIR}/boot" \
	--format mkbootimg)
[ -f "${WORK_DIR}/boot/ramdisk" ] || die "stock ramdisk not extracted"
SELECTED_BOOT_RAMDISK="${BOOT_RAMDISK:-${WORK_DIR}/boot/ramdisk}"
[ -f "${SELECTED_BOOT_RAMDISK}" ] || die "boot ramdisk override not found: ${SELECTED_BOOT_RAMDISK}"
if [ -n "${BOOT_RAMDISK:-}" ]; then
	msg "using explicit test boot ramdisk: ${SELECTED_BOOT_RAMDISK}"
fi

# The 6.6 first boot can spend >60 s in ART's first-boot dexopt under I/O
# pressure; the framework watchdog then kills and restarts system_server before
# the package update can finish.  Scale the framework timeouts exactly like a
# slow emulator.  Set BOOT_TIMEOUT_MULTIPLIER=0 only for a controlled test that
# deliberately wants the stock 1x timeout.
BOOT_TIMEOUT_MULTIPLIER="${BOOT_TIMEOUT_MULTIPLIER:-10}"
if [ "${BOOT_TIMEOUT_MULTIPLIER}" != 0 ]; then
	msg "scaling framework watchdog timeouts: ro.hw_timeout_multiplier=${BOOT_TIMEOUT_MULTIPLIER}"
	python3 "${TOOLS}/add_boot_prop.py" \
		"${SELECTED_BOOT_RAMDISK}" "${WORK_DIR}/boot/ramdisk.timeout" \
		"ro.hw_timeout_multiplier=${BOOT_TIMEOUT_MULTIPLIER}"
	SELECTED_BOOT_RAMDISK="${WORK_DIR}/boot/ramdisk.timeout"
fi

# unpack_bootimg prints the arguments needed to rebuild the image; reuse the
# version fields and build the rest ourselves (the stock cmdline is empty and
# quoting its empty value through the shell is fragile)
OS_VERSION=$(printf '%s' "${BOOT_ARGS}" | grep -o -- '--os_version [^ ]*' | awk '{print $2}')
OS_PATCH=$(printf '%s' "${BOOT_ARGS}" | grep -o -- '--os_patch_level [^ ]*' | awk '{print $2}')
msg "repacking boot.img (os_version ${OS_VERSION:-12.0.0}, patch ${OS_PATCH:-2025-09})"
python3 "${TOOLS}/mkbootimg.py" \
	--header_version 4 \
	--os_version "${OS_VERSION:-12.0.0}" \
	--os_patch_level "${OS_PATCH:-2025-09}" \
	--cmdline "${BOOT_CMDLINE}" \
	--kernel "${IMAGE}" \
	--ramdisk "${SELECTED_BOOT_RAMDISK}" \
	--output "${DIST_DIR}/boot.img"

################################################################################
## dtbo.img
#
# The dtbo overlay is applied on top of the platform DTB that lives in
# vendor_boot, so the two must come from the same source. We take the platform
# dtb from ${STOCK_DIR}/vendor_boot.img, therefore the dtbo must come from the
# same place. Set DTBO_FROM_SOURCE=1 to ship a dtbo built from our devicetree
# instead (only when you also rebuild the platform dtb).
if [ "${DTBO_FROM_SOURCE:-0}" != 1 ] && [ -f "${STOCK_DIR}/dtbo.img" ]; then
	msg "using ${STOCK_DIR}/dtbo.img (must pair with that vendor_boot's dtb)"
	cp -f "${STOCK_DIR}/dtbo.img" "${DIST_DIR}/dtbo.img"
elif [ -f "${DIST_DIR}/dtbo.img" ]; then
	msg "keeping the dtbo.img built from source"
elif [ -f "${STOCK_DIR}/dtbo.img" ]; then
	cp -f "${STOCK_DIR}/dtbo.img" "${DIST_DIR}/dtbo.img"
	msg "using ${STOCK_DIR}/dtbo.img"
else
	msg "warning: no dtbo.img available"
fi

################################################################################
## vbmeta.img
msg "generating vbmeta.img with AVB verification disabled (flags=2)"
python3 "${TOOLS}/avbtool.py" make_vbmeta_image \
	--flags 2 --padding_size 4096 --algorithm NONE \
	--output "${DIST_DIR}/vbmeta.img"

################################################################################
## vendor_boot.img (modules live in its vendor ramdisk, see build-vendor.sh)
if [ -f "${DIST_DIR}/vendor_ramdisk.lz4" ]; then
	msg "repacking vendor_boot.img with our modules"
	rm -rf "${WORK_DIR}/vendor_boot"
	# SELF_DT=1 replaces the stock dtb section with the platform devicetree we
	# build ourselves. The bootloader expects the platform devicetrees as a
	# plain concatenation of FDT blobs with *no* padding between them (the stock
	# section is 14 such blobs, 6443739 bytes, each starting right where the
	# previous one ends). The dtbo partition, by contrast, uses the mkdtboimg
	# table-of-contents format - feeding a TOC image to the vendor_boot dtb
	# section makes ABL skip the boot and sit in fastboot.
	if [ -n "${PLATFORM_DTB:-}" ]; then
		# A pre-patched platform devicetree (see tools/liuqin/patch_platform_dtb.py).
		# The ABL applies the stock overlay on top of it, so all the labels the
		# overlay needs must still be there - the tool verifies that.
		msg "dtb section: ${PLATFORM_DTB}"
		[ -f "${PLATFORM_DTB}" ] || die "${PLATFORM_DTB} not found"
		rm -f "${WORK_DIR}/dtb.self.img"
		cat "${PLATFORM_DTB}" > "${WORK_DIR}/dtb.self.img"
		VB_DTB="${WORK_DIR}/dtb.self.img"
		VB_OUT="${VENDOR_BOOT_OUT:-${DIST_DIR}/vendor_boot.selfdt.img}"
	elif [ "${SELF_DT:-0}" = 1 ]; then
		msg "dtb section: our own devicetree (capep + cape + cape-family, plain concat)"
		rm -f "${WORK_DIR}/dtb.self.img"
		cat "${DIST_DIR}/capep.dtb" "${DIST_DIR}/cape.dtb" \
			"${DIST_DIR}/cape-family.dtb" > "${WORK_DIR}/dtb.self.img"
		VB_DTB="${WORK_DIR}/dtb.self.img"
		VB_OUT="${VENDOR_BOOT_OUT:-${DIST_DIR}/vendor_boot.selfdt.img}"
	else
		msg "dtb section: stock (${STOCK_DIR}/vendor_boot.img)"
		VB_DTB="${WORK_DIR}/vendor_boot/dtb"
		VB_OUT="${DIST_DIR}/vendor_boot.img"
	fi
	VB_ARGS=$(python3 "${TOOLS}/unpack_bootimg.py" \
		--boot_img "${STOCK_DIR}/vendor_boot.img" \
		--out "${WORK_DIR}/vendor_boot" --format mkbootimg)
	VB_PAGESIZE=$(printf '%s' "${VB_ARGS}" | grep -o -- '--pagesize [^ ]*' | awk '{print $2}')
	VB_BASE=$(printf '%s' "${VB_ARGS}" | grep -o -- '--base [^ ]*' | awk '{print $2}')
	VB_KOFF=$(printf '%s' "${VB_ARGS}" | grep -o -- '--kernel_offset [^ ]*' | awk '{print $2}')
	VB_ROFF=$(printf '%s' "${VB_ARGS}" | grep -o -- '--ramdisk_offset [^ ]*' | awk '{print $2}')
	VB_TOFF=$(printf '%s' "${VB_ARGS}" | grep -o -- '--tags_offset [^ ]*' | awk '{print $2}')
	VB_DOFF=$(printf '%s' "${VB_ARGS}" | grep -o -- '--dtb_offset [^ ]*' | awk '{print $2}')
	VB_CMDLINE=$(printf '%s' "${VB_ARGS}" | sed -n 's/.*--vendor_cmdline \(.*\) --board.*/\1/p' | tr -d "'")
	VB_BOOTCONFIG="${WORK_DIR}/vendor_boot/bootconfig"
	# Strip the stock serial console and permissive tokens unconditionally;
	# the opt-in switches below can add them back for a debug build only.
	VB_CMDLINE=$(printf '%s' "${VB_CMDLINE}" | sed -E \
		-e 's/(^| )console=ttyMSM0[^ ]*//g' \
		-e 's/(^| )video=vfb[^ ]*//g' \
		-e 's/(^| )androidboot\.selinux=permissive//g' \
		-e 's/(^| )enforcing=0//g' \
		-e 's/(^| )cnss2\.disable_nv_mac=1//g' \
		-e 's/  +/ /g' -e 's/^ //' -e 's/ $//')
	grep -v '^androidboot\.selinux=permissive$' "${VB_BOOTCONFIG}" \
		> "${WORK_DIR}/vendor_boot/bootconfig.enforcing" || true
	VB_BOOTCONFIG="${WORK_DIR}/vendor_boot/bootconfig.enforcing"
	# SELinux enforcing is the default.  The third party policy was written
	# for the 5.10 kernel, so permissive remains an explicit debug switch.
	if [ "${SELINUX_PERMISSIVE:-0}" = 1 ]; then
		msg "selinux: permissive (debug switch)"
		cp "${VB_BOOTCONFIG}" "${WORK_DIR}/vendor_boot/bootconfig.permissive"
		printf 'androidboot.selinux=permissive\n' \
			>> "${WORK_DIR}/vendor_boot/bootconfig.permissive"
		VB_BOOTCONFIG="${WORK_DIR}/vendor_boot/bootconfig.permissive"
		VB_CMDLINE="${VB_CMDLINE} androidboot.selinux=permissive enforcing=0"
	else
		msg "selinux: enforcing"
	fi
	if [ "${FORCE_NORMAL_BOOT:-0}" = 1 ]; then
		msg "normal Android init requested (androidboot.force_normal_boot=1)"
		case "${VB_CMDLINE}" in
			*androidboot.force_normal_boot=*) die "conflicting vendor normal-boot cmdline flag" ;;
		esac
		python3 "${TOOLS}/normal_bootconfig.py" "${VB_BOOTCONFIG}" \
			"${WORK_DIR}/vendor_boot/bootconfig.normal"
		VB_BOOTCONFIG="${WORK_DIR}/vendor_boot/bootconfig.normal"
		VB_CMDLINE="${VB_CMDLINE} androidboot.force_normal_boot=1"
	fi
	# PSTORE_BLK=1: pstore/blk "best effort" mode, writing panic/console output
	# to the partition named by CONFIG_PSTORE_BLK_BLKDEV (dtbo_b here). The
	# driver now defaults to best_effort on and retries until the partition
	# shows up, so no cmdline parameter is needed; keep the switch for older
	# builds where it was built in.
	if [ "${PSTORE_BLK:-0}" = 1 ]; then
		msg "pstore/blk: best_effort on the configured spare partition"
		VB_CMDLINE="${VB_CMDLINE} pstore_blk.best_effort=1"
	fi
	# CONSOLE_TTY0=1: also send the kernel log to the VT console. SimpleDRM
	# binds it to the framebuffer the bootloader left running (see step 5 in
	# liuqin_GKI.config), so panics can be read straight off the LCD.
	if [ "${CONSOLE_TTY0:-0}" = 1 ]; then
		msg "console: extra tty0 for the framebuffer console (debug switch)"
		VB_CMDLINE="${VB_CMDLINE} console=tty0"
	fi
	# DIAG=1: rule out pointer auth / BTI / KASLR problems and keep every
	# message, for the first bring-up boots.
	# LIUQIN bring-up: fw_devlink also has to be permissive here, the
	# vendor_boot cmdline is the one the bootloader actually merges (see the
	# note further down for the boot.img header).
	VB_CMDLINE="${VB_CMDLINE} fw_devlink=permissive"
	if [ "${DIAG:-0}" = 1 ]; then
		msg "diag: arm64.nopauth nokaslr ignore_loglevel"
		VB_CMDLINE="${VB_CMDLINE} arm64.nopauth arm64.nobti nokaslr ignore_loglevel"
	fi
	# Isolated diagnostics only: g_serial owns the UDC, so Android configfs
	# and ADB cannot bind it until the serial gadget is explicitly disabled.
	# Keep this off in ordinary packages, and validate the matching config
	# rather than assuming that a console= parameter enables the driver.
	if [ "${USB_SERIAL_CONSOLE:-0}" = 1 ]; then
		msg "temporary kernel USB console: ttyGS0 (UDC reserved for g_serial)"
		VB_CMDLINE=$(python3 "${TOOLS}/usb_console_cmdline.py" \
			"${DIST_DIR}/kernel.config" "${VB_CMDLINE}")
	fi
	python3 "${TOOLS}/mkbootimg.py" \
		--header_version 4 \
		--pagesize "${VB_PAGESIZE:-0x00001000}" \
		--base "${VB_BASE:-0x00000000}" \
		--kernel_offset "${VB_KOFF:-0x00008000}" \
		--ramdisk_offset "${VB_ROFF:-0x01000000}" \
		--tags_offset "${VB_TOFF:-0x00000100}" \
		--dtb_offset "${VB_DOFF:-0x0000000001f00000}" \
		--vendor_cmdline "${VB_CMDLINE}" \
		--board "" \
		--ramdisk_type 1 \
		--ramdisk_name "" \
		--vendor_ramdisk_fragment "${DIST_DIR}/vendor_ramdisk.lz4" \
		--dtb "${VB_DTB}" \
		--vendor_bootconfig "${VB_BOOTCONFIG}" \
		--vendor_boot "${VB_OUT}"
else
	msg "note: dist/vendor_ramdisk.lz4 missing, run ./build-vendor.sh ramdisk"
fi

################################################################################
## vendor_dlkm.img
#
# The partition is only 27 MiB, so it carries exactly the set that also goes
# into the vendor_boot ramdisk (core modules + display/GPU): ~19 MiB.
VD_SRC="${DIST_DIR}/vendor_ramdisk_stage"
VD_KB=$(du -sk "${VD_SRC}" 2>/dev/null | awk '{print $1}' || true)
if [ "${DO_VENDOR_DLKM}" = 1 ] && [ -d "${VD_SRC}/lib/modules" ]; then
	if [ -n "${VD_KB}" ] && [ $((VD_KB * 1024)) -gt "${VENDOR_DLKM_SIZE}" ]; then
		# ext4 cannot hold it and vendor_dlkm is not even needed: the same
		# modules are loaded from the vendor_boot ramdisk.
		msg "skip vendor_dlkm.img: ${VD_KB} KiB of modules do not fit the ${VENDOR_DLKM_SIZE} byte partition"
		rm -f "${DIST_DIR}/vendor_dlkm.img"
	else
		msg "packing vendor_dlkm.img (ext4, ${VENDOR_DLKM_SIZE} bytes)"
		rm -f "${DIST_DIR}/vendor_dlkm.img"
		mke2fs -q -t ext4 -b 4096 -L vendor_dlkm -d "${VD_SRC}" \
			"${DIST_DIR}/vendor_dlkm.img" $((VENDOR_DLKM_SIZE / 4096))
		e2fsck -fy "${DIST_DIR}/vendor_dlkm.img" >/dev/null || true
	fi
elif [ "${DO_VENDOR_DLKM}" = 1 ]; then
	msg "note: ${VD_SRC} missing, run ./build-vendor.sh ramdisk"
fi

################################################################################
msg "artifacts"
ARTIFACTS=(boot.img vbmeta.img)
[ ! -f "${DIST_DIR}/dtbo.img" ] || ARTIFACTS+=(dtbo.img)
if [ -n "${VB_OUT:-}" ]; then
	ARTIFACTS+=("${VB_OUT##*/}")
fi
if [ "${DO_VENDOR_DLKM}" = 1 ] && [ -f "${DIST_DIR}/vendor_dlkm.img" ]; then
	ARTIFACTS+=(vendor_dlkm.img)
fi
( cd "${DIST_DIR}" && ls -lh "${ARTIFACTS[@]}" && sha256sum "${ARTIFACTS[@]}" )

cat <<'EOF'

Flash (bootloader unlocked, device in fastboot):

EOF

printf '  fastboot flash boot        %q\n' "${DIST_DIR}/boot.img"
if [ -n "${VB_OUT:-}" ]; then
	printf '  fastboot flash vendor_boot %q\n' "${VB_OUT}"
fi
if [ -f "${DIST_DIR}/dtbo.img" ]; then
	printf '  fastboot flash dtbo        %q\n' "${DIST_DIR}/dtbo.img"
fi
printf '  fastboot flash vbmeta      %q\n' "${DIST_DIR}/vbmeta.img"
if [ "${DO_VENDOR_DLKM}" = 1 ] && [ -f "${DIST_DIR}/vendor_dlkm.img" ]; then
	printf '  fastboot flash vendor_dlkm %q\n' "${DIST_DIR}/vendor_dlkm.img"
fi

cat <<'EOF'

Rollback: re-flash the stock boot/vendor_boot/vendor_dlkm/dtbo/vbmeta from the ROM zip.
EOF
