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
- [x] 基线验证：`gki_defconfig` + 平台片段 → `Image` + `cape*.dtb` 可编译
- [x] 5.10 → 6.6 符号差异分析：425 个符号中 328 个仍在，97 个缺失（见第 6 节）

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

## 6. 关键风险：vendor 侧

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
