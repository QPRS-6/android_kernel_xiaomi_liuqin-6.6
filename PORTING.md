# liuqin 6.6 内核移植笔记（Xiaomi Pad 6 Pro / SM8475 "cape"）

## 1. 这套源码是什么

本仓库内核部分来自 `lineage-24.0-6.6`（基于 Android Common Kernel 6.6.144）。
它是一个 **GKI 内核**：树内只有通用内核 + 少量小米模块（充电、电量计、触摸、指纹、
硬件 ID、触感等），而 **显示 / 相机 / WLAN / KGSL(GPU) / DSP 等高通私有驱动都不在树里**，
它们由原厂 6.6 的 `vendor_dlkm`（以及 `vendor_boot` 里的模块）以预编译 `.ko` 形式提供。

设备相关的一切（面板、触摸、电池、引脚、PMIC 配置、regulator…）都写在设备树里，
通过 `dtbo.img` 覆盖到平台基础 dtb 上：

```
boot.img   : Image (GKI 内核) + ramdisk
dtbo.img   : cape.dtb / cape-v2.dtb / capep.dtb   <-- 平台基础 dtb
             liuqin-sm8475-pm8008-overlay.dtbo    <-- 机型叠加层（本次要写的）
vendor_dlkm : 原厂 6.6 vendor 模块（本仓库不产出）
```

结论：**能不能跑起来，取决于 liuqin 有没有 6.6 的 vendor 侧**；本仓库负责
`Image` + `dtbo.img`。

## 2. 仓库结构（相对上游的改动）

| 路径 | 说明 |
| --- | --- |
| `arch/arm64/boot/dts/vendor/` | 上游是符号链接到仓库同级 `sm8450-devicetrees`；**本仓库已改成实目录并纳入版本管理**（基线：cupid-development `lineage-24.0`，commit `b262396`） |
| `arch/arm64/configs/vendor/liuqin_GKI.config` | 新增：liuqin 机型配置片段 |
| `build-liuqin.sh` | 新增：一键构建 Image + dtbs + dtbo.img（自动下载 AOSP clang r510928） |
| `tools/liuqin/mkdtboimg.py` | 新增：AOSP 官方 dtbo 打包脚本 |
| `tools/liuqin/dump_dt.py` | 新增：dtbo.img / boot.img / dtb → dts 反编译 + overlay 合并 |
| `tools/liuqin/gen-legacy-bindings.py` | 新增：生成 5.10→6.6 dt-bindings 兼容头 |

远端：

```
upstream-tgiraud  https://github.com/tgiraud2007/android_kernel_xiaomi_sm8450-6.6
upstream-cupid    https://github.com/cupid-development/android_kernel_xiaomi_sm8450-6.6
```

工作分支：`liuqin-6.6`。

## 3. 构建

```bash
cd ~/文档/kernel/android_kernel_xiaomi_liuqin-6.6

./build-liuqin.sh          # 全量：配置 + Image + modules + dtbs + dtbo.img
./build-liuqin.sh config   # 只生成 .config
./build-liuqin.sh dtbs     # 只编译设备树
./build-liuqin.sh clean
```

产物在 `dist/`：`Image`、`cape*.dtb`、`liuqin-*.dtbo`、`dtbo.img`、`kernel.config`。

工具链：`../toolchains/clang-r510928`（首次运行自动下载，约 1.5 GB，
来源 `android.googlesource.com`，与 `build.config.constants` 里的
`CLANG_VERSION=r510928` 一致）。

宿主依赖（Arch 上内核构建还需要这几个，缺了会报 `bc: 未找到命令`）：

```bash
sudo pacman -S --needed bc zip
```

`bc` 用于生成 `include/generated/timeconst.h`；如果不想装系统包，`../toolchains/local/bin/bc`
里已经放了一份本地编译的 bc，`build-liuqin.sh` 优先用它。

配置合成顺序（`build-liuqin.sh` 里定义）：

```
gki_defconfig
  + vendor/waipio_perf.config       (SM8450/SM8475 平台，CONFIG_ARCH_CAPE=y)
  + vendor/xiaomi_GKI.config        (小米通用：指纹、触感、hwid)
  + vendor/liuqin_GKI.config        (liuqin 机型)
```

## 4. 已完成

- [x] 建立 `android_kernel_xiaomi_liuqin-6.6` 工作仓库（保留上游 git 历史与远端）
- [x] 把 6.6 设备树基线放进仓库（不再依赖外部 `sm8450-devicetrees`）
- [x] `build-liuqin.sh` 构建脚本 + AOSP clang r510928 工具链
- [x] `liuqin_GKI.config`（依据 5.10 原厂 liuqin 配置裁剪，仅保留 6.6 树里存在的符号）
- [x] **基线编译通过**：`Image`（36 MB）+ 362 个 `.ko` + `cape/cape-v2/capep.dtb`
- [x] `tools/liuqin/dump_dt.py` 反编译工具（dtbo.img / boot.img → dts，自测通过）
- [x] `tools/liuqin/gen-legacy-bindings.py` 5.10→6.6 dt-bindings 宏兼容头生成器
- [x] 5.10 → 6.6 符号差异分析：425 个符号中 328 个仍在，97 个缺失（见第 6 节）
- [x] 为让 6.6 树编译通过所做的源码修复（见第 7 节）

## 5. 待办（按依赖顺序）

1. **拿到 liuqin 的 5.10 设备树**（阻塞项）
   原厂 OSS 仓库把 `arch/arm64/boot/dts/vendor` 整目录 `.gitignore` 掉了，所以
   `Xiaomi_Kernel_OpenSource:liuqin-t-oss` 里没有设备树。目前走的路线是反编译原厂镜像：

   ```bash
   # 先把 dtbo.img（必要时加 boot.img / vendor_boot.img）放到
   #   ~/文档/kernel/incoming/liuqin/
   cd ~/文档/kernel/android_kernel_xiaomi_liuqin-6.6
   export PATH=$PWD/out/scripts/dtc:$PATH     # 用内核自带 dtc/fdtoverlay
   ./tools/liuqin/dump_dt.py \
       ~/文档/kernel/incoming/liuqin/dtbo.img \
       ~/文档/kernel/incoming/liuqin/boot.img \
       -o dt-dump
   ```

   产物：
   - `dt-dump/dtb_*.dts`：dtbo 里每个 overlay 的源码；
   - `dt-dump/*.merged.dts`：平台基础 dtb + overlay 合并后的完整设备树
     （写 liuqin 的 6.6 dtsi 主要参考这个）；
   - 同时会打印每个 entry 的 `id/rev`（dtbo 里各 overlay 的匹配信息）。
2. 把 5.10 的 liuqin 设备树按 6.6 的 cape/waipio dtsi 与 xiaomi-sm8475-common.dtsi 重写，
   加入 `arch/arm64/boot/dts/vendor/qcom/`，并在同目录 `Makefile` 里注册：
   ```make
   dtbo-$(CONFIG_ARCH_CAPE) += liuqin-sm8475-pm8008-overlay.dtbo
   liuqin-sm8475-pm8008-overlay.dtbo-base := cape.dtb cape-v2.dtb capep.dtb
   ```
3. 确认触摸 IC / 面板 / 充电 IC，收紧 `liuqin_GKI.config`（现在是两个触摸驱动都开）。
4. 确认 vendor 侧来源（见第 6 节），确定 `Image` 的 vermagic、模块签名、
   `modules.load` 能被目标系统的 `vendor_dlkm` 接受。
5. 出包测试：`boot.img` + `dtbo.img` 刷入，确认串口/`dmesg` 能过 pinctrl、
   regulator、UFS、display 初始化。

## 6. 关键风险：vendor 侧（已澄清）

### 6.1 原厂 5.10 的 `.ko` 不能直接给 6.6 用（实测证据）

从群里给的 `boot.img` 里解出来的原厂内核：

```
Linux version 5.10.236-android12-9-00003-gfb24cf99ad97-ab14313284
vermagic: 5.10.236-android12-9-... SMP preempt mod_unload modversions aarch64
```

本仓库编译出来的内核 / 模块：

```
vermagic: 6.6.144-4k-g63d06d5d4ff5-dirty SMP preempt mod_unload modversions aarch64
```

两边都开了 `CONFIG_MODVERSIONS`，所以：

1. vermagic 字符串不匹配 → `insmod` 直接拒绝；
2. 即使强改 vermagic，`modversions` 的每个符号 CRC 都对不上（`disagrees about version of symbol module_layout`）；
3. 更根本的是 5.10 的 vendor 驱动依赖大量 6.6 已删除的接口（KGSL/techpack/QSEECOM/SPS…），
   符号根本不存在。

结论：**`vendor_dlkm` 必须重新编译**，不能沿用原厂 5.10 的 `.ko` 二进制。

### 6.2 但"沿用原厂那套 vendor 源码"是可行的，而且已经存在

`cupid-development/android_kernel_xiaomi_sm8450-modules`（分支 `lineage-24.0`）就是
**把原厂 5.10 vendor 驱动做了 6.6 兼容的源码树**：

```
qcom/opensource/
  audio-kernel      音效（lpass-cdc / wsa883x / wcd938x / aw882xx / cs35l41…）
  camera-kernel     相机
  display-drivers   msm_drm（含小米专用 dsi_panel_mi.c / dsi_display_mi.c）
  video-driver      Venus 视频
  cvp-kernel / eva-kernel / mmrm-driver / dataipa / datarmnet(-ext)
  wlan              qcacld-3.0 + qca-wifi-host-cmn
```

因为它是 5.10 代码按 6.6 适配的，**设备树节点名与 5.10 完全一致**，所以我们不需要重写
liuqin 的设备树：继续用原厂 `vendor_boot` 里的平台 dtb + 原厂 `dtbo.img` 里的 liuqin
overlay 即可（本仓库的 6.6 `cape.dtb` 只在对 21 个 label 缺失时才不适用，见 6.3）。

已验证：用本仓库内核编译该 modules 树的 `msm-mmrm.ko` 成功，vermagic 为
`6.6.144-4k-...`，与内核一致。

编译外挂模块的命令（`KCFLAGS=-Wno-error` 是必须的，vendor 代码的 printf 格式过不了
`CONFIG_WERROR`）：

```bash
K=~/文档/kernel/android_kernel_xiaomi_liuqin-6.6
MOD=~/文档/kernel/android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource
export PATH=$K/../toolchains/clang-r510928/bin:$PATH

make -C $K O=$K/out ARCH=arm64 LLVM=1 \
     M=$MOD/mmrm-driver MMRM_ROOT=$MOD/mmrm-driver \
     KCFLAGS="-Wno-error" modules
```

### 6.3 原厂 dtbo 与 6.6 平台 dtb 的差异（109 个 target，缺 21）

把 `dtbo_entry15`（Liuqin，miboard-id 0x10）叠到 6.6 的 `cape.dtb` 上：

```
base labels      : 1174
overlay targets  : 109
missing in base  : 21
  audio_gpr, lpass_cdc, lpass_audio_hw_vote, lpass_core_hw_vote, lpi_tlmm,
  spf_core_platform, stub_codec, va_cdc_dma_0_tx                       (音频)
  mdss_dsi0/1, mdss_dsi_phy0/1, mdss_mdp, sde_dp, sde_rscc,
  smmu_sde_sec, smmu_sde_unsec                                          (显示)
  cam_cci0/1, cam_sensor_active_rst2, cam_sensor_suspend_rst2           (相机)
```

这 21 个正好就是 modules 树里那几个 vendor 子系统。也就是说：只要 vendor 模块齐了，
原厂 dtbo 就能直接用；要自己编译 dtbo 时，需要把这 21 个 label 对应的基础节点补进
6.6 的平台设备树（可以从 `vendor_boot` 里的 "Cape SoC" dtb 反编译得到）。

### 6.4 liuqin 的硬件信息（从原厂 dtbo 反编译得到）

| 项目 | 内容 |
| --- | --- |
| model | `Liuqin based on Qualcomm Technologies, Inc SM8475` |
| compatible | `qcom,cape-mtp`, `qcom,cape`, `qcom,mtp` |
| qcom,msm-id | `531, 540, 530`（cape / capep / cape LTE） |
| qcom,board-id | `<0x10008 0x0>`，xiaomi,miboard-id `<0x10 0x0>` |
| 面板 | `qcom,mdss_dsi_m81_42_02_0b_dualdsi_dsc_lcd_video`、`m81_36_02_0a_...`（双 DSI + DSC，LCD） |
| 触摸 | Novatek `novatek,NVT-ts-spi`，带手写笔（`novatek,pen-support`） |
| 无线充/笔 | `dsi_panel_pwr_supply_M81`、`mi,pen-wireless` 相关节点 |
| 平台基 dtb | `vendor_boot.img` 里的 `Qualcomm Technologies, Inc. Cape SoC`（其余 cp/capep/LTE 变体同处） |
| dtbo 内的 liuqin 条目 | 第 15 个 entry（0-based），另外还有 zizhan/yudi/diting 等同族机型 |

5.10 liuqin 配置里的 425 个符号中，有 97 个在 6.6 树里不存在，其中比较关键的：

```
KGSL / QCOM_KGSL      GPU（6.6 树用 mainline msm+adreno，不能配原厂 GPU 用户态）
CNSS2 / ICNSS2        WLAN 平台驱动
IPA3                  数据加速
QSEECOM / HDCP_QSEECOM / QTI_HW_KEY_MANAGER   安全执行环境
MSM_GENI_SE / SPS / MSM_GLOBAL_SYNX           GSI 相关（UFS/摄像头/网络）
QTI_* 系列（SCMI/SDPM/PMU/PLH/CRYPTO…）        高通私有子系统
QCOM_ESOC / QCOM_MICRODUMP / QCOM_SOC_SLEEP_STATS 调试类
QCOM_PCI_EDMA / MSM_ADSPRPC / MSM_CDSP_LOADER 固件加载相关
```

也就是说：**本仓库单独产出的 Image 无法直接驱动 liuqin 的 GUI / 相机 / WiFi**，
它必须与「原厂 6.6 的 vendor_dlkm」配合使用（这与 cupid/diting 等机型在该分支上的
做法一致），或者把 5.10 的整套 vendor 驱动移植进来（工作量以月计，且要重做
GPU 用户态接口，实际不可行）。

因此第 4 步必须先确认：liuqin 有没有可用的 6.6 vendor（原厂或同平台 SM8475 机型移植）。

## 7. 6.6 适配修复记录

这些是在本机（clang 18 / OpenSSL 4 / gcc16 宿主）编译基线时暴露并修掉的：

| 文件 | 问题 | 处理 |
| --- | --- | --- |
| `certs/extract-cert.c` | OpenSSL 4.x 删除了 ENGINE API，`extract-cert` 链接失败 | pkcs11 分支在 `OPENSSL_VERSION_NUMBER >= 0x40000000L` 时直接报错返回（不使用 pkcs11 签名密钥） |
| `drivers/thermal/mi_thermal_interface.c` | `%s` 打印 `device_node`、`%d` 打印 `PTR_ERR()`，`-Werror` 失败 | 改为 `%pOF` / `%ld` |
## 8. vendor 模块移植进度（modules 树）

vendor 侧源码：`~/文档/kernel/android_kernel_xiaomi_sm8450-modules-6.6`
（`cupid-development/android_kernel_xiaomi_sm8450-modules:lineage-24.0`）

| 组件 | 状态 |
| --- | --- |
| `mmrm-driver` | ✅ `msm-mmrm.ko`（softdep: msm_drm 依赖它） |
| `display-drivers` | ✅ `msm_drm.ko` 25 MB，vermagic 与内核一致（移植清单见下） |
| `video-driver` | ⬜ 编译无报错但未产出 `.ko`（相关 CONFIG 未开） |
| `camera-kernel` | 🟡 已修头文件/pinctrl 等，剩余 `linux/dma-iommu.h`（已并入 iommu.h）、`of_gpio_count/of_get_gpio` |
| `audio-kernel` | 🟡 剩余 `include/sound/cs35l41.h` 与内核同名头冲突等 |
| `wlan`/`dataipa`/`datarmnet` | ⬜ 未开始 |
| `drivers/gpu/msm` (KGSL) | ✅ `msm_kgsl.ko` 13 MB（在内核树里） |

已经打好的镜像（`dist/`，全部校验通过）：

| 文件 | 大小 | 说明 |
| --- | --- | --- |
| `boot.img` | 37 MB | 我们的 Image + 原厂 ramdisk，header v4，os 12.0.0/2025-09 |
| `dtbo.img` | 24 MB | 原厂（vendor 模块按 5.10 设备树解析） |
| `vbmeta.img` | 4 KB | Flags=2，Algorithm NONE |
| `vendor_dlkm.img` | 276 MB | 367 个模块（含 `msm_kgsl.ko`、`msm_drm.ko`、`msm-mmrm.ko`），e2fsck 通过 |

display-drivers 已经做过的适配（都在 modules 树里）：

- 头文件搬家：`drm/drm_dp_helper.h`、`drm_dp_mst_helper.h`、`drm_dsc.h` → `drm/display/`；
  `clk-regmap.h` → 通过 `-I$(KERNEL)/drivers/clk/qcom` 解决；`stdarg.h` → `linux/stdarg.h`
- `class_create()` 去掉 owner 参数；`debugfs_create_bool/ulong()` 在 6.6 返回 void
  → 加了 `dp_debugfs_create_*` 包装
- pinctrl/consumer.h、linux/delay.h 缺 include
- `drm_dp_link_train_{clock_recovery,channel_eq}_delay()` 新增 `aux` 参数
- `drm_mode_create_dp_colorspace_property()` 新增 `supported_colorspaces`
- LLCC 切片 ID 改名：`LLCC_DISLFT/DISRGHT` → `LLCC_DISP_LFT/DISP_RGT`
- `list_sort()` 比较函数参数加 const
- `atomic_best_encoder/atomic_begin/atomic_flush` 改收 `drm_atomic_state *`
- 关掉不需要/依赖缺失驱动的特性：`CONFIG_DRM_MSM_DP_MST=n`（6.7+ topology API）、
  `CONFIG_DRM_SDE_VM=n`（gunyah RM）、`CONFIG_HDCP_QSEECOM=n`（6.6 无 QSEECOM）
- 下游专用 helper（`of_fdt_get_ddrtype()`）就地禁用

剩余（下一轮继续）：`atomic_check` 签名、`drm_rotation_simplify`、`edid_hdmi_dc_modes`、
`drm_framebuffer` 前向声明、`drm_set_preferred_mode` 等。

## 9. 打包

```bash
./build-liuqin.sh              # Image + dtbs
./build-vendor.sh              # vendor_dlkm 模块（mmrm/display/audio/...）
./pack-liuqin.sh               # boot.img + dtbo.img + vbmeta.img + vendor_dlkm.img
```

- `boot.img`：我们的 `Image` + 原厂 ramdisk，header v4（参数取自原厂 boot.img：
  `--os_version 12.0.0 --os_patch_level 2025-09`，cmdline 为空）
- `dtbo.img`：先用原厂（vendor 模块按 5.10 设备树解析）
- `vbmeta.img`：`avbtool make_vbmeta_image --flags 2 --algorithm NONE`（已验证）
- `vendor_dlkm.img`：ext4（`mke2fs -d`），默认 32 MiB，可用 `VENDOR_DLKM_SIZE` 覆盖

刷机步骤见 `FLASH.md`。

| `drivers/power/supply/qti_battery_charger_xiaomi.c` | `CONFIG_WIRELESS_REVERSE_CLOSE=y` 时 `val` 未使用 | 变量声明加上与使用处一致的 `!defined(CONFIG_WIRELESS_REVERSE_CLOSE)` 条件 |
| `drivers/input/touchscreen/fst2/fts_lib/fts_io.c` | `spi_transfer.delay_usecs` 在 6.1 已移除 | 改用 `delay.value` + `delay.unit = SPI_DELAY_UNIT_USECS` |
| `drivers/input/touchscreen/fst2/fts.c` | 缺 `linux/pinctrl/consumer.h`；`.remove` 回调在 6.1 起返回 void | 补 include；I2C 分支保留 `int`，SPI 分支改 `void` |

### dt-bindings 宏漂移（重要）

`arch/arm64/boot/dts/vendor/` 里的 xiaomi 设备树是 5.10 风格，例如：

```dts
reg = <PM8350_ADC7_AMUX_THM1_100K_PU>;
```

而 ACK 6.6 的 `include/dt-bindings/iio/qcom,spmi-adc7-pm8350.h` 把它改成了
**带 SID 参数的函数式宏**：

```c
#define PM8350_ADC7_AMUX_THM1_100K_PU(sid) ((sid) << 8 | ADC7_AMUX_THM1_100K_PU)
```

于是老写法不再展开，dtc 直接语法错误（`pmk8350.dtsi:79 syntax error`）。
`tools/liuqin/gen-legacy-bindings.py` 会对比 5.10 与 6.6 的 dt-bindings，生成
`arch/arm64/boot/dts/vendor/qcom/liuqin-legacy-bindings.h`：对「6.6 改成函数式」的 42 个宏
做 `#undef` + 恢复 5.10 定义，对「6.6 完全删除」的宏（如 `PM8350_SID`）做 `#ifndef` 补回。

复现命令：

```bash
./tools/liuqin/gen-legacy-bindings.py \
    --old ~/文档/kernel/liuqin-5.10-oss/include/dt-bindings \
    --new include/dt-bindings \
    -o arch/arm64/boot/dts/vendor/qcom/liuqin-legacy-bindings.h
```

liuqin 的 overlay dts 只要在开头 `#include "liuqin-legacy-bindings.h"` 就能复用
`xiaomi-sm8475-common.dtsi` 这套 5.10 风格的公共设备树。

## Bring-up 期间的临时补丁（系统起来后要逐个回收）

| 位置 | 内容 | 原因 | 回收条件 |
| --- | --- | --- | --- |
| `kernel/seccomp.c` | `SECCOMP_RET_KILL_*` 降级为 `-ENOSYS` | ROM 的 seccomp 策略是按 5.10 内核写的；6.6 上 init/bionic 会走到策略没允许的路径（目前抓到的是 `ioprio_get`），被 KILL → `SIGSYS` → `Attempted to kill init`。降级成 ENOSYS 等于"装作这个调用不存在"，bionic 会走兼容回退 | 用户态 seccomp 策略更新（或厂商提供 6.6 版本）后恢复 |
| `kernel/panic.c` + `init/main.c` + `arch/arm64/kernel/setup.c` | 启动进度/错误码画到 ABL splash 显存（`0xb8000000`，20.7 MB） | 这台机器没有可用串口；ramoops 每次重启被 DDR 初始化冲掉；`/dev/mem` 被封；pstore/blk 依赖 UFS 太晚 | 内核能正常启动、adb 可用后全部删除 |
| `kernel/panic.c` + `CONFIG_PANIC_TIMEOUT=0` | panic 后不重启并画红条 | 便于肉眼读取崩溃点 | 同上 |

### 5.10 厂商设备树命名 vs 6.6 上游驱动名（SM8450 = "waipio"）

厂商 DT 全部使用 `qcom,waipio-*` 命名，6.6 上游把同一颗芯片叫 `sm8450`。
两者**不是别名**，of_match 表里少一个就整条链起不来：

| DT compatible | 需要的配置 | 漏了会怎样 |
| --- | --- | --- |
| `qcom,waipio-gcc` / `qcom,waipio-*-cc` | `CONFIG_SM_GCC_WAIPIO` 等 | 时钟全无 |
| `qcom,waipio-pinctrl` | `CONFIG_PINCTRL_WAIPIO` | GPIO 全无 |
| `qcom,waipio-<noc>_noc`、`qcom,waipio-clk_virt`、`qcom,waipio-mc_virt` | `CONFIG_INTERCONNECT_QCOM_WAIPIO` | **所有投互连票的外设永久 -EPROBE_DEFER**（i2c、ufshcd、USB PHY、显示…），表现为一长串 `deferred probe pending` |
| `qcom,waipio-rpmh-clk` | `clk-rpmh.c` 的 of_match 表（本轮补上，复用 `clk_rpmh_sm8450`） | **RPMh 时钟 provider 不绑定** → 所有 `ref_clk_src` 消费方永久 -517：`ufshcd_init_clocks: ref_clk clk get failed`、eUSB2 PHY、NoC 时钟 |
| `qcom,waipio-aoss-qmp` | `qcom_aoss.c` 的 of_match 表（本轮补上） | AOSS QMP 不绑定，ADSP/音频侧电源消息通道不可用 |
| `qcom,waipio-asoc-snd` | **上游无对应驱动**（厂商私有 machine driver） | 声卡节点不绑定；音频阶段需要单独移植 |

`CONFIG_INTERCONNECT_QCOM_SM8450` 对厂商 DT 无效，两个都要开。

这类问题**没有任何报错**，只表现为消费方永久 defer，所以用工具扫：
`tools/liuqin/check_waipio_compat.py /tmp/base02.dts`（对 `/tmp/base02.dts` 也就是
`dtc -I dtb -O dts` 反编译出来的平台 DT）会逐个列出没驱动的 compatible。
当前 16 个 `qcom,waipio-*` 中只剩 `qcom,waipio-asoc-snd` 没有驱动。

### interconnect：从属 bcm voter 降级为可选

`drivers/interconnect/qcom/icc-rpmh.c`，`qcom_icc_rpmh_probe()`。

厂商 DT 里 `mc_virt` / `mmss_noc` / `cam_noc` 等的 `qcom,bcm-voters` 是
`<&apps_bcm_voter &disp_bcm_voter>`。`disp_bcm_voter` 是 `rsc@af20000`
（display RSC）的子节点，5.10 由 techpack 的 `sde_rsc` 负责 populate，
6.6 没有这个驱动 → 子节点永不创建 → 这些 NoC 全部 -517。

补丁：第一个 voter（hlos）仍然必需，其余拿不到就置 NULL 继续。
`qcom_icc_bcm_voter_add()` / `_commit()` 都对 NULL 安全，代价只是
display BCM 不再收到带宽投票（bootloader 留下的配置仍然有效）。

回收条件：等 display RSC 有驱动（或 DT 把 `bcm_voter` 挪到 `/soc` 下）后恢复严格检查。

### USB：把控制器强制成 peripheral（`tools/liuqin/force_usb_peripheral.py`）

厂商 DT 里 `dwc3@a600000` 是 `dr_mode = "otg"`，靠 extcon/role-switch 切到 device
后才初始化 gadget。本内核上 extcon provider 一直 defer，没人切角色 →
`dwc3_gadget_init()` 从不执行 → 没有 UDC → adb 无法绑定。

`force_usb_peripheral.py` 在平台 DTB 里把 `dr_mode` 改成 `peripheral`，core 在 probe
时就初始化 gadget；`usb-role-switch` 仍保留，之后 `echo host > .../role` 照样能切。
回收条件：extcon（pmic typec / vbus）驱动在 6.6 上跑起来后，改回 `otg`。

### USB 整条链的排查记录（PHY → glue → core → gadget → ffs）

移植 vendor USB 栈时，"设备静默消失 + 一片 `-EPROBE_DEFER`"背后有**三层**不同的原因，
必须逐层拆掉才能看到真相：

| 层级 | 表现 | 解法 |
| --- | --- | --- |
| 框架层 | `fw_devlink` 在 `->probe()` 之前就返回 `-EPROBE_DEFER`，驱动代码一行都不执行 | 启动参数 `fw_devlink=permissive` |
| 驱动层 | `if (PTR_ERR(x) == -EPROBE_DEFER) return PTR_ERR(x);` 且**不打日志** | 改成 warn + 继续 / 延迟 |
| 日志层 | `dev_err_probe()` 对 defer 静默、`dev_dbg()` 默认不显示 | 换成显式 `dev_err` |

具体到 liuqin，dwc3 里一共有 **5 处**同类型的"可选组件缺失 → 整机消失"：

| 位置 | 组件 | 处理 |
| --- | --- | --- |
| `dwc3_msm_get_clk_gdsc()` | `USB3_GDSC` regulator | 拿不到就 warn + NULL（bootloader 已开启，节点是 `qcom,retain-regs`） |
| `vbus_regulator_get()` | `vbus_dwc3` regulator | 同上（只有 OTG 升压需要） |
| `dwc3_msm_extcon_register()` | extcon provider | 单个实例 defer 就跳过；全都缺失也不再返回 `-ENODEV`，角色控制走 `usb-role-switch` |
| `dwc3_core_get_phy()`（core.c） | `usb-phy` 槽位 1 = QMP ssphy | defer 就当作没有（glue 用的是 nop phy） |
| `dwc3_core_soft_reset()`（core.c） | CSFTRST 轮询 | 见下 |

**软复位"假失败"**：非 DWC31-190A 路径原本是 `1000 × udelay(1)` ≈ 1 ms，而该控制器清
`DCTL.CSFTTRST` 需要几十毫秒。超时后函数返回 `-ETIMEDOUT`，会把 `dwc3_core_init()`
和 `dwc3_gadget_init()` 一起打死。修法：`usleep_range(50, 100)`，并且**永不让它失败**
（复位握手依赖 USB3 PIPE 时钟，QMP PHY 未起时必然清不掉，但 USB2 通路不需要它）。

**gadget 不出现**：`dr_mode = "otg"` 时只有在角色切到 device 后才 `dwc3_gadget_init()`，
而本内核上没人切角色。用 `tools/liuqin/force_usb_peripheral.py` 在平台 DTB 里改成
`peripheral`（`usb-role-switch` 保留，之后仍可 `echo host > .../role`）。

**FunctionFS 绑定 -EBADFD**：Android 的 `g1` gadget 用 ffs，`init` 写完 UDC 时 adbd 往往
还没把描述符推完（`ffs->state` 还是 `FFS_READ_DESCRIPTORS`），`ffs_func_bind()` 返回
`-EBADFD`，而 `init` 不保证重试。修法：在 `_ffs_func_bind()` 里最多等 3 秒直到
`FFS_ACTIVE`（bind 在进程上下文，可以睡眠）。

**观测手段**（这台机器没有串口，也没有 adb，只有屏幕）：
`init/liuqin_fbtext.c` 的"子系统状态板"给每个关键子系统固定一行，永远显示该子系统
最新的一条日志（支持 `^` 行首锚定，避免 `platform ...: deferred probe pending` 这类
行把真正的错误覆盖掉）。排查时的顺序永远是：**先确认 probe 有没有被调用 → 再确认
日志级别够不够 → 最后才看错误码**。

进度标记的读法：splash 区按 1.73 MB 切成 16 条带，前 9 条是"位图"
（1、2、4、…、256），`liuqin_fb_paint_bits()` 用来显示解析出的数值，
最后一条是"已 panic"的红色。

