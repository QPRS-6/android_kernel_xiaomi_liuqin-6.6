# liuqin 6.6 刷机说明（官方 HyperOS + 6.6 内核）

## 前置

1. Bootloader 已解锁（`fastboot oem device-info` 里 `Device unlocked: true`）。
2. 备份原厂镜像（ROM 包里的 `boot.img` / `dtbo.img` / `vbmeta.img` / `vendor_dlkm.img`），
   任何一步出问题都能刷回去。
3. `platform-tools` 版本要新（支持 `fastbootd` / `--disable-verification`）。

## 刷入

liuqin 的 `vendor_dlkm` 只有 **27 MiB**，放不下 `msm_drm.ko`(strip 后 4.2M) + `msm_kgsl.ko`(2.3M)
这套东西，所以 **模块全部放进 `vendor_boot` 的 ramdisk**（原厂也是这么做的：它的
vendor ramdisk 里就有 352 个模块）。

```bash
cd ~/文档/kernel/android_kernel_xiaomi_liuqin-6.6/dist

# 第一轮：只刷这 4 个（全部在 bootloader 的 fastboot 里，不需要 fastbootd）
fastboot flash boot        boot.img            # 6.6 Image + 你 ROM 的 ramdisk
fastboot flash vendor_boot vendor_boot.img     # 89 个 6.6 模块（LZ4 5.3 MB）+ 你 ROM 的 dtb
fastboot flash vbmeta      vbmeta.img          # AVB 校验关闭（Flags=2）
fastboot flash dtbo        dtbo.img            # 内容 = 你 ROM 那份（同源，可不刷）

fastboot reboot
```

**`vendor_dlkm` 第一轮不刷**：vendor_boot 的 ramdisk 已经包含全部 89 个模块，系统起来不依赖它。
这样做的好处是**不会出现"进不去 fastbootd 就回滚不了"的死结** ——
`boot/vendor_boot/vbmeta` 都能在 bootloader 的 fastboot 里刷，随时可以退回原 ROM。

### SELinux 宽容（默认已开启）

`pack-liuqin.sh` 默认会把这两处一起写进 vendor_boot：

| 位置 | 内容 |
| --- | --- |
| vendor cmdline | `... androidboot.selinux=permissive enforcing=0` |
| bootconfig 追加行 | `androidboot.selinux=permissive` |

- `androidboot.selinux=permissive`：init 据此让 SELinux 进入 permissive（**需要 userdebug/eng 构建**，第三方包通常是；可用 `adb shell getprop ro.debuggable` 确认，=1 才生效）。
- `enforcing=0`：内核自身一开始就以 permissive 起，避免早期 init 之前就被拦。
- 想关掉：`SELINUX_PERMISSIVE=0 ./pack-liuqin.sh`。
- 如果 ROM 是 `user` 构建（`ro.debuggable=0`），init 会忽略上述参数强行 enforcing；那时只能改 sepolicy（Magisk 模块）或换 userdebug 包。

等确认能开机、能进系统后，第二轮再可选地清理：

```bash
adb reboot fastboot                      # 进 fastbootd（此时用的是我们的 6.6 内核）
fastboot flash vendor_dlkm vendor_dlkm.img   # 27 MB，替换掉原厂 5.10 模块
fastboot reboot
```
第二轮的目的只是**消除"5.10 模块加载失败"的日志噪音**，以及让运行期 `modprobe` 走我们的模块集；
不刷也能正常用。

## 回滚

设备是 **A/B（`slot-count:2`，当前 `slot:a`）**，`fastboot flash boot` 默认写当前槽，
所以回滚就是重刷原厂三分区：

```bash
cd ../incoming/liuqin
fastboot flash boot        boot.img
fastboot flash vendor_boot vendor_boot.img
fastboot flash dtbo        dtbo.img
fastboot reboot
```

### 卡在 fastboot（ABL 不肯启动）的自救顺序

1. `fastboot --set-active=a` —— 把当前槽重新标成 bootable + 重试次数复位
   （A/B 的槽状态存在 `misc` 的 `bootloader_control` 里，连续启动失败会被拉黑）
2. `fastboot erase misc` —— 清 BCB（只清这块，**绝不碰 `metadata`**，那里有加密 key）
3. `fastboot oem poweroff` 后长按电源 10 秒彻底断电，再单按电源
4. 以上都不行再重刷原厂三分区

判断在哪个模式：`fastboot getvar is-userspace`
→ `no` = 真 bootloader（ABL 阶段就拒绝了镜像）
→ `yes` = fastbootd（用户态，说明内核起来了、init 挂了）

### 分区格式备忘（踩过的坑）

| 位置 | 格式 | 说明 |
| --- | --- | --- |
| `vendor_boot` 的 dtb 字段 | **裸 FDT 零填充拼接** | 原厂 14 个 dtb、共 6443739 字节，后一个紧接着前一个，没有任何对齐填充。喂 TOC 镜像（`d7b7ab1e`）→ ABL 直接停在 fastboot |
| `dtbo` 分区 | **TOC 镜像**（`mkdtboimg create`，magic `d7b7ab1e`） | 原厂 44 条；空 dtbo（0 条）也会让 ABL 停在 fastboot |
| `boot` 分区 | 标准 boot header v4 | kernel + 原厂 ramdisk，cmdline 为空 |

用 `tools/liuqin/walk_dtb_section.py` 可以核对拼出来的 dtb 段是否和原厂同样的排布。

## 已知限制

| 项目 | 状态 |
| --- | --- |
| 内核启动 | 预期可以（Image 已编译，vermagic 与模块一致） |
| first-stage 挂载 | 依赖 `vendor_boot` 里的 5.10 模块 → **可能失败**，下一步要把它换成我们 6.6 的 `ufs-qcom.ko`/`gcc-waipio.ko` 等 |
| 显示 | 需要 `msm_drm.ko`（vendor display-drivers） |
| GPU | `msm_kgsl.ko` 已能编译，运行期（GMU 固件/电源）待调 |
| 相机/音频/WiFi | 需要对应 vendor 模块编译 |
| SELinux | 可能出现 avc denial（内核版本跨代），先 `setenforce 0` 定位 |

## 调试

- `adb shell dmesg | grep -iE "kgsl|msm_drm|ufs|smmu"` 看驱动是否 probe。
- 卡在 splash → 大概率是 `vendor_dlkm` 模块加载失败（`logcat -b kernel` 或
  `dmesg` 里 `version magic ... should be ...`）。
- 无法进系统但能进 fastbootd → 内核起来了，问题在 vendor 模块/设备树。
