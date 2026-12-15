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
export JOBS=12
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

## Current verified images (2026-12-10)

Kernel `6.6.144-4k+ #176`, built-in KernelSU, DroidSpaces options on:

```
boot.img         ec4d4a9c9d24497649730f5529ee842b865755cb75b7ce96b336394d73aac15d
vendor_boot.img  5a1817e31b2636642efcabfb384b83db0358efdc25da57157cf78c9ae2a471d2
```

Previous pair for rollback (2026-12-09): `vendor_boot.img`
`ed5492afe9d85fd339fcd53f45288b17ae22383285af5bbc06c314f1c35e3f4d`.

`boot.img` carries the kernel (with the stock ramdisk and cmdline);
`vendor_boot.img` carries the 6.6 modules and the handoff `init.rc`.  Only these
two images change between kernel/Wi-Fi iterations; the rollback is the previous
pair of files.

## Verified clean build: fix11 (2026-12-15, flashed)

Kernel `6.6.144-android15-QPRS-4k #176`, built from a cleared build cache
(`out/`, `dist/`, generated base ramdisk and module build objects removed):

```
boot.img         7b8506cfb60735e68ac08945f3e8aee3cb47fbe1d7c6f379c47d8cdaf45dd520
vendor_boot.img  166263ed563b469f2c3033bd0cdef09d3dfd30f2898476c67dfef11b53db9fc9
vbmeta-stock.img 66c461ebed02012fe053472beb865c42e34d2fd5d28881e9fe12f52e94dc065f
```

Clean-build verified (422 modules, matching vermagic, CRC audit, preserve
manifest release/build, ramdisk metadata matching fix9-safe) and booted on the
device.  The earlier `fix10-clean` pair is defective and must not be flashed.
Never flash the generated 4 KiB `dist/vbmeta.img`; only `vbmeta-stock.img`
above matches `vbmeta_b`.

## Before flashing

- Keep the previous `boot.img`/`vendor_boot.img`/`dtbo.img` and their SHA-256
  values; those are the rollback.
- Verify the current slot is `a`; this port is only tested on slot `a`.
- The build defaults to SELinux **enforcing**, no serial console and
  `quiet loglevel=3`; `SELINUX_PERMISSIVE=1`/`CONSOLE_TTY0=1` are debug-only
  overrides.
- The charging touch dropout in the middle of the screen is a stock hardware
  issue; do not “fix” it by weakening the touch noise/thermal settings.
- **Do not flash a Magisk-patched `boot.img`.**  Magisk's 2SI layout selection
  conflicts with this init (`/sdcard` mount move fails, init panics) and its
  second stage does not start `magiskd`; use the built-in KernelSU instead.
- Wi-Fi depends on the `vendor_boot` ramdisk: it provides
  `/vendor_dlkm/lib/modules` and the `WCNSS_qcom_cfg.ini` copies (including the
  `qca6490` symlink target).  Flash `boot` and `vendor_boot` as a pair.

## After flashing

```bash
adb shell getenforce                  # Enforcing
adb shell cat /sys/class/touch/touch_dev/pen_connect_strategy
adb shell cat /sys/devices/platform/soc/990000.spi/spi_master/spi0/spi0.0/bringup_status
```

Open a notes/drawing app to exercise the stylus; the MIUI touch HAL sends
`mode 20036` when a client requests stylus posture.  Capture `dmesg` and
`logcat` before reporting a regression.
