# Flash checklist — liuqin (slot `_a`)

Only flash images produced together in the same `DIST_DIR`.  Mixing
`boot`/`vendor_boot`/`dtbo` from different builds can leave the device without
display or with a mismatched module ABI.

## Build

Release kernels must use the frozen #176 config; a fresh
`gki_defconfig`+fragments merge drops QSEECOM, the Qualcomm audio modules, the
NVT touch driver and `TMPFS_XATTR`. Use the checked-in clean3 seed:

```bash
export CONFIG_SEED=$PWD/arch/arm64/configs/liuqin_clean3_defconfig
export JOBS=12 LOCALVERSION=+
./build-all.sh
./pack-liuqin.sh --no-vendor-dlkm
```

The tested clean3 images and hashes are listed in §13 of `BUILD-LIUQIN.md`;
§7.3 explains how its ramdisk differs from a fresh vendor build. For a local
build, check the corresponding images against **its own** build report:

```
dist/boot.img
dist/vendor_boot.selfdt.img
dist/dtbo.img
dist/vbmeta.img
```

## Flash

```bash
adb reboot bootloader
fastboot getvar current-slot          # must be a
fastboot flash boot_a        dist/boot.img
fastboot flash vendor_boot_a dist/vendor_boot.selfdt.img
fastboot flash dtbo_a        dist/dtbo.img
fastboot flash vbmeta_a      dist/vbmeta.img
fastboot reboot
```

Do **not** flash `boot_b`, `vendor_boot_b`, `dtbo_b`, `super`, `userdata` or
the vendor partitions from this repository.

## Before flashing

- Keep the previous `boot.img`/`vendor_boot.img`/`dtbo.img` and their SHA-256
  values; those are the rollback.
- Verify the current slot is `a`; this port is only tested on slot `a`.
- The build defaults to SELinux **enforcing**, no serial console and
  `quiet loglevel=3`; `SELINUX_PERMISSIVE=1`/`CONSOLE_TTY0=1` are debug-only
  overrides.
- The charging touch dropout in the middle of the screen is a stock hardware
  issue; do not “fix” it by weakening the touch noise/thermal settings.

## After flashing

```bash
adb shell getenforce                  # Enforcing
adb shell cat /sys/class/touch/touch_dev/pen_connect_strategy
adb shell cat /sys/devices/platform/soc/990000.spi/spi_master/spi0/spi0.0/bringup_status
```

Open a notes/drawing app to exercise the stylus; the MIUI touch HAL sends
`mode 20036` when a client requests stylus posture.  Capture `dmesg` and
`logcat` before reporting a regression.
