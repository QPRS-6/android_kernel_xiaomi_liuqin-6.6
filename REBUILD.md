# 从 GitHub 重新构建 liuqin 6.6 release

本文说明如何用 `liuqin-6.6` 分支从零重建当前这版可用镜像。内核源码、全部补丁、ramdisk overlay、init.rc、A2DP policy、millet/crash_dump 修复和打包脚本都在仓库里；**原厂镜像和编译器不在仓库里**，必须由本地提供。

## 1. 需要外部提供的东西

| 输入 | 说明 |
|---|---|
| `boot.img` | 原厂 OS3.0.7.0.VMYCNXM（`9dd14961…`） |
| `vendor_boot.img` | 原厂 OS3.0.7.0.VMYCNXM（`752b7597…`） |
| `dtbo.img` | 原厂 OS3.0.7.0.VMYCNXM（`21376daf…`） |
| `clang-r510928` | AOSP prebuilt，路径 `../toolchains/clang-r510928/bin` |
| `android_kernel_xiaomi_liuqin-modules` | 模块树，分支 `liuqin-24.0` |
| `~/.android/adbkey.pub` | 可选；写进 release ramdisk，供 adb 认证 |
| `KernelSU_v3.3.1_32680-release.apk` | 设备端安装，不参与编译 |

目录布局（推荐）：

```text
kernel/
├── android_kernel_xiaomi_liuqin-6.6/   # 本仓库
├── android_kernel_xiaomi_liuqin-modules/
├── incoming/liuqin/{boot,vendor_boot,dtbo}.img
└── toolchains/clang-r510928/bin/
```

工具安装、clang 下载和基础配置详见 `BUILD-LIUQIN.md` 第 2–4 节。本文只补 release 专用步骤。

### 1.1 没有 OS3 原厂镜像时

当前 release 的 `vendor_boot.img` 已经保留了原厂的 `first_stage_ramdisk/fstab.qcom`、AVB 资产、平台 DTB 和 bootconfig，`boot.img` 也保留了原厂 ramdisk 和 cmdline。因此可以把**上一版 release 镜像当作输入**：

```bash
mkdir -p incoming/liuqin
cp /path/to/liuqin-release-20261210/{boot.img,vendor_boot.img,dtbo.img} incoming/liuqin/
```

`build-vendor.sh ramdisk` 会从 `vendor_boot.img` 恢复非模块文件，`pack-liuqin.sh` 会从同一份 `vendor_boot.img` 取平台 DTB/bootconfig，从 `boot.img` 取 boot ramdisk。上一版镜像哈希：

```text
ec4d4a9c9d24497649730f5529ee842b865755cb75b7ce96b336394d73aac15d  boot.img
c0313410748f5e50186c05afaf7917ce780cd3fc82ac7e7c9c4be38b5e5d471f  vendor_boot.img
21376daf2630560a1b791b639703b4c9614b19ead265a3ab2e6866858dd5e2c0  dtbo.img
```

这样即使原厂 OS3 包已不在本地，也能从源码和上一版镜像重建。

## 2. 一条命令

```bash
cd android_kernel_xiaomi_liuqin-6.6
STOCK_DIR=../incoming/liuqin \
MODULES_DIR=../android_kernel_xiaomi_liuqin-modules \
./release/build-release.sh
```

脚本依次做：

1. `build-liuqin.sh config`，从仓库内的 `liuqin_clean3_defconfig`（固定 #176 release 配置）重新生成 `.config`
2. 关闭 KASAN/KFENCE/UBSAN/SLUB_DEBUG/INIT_ON_ALLOC/PM_DEBUG，保留 `SCHED_DEBUG`（WALT 需要）
3. 编译 `Image` + in-tree 模块
4. `build-vendor.sh` 编译 display/camera/audio/video/wlan 等 vendor 模块
5. 编译 `wlan.ko`、`lb.ko`
6. `build-vendor.sh ramdisk` 生成普通 vendor ramdisk（原厂 fstab/AVB + 全部 6.6 模块）
7. `release/prepare-base.py` 注入 `liuqin_module_handoff/` 元数据和 adb key
8. `release/rebuild-ramdisk.py` 编译 preserve 校验模块、替换 `init.rc`/fstab、加入 overlay/脚本，生成 release `vendor_ramdisk.lz4`
9. `pack-liuqin.sh --no-vendor-dlkm` 打包 `boot.img`、`vendor_boot.img`、`dtbo.img`、`vbmeta.img`

产物在 `dist/`，哈希在 `dist/SHA256SUMS.release`。

### 2.1 增量更新 nt36532/msm_drm/ufs-qcom 与 ramdisk 配置

已有可用的 6.6 release `vendor_boot.img` 和已构建的 `out/` 时，可以用
`release/build-vendor-update.sh` 重编 `nt36532.ko`、`msm_drm.ko`、
`ufs-qcom.ko`，并用 `release/modules.options`、`release/boot-final.rc`
刷新 ramdisk 中对应配置，更新 preserve manifest 并重打包
`vendor_boot.img`（不改 `boot.img`、DTB、bootconfig 和其他模块）：

```bash
BASE_VENDOR_BOOT=/path/to/previous/vendor_boot.img \
  ./release/build-vendor-update.sh
```

只打包 UFS/存储/init 调整、保持基础镜像中已验证的触摸/显示模块字节不变时：

```bash
BASE_VENDOR_BOOT=/path/to/previous/vendor_boot.img \
REBUILD_TOUCH_DISPLAY=0 \
  ./release/build-vendor-update.sh
```

可选环境变量：`MODULES_DIR`、`TOOLCHAIN`、`OUT_DIR`、`DIST_DIR`、
`REBUILD_TOUCH_DISPLAY`（默认 1，同时重建 `nt36532`/`msm_drm`）、
`REBUILD_TOUCH`、`REBUILD_DISPLAY`（后两者分别控制触摸/显示模块，默认
跟随 `REBUILD_TOUCH_DISPLAY`）。需要已有的 `out/`（#176 配置）和完整的
`liuqin_module_handoff` 基础 ramdisk。产物写入
`${DIST_DIR}/vendor_boot.img`、`${DIST_DIR}/vendor_ramdisk.lz4` 和
`${DIST_DIR}/SHA256SUMS.update`；详见
[`docs/FIXES-20261215.md`](docs/FIXES-20261215.md#4-一键构建脚本) 和
[`docs/TUNING-20261215.md`](docs/TUNING-20261215.md)。

## 3. 手动分步

如果某一步失败，可以按同样顺序单独执行：

```bash
export CONFIG_SEED="$PWD/arch/arm64/configs/liuqin_clean3_defconfig"
sha256sum "$CONFIG_SEED"   # aa0d5ecce582e23ccdb036759c9f9942a352b2b6576ca49f8cc37f63a31d80cf
./build-liuqin.sh config

for opt in KASAN KFENCE UBSAN SLUB_DEBUG SLUB_DEBUG_ON \
           INIT_ON_ALLOC_DEFAULT_ON INIT_ON_FREE_DEFAULT_ON PM_DEBUG; do
  scripts/config --file out/.config -d "$opt" || true
done
scripts/config --file out/.config -e SCHED_DEBUG
scripts/config --file out/.config -e BTFM_SLIM
make O=out ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=176 LOCALVERSION= olddefconfig
make O=out ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=176 LOCALVERSION= Image modules -j"$(nproc)"
cp out/arch/arm64/boot/Image dist/Image

MODULES_DIR=../android_kernel_xiaomi_liuqin-modules ./build-vendor.sh

make -C . O=out ARCH=arm64 LLVM=1 LOCALVERSION= KCFLAGS=-Wno-error -j"$(nproc)" \
  M=../android_kernel_xiaomi_liuqin-modules/qcom/opensource/wlan/qcacld-3.0 \
  MODNAME=wlan WLAN_ROOT=../android_kernel_xiaomi_liuqin-modules/qcom/opensource/wlan/qcacld-3.0 \
  WLAN_PROFILE=default CONFIG_CNSS_QCA6490=y CONFIG_QCA_CLD_WLAN=m modules
make -C . O=out ARCH=arm64 LLVM=1 LOCALVERSION= KBUILD_BUILD_VERSION=176 -j"$(nproc)" \
  M=../android_kernel_xiaomi_liuqin-modules/qcom/opensource/launch-boost modules

STOCK_DIR=../incoming/liuqin EXCLUDE="synaptics_tcm_reflash.ko" \
  ./build-vendor.sh ramdisk

python3 release/prepare-base.py --ramdisk dist/vendor_ramdisk.lz4 \
  --output release/inputs/reference-vendor.cpio

export LIUQIN_IMAGE_DIST="$PWD/dist" \
       LIUQIN_RELEASE_INPUTS="$PWD/release/inputs" \
       LIUQIN_MODULE_STAGE="$PWD/dist/stage" \
       LIUQIN_HANDOFF_INIT_RC="$PWD/release/boot-final.rc" \
       LIUQIN_HANDOFF_SCRIPTS="$PWD/release/WCNSS_qcom_cfg.ini:$PWD/release/vendor-overlay/audio_policy_configuration.xml:$PWD/release/millet_block:$PWD/release/millet_mask.sh:$PWD/release/crash_dump.rule" \
       LIUQIN_ENABLE_SMCINVOKE=1 LIUQIN_ENABLE_LAUNCH_BOOST=1 \
       LIUQIN_FIRST_STAGE_DROP=camera.ko \
       LIUQIN_EXTRA_MODULES="nanosic_driver.ko:ispv3_cam_dev.ko:ispv3_mfd_dev.ko:cnss_prealloc.ko" \
       PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/tools/liuqin"
python3 release/rebuild-ramdisk.py

STOCK_DIR=../incoming/liuqin ./pack-liuqin.sh --no-vendor-dlkm
```

`release/inputs/reference-vendor.cpio` 是 `prepare-base.py` 生成的中间文件（约 120 MB），已在 `.gitignore` 中；不需要从 GitHub 下载。

## 4. 这版 release 包含的修复

- **首启**：关闭 KASAN/KFENCE/UBSAN/SLUB_DEBUG/INIT_ON_ALLOC，保留 `SCHED_DEBUG`；`sys.boot_completed=1` 后 `policy0/4/7` 从 `performance` 切到 `schedutil`。
- **A2DP**：`vendor-overlay/audio_policy_configuration.xml` 只保留 `bluetooth_qti` 软件编码，`encodedFormats` 覆盖 SBC/AAC/aptX/aptX HD/LDAC/CELT/aptX Adaptive/aptX TWSP/LC3/LHDC；`boot-final.rc` 设 `persist.bluetooth.a2dp_offload.disabled=true`。LDAC 已实测。
- **充电**：67W 金标、电量小数（`charge_counter/charge_full`）。
- **笔**：`point_data[73]/[74]` 用 `s8` 修倾角；不设压感阈值或残留平滑，原始压力直接驱动 `ABS_PRESSURE`/`BTN_TOUCH`，`distance` 仍按控制器上报；resume 按 stock 5.10 顺序恢复笔、充电源模式和 touchfeature `0xBA`；保留 `pen_trace_packets` 调试开关。
- **指纹悬停背光**：`sde_connector_helper_bridge_enable()` 不再用 `bl_last_nonzero` 恢复旧亮度，early-screen 预亮阶段保持背光 0，正常亮屏仍由 MiBrightness 写入目标亮度；按压解锁下悬停侧边指纹不会误亮。
- **MiLink/millet**：`millet_monitor` 用 ramdisk stub 替换，`millet_mask.sh` 由 init 执行；MiLink 主互联保留。
- **crash_dump**：`crash_dump.rule` 通过 `ksud sepolicy apply` 加载，不依赖 KernelSU 模块。
- **display/audio/camera/wlan**：vendor 模块全部来自 6.6 源码树，ABI/CRC 在 `rebuild-ramdisk.py` 中校验；M81 DSI PLL 按 `qcom,dsi-pll-ssc-disable` 关闭 SSC，TDDI 手势路径与 stock 5.10 电源顺序一致。

## 5. 刷写与验证

```bash
fastboot -s 2e5e4cfd flash boot_a        dist/boot.img
fastboot -s 2e5e4cfd flash vendor_boot_a dist/vendor_boot.img
fastboot -s 2e5e4cfd flash dtbo_a        dist/dtbo.img
fastboot -s 2e5e4cfd flash vbmeta_a      dist/vbmeta.img
fastboot -s 2e5e4cfd reboot
```

首启前如需清数据：

```bash
fastboot -s 2e5e4cfd erase userdata
fastboot -s 2e5e4cfd erase metadata
```

进入系统后检查：

```bash
adb shell getprop sys.boot_completed          # 1
adb shell cat /sys/class/power_supply/battery/current_now
adb shell dmesg | grep -i 'liuqin\|nt36532\|LDAC'
```

## 6. 当前 release 哈希

2026-12-15 干净编译正式版（已刷入验证；422 模块匹配
`6.6.144-android15-QPRS-4k`，修复了 fix10-clean 的 ramdisk 元数据遗漏，
详见 `docs/FIXES-20261215.md` 第 8 节）：

```text
7b8506cfb60735e68ac08945f3e8aee3cb47fbe1d7c6f379c47d8cdaf45dd520  boot.img
166263ed563b469f2c3033bd0cdef09d3dfd30f2898476c67dfef11b53db9fc9  vendor_boot.img
66c461ebed02012fe053472beb865c42e34d2fd5d28881e9fe12f52e94dc065f  vbmeta-stock.img
```

2026-12-15 增量更新（基于 2026-12-10 镜像替换 `msm_drm.ko`/更新 preserve
manifest，`boot.img` 保持 #176 不变；详情见
[`docs/FIXES-20261215.md`](docs/FIXES-20261215.md)）：

```text
ec4d4a9c9d24497649730f5529ee842b865755cb75b7ce96b336394d73aac15d  boot.img (unchanged)
1c4deecff39a1db0fb7db9b8e2a0f559cbbc976dd0e27d9174b6c0401fff9f04  vendor_boot.img
```

2026-12-10 基线 release：

```text
ec4d4a9c9d24497649730f5529ee842b865755cb75b7ce96b336394d73aac15d  boot.img
c0313410748f5e50186c05afaf7917ce780cd3fc82ac7e7c9c4be38b5e5d471f  vendor_boot.img
```

如果完整重建结果哈希不同，先确认 `STOCK_DIR` 的三个原厂镜像哈希、clang 版本和模块树提交一致；`boot.img` 还会受 `pack-liuqin.sh` 注入的 `ro.hw_timeout_multiplier` 影响。

## 7. 已知限制

- **LHDC/aptX 软件编码**未逐一实测；LDAC 已实测。6.6 的 QTI/AGM A2DP offload 仍不通，高码率依赖软件编码。
- **笔压感**：已按 5.10 直接上报原始压力，不再使用 1152 阈值或逐帧平滑；抬笔连笔/近悬停黏连若复现需另行抓包处理。`pen_trace_packets` 保留供现场抓包。
- **stock 镜像**：本文按 OS3.0.7.0.VMYCNXM 写；换 OS4 底包时 dtb/dtbo/bootconfig 必须同批，不能混刷。
