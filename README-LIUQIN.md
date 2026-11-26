# Xiaomi Pad 6 Pro (liuqin) — Linux 6.6 port

This tree is a GKI 6.6 kernel plus the Qualcomm vendor modules needed to boot
the **Xiaomi Pad 6 Pro** (`liuqin`, SM8475 / cape) with the stock HyperOS
userspace.  The stock kernel is 5.10; this branch is the 6.6 replacement.

The companion vendor-module tree is a separate git repository. From the
parent directory, check out its **`liuqin-24.0`** branch:

```
git clone -b liuqin-24.0 https://github.com/QPRS-6/android_kernel_xiaomi_liuqin-modules.git android_kernel_xiaomi_sm8450-modules-6.6
```

The image built here is meant to be paired with the **stock** vendor
partition, vendor_dlkm and the `incoming/liuqin` boot images (see below).
Do not mix it with a random vendor image.

## Status

| Area | State |
| --- | --- |
| Boot, simplefb/simpledrm, display, panel | works |
| UFS, ICE/crypto, fscrypt, /data | works |
| QSEECom, KeyMint, fastrpc/adsprpc | works (HAL-dependent paths separately validated) |
| Touch, stylus/pen, pressure, tilt | works; side button is BLE HID |
| Fingerprint (FPC) | works |
| Camera (sensors, CSIPHY/IFE, ICP, sync) | bring-up validated |
| Video decode/encode, IOMMU, VB2 dmabuf | works |
| EVA/CVP + Synx fences | bring-up validated |
| Audio, Bluetooth, WLAN, USB, thermal | works with the stock vendor modules |
| SELinux | **Enforcing** by default |
| Serial console / on-screen boot log | off by default (`CONSOLE_TTY0=0`, quiet cmdline) |

Known issue inherited from the stock ROM: **touch drops in the middle of the
screen while a charger is connected**.  This is charger common-mode noise and
is present on the stock 5.10 build too; it is not a regression of this port.

## Repository layout

```
arch/arm64/...                 platform, DT, defconfig fragments
drivers/...                    GKI + Qualcomm drivers ported to 6.6
drivers/input/touchscreen/nt36532   Novatek NT36532 touch/pen driver
drivers/input/touchscreen/xiaomi    /dev/xiaomi-touch + MIUI modedata bridge
drivers/misc/qseecom                QSEECom compatibility driver
drivers/char/adsprpc*               fastrpc compatibility
tools/liuqin/                       DT/boot-image/module-handoff helpers
build-liuqin.sh                     kernel Image + dtbs
build-vendor.sh                     vendor_dlkm modules + vendor_boot ramdisk
pack-liuqin.sh                      boot.img / vendor_boot.img packaging
build-all.sh                        one-shot wrapper
BUILD-LIUQIN.md                     full toolchain/build/pack/flash tutorial
PATCHES-LIUQIN.md                   what each port does and how
FLASH-LIUQIN.md                     concise flash checklist
```

## Prerequisites

- AOSP clang **r510928** (the scripts download it to `../toolchains/clang-r510928`
  if missing).
- `aarch64` binutils/LLVM, `bison`, `flex`, `python3`, `lz4`, `cpio`, `dtc`.
- Stock input images in `../incoming/liuqin/`:
  `boot.img`, `vendor_boot.img`, `dtbo.img`.
- The modules tree at `../android_kernel_xiaomi_sm8450-modules-6.6`
  (override with `MODULES_DIR=...`).

## Build

The complete host-tool list, directory layout and step-by-step commands are in
**`BUILD-LIUQIN.md`**.  Release kernels must seed the frozen #176 config:

```bash
export CONFIG_SEED=$PWD/arch/arm64/configs/liuqin_clean3_defconfig
export JOBS=12 LOCALVERSION=+

# kernel Image + in-tree modules + device trees
./build-liuqin.sh

# vendor modules (display/audio/camera/video/EVA/...) and vendor_boot ramdisk
MODULES_DIR=../android_kernel_xiaomi_sm8450-modules-6.6 ./build-vendor.sh

# both of the above
./build-all.sh

# repack boot.img / vendor_boot.img from the stock images
./pack-liuqin.sh --no-vendor-dlkm
```

Useful environment variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `JOBS` | `nproc` | parallel build jobs |
| `OUT_DIR` | `./out` | kernel build directory |
| `DIST_DIR` | `./dist` | staged artifacts |
| `CONFIG_SEED` | unset | exact `.config` to feed through `olddefconfig`; the clean3 release seed is tracked in this tree |
| `LIUQIN_KERNELSU` | `0` | set `1` to build in KernelSU v3.3.1 |
| `LIUQIN_DROIDSPACES` | `0` | set `1` to enable the tested container options, including user namespaces |
| `KBUILD_BUILD_VERSION` | `176` | must stay `176` for the preserve module guard |
| `MODULES_DIR` | `../android_kernel_xiaomi_sm8450-modules-6.6` | vendor modules |
| `SELINUX_PERMISSIVE` | `0` | set to `1` only for policy bring-up |
| `CONSOLE_TTY0` | `0` | set to `1` to mirror the log to the panel |
| `DIAG` | `0` | extra early-boot diagnostics |
| `FORCE_NORMAL_BOOT` | `0` | force Android normal boot |

`pack-liuqin.sh` strips stock `console=ttyMSM0`, `androidboot.selinux=permissive`
and `enforcing=0` from the vendor cmdline/bootconfig.  A build with the defaults
therefore has **no serial console**, **no framebuffer console** and **SELinux
enforcing**.

For the optional KernelSU + DroidSpaces profile and the exact matching
`vendor_boot`, see [the build guide, §4.4](BUILD-LIUQIN.md#44-可选kernelsu-与-droidspaces).

## Flash

Only slot `_a` is used.  The exact fastboot sequence and rollback hashes are in
`FLASH-LIUQIN.md`.  Never flash `boot`/`vendor_boot`/`dtbo` from a different
build; the three must come from the same `DIST_DIR`.

## Verification

- `dist/` contains the staged `Image`, `dtbo.img`, `vendor_boot.selfdt.img`
  and the module manifest.
- The fixed #176 ABI/BTF is not rebuilt by the packaging scripts; the
  `tools/liuqin/module_handoff` checks preserve the module handoff contract.
- The boot-log audit and the v03 pen result are recorded under
  `dist/boot-log-audit-20261126-01/` and `dist/host-pen-20261126-03/`.

## License

Kernel code is GPL-2.0-only.  Vendor modules keep their original Qualcomm
licenses; the companion tree is distributed under the same terms as its
upstream.
