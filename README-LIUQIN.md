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
| Audio, USB, thermal | works with the stock vendor modules |
| WLAN (QCA6490) | works; see *Wi-Fi bring-up notes* below |
| Bluetooth | works (`btpower`) |
| Keyboard / pogo | works (`nanosic_driver`) |
| Root | **built-in KernelSU** (`CONFIG_KSU=y`) |
| Containers | DroidSpaces options on; user namespaces verified |
| Magisk | **not supported**, see *Root and containers* |
| SELinux | **Enforcing** by default |
| Serial console / on-screen boot log | off by default; panic log is painted to the panel (`init/liuqin_fbtext.c`) |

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
| `LIUQIN_KERNELSU` | `0` | force `CONFIG_KSU=y`; the clean3 seed already enables built-in KernelSU |
| `LIUQIN_DROIDSPACES` | `0` | force the container options; the clean3 seed already enables them |
| `KBUILD_BUILD_VERSION` | `176` | must stay `176` for the preserve module guard |
| `MODULES_DIR` | `../android_kernel_xiaomi_sm8450-modules-6.6` | vendor modules |
| `SELINUX_PERMISSIVE` | `0` | set to `1` only for policy bring-up |
| `CONSOLE_TTY0` | `0` | set to `1` to mirror the log to the panel |
| `DIAG` | `0` | extra early-boot diagnostics |
| `FORCE_NORMAL_BOOT` | `0` | force Android normal boot |
| `BOOT_TIMEOUT_MULTIPLIER` | `10` | scale framework watchdog timeouts so first-boot dexopt can finish; `0` keeps the stock 1x value |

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

## Verified build (2026-12-09)

Kernel `6.6.144-4k+ #176` with built-in KernelSU and the full container option
set.  Verified on slot `_a`:

| Item | Value |
| --- | --- |
| `boot.img` (new kernel + stock ramdisk/cmdline) | `ce55e24073f35ab9f750b5ed78241aa0937588681ef92826daf705cb9368b906` |
| `vendor_boot.img` (modules + handoff `init.rc`) | `65bf77b661e6e21dbc0f5fb7d934b65c94e5d658ed50598a1b4a81a3cca411b3` |
| `uname -v` | `#176 SMP PREEMPT ...` |
| SELinux | `Enforcing` |
| Radios / input | `wlan0` up, Wi-Fi enabled; Bluetooth, camera, keyboard OK |
| Root | `su -c id` → `uid=0 ... context=u:r:ksu:s0` |
| Namespaces | `su -c 'unshare -Ur id'` → `uid=0(root)`, `max_user_namespaces=11971` |

The kernel lives in `boot.img`; when only the kernel changes, repack `boot.img`
with the original ramdisk/cmdline and keep `vendor_boot` as is.

**Recovery shares the boot kernel.**  This device has `recovery_a`/`recovery_b`
ramdisks and boots them with the kernel from `boot.img`, so the boot cmdline
must **not** contain `androidboot.force_normal_boot=1`; otherwise init ignores
`boot-recovery` and recovery never starts.  Enter recovery with
`fastboot reboot recovery` (or Volume-Up + Power) and leave it with
"reboot to system" so the BCB is cleared for the next normal boot.

## Root and containers

- **KernelSU** is built into the kernel (`CONFIG_KSU=y`, `KSU_VERSION=32680`,
  sources under `drivers/kernelsu`).  The matching manager is
  **KernelSU-Next v3.4.2 (build 33355)**; it reports *installed* and grants
  root.  Its status card prints `BUILT-IN (GKI)`; the `GKI` part is only the
  manager's version-based label (kernel >= 5.10 means "GKI"), not an indication
  of a GKI kernel or of LKM mode.
- **DroidSpaces**: `SYSVIPC`, `POSIX_MQUEUE`, `IPC_NS`, `PID_NS`, `USER_NS`,
  `DEVTMPFS` and `NETFILTER_XT_MATCH_ADDRTYPE` are enabled in the seed, together
  with `NET_NS`, `UTS_NS`, `CGROUPS`/`MEMCG`, `OVERLAY_FS`, `SECCOMP`,
  `VETH`/`BRIDGE`/`TUN` and `BINFMT_MISC`.  User namespaces were verified from a
  KSU root shell.  The `shell` domain itself is still denied `unshare` by
  SELinux, so run containers through `su`.
- **Magisk is not supported** on this port.  Magisk selects its 2SI injection
  layout from `config.force_normal_boot` (the `ro.boot.force_normal_boot`
  property is `0` here), while the Xiaomi init always switches root to
  `/first_stage_ramdisk`.  The mismatch makes `switch_root` move Magisk's
  `/sdcard` file mount onto a directory, `MS_MOVE` fails with `EINVAL`, and init
  dies (`Kernel panic - Attempted to kill init`).  Removing the flag lets the
  system reach zygote/SurfaceFlinger, but Magisk's second stage never starts
  `magiskd`, so `sys.boot_completed` never flips.  Use the built-in KernelSU
  instead; do not flash a Magisk-patched `boot.img`.

## Wi-Fi bring-up notes

Three details cost the most time and are easy to get wrong:

1. **Module directory.**  The 6.6 modules live in
   `/vendor_dlkm/lib/modules` (the handoff tmpfs), not in
   `/vendor/lib/modules` (that path is the stock 5.10 vendor tree).  `modprobe`
   services must use `-d /vendor_dlkm/lib/modules`.
2. **`modules.dep` must not contain a trailing space on empty dependencies.**
   Android's `libmodprobe` splits on whitespace, turns the empty field into a
   module name, and aborts the whole load with no kernel message and no AVC.
   Emit `cnss_prealloc.ko:` (nothing after the colon) instead of
   `cnss_prealloc.ko: `.
3. **`WCNSS_qcom_cfg.ini` must exist at the symlink target too.**  The Wi-Fi
   stack resolves the config through the `qca6490` directory, so ship the file
   in both `/vendor/firmware/wlan/qca_cld/` and
   `/vendor/firmware/wlan/qca_cld/qca6490/`.

`cnss_prealloc` keeps the full QCOM design (per-size mempools plus a reserve).
6.6 removed the `page -> slab_cache` link that `wcnss_prealloc_put()` used, so
the port records `buffer -> pool` in a small xarray and frees accordingly; the
`qcom,wlan` DT check is relaxed to a warning because this DT has no such node.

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
