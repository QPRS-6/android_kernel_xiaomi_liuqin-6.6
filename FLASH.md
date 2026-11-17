# liuqin 6.6 刷机说明（官方 HyperOS + 6.6 内核）

## 前置

1. Bootloader 已解锁（`fastboot oem device-info` 里 `Device unlocked: true`）。
2. 备份原厂镜像（ROM 包里的 `boot.img` / `dtbo.img` / `vbmeta.img` / `vendor_dlkm.img`），
   任何一步出问题都能刷回去。
3. `platform-tools` 版本要新（支持 `fastbootd` / `--disable-verification`）。

## 刷入

```bash
cd ~/文档/kernel/android_kernel_xiaomi_liuqin-6.6/dist

# 1. boot：我们的 6.6 Image + 原厂 ramdisk（boot header v4）
fastboot flash boot boot.img

# 2. vbmeta：关掉 AVB 校验（我们生成的镜像 Flags=2）
fastboot flash vbmeta vbmeta.img

# 3. vendor_dlkm：重编的 6.6 vendor 模块（没有这一步，5.10 的 .ko 加载不了）
fastboot flash vendor_dlkm vendor_dlkm.img

# 4. dtbo：与原厂一致（vendor 模块按 5.10 设备树解析，所以先沿用）
fastboot flash dtbo dtbo.img

fastboot reboot
```

`vendor_boot` **不要动**：平台 dtb 和 first-stage 环境都在里面，原厂那套正好是
vendor 模块期望的 5.10 设备树。

### 如果 `vendor_dlkm` 分区大小不够

我们的镜像默认 32 MiB。分区大小可以用
`fastboot getvar partition-size:vendor_dlkm` 查；如果模块超出，打包时用
`VENDOR_DLKM_SIZE=$((64*1024*1024)) ./pack-liuqin.sh`。
分区本身是动态分区（super）里的逻辑分区，需要 `fastbootd`
（`fastboot reboot fastboot`）才能写。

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
