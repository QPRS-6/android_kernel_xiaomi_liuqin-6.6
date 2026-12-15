# Patch guide — Xiaomi Pad 6 Pro 6.6 port

This is a map of the non-upstream changes on `liuqin-6.6`.  It is grouped by
subsystem; the companion modules tree is noted where the change lives there.

## 1. Platform, boot and display

**Purpose:** boot a 6.6 GKI kernel on the SM8475 “cape” platform and keep the
stock panel/display userspace working.

**How:**
- `arch/arm64/boot/dts/vendor/qcom/` adds/fixes cape/liuqin nodes, reserved
  memory, regulator/clock/interconnect providers, the `xiaomi-touch` node and
  the panel handoff.
- `init/liuqin_fbtext.c` and the simplefb/simpledrm changes keep the
  bootloader framebuffer alive until `msm_drm` takes over; the panel is not
  reset by the kernel.
- `drivers/gpu/drm/tiny/simpledrm.c`, `drm_format_helper.c` and the KGSL
  changes adapt 6.6 DRM/GPU APIs while keeping the Adreno blob interface.
- `drivers/soc/qcom/` ports `llcc`, `rpmh`, `smem`, `mdt_loader`,
  `qcom_q6v5`, `qcom_aoss`, `cmd-db`, `smp2p`, `glink` and friends to 6.6.
- `drivers/clk/qcom`, `drivers/interconnect/qcom`, `drivers/pinctrl`,
  `drivers/regulator`, `drivers/spmi` add the missing 6.6 providers and the
  cape-specific IDs.
- `msm_drm`/`dsi`/`dp` live in the modules tree; they were retargeted to the
  6.6 component/DRM APIs and the stock panel timing.

## 2. Storage, crypto and QSEECom

**Purpose:** bring up UFS, inline encryption (ICE), fscrypt and the QSEECom
keymaster path on 6.6.

**How:**
- `drivers/ufs/` ports the Qualcomm UFS host, crypto and clock-scaling code.
  The UFS DME max-frequency workaround now tolerates an unknown maximum
  (850 MHz on liuqin) instead of failing every devfreq update.
- `drivers/soc/qcom/ice.c` ports the ICE/HWKM driver; `ufshcd-crypto-qti.c`
  maps the block-layer keys to ICE slots and preserves the per-slot clear
  semantics.
- `drivers/misc/qseecom/` provides the 6.6 QSEECom character device and the
  ioctl compatibility layer used by the stock `qseecomd`/keymaster HAL.
- `drivers/char/adsprpc*` and `include/linux/fastrpc.h` provide the fastrpc
  compat layer for the stock DSP services.
- `block2mtd`/`mtdoops` are only used for optional pstore-to-flash; pstore
  also works through the platform ramoops node.

## 3. Touch and stylus

**Purpose:** make the Novatek NT36532 panel, finger touch and the Xiaomi
active pen work with the stock MIUI touch HAL.

**How:**
- `drivers/input/touchscreen/nt36532/` is the 6.6 port of the 5.10 vendor
  driver: SPI transport, firmware download, ReK/reset state machine, report
  parsing, pen reports, suspend/resume and the power-supply/charger
  notification (`0x53`/`0x51`).
- `drivers/input/touchscreen/xiaomi/xiaomi_touch.c` keeps the modern seven-mode
  UAPI for the oneshot sensors and adds the **vendor 12-byte legacy ABI**
  `{touch_id, mode, value}` used by `vendor.xiaomi.hw.touchfeature@1.0`.
- The vendor modedata bridge dispatches `set_mode_value`/`get_mode_value` to
  the touch driver.  `nt36532` handles the MIUI `20036` stylus-posture mode and
  the legacy `20` pen connect/disconnect nibble values.
- `pen_connect_strategy` is exported as a read-only sysfs attribute on
  `/sys/class/touch/touch_dev`, with a `SOURCE=sysfs` uevent, so the MIUI
  pencil service can see the kernel’s pen state.
- Pen reports carry `ABS_X/Y`, pressure, tilt and distance; the side button is
  handled by the BLE HID device (do not report `BTN_STYLUS` from the NVT path,
  or it will double-trigger).

## 4. Camera

**Purpose:** keep the stock camera HAL/Blob working on 6.6.

**How:** the `camera-kernel` module tree is ported to the 6.6
`cam_sync`/`cam_req_mgr`/CAM-IOMMU APIs; sensor I2C command parsing uses
bounded flexible-array access, CSIPHY/IFE bring-up uses the real DT clocks and
regulators, and the ICP/HFI path uses the stock firmware names.  The
`cam_icp` HFI frequency notification is now tolerant of being called before
the HFI interface exists.  Unsupported V4L2 controls are returned as normal
`-EINVAL` instead of error-level log spam.

## 5. Video, IOMMU and VB2

**Purpose:** hardware video decode/encode with the stock media HAL.

**How:** the `video-driver` tree is ported to 6.6: HFI queue sizing, IRIS2
power/reset and UC error handling, VB2 `dmabuf` ownership (the kernel keeps a
reference until the buffer is really done), secure/non-secure CBs and the
`qcom_iommu_util` 6.6 API.  The `msm_vidc` control queries no longer treat an
unsupported optional control as a fatal error.

## 6. EVA/CVP and Synx

**Purpose:** provide `/dev/cvp` for the camera EVA node and the fence ABI the
stock `libeva.so` expects.

**How:**
- `eva-kernel` is the 6.6 port of the CVP driver: probe order (CBs, buses,
  memory, IRQ), HFI firmware download, DSP queue, memory objects with
  `iosys_map`/`dma_buf` ownership, and clean error unwinding.
- The two `cvp_bus_*` DT children get standard `interconnects` properties
  (the legacy master/slave IDs remain for compatibility); the provider
  phandles are resolved with `of_icc_get()` because 6.6 no longer exports
  `icc_get`.
- `synx-kernel` is a fresh Synx v1 port (`/dev/synx_device`, the 2256-byte
  argument and 32 fence groups used by `libeva.so`), with the export key
  initialised and the import key checked.  `qcom_ipc_lite` is its IPC
  transport.

## 7. Audio and Bluetooth

**Purpose:** keep the stock audio/BT userspace working.

**How:** the `audio-kernel` codecs and machine driver are ported to 6.6
(`wcd938x`, `wcd937x`, `cs35l41/43`, `lpass-cdc`, `aw882xx`, `wsa883x`).
`wcd_irq` now respects the IRQ core’s disabled state instead of calling
`enable_irq()` on an IRQ that `request_threaded_irq()` already enabled.
`btfm_slim`/`btpower` are adjusted for the 6.6 Bluetooth/Slimbus APIs.

## 8. Build, DT and handoff tooling

- `build-liuqin.sh`: config fragments → Image, in-tree modules, DTBs and
  `dtbo.img`.
- `build-vendor.sh`: builds the vendor modules and stages them into the
  vendor_boot ramdisk; `pack-liuqin.sh` rebuilds `boot.img`/`vendor_boot.img`
  from the stock images.
- `tools/liuqin/`: libfdt-based DT edits (`add_simplefb.py`,
  `add_camera_gpio_binding.py`, `add_eva_interconnects.py`), boot-image
  unpack/repack, module-handoff manifest and boot-chain audit helpers.
- `tools/liuqin/module_handoff/`: the first-stage module handoff and
  `liuqin_ramdisk_preserve.ko` manifest, which keeps the stock module ABI.

## 9. Boot-log / production hardening

The full boot audit is in `dist/boot-log-audit-20261126-01/BOOT-LOG-AUDIT.md`.
The production defaults are:

- no `console=ttyMSM0`, no `console=tty0`, `quiet loglevel=3`;
- SELinux **enforcing** (permissive is an explicit debug switch);
- `liuqin_probe_trace` compiled out (the 410-line boot trace is gone);
- the touch proc entry is created/removed only when it exists;
- UFS, audio IRQ, camera HFI, video control, EVA queue and display RSC
  warnings are fixed at their source rather than hidden by log levels.

Remaining hardware/DT items (PMIC 1-05 SPMI timeout, `spmi-temp-alarm`,
AOSS QMP mailbox, DP aux, DSI `devm_clk_put` error path, SELinux vendor
policy) are listed in the audit with their evidence.

## 10. Release packaging (2026-11-26)

- `init/liuqin_fbtext.c` is gated by `CONFIG_LIUQIN_FBTEXT` (default `n`);
  when disabled its hooks are inert and the on-screen syscall/fault/panic
  banners are not linked. `pack-liuqin.sh` also strips `video=vfb` and keeps
  `quiet loglevel=3`, no serial/framebuffer console and enforcing SELinux.
- FunctionFS waits silently only if the chosen adb interface is not ready
  to bind; it does not enable adb or delay other USB functions.
- Test/debug-only modules are deleted from the release vendor ramdisk and from
  the stock load/dep/alias lists. The preserve manifest is regenerated and
  `liuqin_ramdisk_preserve.ko` is rebuilt against the exact release config.
  `debug-regulator` and `qti-regmap-debugfs` remain because audio/display
  drivers depend on them.
- Release builds must seed `arch/arm64/configs/liuqin_clean3_defconfig`;
  the default `gki_defconfig`+fragments path does not select QSEECOM, the
  audio modules, the NVT touch driver or `TMPFS_XATTR`.

## 11. CNSS/WLAN, built-in KernelSU and containers (2026-12-09)

- `drivers/net/wireless/cnss2` is a 6.6 port of the downstream driver.  It
  registers the real `/dev/wlan` misc device (the stock HAL polls
  `access("/dev/wlan", W_OK)` and writes `ON`), and keeps the stock link-down
  self-recovery behaviour.
- `drivers/net/wireless/cnss_prealloc` keeps the full QCOM design: one kmem
  cache plus mempool per size class, created at boot.  6.6 removed the
  `page -> slab_cache` link used by the original `wcnss_prealloc_put()`, so the
  port records `buffer -> pool` in an xarray and returns the buffer to the right
  pool; the `qcom,wlan` DT check is relaxed to a warning because this DT has no
  such node.
- The 6.6 modules are exposed at `/vendor_dlkm/lib/modules` by the handoff
  ramdisk; `/vendor/lib/modules` is the stock 5.10 vendor tree and must not be
  used for `modprobe -d`.
- Android `libmodprobe` parses `modules.dep` by whitespace: an empty
  dependency row such as `cnss_prealloc.ko: ` (trailing space) becomes an empty
  module name and silently aborts the whole load — no printk and no AVC.  Empty
  rows must be emitted as `name.ko:` with nothing after the colon.
- `WCNSS_qcom_cfg.ini` has to be present at the `qca6490` symlink target as well
  as the `qca_cld` root; otherwise `ueventd` cannot read it and the interface
  never comes up.
- KernelSU is built in (`CONFIG_KSU=y`, `KSU_VERSION=32680`), together with the
  DroidSpaces option set (`SYSVIPC`, `POSIX_MQUEUE`, `IPC_NS`, `PID_NS`,
  `USER_NS`, `DEVTMPFS`, `NETFILTER_XT_MATCH_ADDRTYPE`).  User namespaces were
  verified from a KSU root shell (`unshare -Ur id`).
- Magisk is intentionally unsupported: its `force_normal_boot` layout selection
  conflicts with this init's unconditional `/first_stage_ramdisk` switch, so
  `switch_root` fails to move Magisk's `/sdcard` file mount (`EINVAL`) and init
  panics.  Use the built-in KernelSU.
- Touch firmware selection follows the stock 5.10 driver: the panel variant is
  read from the LCD-ID strap (`novatek,lcd_id-gpio`, 0 = CSOT, 1 = Tianma) and
  only falls back to the bootloader panel name when that GPIO is unavailable.
  The earlier bootargs-only check left Tianma units with no firmware
  (`-ENODEV`) or the wrong one.
- The digitizer extent is taken from FWINFO as-is instead of being forced to
  1800x2880: a landscape extent is rotated back (`transform` bit 0) and the
  wire-unit multiplier is derived from the reported size (pixels -> 10x,
  already-scaled -> 1x).  This keeps CSOT at `0..17999 / 0..28799` and lets
  Tianma panels report their own extent without dropping contacts.

## 12. Release build and the first-boot animation (2026-12-09)

- Root cause of the "first boot after a wipe never finishes": the ROM's
  `bootanimation01.zip` is 2136x3200 with 325 frames and MIUI's
  `playAnimation()` allocates one full-size texture per frame on the first
  pass (no per-frame `glDeleteTextures`), so the animation holds several GiB
  of kgsl memory until `sys.boot_completed`.  `bootanimation` runs with
  `oom_score_adj=-1000`, so the kernel OOM killer picks `system_server`
  (`-900`) instead and the boot loops forever.  kgsl is not at fault: the
  ported `kgsl.c`, `kgsl_sync.c` and `kgsl_timeline.c` match the stock 5.10
  sources apart from the 6.6 API adaptations, and timestamp frees fire
  normally.
- `liuqin_clean3_defconfig` is now a release config: `KASAN`, `KFENCE`,
  `UBSAN`, `SLUB_DEBUG`, `INIT_ON_ALLOC_DEFAULT_ON` and `PM_DEBUG` are off
  (`SCHED_DEBUG` stays on because WALT references `sched_feat_*`).  This
  removes the ~0.8 GiB KASAN shadow and roughly halves the package scan;
  cold boot then completes with `MemAvailable` still ~0.7-1.2 GiB at the
  animation's 4.3 GiB peak.
- Every module has to be rebuilt against the release config (KASAN changes
  the CRCs).  `wlan.ko` must be built with `WLAN_PROFILE=default` and
  `CONFIG_CNSS_QCA6490=y` (`kiwi_v2` produces the 0x1107 KIWI variant, which
  the WCN6856 at 0x1103 rejects), plus `CONFIG_QCA_CLD_WLAN=m` to make
  Kbuild emit the module.
- `CONFIG_BTFM_SLIM=m` keeps `bt_fm_slim.ko` built from source instead of
  reusing the cached KASAN binary; `btfm_slim_wcn3990.o` is linked into it
  again (the Makefile had dropped the object while the source still calls
  `btfm_wcn3990_*`/`btfm_slim_wcn3990_*`).
- `drivers/gpu/msm/kgsl.c` carries optional `liuqin_cnt` alloc/free counters
  exposed at `/sys/module/msm_kgsl/parameters/liuqin_cnt`; they were used to
  rule out a kernel-side leak and cost a single sysfs attribute.

## 13. Pen/touch alignment and fingerprint hover backlight (2026-12-15)

### 13.1 NT36532 pen and suspend/resume (`2a1e017a66aa`, on top of `b18a5b968738`)

- Remove the 1152 pressure threshold and residual pressure smoothing; report
  raw pressure to `ABS_PRESSURE` and derive `BTN_TOUCH` directly from it.
- Default `force_uncharged_touch_mode` to false and drive the `0x53`/`0x51`
  charger touch mode from actual USB/charger presence.
- Suspend synchronously on early blank, ignore duplicate panel/power events,
  skip the active pinctrl transition while `db_wakeup` keeps the rails/pins
  alive, and on resume restore the pen before queueing the power-supply mode
  and touchfeature `0xBA` resume work.

Companion display commits in `android_kernel_xiaomi_liuqin-modules`
(`liuqin-24.0`):

- `4033eb8cf6` honor `qcom,dsi-pll-ssc-disable` on the M81 DSI PHY; disable
  spread-spectrum clocking when the DT requests it to avoid TDDI pen pressure
  noise after panel re-enable.
- `6ddc5fc5b8` align the M81 TDDI gesture power sequence with stock 5.10:
  track `panel_dead`, pull reset low before re-enabling the two 1.3 V rails,
  toggle panel pinctrl in the gesture path, and keep the whole-set refcount
  instead of the `touch_power_info` handoff copy.

### 13.2 Fingerprint press-unlock hover backlight (`5881126f07`)

- Remove the `bl_last_nonzero` auto-restore from
  `sde_connector_helper_bridge_enable()` and the `sde_connector` field.
- Early-screen prelight from the FPC IRQ/`extCmdAndArgs(100,1)` path leaves
  `props.brightness` at 0; the old restore overwrote it with the previous UI
  level and called `liuqin_backlight_set()`, bypassing SurfaceFlinger's
  first-backlight block. Removing it keeps the backlight off until Android
  writes the target brightness for a real unlock/normal wake.
- Verified via the simulated early-screen power binder call (`brightness=0`,
  `actual_brightness=0` while `bl_power=0`) and normal wake (`2219/2219`);
  physical hover no longer lights the panel.

Full logs, verification and image hashes are in
[`docs/FIXES-20261215.md`](docs/FIXES-20261215.md).
