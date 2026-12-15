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
| Bluetooth | A2DP works (`btpower`; audio-policy overlay, AIDL software encoding) |
| Keyboard / pogo | works, detach-safe (`nanosic_driver`) |
| Double-tap wake | works (`nt36532` + display gesture rails) |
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
export JOBS=12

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
| `LIUQIN_KERNELSU` | `1` | `1`: built-in KernelSU (GKI mode); `0`: clean kernel without KSU; `lkm`: build separate `kernelsu.ko` module |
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
| `boot.img` (release kernel + stock ramdisk/cmdline) | `ec4d4a9c9d24497649730f5529ee842b865755cb75b7ce96b336394d73aac15d` |
| `vendor_boot.img` (modules + handoff `init.rc`) | `ed5492afe9d85fd339fcd53f45288b17ae22383285af5bbc06c314f1c35e3f4d` |
| `uname -v` | `#176 SMP PREEMPT ...` |
| SELinux | `Enforcing` |
| Radios / input | `wlan0` up, Wi-Fi enabled; Bluetooth, camera, keyboard OK |
| Root | official KernelSU v3.3.1 (32680) manager; `su -c id` → `context=u:r:ksu:s0` |
| Namespaces | `su -c 'unshare -Ur id'` → `uid=0(root)`, `max_user_namespaces=11971` |

The kernel lives in `boot.img`; when only the kernel changes, repack `boot.img`
with the original ramdisk/cmdline and keep `vendor_boot` as is.

**Recovery shares the boot kernel.**  This device has `recovery_a`/`recovery_b`
ramdisks and boots them with the kernel from `boot.img`, so the boot cmdline
must **not** contain `androidboot.force_normal_boot=1`; otherwise init ignores
`boot-recovery` and recovery never starts.  Enter recovery with
`fastboot reboot recovery` (or Volume-Up + Power) and leave it with
"reboot to system" so the BCB is cleared for the next normal boot.

## Cold first boot and the boot animation

`/product/media/bootanimation01.zip` (the ROM's 15th-anniversary landscape
animation) is 2136x3200 with 325 frames.  AOSP/MIUI `bootanimation` allocates
one full-size GL texture per frame on the first pass of a part (~27 MiB each)
and only releases them when the part ends or the process exits; `playAnimation`
contains no per-frame `glDeleteTextures`.  The process lives until
`sys.boot_completed` and is pinned at `oom_score_adj=-1000`, so on a slow first
boot the animation grows to ~4.3 GiB of kgsl memory and the OOM killer can
only pick `system_server` (`-900`) — the boot then never completes.  kgsl
itself is fine: `kgsl.c`/`kgsl_sync.c`/`kgsl_timeline.c` only differ from the
stock 5.10 sources by the 6.6 API adaptations, and the timestamp free path
fires normally (measured `ts_req == ts_cb`).

The fix is to make first boot short enough for the animation to exit before it
starves the system, which means a release build.  KASAN's shadow alone costs
~0.8 GiB of the 6.7 GiB and the instrumentation slows the kernel paths used by
the package scan and module loading.  The seed now disables:

```
# CONFIG_KASAN is not set
# CONFIG_KFENCE is not set
# CONFIG_UBSAN is not set
# CONFIG_SLUB_DEBUG is not set
# CONFIG_INIT_ON_ALLOC_DEFAULT_ON is not set
# CONFIG_PM_DEBUG is not set
CONFIG_SCHED_DEBUG=y          # WALT references sched_feat_* symbols
```

Cold boot after `fastboot erase userdata` + `erase metadata`:

| stage | debug kernel | release kernel |
| --- | --- | --- |
| `pms_scan_end` | 73.6 s | 29.8 s |
| `pms_ready` | 76 s | 30.8 s |
| animation peak (kgsl) | 4.16 GiB | 4.32 GiB |
| `MemAvailable` at peak | ~0.34 GiB | 0.73–1.2 GiB |
| `sys.boot_completed` | never (OOM loop) | 110.9 s |

All modules must be rebuilt for the release config because KASAN changes the
module CRCs.  `wlan.ko` comes from `qcom/opensource/wlan/qcacld-3.0` and must
be built for the QCA6490 PCIe id (0x1103) of the WCN6856:

```
make -C <kernel> O=<kernel>/out ARCH=arm64 LLVM=1 KCFLAGS=-Wno-error \
    M=<modules>/qcom/opensource/wlan/qcacld-3.0 MODNAME=wlan \
    WLAN_ROOT=<...>/qcacld-3.0 WLAN_PROFILE=default \
    CONFIG_CNSS_QCA6490=y CONFIG_QCA_CLD_WLAN=m modules
```

`WLAN_PROFILE=kiwi_v2` builds the KIWI variant (id 0x1107); probing the
WCN6856 then fails with `reject unsupported driver`.  `bt_fm_slim.ko` also
needs `CONFIG_BTFM_SLIM=m` and `btfm_slim_wcn3990.o` linked into it (the
Makefile had lost that object), otherwise the cached copy is the only one
available and it depends on KASAN.

## Root and containers

- **KernelSU** is built into the kernel (`CONFIG_KSU=y`, `KSU_VERSION=32680`,
  sources under `drivers/kernelsu`).  Use the official manager from
  **tiann/KernelSU v3.3.1 (build 32680)** — it matches `KSU_VERSION` exactly
  and reports *installed*; after a data wipe it has to be installed again.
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

## Release 2026-12-10

Adds the nanosic detach-safe input fix (pen/keyboard/power), the pen tilt
sign fix, the 67W charging badge and battery-decimal fixes, double-tap
wakeup, the A2DP/slimbus/audio-policy bring-up, the thermal log fix and
the schedutil/millet release-ramdisk changes.  Full change list, build and
release-ramdisk commands, flashing and known issues:
**[`docs/RELEASE-20261210.md`](docs/RELEASE-20261210.md)**.
The release-only overlay/scripts are in `release/`; a fresh-clone rebuild is
documented in **[`REBUILD.md`](REBUILD.md)**.

| Item | Value |
| --- | --- |
| `boot.img` | `ec4d4a9c9d24497649730f5529ee842b865755cb75b7ce96b336394d73aac15d` |
| `vendor_boot.img` | `c0313410748f5e50186c05afaf7917ce780cd3fc82ac7e7c9c4be38b5e5d471f` |
| Double-tap wake | works with `settings put secure double_tap_to_wake 1` |
| Bluetooth A2DP | works; AIDL software encoding (SBC/AAC/LDAC; offload disabled) |
| Pen / keyboard | works; input devices survive detach |
| Pen tilt | works; tilt decoded as signed 8-bit (-60..60) |
| Charging badge | 67W gold badge works; falls back to UCSI PD source caps |
| Battery decimal | works; derived from charge_counter when firmware reports 0 |
| MiLink | works; the `millet` freeze driver is absent and its monitor is masked |

## Update 2026-12-15

Adds the stock-5.10-aligned NT36532 pen/touch suspend-resume flow (raw pen
pressure without threshold or smoothing, touchfeature `0xBA` and power-supply
ordering on resume), the M81 DSI PLL SSC-disable and TDDI gesture rail fixes,
and the press-to-unlock side-fingerprint hover fix: `msm_drm` no longer
restores a stale nonzero brightness during early-screen unblank, so a hovering
finger no longer lights the backlight before the power key is pressed.

Full root cause, verification, image hashes and one-command incremental build
(`release/build-vendor-update.sh`):
**[`docs/FIXES-20261215.md`](docs/FIXES-20261215.md)**.

| Item | Value |
| --- | --- |
| Kernel pen/input commit | `2a1e017a66aa` (on top of `b18a5b968738`) |
| Modules display commits | `4033eb8cf6`, `6ddc5fc5b8`, `5881126f07` |
| `boot.img` | unchanged `ec4d4a9c9d24497649730f5529ee842b865755cb75b7ce96b336394d73aac15d` |
| `vendor_boot.img` | `1c4deecff39a1db0fb7db9b8e2a0f559cbbc976dd0e27d9174b6c0401fff9f04` |
| `msm_drm.ko` | `21bb3d2887cbdff7e1183198363b92b14b8cc599a8ca0a249e8ca1fc96626b73` |

## Update 2026-12-15 — performance, deep sleep and shutdown fixes

This update adds the second tuning/standby round on top of the pen/display
fixes above:

- **Storage/IO/memory**: async UFS cpufreq QoS retry (`FREQ_QOS_MIN` restored
  when `qcom-cpufreq-hw` probes late), `cpq slice_idle=0`, kernel-default dirty
  writeback (`dirty_background_ratio=5`, `dirty_ratio=10`,
  `dirty_writeback_interval=1s`, `dirty_expire_interval=2s`), BBR + `fq`.
- **CPU/GPU**: `schedutil/rate_limit_us=0` on policy0/4/7; KGSL context debug
  off; KGSL hot-path debug counters removed; noisy `liuqin:` bring-up logs
  converted to `dev_dbg/pr_debug`.
- **Binder**: per-transaction debug log entry recording is gated behind
  `binder.debug_mask & BINDER_DEBUG_TRANSACTION`; the disabled debug path is
  inlined so it does not enter the varargs helper. `binder_stats`, binderfs,
  freeze and oneway-spam behavior are unchanged. Re-enable trace collection
  with `echo 0x207 > /sys/module/binder/parameters/debug_mask`.
- **Deep sleep default on**: `persist.sys.deep_sleep.enable=true` in
  early-init and a `u:r:ksu:s0` oneshot service setting
  `sec_pc_config_scenario_policies_open=1` at `sys.boot_completed=1`.
- **Shutdown backlight**: the panel reboot notifier now turns off the external
  KTZ8866 backlight first (before DRM/DSI teardown) and is registered for every
  panel; this removes the delayed backlight-off and garbled-frame window on
  shutdown.

Full tuning/verification record: **[`docs/TUNING-20261215.md`](docs/TUNING-20261215.md)**.
Root causes, verified hashes and incremental build notes:
**[`docs/FIXES-20261215.md`](docs/FIXES-20261215.md)**.

The remaining bring-up hooks were cleaned up (adbd exec/exit, DWC3 SOF
counter, module-format probing, pstore 1 Hz polling and dead fbtext keys).
Kernel `s2idle` is intentionally disabled on this port: USB runtime PM keeps
the glue/core active, so `system_suspend` does not enter s2idle and a long
sleep cannot leave the device unable to wake. Screen-off CPU idle/C4 remains
available. The deepest PSCI domain wake path still needs a separate
fix/shallow-s2idle experiment before s2idle can be re-enabled.

### Last flashed verified build: fix9-safe

| Item | Value |
| --- | --- |
| Kernel | `6.6.144-4k+ #176` (last flashed image; source now builds as `6.6.144-android15-QPRS-4k`) |
| `boot.img` | `c97a63e36fc149f1ed87ad3c3cb271f0ef7008d5a3ab29cca09200fafe0609de` |
| `vendor_boot.img` | `c707e881b39dac1876461d404811b32c8d99eeeecc224dac2e98b9209d559a26` |
| `dwc3-msm.ko` | `eeda11c3fd9f477dedbcca3254859bb89d7bb1200ed6714f3ba5eb12d30de813` |
| `msm_drm.ko` | `cca1b3676edcab5a86697812fc99b28298f38da3bb32d37e4c6cc23f3bdb531d` |
| `nt36532.ko` | `f56d7c77de699fa7dd8ab25f7b3638d3cdd17794cc3143090f827869b3d24bea` |
| `ufs-qcom.ko` | `e6a575398e2ccffff3486d30e0e55900ad68dee1f3c92c42a7a3da51d9f36129` |
| Verified state | slot `_a`, `verifiedbootstate=green`, KSU built-in root |

### Clean build candidate: fix10-clean (not flashed)

Full clean rebuild after removing `out/`, `dist/`, the generated base ramdisk
and all ignored module build objects.  Kernel release is
`6.6.144-android15-QPRS-4k #176` (exact, no trailing `+`); 422 modules
(421 vendor/in-tree + preserve) carry the matching vermagic and pass CRC
checks.  Details and the two clean-build fixes are in
[`docs/FIXES-20261215.md`](docs/FIXES-20261215.md) section 7.

| Item | Value |
| --- | --- |
| Kernel | `6.6.144-android15-QPRS-4k #176` |
| `boot.img` | `f13f4eab52c207e20718fd6cee1e39463b90ef1ee8db01fc7db9f2e1e03e7208` |
| `vendor_boot.img` | `aa0016539b3dd4f586a087aa5752f21e86f5ddf69bc0e3ab9686a9cc042f2300` |
| `vbmeta-stock.img` | `66c461ebed02012fe053472beb865c42e34d2fd5d28881e9fe12f52e94dc065f` |
| `wlan.ko` | `5f0f273e70ccc505d0e9b8d1b8bec49a13f2f7c306a98a187c180c586c51b40b` |
| `msm_drm.ko` | `a86c639056184895a24b9cfda1055c87fcd2a77ac981757af31711b18508a99b` |
| `nt36532.ko` | `e1012be3b1cc9f363f23234ffea98728fa5ff627a814e46f2629ede88f3c974e` |
| `ufs-qcom.ko` | `87aad6443c5194847a214a38308310790dee1202701bcb91d2605515be8c84ec` |
| `dwc3-msm.ko` | `5a251a22821eabacd9871880c1cee289e9c0b8e1ba7ca0a597bc5e17f70c647a` |
| State | clean-build verified only; not flashed |

## License

Kernel code is GPL-2.0-only.  Vendor modules keep their original Qualcomm
licenses; the companion tree is distributed under the same terms as its
upstream.
