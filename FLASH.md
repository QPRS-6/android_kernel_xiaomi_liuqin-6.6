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

fastboot flash boot        boot.img            # 6.6 Image + 原厂 ramdisk
fastboot flash vendor_boot vendor_boot.img     # 89 个 6.6 模块（LZ4 5.3 MB）+ 原厂 dtb
fastboot flash vendor_dlkm vendor_dlkm.img     # 同样 89 个模块（27 MB 分区正好放下）
fastboot flash dtbo        dtbo.img            # 原厂 overlay
fastboot flash vbmeta      vbmeta.img          # AVB 校验已关闭（Flags=2）

fastboot reboot
```

**`vendor_dlkm` 为什么也要刷**：分区只有 27 MiB，我们放的是"核心 86 个 + 显示/GPU 3 个"
（strip 后 18 MB，加元数据 27 MB 正好）。原厂那份是 5.10 模块，在 6.6 上加载必失败，
刷掉它才能消除噪音，也让运行期的 `modprobe` 能找到我们的模块。

模块清单 = `modules.list.msm.waipio` 的依赖闭包 + `msm_drm.ko` + `msm_kgsl.ko` + `msm-mmrm.ko`。

## 回滚

```bash
fastboot flash boot        <原厂 boot.img>
fastboot flash dtbo        <原厂 dtbo.img>
fastboot flash vbmeta      <原厂 vbmeta.img>
fastboot flash vendor_dlkm <原厂 vendor_dlkm.img>
```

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
