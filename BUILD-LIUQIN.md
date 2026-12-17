# liuqin（Xiaomi Pad 6 Pro / SM8475）6.6 内核构建教程

本文面向当前仓库的 `liuqin-6.6` 分支和配套 vendor 模块树，说明从零安装工具、准备输入、构建内核 / vendor 模块、打包和刷写检查的完整流程。

当前 release 的 ramdisk overlay、init.rc、A2DP policy、millet/crash_dump 输入和一键重建脚本已经收进 `release/`，从 GitHub 重新克隆后的完整重建步骤见 [`REBUILD.md`](REBUILD.md)。

> 设备与范围：`2e5e4cfd`、product `liuqin`、slot `_a`。  
> 只使用同一批 `boot` / `vendor_boot` / `dtbo` / `vbmeta`，不要和旧包混刷。  
> 刷写必须单独授权；本文的命令不会自动执行。

---

## 1. 构建产物

一次完整构建会得到：

| 产物 | 来源 | 用途 |
|---|---|---|
| `dist/Image` | `build-liuqin.sh` | 内核本体 |
| `dist/*.dtb` | `build-liuqin.sh` | 平台设备树 |
| `dist/vendor_ramdisk.lz4` | `build-vendor.sh ramdisk` | vendor_boot 的模块 ramdisk |
| `dist/boot.img` | `pack-liuqin.sh` | boot 分区 |
| `dist/vendor_boot.img` | `release/build-release.sh` + `pack-liuqin.sh` | vendor_boot 分区（release 版） |
| `dist/vendor_boot.selfdt.img` | `pack-liuqin.sh`（手动指定 `PLATFORM_DTB`/`SELF_DT`） | vendor_boot 分区（手动打包名） |
| `dist/dtbo.img` | `release/build-release.sh` + `pack-liuqin.sh` | dtbo 分区（原厂 overlay 禁用 PMR735B） |
| `dist/platform.dtb` | `release/rebuild-platform-dtb.py` | 从原厂 3.0.7.0 DTB 复刻的平台 DTB |
| `dist/vbmeta-stock.img` | `release/build-release.sh` | 原厂 vbmeta（禁止刷生成的空 `vbmeta.img`） |

当前 release 包的成品、哈希和逐项校验在：

```text
dist/bringup-liuqin-release-20261126-final/RELEASE-FINAL.md
dist/bringup-liuqin-release-20261126-final/release-verification.json
```

---

## 2. 主机要求

### 2.1 硬件与系统

- x86_64 Linux（当前验证环境为 Arch Linux）。
- 建议 16 GB 以上内存；`-j12` 构建时峰值约 10–12 GB。
- 至少 40 GB 可用磁盘（内核 `out` + vendor 模块 + 打包工作区）。
- 仅支持 64 位主机工具链；不要用 32 位 Python 或旧版 make。

### 2.2 必需工具

| 工具 / 包 | 用途 |
|---|---|
| `bash`、`coreutils`、`findutils`、`sed`、`grep` | 构建脚本 |
| `make` | Kbuild |
| `git` | 仓库与版本检查 |
| `python3`（3.10+） | 打包、DTB、vbmeta、manifest 工具 |
| `perl` | 内核脚本 |
| `bc` | 内核时间常量计算 |
| `bison`、`flex` | Kconfig / 内核解析器 |
| `ccache`（可选） | 加速重复构建 |
| `gzip`、`xz`、`zstd` | 压缩 / 调试节 |
| `lz4` | vendor ramdisk（必须支持 legacy `-l`） |
| `cpio` | newc ramdisk |
| `openssl` | 证书 / 签名工具 |
| `libelf` / `elfutils` | BTF、objtool、模块检查 |
| `pahole`（`dwarves` 包） | `CONFIG_DEBUG_INFO_BTF` |
| `dtc` | 设备树工具（内核也会自建一份） |
| `kmod`（`depmod`） | vendor 模块依赖表 |
| `curl`、`tar` | 下载 / 解压 clang |
| `rsync`（可选） | 同步产物 |
| `adb`、`fastboot` | 设备侧操作（刷写需授权） |

#### Arch Linux

```bash
sudo pacman -S --needed \
  base-devel git python bc bison flex ccache \
  gzip xz zstd lz4 cpio openssl libelf dtc dwarves kmod \
  curl tar rsync perl android-tools
```

#### Debian / Ubuntu

```bash
sudo apt update
sudo apt install -y \
  build-essential git python3 bc bison flex ccache \
  gzip xz-utils zstd lz4 cpio libssl-dev libelf-dev \
  device-tree-compiler dwarves kmod curl tar rsync perl \
  adb fastboot
```

检查关键工具：

```bash
for t in make git python3 bc bison flex lz4 cpio openssl pahole depmod dtc; do
  printf '%-10s ' "$t"; command -v "$t" || echo MISSING
done
lz4 --version
pahole --version
python3 --version
```

### 2.3 AOSP clang r510928

不要用系统 GCC 或发行版 clang 构建本内核。仓库使用 AOSP prebuilt clang：

```text
../toolchains/clang-r510928/bin/clang
```

`build-liuqin.sh`、`build-vendor.sh` 都会把该目录加入 `PATH`，并以 `LLVM=1` 调用 Kbuild。

下载安装（在内核仓库根目录执行）：

```bash
cd /path/to/kernel/android_kernel_xiaomi_liuqin-6.6
mkdir -p ../toolchains
curl -L --fail -o /tmp/clang-r510928.tar.gz \
  'https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+archive/refs/tags/android-15.0.0_r1/clang-r510928.tar.gz'
mkdir -p ../toolchains/clang-r510928
tar -C ../toolchains/clang-r510928 -xf /tmp/clang-r510928.tar.gz
../toolchains/clang-r510928/bin/clang --version
```

应看到 Android clang 18.0.0（r510928）。如果版本不对，先删除旧目录再解压，不要混用两套 clang。

`build-liuqin.sh` 还会优先使用：

```text
../toolchains/local/bin
```

用于放置本机补建的 `bc` 等小工具；没有也可以，用系统包即可。

---

## 3. 目录与源码准备

推荐布局：

```text
kernel/
├── android_kernel_xiaomi_liuqin-6.6/        # 内核仓库（当前目录）
├── android_kernel_xiaomi_sm8450-modules-6.6/ # vendor 模块源码
├── incoming/
│   └── liuqin/
│       ├── boot.img
│       ├── vendor_boot.img
│       └── dtbo.img
└── toolchains/
    ├── clang-r510928/
    └── local/bin/
```

在上面的 `kernel/` 父目录克隆两棵树：

```bash
git clone -b liuqin-6.6 https://github.com/QPRS-6/android_kernel_xiaomi_liuqin-6.6.git
git clone -b liuqin-24.0 https://github.com/QPRS-6/android_kernel_xiaomi_liuqin-modules.git android_kernel_xiaomi_sm8450-modules-6.6
```

配套模块提交为 `6cd7c64939b8`。`build-vendor.sh` 默认从 `../android_kernel_xiaomi_sm8450-modules-6.6` 读取；如果目录不同：

```bash
export MODULES_DIR=/path/to/android_kernel_xiaomi_sm8450-modules-6.6
```

`pack-liuqin.sh` 默认从 `../incoming/liuqin` 读取 stock 镜像；如果不同：

```bash
export STOCK_DIR=/path/to/stock/images
```

当前使用的 stock 输入（OS3.0.7.0.VMYCNXM）校验值：

| 文件 | SHA-256 |
|---|---|
| `incoming/liuqin/boot.img` | `9dd14961ae15aa10d162711d57972c5c62e7af23f2dabc22bac57b24bc185e4b` |
| `incoming/liuqin/vendor_boot.img` | `752b75972f50a71b58ea0da2f227525f4eb16982fba1ea60449c5f63a8bc1b40` |
| `incoming/liuqin/dtbo.img` | `21376daf2630560a1b791b639703b4c9614b19ead265a3ab2e6866858dd5e2c0` |

stock `dtbo.img` 必须和 stock `vendor_boot.img` 中的平台 DTB 配对；不要只换其中一个。

---

## 4. 配置：release 必须使用固定 #176 config

### 4.1 为什么不直接 `gki_defconfig` + fragments

`build-liuqin.sh` 默认流程是：

```text
gki_defconfig
+ vendor/waipio_perf.config
+ vendor/xiaomi_GKI.config
+ vendor/liuqin_GKI.config
+ olddefconfig
```

这条路径适合开发新功能，但它**不会**选中当前 release 需要的：

- `CONFIG_QSEECOM=m`
- Qualcomm audio / QDSP6 模块
- `CONFIG_TOUCHSCREEN_NT36532_HOSTDL_SPI=m`
- `CONFIG_TMPFS_XATTR=y`
- `CONFIG_LOG_BUF_SHIFT=20`

直接用它生成的 Image 会缺 QSEECOM / 音频 / NVT 触摸，且 preserve 模块依赖的 `TMPFS_XATTR` 不满足。

### 4.2 使用固定配置

源码内带 clean3 的完整 `#176` 配置（与正式包的 `kernel.config` 逐字节一致）：

```bash
export CONFIG_SEED=$PWD/arch/arm64/configs/liuqin_clean3_defconfig
sha256sum "$CONFIG_SEED"
# ed9f62aab90ada29c86573367c45a7379a57cadb37f39e18253108b3b9b4bbc5
```

`build-liuqin.sh` 将该文件复制到 `OUT_DIR/.config` 后运行 `olddefconfig`。可选功能的开关只对输出副本生效；不应编辑这个种子。

### 4.3 检查配置差异

```bash
scripts/extract-ikconfig "$DIST_DIR/Image" > "$OUT_DIR/embedded.config"
cmp "$DIST_DIR/kernel.config" "$OUT_DIR/embedded.config"
scripts/diffconfig "$CONFIG_SEED" "$OUT_DIR/embedded.config"
```

用相同 clang 和 pahole，从 clean3 种子、不启用可选功能构建，最后一条命令只应显示 `+KSU n`（新增了默认关闭的选项）。QSEECOM、音频、触摸、`TMPFS_XATTR` 与原版保持一致。

### 4.4 KernelSU 与 DroidSpaces（seed 已默认启用）

`arch/arm64/configs/liuqin_clean3_defconfig` 现在直接包含内建 KernelSU 和
DroidSpaces 所需的全部容器选项，正常构建即可：

```bash
CONFIG_SEED=$PWD/arch/arm64/configs/liuqin_clean3_defconfig \
OUT_DIR=/tmp/opencode/liuqin-release-out DIST_DIR=$PWD/dist \
JOBS=12 ./build-liuqin.sh
```

- KernelSU：内核内建（`CONFIG_KSU=y`，`KSU_VERSION=32680`），源码在
  `drivers/kernelsu`。实机验证的管理器是 **KernelSU-Next v3.4.2（build
  33355）**，状态卡显示 `BUILT-IN (GKI)`；其中 `GKI` 只是管理器按内核版本
  ≥5.10 生成的显示标签，不代表内核是 GKI 或使用了 LKM。
- DroidSpaces：`SYSVIPC`、`POSIX_MQUEUE`、`IPC_NS`、`PID_NS`、`USER_NS`、
  `DEVTMPFS`、`NETFILTER_XT_MATCH_ADDRTYPE` 均为 `y`；实机在 KSU root 下
  `unshare -Ur id` 成功（`max_user_namespaces=11971`）。`shell` 域本身仍被
  SELinux 禁止 `unshare`，容器请通过 `su` 运行。
- 旧的 `LIUQIN_KERNELSU=1` / `LIUQIN_DROIDSPACES=1` 开关保留，用于在自定义
  种子上强制打开这些选项；使用 clean3 种子时可以省略。
- 内核在 `boot.img` 中：只改内核时重打 `boot.img` 即可（保留原 ramdisk、
  cmdline 和 header），`vendor_boot` 不需要重刷。当前验证包的哈希见
  `README-LIUQIN.md` 的 *Verified build* 与 `FLASH-LIUQIN.md`。
- **Magisk 不适用于本移植**：Magisk 用 `config.force_normal_boot` 选择 2SI
  注入布局，本机该属性为 0 而小米 init 总是切到 `/first_stage_ramdisk`，
  `switch_root` 会把 `/sdcard` 的文件挂载搬到目录上，`MS_MOVE` 返回 `EINVAL`
  → init FATAL → panic；去掉 cmdline 里的 `force_normal_boot=1` 后系统能到
  zygote/SurfaceFlinger，但 `magiskd` 不会启动、`sys.boot_completed` 不置位。
  请使用内建 KernelSU。

---

## 5. 构建内核

### 5.1 推荐：release 内核

```bash
cd /path/to/android_kernel_xiaomi_liuqin-6.6

export CONFIG_SEED=$PWD/arch/arm64/configs/liuqin_clean3_defconfig
export OUT_DIR=/tmp/opencode/liuqin-release-out
export DIST_DIR=$PWD/dist/bringup-liuqin-release-rebuild
export JOBS=12

./build-liuqin.sh
```

`build-liuqin.sh` 会：

1. 生成 / 校验 `.config`；
2. 构建 `Image` 和树内模块；
3. 构建 DTBs；
4. 把 `Image`、`kernel.config`、DTB 复制到 `DIST_DIR`。

`KBUILD_BUILD_VERSION` 默认已固定为 `176`。**不要覆盖成别的值**：`liuqin_ramdisk_preserve.ko` 在首阶段会校验 `init_utsname()->version` 必须以 `#176 ` 开头，否则拒绝运行并终止 init。

构建日志建议单独保存，失败时不要覆盖：

```bash
./build-liuqin.sh > dist/build-$(date +%Y%m%d-%H%M%S).log 2>&1
```

### 5.2 只生成配置 / 只生成 DTB

```bash
OUT_DIR=$OUT_DIR CONFIG_SEED=$CONFIG_SEED ./build-liuqin.sh config
OUT_DIR=$OUT_DIR ./build-liuqin.sh dtbs
```

### 5.3 清理

```bash
./build-liuqin.sh clean
```

只删除 `out/` 和 `dist/`，不会删除源码和 `incoming`。

---

## 6. 构建 vendor 模块与 vendor ramdisk

### 6.1 构建 vendor 模块

```bash
cd /path/to/android_kernel_xiaomi_liuqin-6.6
export OUT_DIR=/tmp/opencode/liuqin-release-out
export DIST_DIR=$PWD/dist/bringup-liuqin-release-rebuild
export MODULES_DIR=/path/to/android_kernel_xiaomi_liuqin-6.6/../android_kernel_xiaomi_sm8450-modules-6.6
export JOBS=12

./build-vendor.sh all
```

`DIST_DIR` 要与第 5、7 节保持一致；否则 `pack-liuqin.sh` 找不到 `Image` 或 `vendor_ramdisk.lz4`。

可单独构建：

```bash
./build-vendor.sh display
./build-vendor.sh audio
./build-vendor.sh video
./build-vendor.sh camera
./build-vendor.sh synx
./build-vendor.sh eva
./build-vendor.sh collect
```

说明：vendor 代码目前仍使用 `KCFLAGS=-Wno-error`（`build-vendor.sh` 里的既有债务）。发布内核本身使用 `CONFIG_WERROR=y`；不要把 vendor 的 `-Wno-error` 当成可以继续弱化内核检查的理由。

### 6.2 生成 `vendor_ramdisk.lz4`

```bash
STOCK_DIR=/path/to/incoming/liuqin ./build-vendor.sh ramdisk
```

输出：

```text
dist/vendor_ramdisk.lz4
```

该步骤会从 stock `vendor_boot.img` 恢复首阶段 fstab / AVB 等必需文件，只替换模块。默认保留原厂 `formattable` 标志（与 5.10 一致）；只有 bring-up 明确不希望自动格式化时才设置 `ALLOW_FORMAT=0`，正式镜像不要使用。

`pack-liuqin.sh` 默认向 boot ramdisk 写入 `ro.hw_timeout_multiplier=10`：6.6 首启的 ART dexopt 在 I/O 压力下会超过框架默认 60 秒 watchdog 窗口，`system_server` 被杀死并重启，表现为一直卡开机动画。需要复现原厂 1x 超时可设置 `BOOT_TIMEOUT_MULTIPLIER=0`。

---

## 7. 打包 boot / vendor_boot / dtbo / vbmeta

```bash
cd /path/to/android_kernel_xiaomi_liuqin-6.6

export STOCK_DIR=/path/to/incoming/liuqin
export DIST_DIR=$PWD/dist/bringup-liuqin-release-rebuild
export WORK_DIR=/tmp/opencode/pack-liuqin

./pack-liuqin.sh --no-vendor-dlkm
```

默认参数：

- `BOOT_CMDLINE="fw_devlink=permissive loglevel=3 quiet printk.devkmsg=on androidboot.init_rc=/dev/liuqin-module-handoff/init.rc"`
- SELinux enforcing
- 不启用 `console=ttyMSM0` / `console=tty0`
- 不启用 `USB_SERIAL_CONSOLE`
- 自动去掉 stock 的 `video=vfb`、`androidboot.selinux=permissive`、`enforcing=0`

> `androidboot.init_rc=/dev/liuqin-module-handoff/init.rc` 不能丢。first-stage init
> 只有看到这个 token 才会 import vendor 模块 handoff wrapper；丢失它会走 stock
> init 路径，设备停在开机 logo。`pack-liuqin.sh` 现在默认补上，可用
> `HANDOFF_INIT_RC` 覆盖路径。

输出：

```text
$DIST_DIR/Image
$DIST_DIR/boot.img
$DIST_DIR/vendor_boot.selfdt.img
$DIST_DIR/dtbo.img
$DIST_DIR/vbmeta.img
```

### 7.1 使用平台 DTB

release 完整构建由 `release/rebuild-platform-dtb.py` 从原厂 OS3.0.7.0
`vendor_boot.img` 的 14-DTB 拼接段出发，依次加入 camera GPIO 绑定和 EVA ICC
绑定，并严格校验：

```text
原厂 3.0.7.0 DTB  285dcdb0… (6,443,739 B)
  -> camera GPIO  95b0c4d3… (6,443,994 B)
  -> EVA ICC      ce0b99d0… (6,444,162 B)  # release 产物
```

`release/build-release.sh` 会把复刻出的 `dist/platform.dtb` 通过
`PLATFORM_DTB=...` 传给 `pack-liuqin.sh`，并在打包后再次校验
`vendor_boot.img` 内的 DTB 段。若要手动复刻或校验：

```bash
python3 release/rebuild-platform-dtb.py \
  --stock-vendor-boot ../incoming/liuqin/vendor_boot.img \
  --stock-dtbo ../incoming/liuqin/dtbo.img \
  --output dist/platform.dtb

python3 release/rebuild-platform-dtb.py \
  --verify-vendor-boot dist/vendor_boot.img --output dist/platform.dtb
```

`pack-liuqin.sh` 默认从 stock `vendor_boot.img` 取平台 DTB；手动指定
`PLATFORM_DTB` 时会以该 DTB 为准。平台 DTB 必须和 `dtbo.img` 的 overlay 标签
匹配；否则 ABL 会跳过启动或停在 fastboot。不要混用 stock 默认 DTB 和已经改过
的 `dtbo.img`。

### 7.2 vendor_dlkm 说明

liuqin 的 `vendor_dlkm` 只有 27 MiB，6.6 模块由 `vendor_boot` ramdisk 提供。因此 release 无需单独生成 `vendor_dlkm.img`：

```bash
./pack-liuqin.sh --no-vendor-dlkm
```

**不要删除平板上的 `vendor_dlkm_a` 逻辑分区。** HyperOS 的 `fstab.qcom` 仍要求首阶段按 slot 和 AVB 挂载它。实机 `/proc/1/mountinfo` 显示底层是只读 EROFS，随后 `/dev/liuqin-module-handoff/modules` 的 tmpfs 目录绑定到 `/vendor_dlkm/lib/modules`；`/vendor/lib/modules` 也链接到这个目录。运行中在此看到的是交接后的 6.6 模块，不能据此认定底层分区为空。省略主机生成的镜像即可，不需要改分区或 fstab。

### 7.3 复现当前 release 的 ramdisk

当前 release 的 `vendor_ramdisk.lz4` 不是 `build-vendor.sh ramdisk` 的默认输出，而是在 v03 ramdisk 基础上：

- 删除 22 个测试 / 调试模块；
- 同步修改 `modules.load`、`modules.dep`、`modules.alias`；
- 重新生成 preserve manifest，并重建 `liuqin_ramdisk_preserve.ko`。

对应的 host 脚本是本次构建使用的：

```text
dist/host-release-20261126-02/build-clean3-release-ramdisk.py
```

它读取 `RELEASE_CONFIG`（release Image 的 `.config`）并输出 `vendor_ramdisk.lz4`。如果只是重新打包 `boot.img`，可以直接复用 release 包里的：

```text
dist/bringup-liuqin-release-20261126-final/vendor_ramdisk.lz4
```

从源码重建完整 vendor 模块时，`build-vendor.sh ramdisk` 会生成完整模块集合，包含被 release 过滤掉的调试模块，因此不会与 release ramdisk 逐字节一致；这是预期的。

---

## 8. 一步构建（可选）

确认 stock 输入和工具都就绪后：

```bash
export CONFIG_SEED=$PWD/arch/arm64/configs/liuqin_clean3_defconfig
export OUT_DIR=/tmp/opencode/liuqin-full-out
export MODULES_DIR=../android_kernel_xiaomi_sm8450-modules-6.6
export JOBS=12

PACK=1 ./build-all.sh
```

`build-all.sh` 会依次执行内核、vendor 模块、打包。若只想构建不打包：

```bash
./build-all.sh
```

注意：`build-all.sh` 的 `pack-liuqin.sh` 默认会尝试 vendor_dlkm；release 请按第 7 节单独执行 `--no-vendor-dlkm`。

---

## 9. 刷写（必须单独授权）

先确认：

```bash
adb devices
adb shell getprop ro.product.device      # liuqin
adb shell getprop ro.boot.slot_suffix    # _a
```

进入 bootloader 后：

```bash
adb reboot bootloader
fastboot getvar current-slot             # 必须是 a
fastboot flash boot_a        $DIST_DIR/boot.img
fastboot flash vendor_boot_a $DIST_DIR/vendor_boot.selfdt.img
fastboot flash dtbo_a        $DIST_DIR/dtbo.img
fastboot flash vbmeta_a      $DIST_DIR/vbmeta.img
fastboot reboot
```

禁止：

- 刷 `boot_b` / `vendor_boot_b` / `dtbo_b`；
- 刷 `super`、`userdata`、`vendor`、`vendor_dlkm`；
- 混用不同 `DIST_DIR` 的 `boot` 和 `vendor_boot`；
- 在没有授权的情况下自动刷写或重启。

回退到已验证的 v03：

```bash
fastboot flash boot_a        dist/bringup-normal-qseecom-fs-release-v63-20261125-fingerprint-camera/boot.img
fastboot flash vendor_boot_a dist/bringup-liuqin-pen-20261126-03/vendor_boot.selfdt.img
```

对应哈希：

```text
boot.img         49fb86f08b65b4e99aaca815319953c0a5499a84da1121988ad4ddf627640608
vendor_boot.img  fc40c35a377404619b1b234af8561518455f7aff19740eae98ca2455f3d0b744
```

---

## 10. 刷后只读检查

```bash
adb shell getenforce
adb shell dmesg | tail -200
adb shell cat /proc/version
adb shell lsmod | head
```

笔 / 触摸相关只读路径：

```bash
adb shell cat /sys/class/touch/touch_dev/pen_connect_strategy
adb shell cat /sys/devices/platform/soc/990000.spi/spi_master/spi0/spi0.0/bringup_status
```

不要为了“验证”而：

- 自动打开相机、播放 / 录制、闪光、校准；
- 重启 HAL / 音频 / codec 服务；
- 写 sysfs / mixer；
- 关闭 ESD、watchdog、热保护；
- 改 SELinux 为 permissive 或用假属性伪造 ready。

---

## 11. 校验清单

打包后、刷写前至少执行：

```bash
cd $DIST_DIR
sha256sum Image boot.img vendor_boot.selfdt.img dtbo.img vbmeta.img vendor_ramdisk.lz4

python3 /path/to/tools/liuqin/unpack_bootimg.py \
  --boot_img boot.img --out /tmp/check-boot --format mkbootimg > /tmp/boot.args
cat /tmp/boot.args | grep -E 'console=|video=vfb|permissive|enforcing=0' || echo 'cmdline clean'
```

确认：

- `boot.img` 内的 kernel 与 `Image` 哈希一致；
- `vendor_boot` 内的 ramdisk 与 `vendor_ramdisk.lz4` 一致；
- cmdline 没有 `console=tty*`、`video=vfb`、`selinux=permissive`、`enforcing=0`；
- `Image` 的 `extract-ikconfig` 与 `kernel.config` 哈希一致；
- `Image` 版本包含 `#176`；
- 没有混入 `liuqin_fbtext` / `liuqin: ffs` 调试实现。

完整自动化校验参考：

```bash
python3 dist/host-release-20261126-02/verify-release.py
```

---

## 12. 常见问题

### 12.1 `clang: command not found` / `unknown argument`

clang 路径不对。确认：

```bash
../toolchains/clang-r510928/bin/clang --version
```

并确保没有在环境里设置其它 `CC` / `LLVM` / `CROSS_COMPILE`。

### 12.2 `first-stage init` 直接退出，提示 preserve 失败

常见原因：

- Image 不是 `#176`（没有传 `KBUILD_BUILD_VERSION=176`，或 build 脚本被改）；
- 用了错误的 config，`CONFIG_TMPFS_XATTR` 不是 `y`；
- 重新打包时改了 `lib/modules` 但没有重建 preserve manifest。

重新生成 release 包时不要手工改 `modules.load`；必须同时重建 `liuqin_ramdisk_preserve.ko` 的 manifest。

### 12.3 启动后没有 adb

release 不强制开启 adb；仅在 Android 已选用 adb 接口而 adbd 描述符尚未就绪时，FunctionFS 才会短暂等待。先确认：

```bash
adb devices
adb shell getprop sys.usb.config
```

不要把 `persist.sys.usb.config=adb` 写入 release 或扩展等待范围到 MTP 等其他接口。

### 12.4 屏幕没有日志

这是预期行为：`CONFIG_LIUQIN_FBTEXT=n`，不上屏。请用 `dmesg` / `logcat` / pstore 读取。

### 12.5 `modules.dep` 报依赖缺失

说明删模块时没有同步 `modules.load` / `modules.dep`。`debug-regulator` 和 `qti-regmap-debugfs` 是多个音频 / 显示模块的依赖，不能删。

### 12.6 `vendor_boot` 太大

liuqin 的 `vendor_dlkm` 只有 27 MiB；vendor_boot 也不能无限增大。不要把所有树内模块都塞进去，只保留首阶段和实际使用的模块。

---

## 13. 当前 release 参考值

```text
Image                      22e887993cc4db869a18cbb7d7448c080677f0f29a989807f7ce8903747ca464
boot.img                   39bedfa4072fa4421384df16bb8efd34df240206a183ec9e10c8111504763404
vendor_boot.selfdt.img     8369817a60e2a7f7d54d9cf38f77caa8a87d21cde391f169826ff2e8eecdbdae
dtbo.img                   21376daf2630560a1b791b639703b4c9614b19ead265a3ab2e6866858dd5e2c0
vbmeta.img                 fe1f4b55088fbc97040bc898d8b076f93c93e203c8ba7a15c8348080351f4ca2
vendor_ramdisk.lz4         69e42b622a9b730d0598d7438dead869072b840d79a1f072d43821e4843fe954
kernel.config              ed9f62aab90ada29c86573367c45a7379a57cadb37f39e18253108b3b9b4bbc5
```

这些是实机确认可启动的 clean3 正式包（不含 KernelSU）的哈希，见 `dist/bringup-liuqin-release-20261126-final/release-verification.json`。该包有 416 个模块、403 项加载项、423 个 preserve 清单输入；镜像及 ramdisk 不随源码入库。

---

## 5. 2026-12-10 release（笔/键盘、笔倾角、dt2w、A2DP、thermal、millet）

本版 release 镜像由 `.liuqin-work/build-bt-audio-release.sh` 生成（不是
`build-vendor.sh` 的默认 ramdisk），它通过 `LIUQIN_HANDOFF_INIT_RC` /
`LIUQIN_HANDOFF_SCRIPTS` 注入 governor、millet mask、`crash_dump` 规则和
A2DP audio-policy overlay。完整的改动列表、`boot-final.rc` 追加内容、
`millet_block`/`millet_mask.sh`/`crash_dump.rule`、单模块重编命令
（`msm_drm.ko` 的 `mmrm` symvers、`machine_dlkm.ko` 的 `MODNAME`）和刷写
步骤见：

```text
docs/RELEASE-20261210.md
```

其中 `nt36532.ko` 还包含笔倾角修复：`point_data[73]/[74]` 按有符号
8 位（`s8`）解码，负倾角不再被当成 196..255 而顶到 +60；压力滤波改为
单帧限幅平滑。只改了这一处时，按本文的单模块命令重编 `nt36532.ko`
（或在根目录 `make modules`）即可。

67W 金标修复在 `qti_battery_charger_main.ko`（`drivers/power/supply`）：

```bash
make -C android_kernel_xiaomi_liuqin-6.6 \
  O=android_kernel_xiaomi_liuqin-6.6/out \
  M=drivers/power/supply ARCH=arm64 LLVM=1 modules
```

同一个模块还包含电量小数修复：固件 `XM_PROP_SOC_DECIMAL` 为 0 时，
用 `battery/charge_counter / charge_full` 计算 `0.01%` 的小数位。

本版重新打包后的 `vendor_boot.img` 为
`c0313410748f5e50186c05afaf7917ce780cd3fc82ac7e7c9c4be38b5e5d471f`，
`boot.img` 未变（`ec4d4a9c...`）。
