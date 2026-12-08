# liuqin 6.6 内核移植笔记（Xiaomi Pad 6 Pro / SM8475 "cape"）

> **2026-12-08 00:30：清数据首启卡点的定位纠正。**
> `OrangeFox/TWRP` 每次启动都会在 `/data/system/locksettings.db` 创建一个
> 0 字节、`root:root 0600` 的文件；已用“删除→重启 Recovery→文件重新出现”实机复现。
> 6.6 的 `system_server`（uid 1000）随后在 `TrustManagerService` 打不开该库而崩溃，
> 这不是 5.10/6.6 内核差异，而是 Recovery 残留。修复：`post-fs-data` 只
> `chown system system /data/system/locksettings.db`，不删除有效数据库；清数据验收时
> 不要在首次 Android 启动前再进 Recovery，或进过 Recovery 后先删/改属主再启动。
> 同时把原厂 5.10 `formattable` 恢复为构建默认值：`/metadata`、`/data`、
> `/mnt/vendor/qmcs` 被擦除时 `fs_mgr` 需要这些标志才能格式化；`ALLOW_FORMAT=0`
> 仅保留为 bring-up 例外。首启 dexopt 仍按已验证配置限 1 并发。
> 本设备 pstore 不可用，后续证据只走 `/metadata` 落盘日志，不依赖 `/sys/fs/pstore`。
> 真正的首启卡点是 `system_server` 在 ART first-boot dexopt 期间被框架 Watchdog
> 以 63s 超时杀死并循环；5.10 同一段 dexopt 92s 但未被杀。现在 `pack-liuqin.sh`
> 默认向 boot ramdisk 写入 `ro.hw_timeout_multiplier=10`，并停止把首启 dexopt
> 并发压到 1；`BOOT_TIMEOUT_MULTIPLIER=0` 可复现原厂 1x 超时。
> 同时确认测试镜像的 `modules.options` 写死了 `options ufs_qcom disable_clk_scaling=1`，
> 这会把 UFS 运行时升频/升档关掉，首启 dexopt 的 io some avg10 达 60%；正式镜像
> 不得携带该参数（它只是早期 bring-up 的诊断开关）。
> 同时补上 6.6 UFS DME 表缺失的 850 MHz 项（5.10 原厂为 `(213, 9)`）：否则
> `unipro max_freq=850000000 has no DME VS core clk entry; skipping`，链路停在
> 低档，`disable_clk_scaling=1` 下首启 I/O 仍然极慢。

> **2026-11-22 11:20：display/GPU/MMRM已进fs-release v3（主机侧），EXCLUDED去掉三模块，模块长期留vendor_boot。**
> msm_drm/msm_kgsl/msm-mmrm三模块ABI已核(vermagic/layout1408/imports)，dep/softdep/preserve manifest重建，672 host tests过。
> boot/Image/371驱动不变；未实机验证GMU/DPU/composer运行期。crypto链已通/data，display为下一实机验证点。

> **2026-11-22 10:51：fs试验实机 /data 已由原vold真实挂载成功，gate通过；GUI/crypto/data仍待证。**
> 关键点：33.249s release request→43.456s gate passed→58.889s vold __mount userdata→/data f2fs成功(242ms)→fscrypt XTS blk-crypto(native)。
> 证明QSEECom/listener/ICE/blk-crypto链推进到真实data挂载，但wrappedkey program/transport broadcast/CE文件解密/完整GUI仍未逐条证实。
> SurfaceFlinger/zygote重启、UDC syscall35(-16)/g1 busy、sda34 EXT4 bitmap/ENOSPC为待查问题，不推userdata损坏。matcher timing格式已修。

> **2026-11-22 10:03：自动bootloader切换已验证a，#176fsrelease受控pair/solecapture/boot作业launch待结果。**
> 原kernel/371drivers不变，noactivecleanup，candidateonlyinitrelease+preserve；不根据launch/hosttests认wrappedkey/data成功，不重放不二reader。

> **2026-11-22 10:00：fsrelease v2已独立核验，原#176Image/371drivers保持，explicitgate+preserve-only，无新#177。**
> 原BTF提取/标准parse、新preserve.BTF同loaded版，CRCdepsmanifest过；初版verboseecho误报和ABI差异均留证据，无ABI放宽。
> 永久允许自动切bootloader已记；唯一新transitionjob等待结果，未刷/未放行runtime。本trialreader/ordinaryboot已批准，不清data/misc/keys。

> **2026-11-22 08:55：受控fs试验明确批准，protectedview已readback核验；新O ABI构建中未刷写/放行。**
> 原#176Image/driver模块必须保留字节，真实exports+BTF基础核一致后仅构建新manifestpreserve并显式release；669hosttests过。
> 不清data/misc/keys/format/改crypto或假ready；ROview一致、原wrappedkey_v0保持，metadata已RW，当前/data未挂载。

> **2026-11-22 02:34当前：#176复启再次9listener raw0accepted，standingquery取得四security AIDL运行列表，fs未放行。**
> KeyMint/RKP/SecureClock/SharedSecret default实际list证据已补，不再混为仅进程或声明；TA/transport/wrappedprogram/data仍未验。
> queryshell voldfind AVC不认服务消失；0所选logcat/WCHAN0只限定覆盖，无HIDLget/crypto-call/false ready/新内核改动。
> noflash/nocleanup，新onceboot及solecapture完成、无后台；原数据/keys保持。下一fs/data实验单独决定，不盲造#177。

> **2026-11-22 02:19：只普通启动现有#176的一体式新作业已单独批准并launch，结果待通知，不重复刷入/清理/fs放行。**
> currentjob `sh_1ff55f2890014gYc2K10F6y92H`，证据stage `dist/trial176-atomic-observe-20261122-021922/`；actualreboot/capture结果尚未读取。
> capture结束后再按standing查询许可补HAL列表/日志，不开第二reader、不重放失败操作；内核源码和pair保持#176。

> **2026-11-22 02:06：ordinaryboot未发送，原reader300s等待到期0bytes，无kernel/HAL失败证据。**
> 一体式host readiness→identity→reboot脚本更新后19mock tests通过（旧13版保留），但未再运行设备；#176未新build/flash，crypto/注册仍缺live证据。

> **2026-11-22 01:47最新：查询/核验后配对刷入是持续授权，旧逐项query/flash许可要求已被覆盖。**
> 新硬规则允许data/misc清理，但范围/方式未选、未执行；不自动format/全擦，metadata及其他分区不授权，ABI/crypto/watchdog保护不改。
> 当前bootloader fastboot2e5e4cfd/liuqin/a/getvars通过，registry无console准备期停/无ttyI/O；没有新kernel build或新flash。
> 普通重启/sole passive reader/fsrelease仍分别决定，下一补现有#176注册日志不盲造#177；不推fastboot原因或清BCB。

> **2026-11-22 01:32：下一新候选完整构建/独立核验后boota+vendora配对刷入新许可已记，尚无新kernel delta/build。**
> 用户“待会编译完直接刷入测试”不扩展registry重试/preflight/reader/reboot/fsrelease，不重复刷现装#176；加密/keys保持。

> **2026-11-22 01:29当前：registry host-launch compile失败未到tty；只做filelauncher修复和主机验证，未重试设备。**
> failedstage223242原intent/result/log保留，0prompt/ps/dumpsys/logcat；不得推HAL/TA/console失败。先前9listener accepted仍有效。
> launcher拒重放query-started marker、只加载核验codeobjects不读.pyc/缓存module；19launcher tests与完整657host tests分别通过。
> 新现场单次查询需新授权/新stage，serverrestart或continue不是重试许可；无新kernel build/flash/reboot/mount/fsrelease。
> #176v2/source/pair SHA匹配，fs未放行，原加密保持；HIDL/AIDL注册与真实transport/wrappedprogram/data解密仍待实际证据。
> 详见 `dist/host-qseecom-registry-query-20261121/README.md`，旧dist/out/失败产物与日志全部保留。

> **2026-11-21 22:08当前：#1769个listener accepted之后，另授权只读查询补正常installed配置/节点/进程证据。**
> Keymaster447、KeyMint448、qseecomd449/T459、qseecomservice450存在，节点0660 system:drmrpc/tee_device；非HAL注册证明。
> 4完整oninitstart rc无listenerwait、2XML声明hash核验；3first320片段不当完整图。shell拒读listenerprops/固件/部分VINTF，
> 空结果不认missing/notready，不改policy/伪造ready/fsrelease。raw96dfd3a7…/66280B、tty4670B fixedreadonly，query已退出0无retry。
> lastinstalled#176保持，transport/wrappedkey/data仍未证；下一设备操作重新分别授权，641hosttests仅host，未新build/刷写。

> **2026-11-21 21:29当前：#176实机9个listener注册被TZ接受，采集已结束，fsclosed。**
> exactpair `dist/bringup-normal-qseecom-listener-20261121-v2/`，boota16083cb5…/vendora90defd84…，双Sending/Writing OKAY。
> 9对SMC/driver记录rawa0/errno/secure_result均0，原4个-22请求已通过，仍cmd0x06无扩fallback。
> 本轮现场核验/sole reader/普通reboot均单独批准且已使用；reader已退出0，无postrebootquery/回刷/切槽/放行fs。
> normalinstalledinit/Enforcing/bootstrap/UFSHWKM保持，daemon稳定/HAL/Keymaster/transport/wrappedprogram/data仍未证。
> 保留原encryption/keys/UFSHWKM/watchdog/ABI；metadatafirststage闸前RW/journal风险依然不是closed能阻止的。

> **2026-11-21 20:23：#176 listener长度修正/有界raw SCM诊断候选通过完整构建及独立核验，未刷。**
> `dist/bringup-normal-qseecom-listener-20261121-v2/`，boot16083cb5…/vendor90defd84…；626hosttests/19064exports保持。
> wire用真实exporter allocation，user reply范围不扩大；SCMID/arginfo/fallback仅-EIO保持。不能当实机listener成功。
> 当前仍lastinstalled#175，用户称已手动fb；下一配对刷入授权已记但现场只读/sole reader/reboot仍分别确认，fsclosed。

> **2026-11-21 19:29当前状态（优先于下方历史约定）：#175采集已结束，真实probe/正常init通过，listener注册SCM -22，fsclosed。**
> `dist/bringup-normal-qseecom-20261121-v2/`，boot363f24b0…/vendora3ccb603…；605hosttests/19058existingCRCexportsunchanged。
> 用户逐项批准本轮boota+vendora/现场只读身份容量/soleboundedrootreader/一次ordinaryreboot，不改slot。
> 不擦任何其他分区、不清misc/metadata/userdata/keys、不自动回刷，不禁watchdog/放宽ABI/HALready/crypto。
> 下方旧“无需再问”“允许清misc/metadata/userdata”已被后续保留加密与逐项授权规则取代，**不得据此操作**。
> firststage早期metadataRW/journal在fs闸之前，fsclosed不保证metadata零写；本轮reboot前已明确披露。
> 26.828680sQSEECom发布设备，userspace已进真实注册ioctl；4个listener失败-22，raw SMC错误尚未知，不能盲扩fallback。
> normalinit/Enforcing/5bootstrap及HWKMBIST0x287保留，daemon稳定/listener成功/Keymaster/transport/wrappedprogram/data未证。
> reader已退出0、440459B/5557行、0ttywrites，未追加设备命令。用户新下一候选配对刷入授权已记，
> 现场只读核验/唯一reader/一次ordinaryreboot仍分别确认，fsrelease仍未授权；hosttests或SendingOKAY不是crypto成功。

> **最新进度（2026-11-19）见第 22–24 节。** 当前优先正常Android启动，不修rec GUI。
> 白条已关闭并刷入；正常启动仍黑屏/无adb。已确认调试init还要求真实策略文件，正在用只读救援取得系统匹配策略。前面的数量/待办是历史记录，
> 不等于已经能正常进入图形系统。

> **当前协作约定：** 用户要求后续使用 `make -j16` / `JOBS=16`，并已授权本任务
> 核验通过的测试包直接刷入并重启，不再逐轮询问。限定设备 `2e5e4cfd`（liuqin）
> 的槽 a boot/vendor_boot；设备身份或槽位改变应停止确认。其他分区、擦除、切槽和
> 自动格式化不在授权范围内。
> 用户另要求移除定时模拟重插线的 liuqin_replug；保留真正的 DWC3 驱动，后续默认不恢复该工作线程。
> **2026-11-19 本次正常启动测试的追加授权：** 用户明确允许启用调试ADB，并允许清
> misc/metadata/userdata，称这些分区没有需保留的数据。不是清其他分区或切槽授权。
> 本轮先只计划清misc的2048字节BCB，保留其后的槽控制区；metadata/userdata仍不自动擦除。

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

## 10. 2026-11-18：补完 PID 1 panic 诊断并刷入新测试包

### 当前阻塞与本轮范围

用户确认上一轮仍然是 `Attempted to kill init`。本地 `dist/last.jpg` 中的
`exitcode=0x00007f00` 表示退出状态 127，不是已经证实的某个 USB 错误；
`last syscall 167 returned -22` 也不能单独当作退出原因。
当时屏幕被 panic 后的寄存器/CPU 转储覆盖，看不到 init 退出前的完整日志。

本轮接着现有、尚未完成的 `init/liuqin_fbtext.c` 改动继续修复，没有回退
用户的源码、配置或 vendor camera 改动，也没有开始新的音频/相机移植分支。

### 已完成的源码修复

- printk 前缀：分别识别 `<priority>`、`[timestamp]`、`[Tpid]` / `[Ccpu]`，
  不再留下 `[T1]` 干扰行首噪声匹配，也不剥掉任意用户消息中的方括号。
- `kmsg_dump_get_line()` 实际返回一条 **record**，可能包含多行；使用 2048 字节
  静态缓冲并逐行处理，不再把后续行截掉或粘成一行。
- 不在 panic 时清空之前的日志；收录 panic 行后停止读取 CPU/notifier 转储。
  系统调用失败记录在噪声过滤前进入独立的 12 行环形缓冲。
- 屏幕正文按状态栏实际行数裁剪，只画能放下的最新尾部。
  字符数由 118 修为 112，适配 1800 像素宽、8 像素字体、2 倍缩放；
  字符绘制有坐标边界检查，88 行文本外的底部 64 像素留给 panic 标记。
- panic、最后失败的系统调用（包括 syscall 0）、模块错误、PC/LR 和各状态槽
  各占独立行；同一条消息可以更新多个相关状态槽。早期状态在 printk 环形缓冲
  滚动后仍保留。周期快照避免重入，panic 不会等待已停住的快照 worker。
- arm64 的 `exit/exit_group` 诊断移到 `invoke_syscall()` **之前**：原来放在
  返回后永远执行不到。保留正常 stat/access 的 `-ENOENT` 降噪，但让
  `execve/execveat/finit_module` 的 `-ENOENT` 可见，并单独标出 exec 失败。
- `pack-liuqin.sh --no-vendor-dlkm` 现在优先于 `VENDOR_DLKM=1`；
  产物校验和刷机提示使用本次实际生成的 vendor_boot 文件，而不是固定指向 selfdt。

### 本机验证

- 当前 `out/.config` 未重新合成，使用 clang r510928 增量构建 `Image modules` 成功。
- `tools/liuqin/tests/`：13 个宿主测试通过（系统调用诊断测试含 10 个子用例），
  编译真实生产函数、mock 内核原语，启用 AddressSanitizer/UndefinedBehaviorSanitizer。
  覆盖前缀、多行/长记录、panic 前历史、状态槽、布局/显存边界、快照重入及
  不返回的 exit、ptrace 改写参数、exec/module `-ENOENT` 等。
- 内核 C 改动通过 `checkpatch.pl`（0 errors / 0 warnings）；脚本通过 `bash -n`。
- 本包 370 个模块：0 个符号依赖缺失，vermagic 全部为
  `6.6.144-4k+ SMP preempt mod_unload modversions aarch64`；
  22,249 个导入符号 CRC 与 `out/Module.symvers` 一致。
- 已解包核验两张镜像：header v4、Image、原厂 boot ramdisk、vendor ramdisk、
  平台 DTB 内容都与打包输入一致。LZ4/newc 完整，modules.load 无遗漏、无重复。

### 原厂 overlay 的离线校验陷阱

直接 `fdtoverlay` 合并 entry 15 会报 `FDT_ERR_BADVALUE`，但对**未修改的原厂
CapeP 基 DTB + 原厂 overlay** 也完全一样。原因是原厂 `__symbols__` 有 4 个
多字符串路径导出：`cirrus_reset_default_0/3`、`cirrus_irq_default_0/3`，
上游 libfdt 要求每个导出只有一个 NUL 结尾的路径。

本轮仅在 `/tmp/opencode` 的校验副本中把这 4 项规范为单路径，保留所有 fragment、
phandle、`__fixups__`、`__local_fixups__`；合并本包平台 DTB 成功。
**刷入的 DTB 与原厂 dtbo.img 都没有为此修改**，不能把这个离线工具限制误判为
平台缺 label，也不要直接把校验副本刷入设备。

### 本轮产物和实机操作

独立产物目录：`dist/bringup-init-20261118/`，详见该目录的 `README.md`。
原 `dist/Image`、`dist/kernel.config` 和旧镜像没有被本轮覆盖。

- 平台 DTB 沿用上轮 `out/pack/dtb.self.img`（CapeP，480,973 字节），不增加新的 DT 改动。
- 显示/GPU、触摸 reflash 仍按原 bring-up 排除项不加载。
  本包另行排除 `pstore_blk.ko` / `pstore_zone.ko`，避免现有配置写入 `dtbo_b`；
  没有更改原配置和原镜像中的 pstore 策略。
- 屏幕构建标记：`liuqin: build Nov 18 2026 23:25:33`。
- 用户连接 fastboot 后，只读确认 product=liuqin、current-slot=a、unlocked=yes。
  boot 分区 192 MiB、vendor_boot 分区 96 MiB，产物分别约 48/17 MiB，能放下。
- 经用户明确授权，`boot_a`、`vendor_boot_a` 均已刷入（Sending/Writing OKAY），
  然后 `fastboot reboot` 成功。**未刷 dtbo/vbmeta/vendor_dlkm，未擦分区、未切槽**。
  记录在 `dist/bringup-init-20261118/flash.log`；镜像校验值在 `SHA256SUMS`。

下一步：核对实机屏幕构建标记，读取新的 `init: exit_group(...)`、`usbfail` / 模块
错误、panic 前正文和底部系统调用历史，再修复真正让 init 退出的组件。
**尚未验证进入系统，不能把本轮“构建/刷入成功”当作“移植完成”。**

## 11. 2026-11-18/19：实机反馈确认 init 主动退出，恢复丢失的 ramdisk 文件

### 新证据

用户提供的 `../last.jpg`（已保存到 `dist/bringup-init-20261118/last-photo.jpg`）
显示构建标记为 `Nov 18 2026 23:25:33`，与第 10 节镜像一致。
屏幕已能保留 panic 前的正文，明确记录 `init: exit_group(127)`；
没有显示模块加载失败，仍有 USB/repeater `-EPROBE_DEFER`，但不能据此认定 USB 导致退出。

继续检查原厂 vendor ramdisk 的实际 CPIO 内容后发现：其 366 个成员中除了
352 个模块，还有 `first_stage_ramdisk/fstab.qcom` 和 3 个 AVB 公钥。
旧 `build-vendor.sh ramdisk` 创建全新目录、仅收集模块，**把这些挂载必需文件丢掉了**。
这是确定的打包缺陷，与 first-stage init 主动退出吻合，最终运行结果仍需验证。
stock init 的普通 ELF/字符串检查也可见 fstab/default-fstab/first-stage-mount 的错误消息，
但没有获得原厂 init 的 native 反编译，不能把字符串本身当作已证明的执行路径。

### 修复及数据保护

- 新增 `tools/liuqin/restore_vendor_ramdisk.py`：复用 AOSP vendor_boot 解包器，
  读取原厂单个正常 vendor fragment 的 LZ4/gzip/newc，恢复非模块资源。
  完全跳过旧 `lib/modules` 及其元数据，不掺入 5.10 模块。
- 提取器拒绝路径穿越、通过父目录符号链接逃逸、特殊文件、需要另行处理的硬链接、
  截断 CPIO 等；不覆盖目标中已有的普通文件。多 fragment/recovery-only 镜像拒绝混合处理。
- `build-vendor.sh` 从 `STOCK_DIR` 的原厂 vendor_boot 保留这些资源，CPIO owner 设为 0:0。
- 原厂 fstab 对 `/metadata`、`/data`、`/mnt/vendor/qmcs` 带有 `formattable`。
  开发内核挂载失败不能触发格式化，更不能清空 metadata 中的加密密钥，因此
  构建脚本**默认保留**原厂 `formattable`（与 5.10 一致），只有 bring-up 显式设置
  `ALLOW_FORMAT=0` 才用 `--no-format` 移除这 3 个 fs_mgr 自动格式化标志。
  其余挂载、加密、slotselect、AVB 参数不变，原厂输入文件未改。

### 验证与产物

新目录为 `dist/bringup-fstab-20261118/`（本轮从 11 月 18 日开始，跨到 19 日完成测试）。
**没有重新编译内核**：Image、boot.img、配置、DTB、DTBO、vbmeta 与上一轮逐字节一致。
370 个模块内容也与上一轮已核验 CRC 的模块集逐字节一致，只更新 vendor ramdisk。

恢复的资源：

| 文件 | 本包大小 | 核验 |
| --- | --- | --- |
| `first_stage_ramdisk/fstab.qcom` | 11,036 字节 | 原厂 11,072 字节，仅减去 3 个 `formattable` token 及逗号（36 字节） |
| `avb/q-gsi.avbpubkey` | 1,032 字节 | 与原厂逐字节一致 |
| `avb/r-gsi.avbpubkey` | 1,032 字节 | 与原厂逐字节一致 |
| `avb/s-gsi.avbpubkey` | 1,032 字节 | 与原厂逐字节一致 |

本机 24 个回归测试通过（含 ramdisk 路径/内容/权限和格式化标志保护用例）。
实际 vendor_boot 解包后，header v4、DTB、LZ4/newc、资源权限、root:root 所有者和
370 个模块均核验通过；没有旧模块、没有 vendor_dlkm 镜像。日志与校验值在新目录中。

### 实机操作与下一步

用户再次明确授权后，只刷入了 `vendor_boot_a`，Sending/Writing 均 OKAY，并重启成功。
此次**没有重复刷 boot_a**，没有改 DTBO/vbmeta/vendor_dlkm，没有切槽或擦除分区。
由于内核没有重编，屏幕标记仍是 `Nov 18 2026 23:25:33`，这是预期，不是刷入旧包。

下一步读取这轮启动的新屏幕/adb 结果，验证是否能越过 first-stage mount。
若仍退出，再定位新的挂载/块设备或 init 日志通道，不再把“没有 fstab 的模块-only ramdisk”
当作有效的测试基线。**截至本节记录，尚未确认进系统。**

## 12. 2026-11-19：推进到等待必需分区，添加 UFS 分阶段诊断

### 第 11 节的实机反馈

新照片已保存在 `dist/bringup-fstab-20261118/after-fstab-photo.jpg`。
init 不再在刚加载模块后立即退出，而是等待 10 秒，随后明确报：
`Wait for partitions returned after 10000ms`、`partition(s) not found`、
`Failed to mount required partitions early`，最后 `exit_group(127)`。
这表明已经推进到 first-stage 块设备/分区初始化；具体缺失分区名被长 C++ 签名截断。

syscall 212 的 `-11` 是非阻塞 `recvmsg()` 等待 uevent 的 `-EAGAIN`，不能当作根因。
本轮转向 UFS/分区枚举，不再回到已修复的 ramdisk 资源丢失问题。

配置和离线 DT 核验：`CONFIG_BLK_DEV_SD=y`、`CONFIG_EFI_PARTITION=y`、
UFS core/platform 已启用，`ufs-qcom.ko` 和 cape PHY 模块存在。
stock overlay 合并后，`ufshc@1d84000` 为 `qcom,ufshc` / status=ok，
`ufsphy_mem@1d80000` 为 `qcom,ufs-phy-qmp-v4-cape` / status=ok。
这不等于实机 probe 成功：多处 `dev_err_probe()` 对 `-EPROBE_DEFER` 静默，
而 10 秒后的 `sync_state() pending due ...` 汇总又把之前的错误挤出了屏幕。

### 本轮改动（仅诊断，不绕过硬件检查）

- `drivers/ufs/host/ufshcd-pltfrm.c`：记录 mmio、IRQ、host 分配、时钟/供电解析、HBA 初始化返回点。
- `drivers/ufs/core/ufshcd.c`：记录 host regulator/power、clock get/enable、device regulator/power、variant 阶段。
- `drivers/ufs/host/ufs-qcom.c`：记录 probe 前置依赖、reset、PHY、interconnect、
  设备 reset GPIO、PHY init、供电、lane clocks、ICE 阶段；给 clock/interconnect 资源错误明确名称。
  **原来的返回值、失败清理和供电/时钟/PHY/加密检查保留，没有把失败降级为成功。**
- `init/liuqin_fbtext.c`：追加 UFS 状态槽；仅从屏幕正文过滤 sync_state 汇总；
  长 init 错误自动换行以保留分区列表。动态行数/显存边界测试继续通过。
- `arch/arm64/kernel/syscall.c`：只降噪 init 的非阻塞 recvmsg `-EAGAIN`，系统调用本身不改。

### 构建、刷入与下一步

产物目录：`dist/bringup-ufs-20261119/`。
本轮重新生成了 Image 和模块（原 `out/.config` 未重合成），没有修改 DTB 或原厂 DTBO。
受保护的 fstab/AVB 文件与第 11 节包相同，自动格式化和 pstore/blk 仍禁用。

- 26 个宿主回归测试通过；内核 C diff checkpatch 0 errors / 0 warnings。
- Image/modules 构建成功；370 个模块无缺失依赖，vermagic 匹配 `6.6.144-4k+`，
  22,249 个导入符号 CRC 与新内核一致。
- 镜像解包、原厂 boot ramdisk、新 vendor ramdisk、同一 DTB 和挂载资源核验通过。
- 新屏幕构建标记：`liuqin: build Nov 19 2026 00:14:40`。
- 用户确认后，已成对刷入 `boot_a` / `vendor_boot_a`，Sending/Writing 和重启均 OKAY。
  没有改其他分区、擦除分区或切槽；校验值和刷机日志在本轮目录。

下一步看新照片中的 `ufs probe/platform/hba/variant/resource` 行和完整分区缺失错误。
`ready` 只表示相应初始化阶段返回成功，还要核对 LUN、GPT、分区枚举；
**截至此记录，UFS 的具体阻塞资源尚未从实机确认，仍不能宣称能进入系统。**

## 13. 2026-11-19：UFS reset GPIO 阻塞，补上 Cape TLMM 匹配与引脚差异

### 已确认的阻塞点

最新实机图保存为 `dist/bringup-ufs-20261119/ufs-reset-gpio-photo.jpg`，
构建标记为 `00:14:40`。UFS 阶段明确是：

```
ufs variant device-reset-gpio err -517
ufs hba variant err -517
ufs platform init-hba err -517
ufs probe platform-init err -517
```

因此不再猜测时钟/供电，也不跳过 UFS reset。DT 的 `reset-gpios` 指向 TLMM GPIO210。
进一步检查发现，原厂 TLMM 节点是 **`qcom,cape-pinctrl`**，而非早期笔记里泛指的
`qcom,waipio-pinctrl`；6.6 树此前没有任何驱动匹配 Cape 名字。
已有 Waipio/SM8450 模块的 OF aliases 也不匹配它，故整个 GPIO provider 没注册。

### 修复

在 `drivers/pinctrl/qcom/pinctrl-waipio.c` 中支持正常 `qcom,cape-pinctrl` 设备，
但不是不加分析的别名：对比 Xiaomi 5.10 `pinctrl-cape.h` 后，使用设备私有数据保留差异：

- GPIO98 补回 Cape 的 PLL mux（slot 3）和 `pll_clk` 的 GPIO98/107 group；
- GPIO165..209 的额外虚拟 eGPIO mux 不再对 Cape 暴露；共享 Waipio 表不变；
- 5.10 Cape 在正常 mux 时会设置 eGPIO ownership，6.6 common 代码把这一步
  放在 `egpio_func` 条件下，故保留 ownership 更新，而不是误把该字段清零。
- pin、普通寄存器布局、UFS_RESET210、wake map、QUP 都复用逐项核验相同的公共数据。

`pinctrl-msm.c` 追加 GPIO chip / wake-parent 错误信息，失败仍返回原错误码；
屏幕追加 TLMM probe/resource 状态槽。没有移除 reset-gpios，也没有绕过 GPIO/PDC 检查。

新增 `tools/liuqin/tests/test_cape_pinctrl.py` 编译真实生产表和 Cape 转换函数，
并比较原厂 214 个 pin、210 组 GPIO mux/寄存器、全部允许的 function/group、wake map、QUP；
结果一致，且共享 Waipio 表未改。还验证全部 48 个分配失败点正确返回 `-ENOMEM`。
这证明数据转换正确，不等同于已观察到实机 GPIO 注册成功。

### 构建、刷入及下一步

产物：`dist/bringup-cape-gpio-20261119/`。
按用户新要求使用 `-j16` 增量构建 Image/modules，配置未重合成，DTB/DTBO 未改。
受保护的 fstab、AVB 公钥、pstore 排除项和原 vendor 用户态继续保留。

- 30 个宿主回归测试通过；C diff checkpatch 0 errors / 0 warnings。
- 370 个模块无缺失依赖，vermagic 匹配 `6.6.144-4k+`；
  22,260 个导入符号 CRC 与新内核一致，实际模块包含 `qcom,cape-pinctrl` OF alias。
- 新屏幕构建标记：`liuqin: build Nov 19 2026 00:45:04`。
- 按用户本任务后续刷写授权，已成对刷入 `boot_a` / `vendor_boot_a` 并重启，均 OKAY。
  没有改其他分区、擦除或切槽。记录和 SHA256SUMS 在本轮目录。

下一步看 `tlmm probe ready 211 GPIOs` 及 UFS 是否越过 device-reset-gpio，
然后确认 PHY 初始化、LUN/GPT/必需分区枚举。若 TLMM 本身仍失败，以新 TLMM resource
行定位，而非再次盲改 UFS 电源。**截至本节，尚未收到此包的实机结果，仍未确认进系统。**

## 14. 2026-11-19：实机进入 second-stage init，修复 legacy GENI DT 归属

### 第 13 节实机结果与黑屏

用户两张新图已保存到 `dist/bringup-cape-gpio-20261119/second-stage-photo1.jpg` 和
`dist/bringup-cape-gpio-20261119/second-stage-photo2.jpg`。构建标记仍为 `00:45:04`。
已明确看到 `tlmm probe ready 211 GPIOs`、UFS probe/platform/hba/variant ready，
以及等待 `/dev/block/platform/soc/1d84000.ufshc` 耗时 0ms。
logd、servicemanager、aconfigd 等 second-stage 服务已经启动。

此后用户反馈黑屏，但照片不能把它证明成 panic。本测试集仍排除了显示/GPU，
显示接管/资源关闭等原因尚未定位。此时无 adb，I2C/SPI 仍反复报 **SE Wrapper is NULL**，
这是下一条需要解决的明确链路。另有运行期 `/vendor/lib/modules` 原厂 5.10 模块的
`.gnu.linkonce.this_module` 尺寸错误和 Exec format error，**不允许强改 ABI 或把旧模块强行加载**。

### GENI 的 5.10 DT 与 6.6 数据模型差异

原厂 wrapper compatible 为 `qcom,qupv3-geni-se`，旧 6.6 driver 只匹配
`qcom,geni-se-qup`。SE 节点是 `/soc` 下的平级节点，经 `qcom,wrapper-core` phandle
关联 wrapper；此前代码取 `dev->parent`（soc），所以取不到 wrapper drvdata。
原厂还把共享 m/s-ahb clocks 放在 SE 上、ICC 放在 wrapper 上，路径名为
`qup-core / snoc-llcc / qup-ddr`，不等于新 DT 的 per-SE 资源布局。

离线检查确认三个 wrapper（9c0000、ac0000、8c0000）对应的 15/15/16 个带时钟的平级
SE 节点分别引用一致的共享 AHB 时钟；核验结果在新包 `dt-binding.log`，未改 DTB。

### 本轮修复

- `qcom-geni-se.c` 支持 legacy compatible，按对应 SE 的 DT 取得真实共享 AHB clocks，
  保留 bulk clock 的正常启停，**不是把 num_clks 置零跳过时钟**。
- 新增 `geni_se_get_wrapper_dev()`：支持 phandle 与原 nested parent 写法，检查 legacy
  目标 compatible、未就绪时 defer，持有 consumer-managed device 引用并建立 supplier link。
- I2C/SPI/UART/I3C 使用真正的 wrapper，按 DT 实际位置获取 AHB clocks，DMA 也使用正确 wrapper device。
- ICC 在 legacy per-SE 未定义路径时从 wrapper 查找，并映射原厂路径名称；仍正常投带宽票。
  旧布局路径的引用由 consumer 管理，失败/解绑时释放，不挂在 wrapper 的 devres 中泄漏。
- 模块错误记录从 dentry snapshot 取得实际文件名并保存在本次加载的局部副本中。
  旧模块在 ELF layout 检查前失败时不再误报上一个成功加载的 zram；新增共享诊断头文件。
  vermagic、CRC、module layout 检查没有放宽。
- 屏幕追加 GENI wrapper/ICC 与 USB 所在 994000 I2C 的固定状态行。

### 验证、产物与当前状态

新包：`dist/bringup-geni-20261119/`。
`-j16` Image/modules 构建成功，47 个回归测试通过（GENI 17 个 helper 场景含引用/时钟/ICC
失败清理，编译真实生产函数、mock 内核接口，不执行 MMIO）；C diff checkpatch 0/0。

370 个模块无依赖缺失，vermagic 匹配 `6.6.144-4k+`，22,268 个导入符号 CRC 匹配新内核。
legacy compatible/API 存在于实际产物。boot/vendor_boot 解包与 Image、ramdisk、同一 DTB
及受保护 fstab/AVB 核验通过；DTBO/vbmeta 与前包相同，没有 vendor_dlkm 镜像。

新屏幕构建标记：`liuqin: build Nov 19 2026 01:30:07`。
2026-11-19 07:41 用户再次要求刷入后，已确认设备 `2e5e4cfd` / liuqin / slot a / unlocked=yes，
镜像 SHA256 和两分区大小复核通过。已成对刷入 boot_a/vendor_boot_a 并重启，均 OKAY。
未修改其他分区、擦除或切槽。日志：`dist/bringup-geni-20261119/flash-20261119-074108.log`。
当前等待此包的实机 GENI/USB/adb 反馈。

下一步验证 wrapper ready、994000 I2C probe 0、repeater/USB/adb 枚举。
取得 adb 后再定位黑屏、显示/GPU，以及运行期旧 vendor 模块路径，避免只靠截图盲改。

## 15. 2026-11-19：GENI wrapper 与 FFS active，修复旧 RPMh 数字 ID ABI

### 实机反馈

第 14 节包刷入后，新图已保存到 `dist/bringup-geni-20261119/geni-ready-no-udc-photo1.jpg` /
`geni-ready-no-udc-photo2.jpg`。构建标记为 `01:30:07`。
GENI wrapper 已 `ready 2 clocks`，adbd/FunctionFS 描述符已经 active；
但 USB 所在的 `994000.i2c` 仍显示 `geni ICC qup-ddr err -517`，
repeater/eUSB2 继续 defer，UDC g1 绑定报 unavailable/busy（-16）。
**FFS active 不等于 USB 电气枚举完成或电脑已连上 adb。**

另外看到运行期旧 5.10 `panel_event_notifier.ko` / `qcom_glink.ko` 的布局错误；
日志现在已经正确记录实际文件名，而非上个成功模块 zram。
一张截图中还出现 recovery 服务，黑屏原因仍未确定；没有清理 BCB/misc 或切槽。
UFS 有 `unipro max_freq=950000000 entry missing` / DFS -22 警告，尚未凭猜测改硬件时序。

### 已发现并修复的绑定差异

`qup-ddr` 的 source 为 AGGRE2 NoC（1700000，MASTER_QUP_0=9），其 DT clocks 中有
RPMh `<provider 22>`。Xiaomi 5.10 Waipio binding 中 **22 是 IPA_CLK**，
而 ACK 6.6 binding 中 **22 是 RF_CLK5_A**；同样旧 ID4 是 LN_BB_CLK2，新 ID4 是 LN_BB_CLK3。
此前 vendor compatible 直接使用现代 SM8450 时钟表，使数字 ID 被错误解释。

`drivers/clk/qcom/clk-rpmh.c` 现在仅对 `qcom,waipio-rpmh-clk` 的 OF lookup 转换原厂 ID。
原厂 Waipio 支持的 17 个时钟与现代对应对象一致；原厂孔位/越界仍拒绝，
现代 `qcom,sm8450-rpmh-clk` 等 lookup 完全不改。时钟注册/enable/disable、
带宽投票/QoS 检查保留，不把取时钟或取路径错误降级为成功。

另在 interconnect core 中显示 source/destination provider、ID 和实际错误码，
OF node 引用保留到查询/错误日志完成再释放；WAIPIO probe 显式显示返回值，
屏幕固定显示 AGGRE2/ICC src/dst。这些用于验证是否真正解除 qup-ddr 阻塞。

### 本轮产物与当前操作状态

新包：`dist/bringup-rpmh-id-20261119/`。
`-j16` Image/modules 构建成功，53 个回归测试通过；新增测试编译真实 lookup 与 SM8450 表，
核对旧 IPA22、LN_BB2 4、现代绑定不变、孔位/越界及全部原厂 17 个支持时钟。
C diff checkpatch 0 errors / 0 warnings。

370 个模块无依赖缺失、vermagic 匹配 `6.6.144-4k+`，22,270 个导入符号 CRC 匹配新内核。
镜像解包、同一 DTB/DTBO、受保护 fstab/AVB 都核验通过。
新屏幕标记：`liuqin: build Nov 19 2026 08:05:21`。

2026-11-19 11:56 用户要求直接刷入测试后，已复核设备/槽 a/解锁、SHA256、分区大小，
成对刷 boot_a/vendor_boot_a 并重启，均 OKAY；日志 `flash-20261119-115643.log`。
45 秒只读 adb 等待超时（124），没有执行 adb shell；日志 `adb-test-20261119-115743.log`。
实机后续结果见第 16 节，未修改其他分区。

## 16. 2026-11-19：I2C/repeater 就绪，修 QMP 三元组被当成二元组的 Oops

### 本轮实机进展与新阻塞

照片保存到 `dist/bringup-rpmh-id-20261119/i2c-ready-qmp-oops-photo.jpg`，构建标记 `08:05:21`。
旧 RPMh 数字 ABI 修复已生效：AGGRE2 注册 ICC，994000 I2C probe 0，
eUSB2 repeater probe/init 成功，`eusb2 step 2 (repeater ok)`。

但出现真实 kernel Oops：`writel_relaxed+0x18`，LR 为
`msm_ssphy_qmp_init+0x64c/0x8c8`，ESR `0x96000061`，fault address 尾部 `0x0e`。
本轮模块 DWARF/反汇编把调用点定位到 `configure_phy_regs()`（原行 422）及 PHY init（原行 585）。
这是不对齐的 MMIO 写入，不是继续等待 wrapper 或 GPIO。

### 已确认的初始化表错误

离线平台基础 DT 的 QMP init 表为二元组 `(offset,value)`，但原厂 overlay 覆盖为
522 个 u32 cells：173 个 `(offset,value,delay)`，加
`(0xffffffff,0xffffffff,0)` 结束标记。6.6 当前 `qmp_reg_val` 只有 offset/value，
按二元组步进，把某个 value `0x0e` 当成 register offset，准确对应 fault address。
旧 5.10 driver 的三元组和结束标记逻辑也从 OSS 源码确认。

本轮 `phy-msm-ssusb-qmp.c`：

- 同时支持现有二元组和旧三元组，三元组必须有 legacy terminator；
  无法识别/歧义编码返回错误，不猜测硬件格式。
- 原厂 offset/value/delay 全部保留并规范成统一序列，terminator 不写入硬件。
- 检查对齐和 MMIO 映射范围；**在任何寄存器写入前验证完整序列**，坏偏移不产生部分写入。
- 保留 sleep delay 语义，读取/映射/必需序列错误仍失败；NULL 映射不再返回假成功。
- 没有修改 DTB/DTBO 校准数据，也没有跳过供电/PHY/clock 初始化。

### 后续 NoC 与 live DT 核对

USB 另报 ICC source ID50 / `/soc/interconnect@16c0000` defer。
原厂 qnoc-waipio 模块静态数组/重定位验证：MASTER_GIC=50 位于 system_noc，
不在 pcie_anoc，和 OSS 一致；离线平台 USB interconnect 参数与这个 runtime 报错不一致。
USB glue 当前会把 ICC get 错误置 NULL 继续，故不能仅凭这条日志认定它是新 Oops 的原因。
本轮只增加 live USB interconnect 原始 cell 日志，不盲搬 NoC 节点或改硬件拓扑。

### 构建、刷入与当前测试

产物：`dist/bringup-qmp-seq-20261119/`。
`-j16` Image/modules 构建成功，63 项回归通过（真实生产 decoder/writer，mock MMIO/sleep）：
二/三元组、延时、结束标记、范围/对齐/歧义/截断/空映射/零部分写入，
以及实际原厂 173 次写入和平台二元组表的完整比较。C diff checkpatch 0/0。

370 个模块无缺失依赖、vermagic 匹配 `6.6.144-4k+`，22,273 个导入符号 CRC 匹配新内核。
镜像/原厂 boot ramdisk/新 vendor ramdisk/同一 DTB/受保护 fstab/AVB 全部核验通过。
自动格式化和写 dtbo_b 的 pstore/blk 仍禁用，旧 5.10 模块 ABI 检查未放宽。

新屏幕标记：`liuqin: build Nov 19 2026 12:29:55`。
按已有授权已对刷 boot_a/vendor_boot_a 并重启，均 OKAY；
日志 `flash-20261119-123706.log`，未改其他分区、擦除或切槽。
45 秒 `wait-for-device` 超时（124），但同一日志中的设备实际已枚举为 `recovery`。
这不是“无 adb”；后续只读实机验证见第 17 节。

## 17. 2026-11-19：USB/adb 打通，保留 recovery 现场并定位黑屏

### 已确认的实机里程碑

设备 `adb -s 2e5e4cfd` 状态为 **recovery**，而非正常 Android 的 device。
只读 shell 可用，`uname -r` 为 `6.6.144-4k+`，原本即为 uid=0 / `u:r:su:s0`；
没有调用 `adb root`、remount 或清理/写入任何分区。

- QMP 日志为 `qmp seq normalized 173+0 writes`，原先的对齐 MMIO Oops 未再出现。
- `/sys/class/udc/a600000.dwc3/state` 为 `configured`；USB config/state 都是 `adb`。
- 完整日志已保存至 `dist/bringup-qmp-seq-20261119/runtime-20261119-124219/`：
  dmesg、全 buffer logcat、recovery.log、进程、挂载、bootconfig、init 文件和 1,155,777 字节 live FDT。
- live USB ICC 原始 cells 与离线平台一致；ID50/PCIe NoC 诊断仍未解释，
  但 USB 已工作，不能盲搬 NoC 节点。

`sys.boot_completed` 仍为空，不能宣称正常系统启动。
OrangeFox R12.0_260826 日志有 `boot command: boot-recovery`；bootconfig 中 slot 为 `_a`，
dtbo_idx=15、dtb_idx=0、没有 force-normal-boot 值。
BCB/misc/recovery 状态保留，没有 clearing、格式化、解密或额外重启。

### 当前黑屏与显示阻塞

OrangeFox 找不到 DRM 设备及 `/dev/graphics/fb0`，GUI 服务反复收到 SIGSEGV；
`/dev/dri`、`/dev/graphics` 均不存在，vendor 显示/GPU 模块尚未加载。
内置 SimpleDRM 日志为 `probe of chosen:framebuffer@b8000000 failed with error -22`。

live `/chosen` 无 `#address-cells`、`#size-cells`、`ranges`，root 是 2/2；
`of_translate_one()` 在缺少 ranges 时拒绝转换，SimpleDRM 没有 platform memory resource
就返回 -EINVAL。现有工具还错误描述 2880×1800/stride11520，
此前屏幕校准与诊断渲染已验证实际 native scanout 为 **1800×2880/stride7200**。

只读 `/proc/iomem` 进一步确认 splash `b8000000-baafffff` 是
`a7000000-dfffffff : System RAM` 内的保留区，且原厂没有 no-map。
不能用 WC/ioremap 与既有 WB 线性映射制造缓存属性别名，也不能随意加 no-map
破坏早期诊断使用的 phys_to_virt。将修复 DT 地址/尺寸与匹配的 RAM 映射，
并在显示接管后停掉 8/16/24 秒诊断覆盖；真实 panic/Oops 仍保留诊断能力。

本机 `JOBS=16` 已重建 mmrm，但 vendor display 在 modpost 失败：
缺 `msm_fbdev_init` / `msm_fbdev_free`，当前模块树没有对应源码。
不能加载旧的 `msm_drm.ko` 或补空函数骗过链接；后续需按 6.6 DRM client/fbdev 生命周期迁移。
本轮优先打通 SimpleDRM/recovery，不启用 vendor display/GPU。

### SimpleDRM 修复包：本机通过，已刷入待实机验证

新包 `dist/bringup-simplefb-20261119/`，构建标记 `Nov 19 2026 13:18:35`。
只在平台 DTB 的 /chosen 增加 address-cells=2、size-cells=2、空 ranges，
并将已有 framebuffer 的 width/height/stride 改为 1800/2880/7200。
总共六项属性变化；地址、大小、format、1451 个平台符号、所有 phandle、bootargs、
其他节点/属性和保留内存不变。使用 libfdt 定点修改，不反编译重编。
前后都应用原厂 entry15 比较，四个 Cirrus 符号只在临时校验副本规范化；
刷入的仍是平台 DTB，原厂 DTBO 及预合并校验副本不刷。

SimpleDRM 对 System RAM 走 MEMREMAP_WB，并在损伤更新/清屏后写回 CPU cache；
MMIO 与非 RAM memory-region 的原 WC 分支保留。缺失、过小、混合资源与坏 stride
仍返回错误。不增加 reservation/no-map，不改面板时序、时钟、电压或 NoC。
DRM 注册后原始进度画面及周期快照不再覆盖 scanout；真实 Oops/panic 仍保留。

`-j16` Image/modules 构建成功；114 项回归通过，含真实生产 SimpleDRM 和 OF
函数、缓存范围、RAM/WC 分支、失败路径、GUI 接管、原厂/live FDT 与修改范围检查。
370 模块无缺失依赖，22,273 导入 CRC 匹配；镜像、受保护 fstab/AVB、原配置与
原厂 boot ramdisk 核验通过。vendor 显示/GPU、pstore_blk/zone 仍排除。

只读保存了重启前 dmesg、UDC/属性和 BCB 2048 字节（命令仍为 boot-recovery）：
`preflash-readonly-20261119-132920/`。
按已有授权进入 bootloader，复核 liuqin / slot a / unlocked=yes 后成对刷
boot_a/vendor_boot_a 并重启，全部 OKAY；日志 `flash-20261119-133100.log`。
没有刷其他分区、擦除、切槽或手动清 BCB/misc。

第一份 `runtime-20261119-133209/adb-wait.txt` 显示主机 adb 不接受 wait-for-any
（`short wait-for-: any`），该脚本提前退出，**不是有效的 45 秒启动超时结论**。
已改用该版本支持的 wait-for-any-recovery 做一次真正限时等待；
该次 **45 秒等待确实超时**，见 `runtime-20261119-133720/`。
adb/fastboot/lsusb 未看到目标设备，故没有发送任何后续 adb shell 命令。
目前没有本包的 live FDT/dmesg/fb0 证据，不能确定 SimpleDRM probe、fbdev 初始化、
GUI 是否完成，也不能仅凭未枚举就断言内核 panic。

当前先需要屏幕状态/照片，不再无依据改时序或清 recovery 状态。
后续可加更早的初始化阶段诊断，或用受支持的 drm_kms_helper.fbdev_emulation=0
隔离 fbdev/fbcon 与 DRM 注册路径；这些尚未实施/刷入。
若需要回到已验证 adb 的现场，应成对恢复 QMP 包的 boot_a/vendor_boot_a，
不能混搭本轮 DTB 与旧 boot，更不能改其他分区。

## 18. 2026-11-19：SimpleDRM/fbdev 已 ready，删除模拟重插线并修 USB diag cookie Oops

### 照片已确认的实际结果

`dist/bringup-simplefb-20261119/usb-imem-null-oops-photo.jpg`，构建 `13:18:35`，
明确报告 `simpledrm 1800x2880 stride 7200 WB RAM fbdev ready`。
GPIO 211、994000 I2C、repeater/eUSB2、UFS 与 QMP `173+0 writes` 仍就绪。
原始 panic 诊断在 DRM 接管后仍能显示，说明不能把此前无 adb 误判为 SimpleDRM 卡住。

本轮真正的 kernel panic 是 NULL dereference `0x14a`，PC/LR
`dwc3_msm_notify_event+0x44c/0xe98`；Workqueue 为 events / liuqin_replug，
经过 entry_dwc3_gadget_pullup / kretprobe 触发。
模块 build-id `da1d2078060161eed48e8e5a47f64c45db26b210` 与本机调试模块完全一致。
已保存 `dwc3-msm.oops-debug.ko`（只用于离线分析，不加载）及 `usb-imem-oops-analysis.log`。
DWARF/反汇编确认是 `dwc3_msm_update_imem_pid()` 原行3244 的
`cdev->desc.idVendor`：cdev=NULL，idVendor 偏移恰为 `0x14a`。
底部 syscall52 / -9 和旧 panel_event_notifier.ko / -8 不是该 panic 的 fault 指令。

### 用户要求与本轮源码修复

用户明确要求“重插线的那个模块去掉”。实际不是独立 .ko，而是 dwc3-msm 内的
liuqin_replug delayed work；已删除函数、全局指针/计数器以及 probe 的 init/schedule 入口。
不再每12秒绕过 UDC 生命周期直接执行 ops->pullup(0/1)。
**没有删除 dwc3-msm.ko 或正式 USB 驱动**；正常 gadget 绑定、VBUS、pullup、
controller recovery、PHY、电源/时钟/ICC 和现有 role bring-up 保持不变。

同时保留必要的 diag cookie 安全修复，因为正常 pullup 也会调用该 notifier：

- 获取 canonical gadget data，并要求其与 EP0 context 一致；未绑定、部分绑定、
  清掉 canonical data 后残留的 EP0 或不一致上下文都不读取 composite descriptor。
- 缺少 diag IMEM、dwc/gadget/EP0/context 时不写可选诊断 cookie，不影响真正 USB pullup。
- 扫描配置中实际 function 列表，检查 fi/name；不再直接解引用 interface[0] 的空实例。
- 检查字符串表头，PID/serial 仍按原格式写入已绑定的 Qualcomm ffs.diag gadget。
  不是删除功能或补空函数骗过编译，更没有放宽硬件错误/模块 ABI 检查。

### 当前本机验证与下一步

修改 C 已编译通过，checkpatch 0/0，140 项回归通过。
新增测试运行真实生产 helper 和未改的 pullup entry/exit callback，ASan/UBSan 检查：
NULL/未绑定/部分绑定/陈旧或不一致 context、空配置/函数/fi/name/字符串表、
非 diag/non-Qualcomm、diag 不是首个函数、正常 PID/serial、长度界限、unbind/rebind，
并核验模拟重插线源码及直接 pullup 入口已不存在，正式回调仍存在。

新包 `dist/bringup-usb-no-replug-20261119/`，`-j16` Image/modules 构建成功。
构建标记 `liuqin: build Nov 19 2026 17:07:47`。
370 模块无依赖缺失，22,269 导入 CRC 匹配；模块本体确认无 liuqin_replug 符号/字符串，
正常 pullup entry/exit 和 notifier 仍存在。平台 DTB 与前包逐字节相同，
受保护 fstab/AVB、原厂 boot ramdisk、DTBO/vbmeta/.config 全部核验不变。

构建时设备停在 panic、无 adb；用户进入 fastboot 后，17:15 按已有授权复核
liuqin / slot a / unlocked=yes，成对刷 boot_a/vendor_boot_a 并重启，全部 OKAY。
日志 `flash-20261119-171519.log`。未回退显示修复、清 BCB/misc、擦除、切槽或刷其他分区。
已开始一次受支持的 wait-for-any-recovery 限时只读测试，USB/GUI 结果以 runtime 日志为准。

实机结果保存在 `runtime-20261119-171612/`：ADB recovery 等待成功，
内核 `6.6.144-4k+ #161`，UDC configured，sys.usb.state=adb。
`/dev/dri/card0`、`/dev/graphics/fb0` 已出现；fb0 为 simpledrmdrmfb，
1800×2880、stride7200、32bpp。未再出现该 USB Oops 或任何 liuqin_replug 工作。
只读比对 BCB 2048字节与 13:29 保存值完全相同，仍为 boot-recovery。
正常 Android 的 boot-completed 仍为空，GUI 剩余问题见下一节。

## 19. 2026-11-19：USB 与 fb0 同时可用，修 OrangeFox 请求 XBGR8888 的格式不兼容

### 新实机证据

OrangeFox 现在已找到 DRM 并识别正确的 1800×2880，但日志明确请求
`DRM_FORMAT_XBGR8888` / `GGL_PIXEL_FORMAT_RGBA_8888`，
随后两次 `drmModeAddFB2 failed ret=-22`，进程收到 SIGABRT（signal6）并重启。
这与前包“无 DRM/fb0”时的 SIGSEGV 已不同，不能再按缺显示设备或 USB Oops 来处理。

6.6 的 drm_fb_build_fourcc_list 对本机原生 ARGB8888 只公布无 alpha 的 XRGB8888；
drm_gem_fb_init_with_funcs 会拒绝 primary plane 没有的 XBGR8888，准确对应 -EINVAL。
现有 blitter 支持 XRGB->BGR 的方向，却不支持 recovery 所需的 XBGR->RGB。

### 本轮源码修复与验证

- SimpleDRM 仅对原生 XRGB8888/ARGB8888 额外公布 XBGR8888，保留原来格式顺序/首选项。
  16位等不支持该转换的 scanout 不添加该模拟格式。
- drm_fb_blit 增加 XBGR8888->XRGB8888/ARGB8888，复用实际 R/B 对称交换的 line helper；
  ARGB 目标填不透明 alpha，source/destination stride 和局部 clip 按现有真实 xfrm 处理。
  不是改 DT format 伪装支持，不是仅放宽 AddFB2 后让颜色错误。
- 新路径返回真实内存分配/转换错误。SimpleDRM 检查 blit 返回值，使用已裁剪的 dst_clip，
  只在写入成功后做 cache writeback。
- 定时重插线继续删除，正常 USB/IMEM 安全检查、已验证 native几何/WB RAM映射保持不变。

`-j16` 目标 C 编译通过，checkpatch 0/0，157 项回归通过。
新测试运行生产 fourcc-list、blitter、RAM/I/O xfrm 和 pixel-line helper，覆盖
实际 RGBA 红/绿/蓝通道、opaque alpha、XRGB旧路径、不同pitch/非零clip、
输出容量/guard、unsupported转换、RAM/I/O分配失败且零写入，以及 atomic clip/error 处理。
新包 `dist/bringup-simpledrm-xbgr-20261119/`，`-j16` Image/modules 构建成功。
构建标记 `liuqin: build Nov 19 2026 17:27:07`。
370模块无依赖缺失、22,269 导入 CRC 匹配；157 项测试及 paired-image 核验通过。
新 Image 与本机产物完全一致且含 XBGR8888 emulated 日志；定时重插线仍不存在。
平台 DTB、原厂boot ramdisk、保护fstab/AVB、DTBO/vbmeta/.config保持不变。

保存重启前只读日志与 BCB到 `preflash-readonly-20261119-173127/`。
17:32 按既有授权进入bootloader，复核 liuqin/slot a/unlocked 后成对刷
boot_a/vendor_boot_a 并重启，全部OKAY，见 `flash-20261119-173219.log`。
未刷其他分区/擦除/切槽/清BCB，不恢复模拟重插线。

用户已反馈“看到orangefox的标了”，首次确认GUI图像能在实机显示。
正在执行一次只读日志/35秒观察，核对 AddFB2 -22、SIGABRT、recovery PID与USB稳定性；
主界面/正常 Android启动仍不能仅凭logo或宿主测试宣称成功。

## 20. 2026-11-19：Logo后仍黑屏，确认recovery在安全服务等待，未进入主界面

`runtime-20261119-173352/` 只读验证：运行 `6.6.144-4k+ #162`，
adb recovery、UDC configured、fb0 1800×2880/stride7200。35秒观察中PID264保持running，
AddFB2 -22/SIGABRT未再出现，BCB2048字节与重启前完全一致，仍为boot-recovery。
**用户随后确认：看到OrangeFox标志，但仍然黑屏。** 进程稳定仅表示没有退出，不等于GUI可用。

继续只读检查得到：

- DRM connector connected/enabled/DPMS On；无真实panel backlight节点。
- recovery只有主线程，长期在futex_wait_queue；没有进入GUI主循环的证据。
- recovery.log停在追加fstab的自动/data初始化；logcat明确为
  `Retrieving key from keymaster`，等待 `android.system.keystore2.IKeystoreService/default`。
- keystore2 PID263又一直等不到 `android.hardware.keymaster@4.0::IKeymasterDevice/default`。
- /dev/qseecom 不存在；vendor.sys.listeners.registered为空。
  原init.recovery.qcom.rc必须等该属性true才start vendor.keymaster-4-1，故该服务未起来。
- 当前qseecom_proxy.c只有内核函数转发，未提供设备/用户态ioctl，不能把打开
  CONFIG_QSEECOM_PROXY当成完整QSEECom驱动。真实5.10源在 liuqin-5.10-oss/drivers/misc/qseecom.c。
- 未人为启动解密/格式化/删除密钥；日志是原recovery自身的metadata挂载路径（encrypt0、format0）。

已保存线程syscall/stack/maps、服务rc/状态、live logcat、DRM节点与fb0只读raw。
fb0读的是fbdev shadow，不等于当前DRM scanout，不能单凭它的像素统计判定面板内容。
Native REA工具/CLI/引擎在本会话不可用；未安装引擎或修改MCP配置。
源文件/普通工具观察没有伪装成REA Evidence，也不从文件名/字符串宣称已验证native控制流。

## 21. 2026-11-19：用户改为优先正常Android启动，准备可撤回的调试boot

用户要求“先不修rec，先修进系统”，并计划自行清数据。已说明擦数据无法补齐QSEE/Keymaster，
且会丢文件/密钥；agent尚未执行任何userdata/metadata清理。
询问正常启动的调试ADB后，用户明确答复“启动，可以清misc、metadata、userdata，
这些里面都没有数据的”。本次授权已记录；仅对指定设备/分区生效，不扩展到其他分区或切槽。

当前输入boot ramdisk是20成员的Android12 generic_arm64 **user** GKI init，
只有/init（2523864字节）、标准目录和ramdisk/build.prop，USB默认none，并无OrangeFox。
设备有独立 recovery_a/recovery_b；当前 `/system/bin/init` 来自恢复环境，
BCB有boot-recovery、bootconfig没有force_normal_boot。
first_stage_ramdisk目录及保护fstab已经存在，下一步先验证正常init/switch-root，而非继续修rec GUI。

计划与边界：

- 复用已验证的 #162 Image/模块/DTB，避免无意义重编；后续代码构建仍-j16。
- 仅给boot ramdisk加入临时AOSP调试标记/属性，所有原始成员与/init不改。
  这会降低测试镜像ADB认证，已获授权；不伪造unencrypted状态，最终应撤回调试设置。
- 已准备可选normal-boot参数工具，但首轮先清BCB、让bootloader按原厂正常路径选择，
  **不盲目强制chroot或改变vendor bootconfig**。若原厂选择仍不正确，再以实际日志验证显式参数。
  调试标记的效果同样必须由新boot验证，不能仅凭文件中有字符串判定成功。
- 镜像核验后才允许BCB-only操作：先备份misc前32KiB，只清前2048字节，物理fsync，
  读回验证后面的A/B控制等字节完全不变。识别设备/槽/root/已有BCB命令；未知/变化状态停止。
- 暂不动metadata/userdata，不清其他分区，不切槽，不恢复模拟重插线。
- 正常Android仍需真正vendor显示/GPU/QSEE等，先定位Android init和运行期模块/HAL问题，
  不把SimpleDRM/启动Logo当成HyperOS完整开机。

BCB与normal-boot打包辅助代码的17项宿主测试已通过，打包脚本bash语法检查通过。
调试ramdisk编辑器的48项测试及当前完整222项测试通过；仅新增4条debug记录，
原20条newc记录/metadata/硬链接/trailer逐字节保留，压缩类型保持legacy LZ4。
只读BCB计划已保存到 `dist/bringup-normal-init-20261119/bcb-plan-readonly/`：
仍是boot-recovery，需要写入的范围只有offset0/length2048；没有执行写入。
18:33 镜像核验后已执行授权的BCB-only清理，备份
`bcb-clear-20261119-183356/misc-before-32k.bin`，原命令boot-recovery。
只写offset0/length2048，conv=notrunc,fsync；读回前2KiB全零，2048之后窗口字节完全不变。
metadata/userdata未擦除。成对刷boot_a/vendor_boot_a并重启全部OKAY，
见 `flash-20261119-183356.log`。

`runtime-20261119-183524/` 的正常adb-device等待60秒超时，没有授权shell/USB枚举；
用户反馈跑码之后黑屏。不能据此确认已到Android init，更不能宣称系统已完成启动。
调试文件只是请求，精确init门控分析见第24节。

## 22. 2026-11-19：按用户要求关闭白条/位图诊断，保留实际硬件检查与panic日志

用户要求“把白条检测关了”。`LIUQIN_FB_BOOT_BARS=0`，
setup_arch进度白条/早期映射自测线、init/main阶段/系统调用位图、stride白黑校准
均在访问/映射framebuffer之前返回。状态记录仍保留，文字kmsg/panic及红色panic标记不关闭。
SimpleDRM、GPIO/UFS/USB/clock/ICC等真正硬件探测和模块ABI检查不变，重插线工作仍删除。

`-j16` Image/modules构建成功，构建标记 `Nov 19 2026 18:45:06`。
`dist/bringup-normal-no-bars-20261119/` paired-image核验通过；370模块无依赖缺失、
22,269导入CRC匹配，调试ramdisk/原始init/DTB/保护fstab/AVB/配置保持不变。
白条关闭的生产函数测试验证零early_memremap、零phys映射/写入，并保留文字和panic路径。
当前完整235项回归通过（含下节vendor fbdev测试），不是实机开机成功的替代。

19:13 设备进入fastboot后成对刷boot_a/vendor_boot_a，全部OKAY，
为读取正常系统策略而临时 `fastboot reboot recovery`，不是继续修rec主界面。
日志 `flash-readonly-recovery-20261119-191320.log`；没有清任何分区或切槽。
该次恢复等待也未返回adb，未发送挂载/文件/分区命令，原因尚未确定。
准备了 `boot.plain-rescue.img`：同一无白条内核，恢复精确原始20成员generic ramdisk，
排除缺策略的调试标记干扰；仅本机解包核验，**尚未刷入**。
当前无adb/fastboot，需要用户重新进入fastboot才能继续只读救援/正常启动验证。

## 23. 2026-11-19：系统侧vendor显示模块fbdev链接/生命周期修复，本机通过但未启用

正常Android需要真正vendor显示/GPU，不能只靠SimpleDRM。
模块仓库msm_drv.c/h原始源码未有未提交改动，调查全部priv->fbdev用户后进行了本轮迁移：

- 缺失msm_fbdev_init/free调用和私有fbdev指针删除，注册后用6.6 drm_fbdev_generic_setup。
- hotplug发给DRM client，lastclose使用当前dev->fb_helper，异步初始配置不会留下陈旧私有指针。
- embedded kms->client有真实unregister callback，只release且清dev，不让core kfree嵌入对象。
- poll/client unregister/atomic shutdown发生在KMS线程和IRQ仍可用时；之后停线程/IRQ，
  最后清mode_config再destroy KMS。unregister期间lastclose不恢复已销毁client。
- 未加空函数骗链接，未放宽HAL/ioctl/供电检查，不使用旧msm_drm.ko。

8项真实生产client helper/ownership/顺序测试通过，checkpatch 0/0。
JOBS=16 mmrm/display构建成功，先前两个undefined fbdev符号已消失。
msm-mmrm.ko的52、msm_drm.ko的669导入CRC匹配当前内核和MMRM symbol table。
记录 `/tmp/opencode/liuqin-vendor-fbdev-build-20261119.log` / `liuqin-vendor-fbdev-abi-20261119.log`。
**没有live加载，也没有在无白条包启用vendor display/MMRM/GPU**。probe/硬件/SimpleDRM接管尚需验证，
源树已有其他vendor stubs的真实硬件覆盖也不能以本次ABI通过证明。

## 24. 2026-11-19：精确generic init调试门控：属性和真实策略两次复制都必须成功

普通工具的离线native证据保存在 `dist/bringup-normal-init-20261119/init-static-evidence/`。
REA工具/CLI/引擎不可用，未安装或改客户端配置；这些不是REA Evidence，也不是运行证明。
精确/init SHA256 `a4400f3de64c620d542425c57767a679d73f12b7b6b6111529fe5926fe6d7120`，
build-id `26b6f5562baa66f271f889ab793e92c8`，嵌入.gnu_debugdata给出函数符号。

FirstStageMain VA 0x2da544–0x2da6ec 的门控是：
access(/force_debuggable)成功，依次copy_file
`/adb_debug.prop -> /debug_ramdisk/adb_debug.prop` 和
`/userdebug_plat_sepolicy.cil -> /debug_ramdisk/userdebug_plat_sepolicy.cil`，
两次都成功才setenv INIT_FORCE_DEBUGGABLE=true；失败只记录Failed to setup debug ramdisk。
这段不检查orange/vbmeta.device_state/secureboot，但AVB在其他后续挂载路径仍可能影响启动。

之前四个文件缺真实策略，故存在确定的静态缺项；不能塞空CIL、不同OS版本的策略或
仅从路径/字符串宣称修复。策略必须来自本机正常系统匹配输入，实际生效还要新boot日志验证。
SwitchRoot移动独立debug_ramdisk tmpfs；normal /system根切换不要求显式force-normal参数。
force_normal_boot虽然没有连续raw字符串，仍由MOV/MOVK/XOR代码实现——不能从字符串缺失
误判行为不存在。精确范围/汇编/未知项见REPORT.md。

当前为取得匹配策略而做临时只读救援，不修rec GUI，不格式化/删除密钥。
救援debug版未枚举，准备改用原始generic ramdisk；策略来源/下游init/正常启动实际阶段仍未确认。

## 25. 2026-11-19：只读取得正常系统及匹配调试策略，完整调试包仍无正常 ADB

19:35 重新出现的 ADB 是 recovery，不是正常 Android。核对 `2e5e4cfd` / liuqin /
slot `_a` / `6.6.144-4k+ #163` 后，只读挂载 `system_a` 到 `/system_root`，
`system_ext_a` 到 `/mnt/normal-system-ext-source`，均为 EROFS，ro/nosuid/nodev/noexec。
REC 的 `/system` 是自己的 Android12；读取正常系统必须用 `/system_root/system/...`，
避免顶层绝对符号链接解析回 REC。未挂载/删除 userdata 文件或密钥。

正常 build.prop 标为 Xiaomi/missi Android17/HyperOS4、SDK37、user/release-keys，
安全补丁2026-10-01；这些只是被读取产物的声明。正常 init、平台策略、rc、
libfs_mgr、adbd CAPEX/APEX 等以设备与宿主 SHA256 一致性校验留档：
`dist/bringup-normal-no-bars-20261119/connected-rec-policy-20261119-193512/normal-system-files/`。

- 下游正常 init SHA256 `9bb24ead728c13c50a5c734e6b3f951c83c7a81d86e2f973b1a1bd4fa9cab020`。
  精确离线证据在 `dist/bringup-normal-policy-20261119/system-init-static-evidence/`，
  是普通 LLVM/嵌入符号证据，不是执行结果或 REA Evidence。
- 调试策略/第二阶段属性门控要求 `INIT_FORCE_DEBUGGABLE` 精确为 `true` 且
  匹配 unlock helper 返回真。该 libfs_mgr SHA256
  `aa0a9ee08340310992c77df3fad679c51c81761ba4ccddda3311333f9dfd9094`，
  helper VA `0x8ee94` 检查 `verifiedbootstate == orange`；REC 实测 orange。
- init 优先选择 `/system_ext/etc/selinux/userdebug_plat_sepolicy.cil`，
  再选 `/debug_ramdisk/userdebug_plat_sepolicy.cil`。本机 system_ext 的原始文件
  3444874字节，SHA256 `218df634f12534feb8f130757b08cc6b931733fd29dff342c8dda6ad588999e4`。
  最终包用该真实同系统策略，字节/规则完全不改；没有空 CIL 或其他 Android 版本的替代。
- 选中调试策略会替换正常平台 CIL 输入、强制编译完整 split policy、绕过预编译缓存，
  编译失败不回退；还依赖 mappings/vendor/system_ext/product/odm/genfs。
  这版 user init 请求 enforcing=1；不能把打包 permissive 参数当成运行期必定宽容。
- accepted second stage 在 debug tmpfs 卸载前读取 adb_debug.prop；rejected gate 先卸载。
  `ro.boot.init_rc` 非空会跳过默认脚本且无该处回退，解析晚于 debug tmpfs 卸载，故未使用。
- 正常 adbd 来自 `com.android.adbd.capex` 中的 APEX `/etc/init.rc`，class core、disabled、
  override；需要 APEX 激活及已有 USB 属性规则。只读解包不代表服务已运行。

最终 `dist/bringup-normal-policy-20261119/` 保留原20条 newc记录和 /init，只加4条
marker/property记录与1条真实策略。额外调试属性请求 `sys.usb.config=adb`、configfs=1、
controller=a600000.dwc3，不改系统rc/正常USB回调；原 #163 内核、370模块、DTB不变。
完整244项宿主回归通过；模块依赖/22269导入CRC/镜像内容核验通过。

20:29 再次发现 BCB boot-recovery，备份32 KiB后只清前2048字节并 fsync/读回核验后段不变。
仅刷 boot_a/vendor_boot_a 并重启，均 OKAY：`flash-20261119-202901.log`。
`runtime-20261119-203214/` 正常 ADB 等待90秒超时，随后 adb/fastboot/USB 均未见目标，
没有 postboot 文件系统/分区命令。没有日志证明走到 first-stage、SELinux 或 /data/APEX；
不能据此归因最新黑屏，也不能宣称正常 Android 已启动。

21:22 再次只读核对到 recovery #163、slot a、UDC configured，现场保存在
`connected-rec-diagnostics-20261119-212235/`。现有 ramoops RAM 后端已注册在原厂
`0xa7000000`/4 MiB 保留区域，但 pstore/恢复日志目录无旧记录可读；没有新启用日志后端，
pstore_blk/pstore_zone 仍排除。BCB-only计划再次保存，尚未为下一轮清理。

下一步先用独立内核 USB 串口取得正常启动日志；不继续盲改 init 或擦数据。

## 26. 2026-11-19：独立 USB 串口日志包已构建核验，未刷入，等待主机采集权限

`dist/bringup-normal-usb-console-20261119/`：独立输出目录
`/tmp/opencode/liuqin-usb-console-out-20261119/`，make -j16 Image/modules 完成，
`#164 SMP PREEMPT Thu Nov 19 21:32:27 CST 2026`，Image SHA256
`c15e17c22c5d5f36232d1bb02a179948d421b637ead6065c77f33fef15ca3909`。
原 #163 的 out/.config/Image、旧包及用户已有修改没有替换。

- 临时开启 USB_G_SERIAL/U_SERIAL_CONSOLE，kernel log shift17->20；
  Kconfig 自动选中 USB_F_OBEX。新增 U_SERIAL_CONSOLE_BUF_SIZE，默认8192不变，
  本诊断包设1048576。总计五项实际配置差异，其他配置字节含义保持。
- gserial_alloc_line 为0号端口调用 gs_console_init，原 CON_PRINTBUFFER 仍保留；
  kernel linked symbols 与 modules.builtin 确认驱动/控制台已链接。
  这是代码/构建证据，不是串口实机可用证据。
- pack 的 USB_SERIAL_CONSOLE 默认0；开启时严格校验 builtin 与足够缓冲，
  只追加 vendor cmdline 的 console=ttyGS0、g_serial.use_acm=1、n_ports=1、
  iSerialNumber=2e5e4cfd、ignore_loglevel。原 boot cmdline/bootconfig/normal-init选择不改。
  不设置 nokaslr/nopauth，不新增拔插或接管计时器；白条/原模拟重插线仍关闭。
- 使用标准CDC ACM 0525:a4a7，不伪装成ADB。g_serial将占用UDC，
  因此该轮ADB/configfs的busy属于诊断限制；取得日志后必须撤回这项占用。
  USB探测前故障或panic后异步USB停止仍可能无日志，不能把它当成完整持久记录器。
- 同名370模块全部为本次 in-tree 重建，22269导入CRC一致、无缺失依赖；
  module-provenance.json保存新/旧来源与SHA256。不混旧5.10模块，不启用vendor显示/GPU/MMRM。
- 成对镜像解包验证、容量限制、25条debug记录/真实策略/原非模块资产校验通过。
  初次staging把llvm-strip符号链接解析成llvm-objcopy而失败，核对临时stage仍与旧包一致后
  保留argv[0]重新staging；没有使用失败产物或执行任何flash。

完整269项宿主回归通过，内核增量checkpatch 0错误/0警告，SHA256SUMS全部通过。
validation-summary.json区分本机验证通过与尚未刷入/未观测实机日志的状态。

新增采集器严格过滤指定serial/VID/PID/物理USB口，仅O_RDONLY打开匹配tty，
不flush初始日志、不发送命令/登录/分区操作。记录USB事件、原始字节、SHA256与捕获状态；
sudo运行完成后只调整本次固定输出文件的所有权，方便调用用户读取。
主机NETLINK监控自检可运行；当前设备仍为REC，故自检没有serial console数据，非实机失败归因。

主机默认ttyACM权限归uucp，agent当前不在该组且sudo -n要求密码；未改主机udev/组或尝试绕过。
因此**本包尚未刷入，BCB也没有为此轮清除**。先请用户在自己的主机终端启动README中的
sudo只读采集命令，看到reader armed后，再按已有授权仅成对刷boot_a/vendor_boot_a并正常启动。
metadata/userdata仍未由agent擦除，不能把本轮准备宣称成正常Android成功。

## 27. 2026-11-19 21:56：主机特权采集已就绪，成对刷入 #164 串口诊断包

用户确认 reader armed。只读核对唯一Python采集进程PID297725、UID0、物理USB口6-1、
输出 `dist/bringup-normal-usb-console-20261119/capture-root-20261119-215321/`，
进程仍运行且尚未生成完成报告；记录在 active-host-reader.json。
当时设备仍为REC #163、serial2e5e4cfd、liuqin、slot a；镜像SHA256SUMS全通过。

21:56:14 BCB仍有boot-recovery，在已授权范围内备份32KiB后只清offset0/length2048，
fsync并读回确认其余控制区字节不变；备份 bcb-clear-20261119-215614/。
没有擦metadata/userdata。进入bootloader后再次核对liuqin/current-slot a/unlocked yes，
实际读取boot_a=0xc000000、vendor_boot_a=0x6000000容量，均容纳本次镜像。
只刷boot_a/vendor_boot_a并正常reboot，全部OKAY；
`flash-20261119-215615.log` / latest-flash.json保存命令、容量、镜像SHA256和执行状态。

仍沿用原normal-init/bootconfig选择，不强制chroot/force_normal_boot，不切槽、不刷DTBO/vbmeta。
g_serial占用UDC时不预期ADB；当前等待用户采集进程结束的pidfd事件后读取完成日志，
不轮询文件/重复请求或盲目修改新的启动选项。USB枚举、实际正常init及启动障碍须由日志确认。

## 28. 2026-11-19：正常first-stage/SELinux/bootstrap已过，保存完整串口现场

外部root采集完成后由pidfd通知读取：375343字节、4647行、
SHA256 `ec01c6ba7c3e5586b2816b3d8c182c1be72d741aad57496813b42875f536009b`。
capturer的bytes_sent_to_tty=0，VID/PID/serial/port和原始字节SHA256都复核一致。
capture_timeout是120秒窗口结束，数据非空；不是ADB/USB等待失败。
原始console.log、capture.json、runtime-capture-summary.json均留档。

直接观察：#164；26.57秒ttyGS0 console启用，28.66秒g_serial配置成功；
normal system/system_ext/product/vendor/vendor_dlkm/odm/mi_ext均以EROFS挂载。
ext4候选失败之后EROFS成功不应被误判成first-stage失败。
30.46秒选择真实system_ext userdebug策略，secilc完整编译成功，audit政策加载res=1，
31.94秒enforcing从0->1，32.07秒正常second-stage init。
读取真实正常配置，aconfigd运行指纹标为Xiaomi/liuqin/liuqin:17/CP2A.260605.016/
OS4.0.5.2.XMYCNXM:user/release-keys；声明不等于版本来源认证。
apexd-bootstrap扫描44个预装APEX，激活5个bootstrap包且OnBootstrap完成，
service manager/logd及原有console shell随后有输出。
这确立正常用户态已启动到该阶段，但没有完整/data、后续APEX、zygote或boot_completed证据。

真实后续问题/诊断限制：

- /vendor/lib/modules/mdt_loader.ko被.gnu.linkonce.this_module结构大小检查拒绝，
  vendor.modprobe退出1；保留ABI检查，不准加载旧5.10模块或忽略版本。
- vendor init写UFS clkscale_enable时触发unipro max_freq=850000000缺表、scale-up -22。
  是运行期频率支持缺项，有dump_stack但不是kernel panic；不能凭此认定当前/data障碍。
- 31.75秒起display_panel_vsn/vsp/dvdd/vddd等无消费者供电被关；
  SimpleDRM不提供真正显示供电/KMS/GPU接管，不能当成正常Android完整显示驱动。
- g_serial连入触发__queue_work WARN，栈经android_set_connected/composite_setup。
  源码确认Android configfs的work仅在android_device_create初始化，legacy cdev没有此设备。
  之后系统仍运行，尚未为该WARN重编/刷入，不把它当作已经确认的系统启动阻塞。
- init写/dev/kmsg有742条（及后续2条）限流丢弃；这来自devkmsg_user的独立限流，
  不能将它误归因为arch syscall printk消耗了同一个限流器。
  最后一条可见的boringssl self-test启动日志不足以证明该自检挂死；后续logd/console已有输出。

next：不盲改init、自检、SELinux或擦数据。借助已经存在的console shell先只读查
当前属性/进程/挂载和logcat；专用query工具无任意命令入口，不提升权限、不改服务/文件/分区。
节点当时是ttyACM0，已核对serial/port/VID/PID；当前agent对节点无读写权限。
用户随后说明刚拔线，因此**尚未发送任何串口查询**，先接回原USB口并核对新节点，
不假设旧tty/ACL仍有效，也不为拔线重刷或清分区。

## 29. 2026-11-19 22:25–22:47：串口只读查询确立模块就绪等待，未伪造状态

用户接回原USB口并执行当前ttyACM0的临时主机ACL授权。核对6-1/0525:a4a7/2e5e4cfd，
无其他采集器后执行固定只读查询；shell身份UID2000、u:r:shell:s0、liuqin/_a/#164。
第一次仅发空行，返回`2|console:/ $`，旧提示符匹配过严，故尚未发查询正文。
修正状态前缀匹配；主机TTY初始化后不再恢复ECHO/ECHONL，避免设备日志被自动反射成输入。
清理已有编辑行使用Ctrl-U和空行，不发送Ctrl-C、密码或任意命令。
显式发送计数是os.write计数，不应被误用成独立测量USB线上所有流量。

正常只读结果：
- ro.debuggable=1、ro.force.debuggable=1、ro.adb.secure=0、ro.boot.init_rc为空，Enforcing。
- PID1为init second_stage，logd/lmkd/service manager/hwservicemanager/vndservicemanager有进程。
  尚未见vold/zygote/system_server，console自身挂载表没有/data，仅5个bootstrap APEX。
  PID1 mount namespace/可执行文件链接读取不获权限，不能把console视图冒充完整系统namespace。
- BoringSSL32/64 vendor自检状态均stopped；不能从早期最后一条启动日志推断它们挂死。
- ro.hardware=qcom、ro.bootmode=unknown、force_normal_boot=0；未据此盲改启动模式。
- vendor.all.modules.ready、apexd状态等读取被SELinux拒绝，空值不代表实际不存在或等于0。
- 正常/vendor/lib/modules是指向/vendor_dlkm/lib/modules的链接；新boot ramdisk的/lib/modules
  与/debug_ramdisk/lib/modules在second-stage已经不可见。
- /proc/modules明确列出6.6 mdt_loader及msm_sysstats为Live；不重新加载/放宽旧模块ABI。
- 实际/vendor/etc/init/hw/init.qti.kernel.rc：early-init启动vendor.modprobe，
  on init等待vendor.all.modules.ready=1；其service实际是/vendor/bin/vendor_modprobe.sh，
  user root、u:r:vendor_modprobe:s0。正常启动日志该service退出1，曾拒绝不兼容mdt_loader.ko。
- 实际vendor_modprobe.sh与vendor_dlkm模块文件被当前shell权限拒读；没有su。
  因此尚未确认该脚本完整模块要求/状态发布条件，不能直接设ready=1。

完整raw session与各段文件保存在readonly-query-20261119-222506、
readonly-startup-20261119-223345、readonly-modules-20261119-224216、
readonly-loader-20261119-224719；nonce标记区分执行输出与命令回显，身份校验失败不继续。
profile全部固定只读，无任意命令入口/提权/服务控制/文件系统变更。
用户询问正常可用还差多少：已明确不能承诺今天或几小时，QSEE/显示GPU及稳定性仍有大块工作，
不得把正常init/bootstrap成功换算成臆测完成百分比。

## 30. 2026-11-19 22:58：同#164临时关闭legacy串口，以REC root只读取得真实加载器

`dist/bringup-normal-readonly-rec-20261119/`：Image/370模块/原始和debug ramdisk/真实策略/
DTB/DTBO/fstab/AVB/bootconfig不变，vendor_boot.selfdt.img与正常串口包逐字节相同。
仅boot header cmdline追加g_serial.enable=0，在驱动init前禁止legacy gadget注册，
释放UDC给REC的ADB。未重编内核，也未关闭SELinux或新增伪造provider。
解包/字节比较/依赖/容量/SHA256核验通过。

用同一console再次核对UID/product/slot/#164后，在已授权重启范围内仅调用
/system/bin/reboot bootloader；这是独立、明确的模式操作，不混入只读profile。
init确实接收sys.powerctl并进入shutdown；日志含Bootloader command pending，但随后
真实fastboot出现。重新核对serial/liuqin/current-slot a/unlocked yes，仅刷boot_a/vendor_boot_a，
再fastboot reboot recovery，均OKAY：flash-readonly-recovery-20261119-225815.log。
没有本轮BCB清除或其他镜像分区/metadata/userdata擦除；同一kernel及所有硬件补丁保持。

当前等待一次有界ADB/root身份验证，再独立只读挂载正常vendor_a/vendor_dlkm_a，
不是继续修REC GUI。不能在得到root/文件哈希/真实脚本前宣称修复模块等待或正常启动。

## 31. 2026-11-19 23:00–23:04：REC root返回，正常vendor源文件完成只读哈希核验

同#164临时REC包实际返回ADB recovery，2e5e4cfd/liuqin/_a/UID0，SDK32、recovery running、
g_serial_enable=N。结果：dist/bringup-normal-readonly-rec-20261119/runtime-20261119-230030/。
独立挂载逻辑vendor_a及vendor_dlkm_a到/mnt/normal-vendor-source和
/mnt/normal-vendor-dlkm-source；验证ER​​OFS及ro,nosuid,nodev,noexec，未挂userdata。
源文件路径、尺寸、设备/宿主SHA256全部一致，存于normal-vendor-files-20261119-230428/。

取得真实vendor_modprobe.sh（1515字节，SHA256
389d551584b569fab32321bbb6156ed000c1bab3c94b02f57bc23233039532b8）、init.qti.kernel.rc、
fstab、modules.load/blocklist/dep和旧mdt_loader/msm_sysstats。旧两模块声明vermagic为
5.10.160-gki-gd28eeb36ae86 SMP preempt mod_unload modversions aarch64，与#164不匹配。
拒绝加载它们是正确行为，不能放宽kernel module ABI/CRC/section size检查。

原加载器遍历/vendor_dlkm/lib/modules和/vendor/lib/modules（后者正常是前者的symlink），
过滤blocklist后同步modprobe第一个请求；失败continue，全部目录失败exit1而不发布ready。
首模块成功才启动后续逐项后台modprobe，wait后setprop ready1并exit0；原设计不检查每个
后台退出状态。不能把它的ready解释为所有硬件驱动成功，不能由助手自己伪造此属性。

精确复现其grep -w -v和pattern的hyphen->underscore转换，不执行原脚本/insmod：
317原行->315次/308唯一请求，去掉llcc_perfmon/mmrm_test_module；7个名字各重复一次。
**首请求是msm_sysstats.ko**，旧modules.dep将它依赖于msm_kgsl/msm_performance/mdt_loader，
因此最先见mdt_loader ABI错误。真正6.6 msm_sysstats只依赖qcom_dma_heaps，不能沿用旧dep。
147请求有同名staged、2为builtin、166无同名匹配（含可能重命名项），module-comparison.json
保留完整逐项对照与旧Live证据边界。QSEE/display/GPU/audio/Wi-Fi等仍有大量未完成工作。

## 32. 2026-11-19 23:53–11-20 00:30：RAM-only交接/只读overlay测试，撤下未刷的file-bind候选

新增tools/liuqin/module_handoff/与prepare_module_handoff.py，独立模块不是默认Kconfig项，
enabled=1才允许运行；以make -j16 against同一/tmp/opencode/liuqin-usb-console-out-20261119
构建，9导入CRC匹配，原Image/.config/Module.symvers/UTS不变。模块最后由第一阶段加载，
同步UMH运行固定静态AArch64/nolibc helper，不运行shell、不insmod、不触碰partition或ready。

helper固定379文件的路径/大小/哈希，校验#164/aarch64/UID0/PID1 exe为/init及/dev tmpfs；
先核验全部来源，再创建独立/dev/liuqin-module-handoff tmpfs，复制+读回SHA256校验，
标签仅使用实际现有rootfs/vendor_file/vendor_configs_file，再remount ro,nosuid,nodev,noexec。
任意原有目录/文件冲突拒绝，失败只umount自己新建mount，不递归删除、不lazy detach。
通用boot ramdisk及原20记录完全保留；vendor ramdisk仅load/dep/options增加临时helper和新文件，
其余原始newc记录、fstab/AVB/模块逐字节不改。第二阶段原load/blocklist重复/缺失项保持完整。

初始file-bind候选dist/bringup-normal-module-handoff-20261119/完成301宿主测试、
371模块/22278导入CRC和REC独立复制379文件测试，但**从未刷入**。随后只读取真实vendor CIL/
plat_pub_versioned/init.target.rc（additional-vendor-source.json），发现init并无vendor fstab
文件的mounton权限，直接file bind不能延续第二阶段禁止format保护，故撤下候选并保留审计。
REA工具未连接/无native engine，仅作read-only doctor记录，未更改MCP或安装分析engine；
实际声明来自宿主modinfo/readelf及实测，Android16 upstream init source只作参考非原binary证明。

改用标准overlayfs：原vendor只读bind到空的rootfs标记目录，在/vendor目录挂只读双lower：
第一个lower仅含保护fstab，第二个lower原vendor。无upperdir/workdir/copy-up、无厂商脚本重写。
fstab仅去掉原三处formattable，既有AVB/加密/keydirectory/inlinecrypt/latemount不变。
新增**on fs明确安全等待sys.liuqin.fs_guard_release=1**，本包不设置该属性；在原mount_all
前停止，正常early-fs可start vold。未证明normal PID1/default namespace保护视图前绝不放行。

REC测试仅在独立/dev/liuqin-module-handoff-test/vendor-view挂overlay，未替换REC /vendor。
379复制文件hash匹配；fstab保护视图hash11720aa7f4a03c6701b201df76ce3b15ae4626e8d27fe6b619914baf817a89f4；
vendor loader/build.prop/kernel rc/target rc/vendor policy仍与原只读来源hash一致，标签与canonical
test路径正确，原正常vendor source mount完全不变。REC测试binary与生产binary分开，正式程序
正确拒绝REC二阶段，test binary绝不进刷入ramdisk。REC Permissive结果不是normal Enforcing证明。
结果：dist/bringup-normal-module-handoff-guarded-20261120/rec-readonly-overlay-test-20261120-003033/。

## 33. 2026-11-20 05:39：带fs安全停点的正常交接包成对刷入，尚待运行证据

dist/bringup-normal-module-handoff-guarded-20261120/经独立解包/记录字节/CRC/依赖/容量/
原策略/原boot记录/原bootconfig/DTB/不含test binary检查；301宿主测试、371模块/22278导入CRC
匹配。唯一boot header新参数androidboot.init_rc=/dev/liuqin-module-handoff/init.rc；
wrapper保持原主rc+所有正常rc目录导入顺序，无服务override/手动late-init/伪造ready。
仍是#164，未重新启用白条、模拟重插线、block-backed pstore或未验证display/GPU。

当前REC产品/slot/UID/kernel再次核对后，授权BCB清理备份32768字节、仅清0..2047、fsync及
tail验证一致（bcb-clear-20261120-053915/），未擦metadata/userdata或其他misc区。
adb明确reboot bootloader，fastboot再确认serial/product liuqin/current-slot a/unlocked yes，
仅flash boot_a/vendor_boot_a，再普通fastboot reboot，OKAY记录flash-guarded-normal-20261120-053915.log。
fs安全放行属性没有设置，未尝试任何其他镜像分区或slot更改。

启动USB只读capture已arm，尚未有真实console/policy/overlay/ready/early-fs/vold的本轮证据。
有界capture等待/ACL失败不能等同boot失败；写入OKAY与REC overlay测试不能冒充normal成功。
正常/data/regular APEX/zygote/system_server/display仍未证明，fs停点是本包有意行为。

05:43有界capture完成：确认6-1/0525:a4a7/2e5e4cfd已枚举到/dev/ttyACM0，但重启生成的新节点
不继承先前ACL，open errno13，结果console_open_failed、bytes_sent_to_tty=0，未读取正文。
这证明串口gadget枚举，不证明第二阶段/交接成功，也不能据此推断boot失败；不为主机ACL重刷。
serial-access-blocker.json记录需要用户主机执行sudo setfacl -m u:zrx:rw /dev/ttyACM0。
加入固定handoff只读profile，查询init_rc、实际mountinfo/标签/fstab哈希/模块/进程/kernel log，
不setprop/提权/nsenter/挂载/释放fs安全停点；新增测试后全套通过（tests-after-handoff-query.log）。

## 34. 2026-11-20 05:46–06:00：实际运行纠正UMH空操作，隔离#165补pre-policy标签存储

用户回复ok后确认当前6-1/0525:a4a7/2e5e4cfd/ttyACM0临时ACL读写有效，无另一reader。
被动采集保存310982字节3575行，SHA256
86b2a108f5f88a0f13eb36cf1d576846f830fcf4d282faee666a85f0df8323c1；该20s采集被50s主机timeout
中断，原capture.json缺失，保存interrupted-capture-evidence.json而不是编造完成状态。
实际#164日志确认32.431471s正常init second stage，31.935s策略加载，32.314678s enforcing=1。
新的固定handoff只读query没有shell prompt，仅Ctrl-U+空行2字节，没有identity/查询正文/放行命令。

首阶段模块22.236522s打印start、22.236528s立即打印helper completed，未见任何preserved/readback。
源码及真实.config确证CONFIG_STATIC_USERMODEHELPER=y、PATH=""，kernel/umh.c:369/423把
所有请求改为空路径、返回0的空操作，**成功返回不保证执行**。因此旧模块解释错误，helper并未
执行，override路径没有获得保存；不能据此认定modules ready/early-fs/vold已过，更不能释放fs。
tools/liuqin/module_handoff/liuqin_module_handoff.c已加显式拒绝这个配置的guard，旧binary保留审计。

同时发现#164 CONFIG_TMPFS_XATTR=n；SELinux在pre-policy getsecurity fallback及setsecurity
不保证可用持久backing标签，REC已加载策略后的label测试不能外推。禁止修改LSM或伪造labels。
新tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c改普通VFS RAM文件复制：
仅PID1/UID0/原init inode/RAM root及tmpfs /dev，固定manifest、RAM source size/type/UID/no symlink/
SHA256，copy+readback+真实xattr readback，O_EXCL；不UMH/override_creds/函数指针/LSM或module ABI bypass。
wrapper延后到全部输入实际复制后发布，文件0444/目录0555；标准init self-bind+read-only remount
及vendor overlay/module视图仍有强制fs安全停点。新manifest含原370模块+8元数据，不包含它自己。

隔离/tmp/opencode/liuqin-ramdisk-xattr-out-20261120从#164普通复制（无hardlink）后仅打开TMPFS_XATTR，
配置delta严格为n->y、STATIC_USERMODEHELPER/PATH不动、原out/dist/Image及#164输出保持。
make ARCH=arm64 LLVM=1 KBUILD_BUILD_VERSION=165 -j16 Image modules完成，UTS
Fri Nov 20 05:59:45 CST 2026，Image52578816字节，SHA256
f32f5b9ccde823e843ee124ffee7d8279b2ba01cbaabfec92ef89431c6d6b77b。
新dist/bringup-normal-ramdisk-preserve-20261120/候选保存#165及370fresh staged模块/22269 CRC匹配，
尚未刷入；外部preserve模块/manifest及镜像还须对应#165重编核验，不能混用#164CRC/header。
当前没有normal shell/ADB/fastboot，下一轮设备模式需明确由用户按键进入fastboot；不无身份发送重启。

## 35. 2026-11-20 06:10：#165 RAM-copy诊断对核验通过，等待手动fastboot，未刷入

dist/bringup-normal-ramdisk-preserve-20261120/完成独立verify-images.py：306宿主测试、
370原模块名+1临时RAM-copy模块，22310导入CRC全匹配（原370合计22269、preserve为41），
0 of371 unmet deps。原370对应#165输出stage，不混用#164CRC；普通depmod重新生成元数据。
新RAM-copy模块manifest为378固定文件，编译内核build guard为#165，不把module本身放进递归hash。
模块nm imports没有UMH/kernel_execve/override_creds/kallsyms/noperm接口，static UMH配置仍为空禁用。

vendor原newc记录保持顺序，原AVB/fstab/symlink/directory记录/尾部byte保留；模块内容对应#165，
仅module load/dep/options增加preserve，新增固定rc/fstab/metadata，无任何userspace helper/test ELF。
boot ramdisk与#164逐字节相同，原20+debug5不改/init。vendor DTB/bootconfig/cmdline与#164相同，
boot header仅既有androidboot.init_rc wrapper参数，正常g_serial保持启用。容量检查通过：
boot54308864字节，vendor_boot18092032字节。SHA256SUMS/validation-summary.json完整记录。

本候选未刷入、实际pre-policy复制/标签/readonly bind/overlay/normal loader/early-fs/vold尚未验证。
fs安全停点仍强制保留，不发布任何fake ready，不尝试mount userdata或keys删除/format/SELinux放宽。
当前设备仍是上一轮#164，仅有CDC串口、没有经过验证的Android shell/ADB/fastboot；准备好后请用户
在保持USB连接下长按电源+音量下进入FASTBOOT，再重新核对2e5e4cfd/liuqin/current-slot a/unlocked。
**没有使用无身份串口命令重启或盲刷**；下一轮只允许正常授权boot_a/vendor_boot_a镜像对。

## 36. 2026-11-20 09:06：#165真实RAM-copy诊断对已刷，等待实际复制/正常启动证据

用户手动进FASTBOOT并回复ok，宿主fastboot devices明确2e5e4cfd；重新读取product liuqin、
current-slot a、unlocked yes，并核对候选SHA256SUMS/306测试/371模块22310CRC/fs安全停点。
随后再次核对目标，仅flash boot_a和vendor_boot_a、普通fastboot reboot，均OKAY。
flash-normal-preserve-20261120-090653.log/latest-flash.json保存实际操作；boot哈希
32ca4fc338ad6981803be395c29fd5d623fc68f35c4c0b1ab2c212c6ed3f9ce9，vendor_boot哈希
232fc9adcb1fc19960db4bb0fad7b69602a872960ca7e6f693e6bb62f1e00b18。

本轮没有BCB/metadata/userdata擦除，没有切槽/写其他镜像，没有设置fs放行属性或fake ready。
#165唯一内核配置新增TMPFS_XATTR，static UMH仍禁用；RAM-copy在第一阶段PID1内完成，不用helper。
原generic init/debug-policy/AVB/fstab/DTB/DTBO/白条关闭/无模拟重插线约束保持。
normal-console有界只读采集已启动，09:08的一次sysfs preflight尚未看到目标console；
这是尚无观测，不认定复制失败/启动失败，也不重复重启或刷入。
必须取得真实copy/readback日志、normal Enforcing/原vendor loader完成/early-fs/vold和保护视图，
才能把本包视为成功交接；fs安全停点仍不放行，不宣称/data/framework/display已启动。

09:11有界capture完成，目标6-1/0525:a4a7/2e5e4cfd再次枚举/dev/ttyACM0，但每次重启重建节点
会丢失临时ACL，open errno13、console_open_failed、零显式发送，日志正文没有读取。
normal-console-20261120-090704/capture.json和serial-access-blocker记录；用户需再次执行
sudo setfacl -m u:zrx:rw /dev/ttyACM0。此时无需按键/重插/重启/再刷，不据此判断RAM-copy成功或失败。

## 37. 2026-11-20 09:14：#165实际复制378文件与normal Enforcing已过，未接上rc/shell

用户回复ok，临时ACL有效，无另reader。console-after-acl-20261120-091420/被动采集25秒
正常完成capture_timeout（是窗口到期，不是枚举失败）；309224字节3527行，SHA256
568c78e655b0387882a9ca9b5894e686628f55df532c72b62bb9349995ebcaa2，显式发送0、无host echo恢复。
这次23.350324s实际“copied and readback-verified378files”明确证明第一阶段RAM-copy运行，
非UMH假成功；29.976567s enforcing=1、30.079346s正常second-stage继续通过。

固定handoff只读query仍无既有shell prompt，只发Ctrl-U+空行2字节，身份guard/正文没执行，
readonly-handoff-*/query.json记录无section；没有mode/property/partition/安全停点放行命令。
30.446s stat与30.454s open errno13（未记录path，不能据此确定哪一文件）；未见wrapper early-init
标记、原vendor.modprobe、vold。因此只承认复制成功/normal policy，不认定rc导入/mount/ready成功。
latest-normal-runtime.json完整保留观测与推断边界，prepolicy backing标签读回不是生效SID读回。

真实CIL为fsuse trans tmpfs；SELinux inode_doinit_with_dentry的SECURITY_FS_USE_TRANS在初次
policy load时从task/fs SID赋值，不读先前写下的xattr，解释文件虽在RAM但init读不到的可能性。
该结论目前是源码+errno推断，尚未有运行时effective-label输出，不能直接归为确认的唯一阻塞。

## 38. 2026-11-20：同#165一次性effective标签恢复候选已核验，尚未刷入

dist/bringup-normal-ramdisk-labels-20261120/保持#165 Image/.config/Module.symvers/原370模块/
boot.ramdisk/真实CIL/DTB/DTBO/AVB/bootconfig逐字节不变，boot.img也与上一包一致；
只改变独立preserve模块和compiled manifest的目标文件类型，make -j16、307宿主测试、
371模块22314导入CRC（原22269+45）/0unmet deps/独立解包验证通过。
新vendor_boot SHA256794c11d3c215ce10345ef628c2817afe1aea8f7d1ac5eec1ac96f55b3083a291。

新模块仅在初次LSM_POLICY_CHANGE普通blocking通知下同步打印root/wrapper当前生效context，
仅真实PID1/UID0/#165且一次性；通过普通VFS setxattr恢复自己新建RAM目录为vendor_file、
wrapper为vendor_configs_file及模块/受保护fstab的真实已有类型，effective VFS getter读回
兼容trailing NUL，完成/失败明确日志。path引用仅自己文件且释放；返回NOTIFY_DONE，
不改policy/enforcement/credential/返回决定，不override_creds，不noperm/SID注入/LSM内部写接口，
不执行shell/UMH/写块设备/发布ready。原boot调试参数不动，后续仍须实际回Enforcing证明。
原文件复制378+5个目录的标签恢复是候选，实际普通VFS权限是否接受尚须测，不承诺成功。

继续保留fs安全停点、原loader/full modules.load/blocklist和缺失项，不从shell放行。
当前平板仍上一包#165无shell/ADB/fastboot，新候选尚未刷；需要用户按键进FASTBOOT后重新
核对2e5e4cfd/liuqin/slot a/unlocked，才按已有授权成对刷boot_a/vendor_boot_a，不发无身份重启。

## 39. 2026-11-20 09:47：同#165初次policy标签诊断对已刷，未提前宣称生效标签成功

用户按键进FASTBOOT后回复ok，重新核对fastboot devices中的2e5e4cfd、product liuqin、
current-slot a、unlocked yes；SHA256SUMS/模块source/307测试/22314CRC/fs停点再次匹配。
只flash boot_a/vendor_boot_a、普通fastboot reboot，OKAY：
dist/bringup-normal-ramdisk-labels-20261120/flash-normal-labels-20261120-094757.log/latest-flash.json。
boot32ca4fc338ad6981803be395c29fd5d623fc68f35c4c0b1ab2c212c6ed3f9ce9，
vendor_boot794c11d3c215ce10345ef628c2817afe1aea8f7d1ac5eec1ac96f55b3083a291。

本轮无BCB操作/数据擦除/slot切换/其他image写入，无policy/credential/Enforcing命令或fs释放。
同#165内核、原370模块/原generic init/debug-policy/fstab/AVB/DTB/DTBO/bootconfig保持。
有界被动console采集已arm，预期仍是0525:a4a7的ttyACM而非ADB；新节点ACL可能需要重授。
需实际root-before/wrapper-before/普通VFS restore/effective-readback日志和normal Enforcing/
rc导入/原loader完成/early-fs/vold/只读保护namespace才能判断下一步，不凭镜像OKAY假设标签通过。

09:49一次独立sysfs preflight确认6-1/0525:a4a7/2e5e4cfd的ttyACM0已重新枚举，但新节点
read/write access均false，之前临时ACL不跨重启保留。被动capture尚待当前节点主机授权，
未读取本輪正文/未发送查询；只需重新sudo setfacl -m u:zrx:rw /dev/ttyACM0，不重启/拔线/刷机。

## 40. 2026-11-20 09:51–09:54：#165日志暴露更早RPMh BUG/ICC锁owner UAF，标签未测到

用户授权当前ACL后，原后台capture接管成功，未并行开启第二reader。
normal-console-20261120-094808/capture.json：299029字节3307行，SHA256
f0e5489042aebe2506c2a3e6bb6faa59dde814a961092bfee8ce2831be30e4e6、显式发送0、host echo未恢复。
open_errors中的errno13是此前事件；随后capture_timeout是60s窗口结束而非未采集。
本轮仍记录27.886251s真实RAM-copy378文件，但没有初次policy notification/生效标签/second-stage。
随后固定handoff query无shell，仍仅Ctrl-U+空行2字节，没有身份/正文/提权/fs释放命令。

更早23.563105s rpmh.c:365 BUG_ON在GENI I2C runtime suspend -> geni_icc_disable -> icc_set_bw ->
qcom_icc_bcm_voter_commit -> rpmh_write_batch超时路径杀worker/7:4(pid163)，留下icc_bw_lock
及bcm voter mutex持有状态。HWIRQ37 pending、completion日志误报PENDING，尚不能断言硬件未完成。
28.455994s ufs_clk_gating_0/ufshcd_ungate_work在icc_set_bw -> mutex_lock发生KASAN slab-use-after-free，
addr落入已释放task_struct+60，符合owner worker死亡后optimistic spin读owner的继发错误。
不把它误判成已释放icc_path，也不能把本轮失败推给policy label observer，初次policy尚未到。
另有SPMI transaction WARN/USB configfs WARN/idle context WARN，单独保留，未认为不存在。
latest-normal-runtime.json记录本轮限度和错误链，无userdata/data/keys操作。

## 41. 2026-11-20 10:16：#166修RPMh完整batch/请求生命周期/超时错误，候选核验通过未刷

修drivers/soc/qcom/rpmh.c、rpmh-rsc.c、rpmh-internal.h，常规request completion/IRQ接口：
- async API不再返回后保留栈请求；使用owned heap，真实IRQ才释放。RSC不因async语义提前
  清hardware in-use/禁IRQ；TCS需真实结束，迟到completion不能读已释放memory。
- 完整batch段和command偏移都发送/缓存，不再只处理n[0]；sleep/wake cache list保持所有段。
- 超时对确切request引用在DRV lock内同步detach，IRQ query/trace/callback用同lock，
  所有引用终止后才释放stack/heap；**不**清hardware-in-use/不fabricate completion。
- rpmh_write_batch和timeout diagnostic不再BUG杀持mutex线程，实际未完成返回ETIMEDOUT；
  仅IRQ真实恰好完成时认可成功。硬件slot等待有界、不过期复用TCS。
- timeout diagnostics只锁内snapshot、锁外printk，pending/done文字不再反转；未知channel IRQ
  只清latch不越界，保留真正solver/error条件，未开启standalone或伪造bus vote。

宿主test_rpmh_requests.py编译实际RPMh/IRQ/cancel函数，用mock MMIO+真实函数ASan/UBSan
覆盖17场景（完整batch/async lifetime/timeout+lateIRQ/partial submit/alloc/缓存/fullslots/
unmappedIRQ/solver error），全部通过；不是硬件寄存器/中断成功证明。
隔离/tmp/opencode/liuqin-rpmh-safe-out-20261120从#165 reflink/普通copy（无hardlink）创建，
config完全不变、static UMH保持禁用，make -j16 Image modules完成#166，UTS
Fri Nov20 10:16:01 CST2026，ImageSHA256
d211eef1e7d13e7a85cf7737fd414c5dfbdb421b1d0338218f3ce207e7da73b8。
旧#165/164/out/用户tracked artifacts未覆盖；kernel/module/main.c已有init失败容错未改，
已另记Live不等于module-init/hardware成功，不能由live list宣称支持所有模块。

dist/bringup-normal-rpmh-safe-20261120/独立verify-images.py通过324宿主测试、371模块/22319导入CRC。
原370合计22274（qcom_rpmh合法新增5 imports,107->112），preserve额外45，manifest build guard#166。
fixed378文件/初次policy普通VFS标签核对/原loader/full request list/fs安全停点保持；
原init/debug ramdisk/CIL/fstab/AVB/DTB/DTBO/bootconfig/白条关/无模拟重插线均未变。
boot SHA2561339e0c91e6716bcc4f93e165cb0ccdf647d2c165c70310a416b39d88f2154d4，
vendor_boot SHA256457d6cf48e310828a1d15150cf6d67eb638ef452f6c9698391e30f4425d9661a。
候选**未刷**，正常RPMh可靠完成/policy label/rc/ready/early-fs/vold/namespace仍待实机。
当前#165旧包无经验证shell/ADB/fastboot，需用户手动FASTBOOT，再严格核对liuqin/2e5e4cfd/a/unlocked，
不无身份重启/擦data/释放fs，不在ABI未核验前刷；只允许boot_a+vendor_boot_a。

## 42. 2026-11-20 11:45：#166 RPMh生命周期诊断对已刷，目标串口枚举，待当前ACL

用户回复好了，fastboot devices明确2e5e4cfd；重新核对product liuqin、current-slot a、unlocked yes，
候选SHA256SUMS/324测试/371模块22319CRC/fs安全停点和RPMh源hash一致。
随后再次核对，仅flash boot_a/vendor_boot_a并普通fastboot reboot，均OKAY：
dist/bringup-normal-rpmh-safe-20261120/flash-normal-rpmh-safe-20261120-114539.log/latest-flash.json。
boot1339e0c91e6716bcc4f93e165cb0ccdf647d2c165c70310a416b39d88f2154d4，
vendor_boot457d6cf48e310828a1d15150cf6d67eb638ef452f6c9698391e30f4425d9661a。

本轮没有BCB写入/metadata或userdata擦除/slot切换/其他image写入/policy或Enforcing命令，
没有fake ready或fs释放。仍保留原generic init/CIL/fstab/AVB/DTB/DTBO/bootconfig和白条关闭/无重插线worker。
有界被动capture已arm；11:46一次sysfs preflight明确6-1/0525:a4a7/2e5e4cfd的ttyACM0已枚举，
但新节点read/write access均false，旧临时ACL不跨重启保存。
当前只需主机重新sudo setfacl -m u:zrx:rw /dev/ttyACM0，保持USB不拔线/按键/重启/再刷。
尚无本轮正文，不能宣布RPMh可靠完成或UFS UAF已消失；必须实际日志证明正常错误返回/请求生命周期/
policy label/rc/原loader/early-fs/vold及保护namespace，fs安全停点不放行。

## 43. 2026-11-20 11:51：用户确认#166循环重启，严格两分区恢复原#164

用户提供连续重启现象和照片，按实际bootloop处理，不能把先前capture无ACL当正常运行。
照片原文件SHA256另存/tmp/opencode/liuqin-bootloop-photo-20261120/photo-source.json，未改原图；
放大裁剪/OCR仅帮助定位，OCR文字不是权威符号/数值证明。画面有#166、真实copy378消息、
__queue_work -> android_set_connected -> composite_setup WARN、watchdog bark/last-pet/CPU alive日志；
没有完整串口panic末尾，不能据此确认单一重启根因，RPMh补丁也不能声称已经runtime验证成功。

检测fastboot devices已是2e5e4cfd，立即重新核对liuqin/current-slot a/unlocked yes，
原已runtime验证#164镜像的硬编码SHA256/容量均一致，只刷boot_a/vendor_boot_a并普通reboot。
恢复boot70bfcd38fdd6a3289d2d15e5b7e05663de38e686238ae155255090c477ac96cd，
vendor_boot995f80c94d7ebbabfb3b3b5eff7480f608f1435b17a99880c72d0303d3f89db7。
未覆盖旧Image、未回退用户源码、未擦misc/metadata/userdata、未切槽或写其他image，
操作存dist/bringup-normal-rpmh-safe-20261120/rollback-stable164-20261120-115155.log/latest-rollback.json。
这是恢复normal debug底座而非恢复stock/修REC，也不代表Android可用。

## 44. 2026-11-20 11:53–12:00：#164恢复shell/Enforcing，观察期boot ID和uptime连续

用户授新ACL后原capture继续读，未另开第二reader。rollback164-console-20261120-115224/：
341183字节，SHA2565a879c5a732c2df0632a31ca54c47d282587e1b8085b56ec135b0f4dfd8e0ce9，
60s窗口到期capture_timeout，0显式发送，前面open_errors(errno13)不抹掉后续真实捕获。
日志#164，27.690sEnforcing、27.716s正常second_stage，38.5sconsole shell prompt。
固定basic只读query身份liuqin/_a/UID2000/u:r:shell:s0/#164，成功9section，3446显式发送字节。
原system/vendor EROFS和5bootstrap APEX已挂；未见vold/zygote/system_server或console视图/data，
当前shell无法读取PID1namespace，空受限property仍不当不存在。

固定新增stability profile仅读boot_id/uptime/进程/init kernel log/pstore目录，无任意命令/
提权/nsenter/setprop/重启。两轮boot_id同为b72875c3-33e3-4993-8463-e6457e880b37，
uptime362.30->515.03秒（152.73秒观察段不重启），Enforcing两次成立；结果
rollback164-stability-result.json及两个完整nonce/identity/query证据。当前bootloop在该观察期未见，
不夸大成长期稳定或Android已经启动。pstore目录SELinux拒读，不当成空目录/没有panic记录。
init kernel log再见旧vendor msm_sysstats/mdt_loader Exec format error，仍是真模块交接等待。

## 45. 2026-11-20：修legacy composite未初始化Android事件work，333宿主测试通过未刷

drivers/usb/gadget/android_configfs_uevent.c新增两处普通生命周期guard：
__android_set_connected/configured在原opts_lock内先检查opts->dev，只有真正由
android_device_create初始化work并发布device的configfs对象才更新状态/排work。
legacy g_serial从未create该device，因此不能调度embedded未初始化work；destroy先清dev再flush，
同lock中的guard也避免clear后的再queue。不是初始化伪造Android设备/强行skip整个USB绑定，
保持真实configfs connect/config/disconnect行为、不重启/模拟replug、不改ABI/public结构。

新test_usb_configfs_uevents.py编译实际set函数、ASan/UBSan，8测试覆盖legacy零初始化/
合法configfs/重复事件/teardown/混合gadget/设备未发布，全部通过。初始mock锁参数与comment匹配
错误已修，生产guard本身未因测试失败改变。全套333tests通过，新增stability queries只读。
本USB源更改**尚未编进或刷入镜像**，当前设备明确保持已观察稳定#164，下一包只准备/核验，
不拿host tests代替USB hardware/看门狗/正常交接证据，不关闭watchdog以掩盖问题。

## 46. 2026-11-20：#167隔离构建、成对打包及独立核验完成，保持原#164未刷

完成§45两处USB dev生命周期guard的下一候选，不再更改policy/配置/RPMh源。
隔离/tmp/opencode/liuqin-usb-uevent-safe-out-20261120从原#166 reflink/普通copy创建，
核对无hardlink并保留#166原config/Image/symvers/UTS，make -j16 Image modules完成。
UTS#167 SMP PREEMPT Fri Nov20 12:07:04 CST2026，Image52578816字节SHA256
980d4e3664aa4d950348e185f9bdbb7bae5b55d2c73a9b9a554f55f44c83add1。
kernel.config与#166字节相同，static UMH仍y/空PATH，TMPFS_XATTR保留；原#165/164、
out/、用户tracked dist/Image及vendor-camera工作不覆盖、不revert、不提交/推送。

dist/bringup-normal-usb-uevent-safe-20261120/已stage全部原370模块名，load顺序不变，
370模块打包字节均刷新但导入数量与#166相同：原模块22274，preserve额外45，总22319。
preserve源与#166相同，仅378文件manifest/build guard重建为#167，M=隔离目录make -j16。
USB对象SHA2563e0b1883...->fb58ee87...，build.log明确CC该对象，内建archive及vmlinux符号均核对；
仅两处USB guard的源diff和继承RPMh的源hash各自记录，不能把所有模块字节变化称为无变化。

helper-free vendor.ramdisk.baseline167/preserve167.cpio及LZ4已成对打包，未生成vendor_dlkm.img。
boot.img54308864字节SHA2561e57cb14f8815ba08cce391f54071fc656055c0d560deb2b6025f82796eacbd3；
vendor_boot.selfdt.img18100224字节SHA2567de57221c802800b6e7a9aaa3a27cca102d95423f91b344e4228616d74949125；
vendor_ramdisk.lz4共17602222字节。pack.log尾部通用脚本仍打印旧四分区示例，README明确
不得执行dtbo/vbmeta写入；唯一授权仍2e5e4cfd/liuqin/a、成对boot_a+vendor_boot_a。

更新本候选独立verify-images.py，不沿用#166 OUT/UTS/manifest/source_delta或旧import增量。
核验#167构建及#166/165/164来源、全部371个module llvm-strip重现字节/实际CRC/依赖闭包，
0 of371 unmet deps；333全套host tests、8USB和17RPMh mock函数测试记录均通过。
解包boot/header/ramdisk原20条和debug25条/真实CILSHA256，并与stock原boot ramdisk比较；
vendor所有非module原记录字节保持、stock AVB公钥逐项比较、fstab仅去原3行formattable、
DTB/DTBO/bootconfig保持、原loader/full request/blocklist保持、378manifest和无helper/fs停点核对。
validation-summary.json明确host_only/runtime_not_validated，SHA256SUMS含镜像、清单、来源、
tests、verifier/README/runtime-plan；成功输出只在全部所需输入核验后生成。

**本轮无设备打开/查询/重启/刷写/fs放行命令，当前#164恢复对不动，候选#167未刷。**
README和runtime-plan.md列下一次明确试验决定、单reader/新ACL/双重identity guard、实际copy/
初次policy-effective labels/Enforcing/原loader/early-fs/vold/fs stop/namespace/stability证据。
#166 bootloop唯一原因未定，USB/RPMh/看门狗及post-policy标签、PID1/default保护视图仍未实机证明。
不把Live或原ready当全部probe成功，不凭console namespace/data缺失解除fs停点；未来去停点须
先真实PID1/default受保护fstab及只读模块视图，继续真实安全服务/display/GPU/解密/framework工作。

## 47. 2026-11-20 12:42–12:46：用户决定#167实机试验，RAM/初次标签过但vendor视图拒读和重启

用户“下一步”决定受控试验，host独立核验/SHA256SUMS再次通过，发现目标已在FASTBOOT，
未发送无身份shell reboot。双次核对2e5e4cfd/product liuqin/slot a/unlocked yes/is-userspace no，
容量boot_a0xC000000/vendor_boot_a0x6000000，只flash两个#167镜像并普通reboot，均OKAY。
dist/bringup-normal-usb-uevent-safe-20261120/latest-flash.json及124232.log记录；无BCB/数据/
slot/其他镜像写入、无policy/credential/enforcement命令和fs release。一个被动capture已arm。
用户授sudo用于主机单ttyACL，未向目标提权、未把口令放入审计日志或源码文件。

normal-console-20261120-124159/console.log315644字节3702行，SHA256
c17274711860ea71e9e93197323f48c346d39b0a8f7e7b9333f750eb88ff235b。
#167实际28.949s复制/读回378文件；31.670s初次policy通知，root-before/wrapper-before均tmpfs，
普通VFS恢复后root vendor_file、wrapper vendor_configs_file，31.824s383标签有效读回。
相关kernel-domain relabelto/getattr AVC为当时permissive=1，原样保留，未修改政策/强制成功；
32.356s真正Enforcing，32.399snormal second-stage。此证据只证明初次恢复到读回，不保证
后续restorecon/overlay/new namespace标签永远不变，也不证明已进入正常Android框架。

33.594s wrapper动作到达requested read-only mount消息，不能把消息当各mount成功。
33.964sueventd读取/vendor/etc/ueventd.rc EACCES；34.400sbootstrap APEX扫描/vendor/apex EACCES；
34.431s起SCSI cache sync，日志尾58.481sDWC3 pullup0。未见原loader完成/early-fs/vold/fs stop，
无该包shell/只读模块/PID1default保护视图证据。保留段没见旧USB queuework WARN/完整panic/bark，
但此段截断不能说明后面没有问题，用户“现在会重启”作为实际失败，立即停止#167测试。
初步优先查vendor overlay父目录/有效标签/访问权限，未声称这是唯一重启原因或watchdog/RPMh已修。

被动reader已fsync日志后目标tty断开，finally的tcsetattr抛termios.error(EIO)，Python该异常
不继承OSError，因此旧except OSError未捕获，退出1且原capture.json未生成。
不当成无日志/不fabricate原capture.json；capture-analysis.json明确派生记录，
latest-normal-runtime.json存原hash、实际阶段和失败限制，原console/usb-events字节均不改。

## 48. 2026-11-20 12:49–13:00：只恢复原#164，shell/Enforcing与同boot ID观察、vendor只读对照

12:46预检无FASTBOOT/可信shell，未发送无身份reboot或试擦数据；用户手动FASTBOOT回复好了，
重新核对所有目标/槽a/解锁/容量/硬编码rollback hash，只恢复原#164boot_a/vendor_boot_a并reboot。
latest-rollback.json、rollback-stable164-after167-20261120-124933.log记录两张OKAY，旧失败包/源不回退。
恢复hash仍boot70bfcd38fdd6a3289d2d15e5b7e05663de38e686238ae155255090c477ac96cd，
vendor_boot995f80c94d7ebbabfb3b3b5eff7480f608f1435b17a99880c72d0303d3f89db7。
当前设备保持该原#164，不复刷失败#166/#167；本轮无BCB/metadata/userdata/slot/其他镜像动作。

新节点核对identity后仅授主机单ttyACL，原capture保持唯一reader，60秒观察后返回capture_timeout，
369134字节SHA256c0d5b8170768c1687716e8d2b407da66ca2163406692edb354c39212278dafd5，
日志31.969sEnforcing、32.032ssecond-stage；旧USB queuework WARN仍出现，不把单WARN当必然reboot。
固定stability两次身份liuqin/_a/#164/UID2000/shell domain，boot_id
0b18582a-1b5f-4f87-ba9c-6fafa1bce6b9，uptime150.93->286.38秒，135.45秒观察段未重启；
query每次1131发送字节均只读，无提权或property写。pstore目录仍拒读，不当空目录/无panic。
正常vold/zygote/system_server未见，原vendor loader仍旧5.10 mdt_loader/sysstats Exec format error。

固定handoff baseline及新vendor_access分别2720/1349只读发送字节：#164原/vendor EROFS/
vendor_file，/vendor/etc vendor_configs_file，ueventd.rc28760字节configs标签且可读，SHA256
62476865da5b81f9c252fdc14441811c71e95d69b8acfbcaca5d13d866ea2c83。
原/vendor/apex当前shell视图为ENOENT（不是#167EACCES），与候选父目录遍历/label问题相关但不定因。
vendor_modprobe.sh是vendor_modinstall-sh_exec、当前shell依policy拒读，仍用先前REC真正只读来源。
本次**cat /proc/1/mountinfo成功**，实际PID1/vendor和vendor_dlkm为原EROFS，与shell观察可比较；
/proc/1/ns/mnt readlink仍失败，未nsenter/访问/proc/1/root、不因mountinfo可读就推断所有namespace同一。
/data目录在system EROFS中存在但shell/PID1 mountinfo无/data mount，不当解密或userdata格式化证据。
vendor-access-baseline.json保存queryhash、源hash和限制；原fstab hash c19019a...仍含formattable，
不把#164原vendor视图当成候选#167保护，也绝不以此放行fs。

## 49. 2026-11-20：主机termios错误报告修复/固定vendor-access只读测试，失败审计更新

capture_usb_console.py清理同时捕获OSError/termios.error，保留已读bytes/hash/status和
host_tty_restore_error；setup异常由main生成真实capture_error，关闭fd，不丢已写文件。
query_usb_console.py同样捕获setup/cleanup异常，保留原query_error/发送计数/日志，不把清理错盖过原错。
新增6测试模拟断开/termios setup/cleanup和primary timeout，339host tests通过；新增固定只读
vendor_access profile仅读精确失败路径label/hash/ls/mountinfo/有界logcat，再全套340tests通过。
不提供arbitrary command、无mount/override_creds/relabel/su/nsenter或target写，未改kernel二进制。

#167原Image/镜像/378manifest/源/333tests原样保留，额外339/340host测试独立日志不替换旧结果。
原pretrial verifier/README/计划/SHA256SUMS和summary先做字节快照，再更新当前失败审计。
host结构/ABI核验通过仅说明包自洽，实际reboot失败不能再称runtime尚未测试或已稳定。
当前分析fs/overlayfs普通两次权限检查、有效label和父目录来源；未改SELinux策略、忽略EACCES、
扩大权限或关闭override_creds。下一包须先有确定的窄修正/诊断及主机验证，再明确决定试验，
现阶段#164保持不动，不制作/自动刷新包，不释放fs停点。

## 50. 2026-11-20：安装bootstrap服务契约与REA离线顺序核验，重启链收窄不改策略

固定vendor_access新增cat /system/etc/init/apexd.rc和head150原init.rc，无启动命令。
rollback164-bootstrap-contract-20261120-132302/query.json身份#164/liuqin/_a/UID2000，1567字节
只读发送，session SHA256a625d10723b5cfdf92eed39f9dc562af0fae094e7880b2e9ee1ebbd74cbce632。
原service apexd-bootstrap /system/bin/apexd --bootstrap的reboot_on_failure确为
reboot,bootloader,bootstrap-apexd-failed；原early-init先start ueventd再exec_start该服务。
与#167/vendor/apex EACCES、bootstrap扫描失败、SCSI sync/USB断开及用户重启吻合；
bootstrap-contract-review.json明确强支持该init重启链，但未取得#167最终service exit status，
不宣称唯一原因，不删reboot_on_failure或跳过APEX安全检查。新增1工具测试后全套341通过。

用户接入REA MCP6.9.0，本session可用工具已验证；原生Ghidra/Hopper/IDA/Kuna未就绪，
不安装/更改工具配置。MCP普通objdump不能反汇编AArch64，失败Evidence完整保留。
现有REA CLI单进程REA_OBJDUMP_COMMAND=/usr/bin/llvm-objdump成功，exit0/无截断/目标不变，
system-init目标SHA2569bb24ead728c13c50a5c734e6b3f951c83c7a81d86e2f973b1a1bd4fa9cab020。
父REA Evidence ev_a4f24eadff707ddc2d24270b9875b21e46d6b60b181bd2a9a41fde379ee814d0，
summary ev_b91a1e000aaee18dee14527b7c8c80fc49df7b9767c07b9a5dfa982487212271；
bundle /tmp/opencode/liuqin-vendor-init-rea-llvm-20261120/evidence-bundle.json，摘要/143选中行另保存。
旧ordinary工具静态输出仍标不是REA；本次没有运行目标，不把text/string当执行证据。
实际SelinuxRestoreContext/dev调用flags0，明确recursive flags4为/dev/block及/dev/dm-user，
动态路径0x11a9e8暂未展开，不以“递归/dev覆盖标签”作为已证明失败原因。

## 51. 2026-11-20：明确修RAM set_mode类型位丢失，9实际函数/350全套测试，只编译未部署

复核tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c:set_mode原`.ia_mode=mode`，
调用方0444/0555只是chmod权限而非全mode。fs/attr.c:setattr_copy直接inode->i_mode=mode，
notify_change不补S_IFMT，因此5个目录和378文件变为无有效类型inode。
#167同一个根对象ino10 AVC先class dir后file；SELinux inode_mode_to_security_class对无类型
default FILE，和源码缺陷一致。此前context字符串有效读回只证明context，不证明类型正常。
这可造成目录search/overlay下层读取异常；不以此声称全部bootloop唯一因果或已经运行修复。

窄修只在已有inode lock内按fs/open.c:chmod_common计算
attr.ia_mode=(mode & S_IALLUGO) | (inode->i_mode & ~S_IALLUGO)，仍notify_change/原ret/原0444/0555，
不改policy/credential/LSM/VFS/overlay权限检查，不ATTR_FORCE、不放大0777、不改分区/keys。
test_ram_preserve_mode.py编译实际set_mode及实际setattr_copy，用mock notify；修前9tests暴露
7fail/1源断言error、legacy payload直接复现；修后9ASan/UBSan全部过，覆盖目录/regular/其他type、
caller不能换type、原EACCES传播、SGID正常drop与锁内计算。全部350tests通过。

保留失败#167原模块源preserve-module-source167.c SHA2564a7becac...；当前修正源21c6a784...。
M=/tmp/opencode/liuqin-ram-mode-fixed-module-20261120，原#167headers/manifest仅作make-j16编译检查，
45imports/CRC一致、deps空，未staged、未加载、未pack，原#167core/config/symvers/UTS/.version不变。
ram-mode-fix-review.json和followup-mode-fix/保留diff、原失败tests、修正tests和compile-only来源。
核验失败镜像时按冻结#167源/旧manifest，不再误用当前修正源代表旧二进制；原33x测试/源/镜像
及pretrial审计仍保留。当前平板保持原#164，不自动刷下一包、不放行fs；下一轮需要actual
mode/type/readback、mount返回/只读flags、vendor读取/真实loader/PID1default保护及有界稳定证据。

## 52. 2026-11-20 13:50：#168独立类型/权限读回候选核验完成，保留原#164不自动刷

用户“继续”后准备独立dist/bringup-normal-ram-mode-safe-20261120/，不复用失败#167镜像名，
不改核心配置、USB/RPMh/SELinux/VFS实现或wrapper rc。保留§51窄修set_mode原类型位，
另外用普通vfs_getattr读取STATX_TYPE|STATX_MODE及其result_mask，严格核对S_IFDIR|0555
和S_IFREG|0444，不vfs_getattr_nosec、不直接读inode字段替代VFS检查，不吞实际EACCES。
5目录/378文件在first-stage-complete、policy-before-labels、policy-after-labels三处核对；
只有全部383对象通过才打印actual VFS-readback消息。policy通知仍一次NOTIFY_DONE，不改policy/
credentials/enforcement/现有权限或ready。单文件和每个目录设置mode后也普通VFS读回。

17个实际set_mode/setattr_copy/verify_mode ASan/UBSan mock tests通过（原9+8读回/顺序检查），
完整358tests通过并在打包后再跑一次。readback wrong type、裸权限无type、可写mode、缺result mask、
真实getattr拒读及不同于inode直接字段的有效结果都正确拒绝；不是实机挂载/SELinux/probe证明。
隔离/tmp/opencode/liuqin-ram-mode-safe-out-20261120从#167 reflink/普通copy，无hardlink，
保留#167原config/Image/symvers/compile/UTS/.version，make-j16 Image modules完成#168。
UTS#168 SMP PREEMPT Fri Nov20 13:50:35 CST2026，Image52578816字节SHA256
75a33771965964ec86e44c8a6529d8c16cd5e56dcb052dbfe602b0893774c1ab，config/symvers与#167字节相同。
核心仅构建身份刷新，继承USB guard object字节相同；不是借改更多驱动绕开拒读。

stage原370模块名/load顺序、原导入CRC22274和全部module字节都与#167一致，baseline cpio也字节相同。
M=隔离preserve module目录make-j16，#168manifest固定378文件/build guard168、源b733b7f3...，
唯一新增普通vfs_getattr import CRCe11b030a，preserve45->46，371模块共22320导入CRC。
helper-free vendor.ramdisk.preserve168.cpio相比preserve167只有lib/modules/liuqin_ramdisk_preserve.ko
一个原记录改变，402192->408304字节，其他记录/资源/load/dep/options/stock keys/fstab/label保持。
LZ4共17603957字节；boot.img54308864字节SHA256
99ca00c3f85844e3485b77f98ba50569d44e7890adf26b1806f4534d530b8506，
vendor_boot.selfdt.img18100224字节SHA256830a24775a2fa648126b5c256a007e2098ef5342fe10030d4f978627a09df3e6。
未生成vendor_dlkm.img，pack.log通用四分区示例明确不是授权方案，仍只允许2e5e4cfd/liuqin/a两分区。

新verify-images.py独立重现371模块strip/实际CRC/依赖闭包0unmet，17mode和358全套记录核对，
解包header/stock原boot20记录/debug25/真实CILhash、stock AVB公钥/fstab仅去3formattable、DTB/DTBO/
bootconfig/原loader/full load/blocklist/helper排除/三阶段mode读回与fs停点均核对。
source-tool-provenance、旧/新冻结preserve源与差异、manifest/配置/USB object/导入增量都固定hash，
validation-summary.json明确host_only/runtime_not_validated，SHA256SUMS只在所有输入通过后生成。
旧#167失败审计verifier改用其compile-only冻结源检查旧45imports修正，避免当前新增readback源
被误当成旧binary。父#167镜像/源/运行失败/回滚/观察证据独立复核仍通过，不重写失败结论。

README/runtime-plan列下一受控试验需要#168真实378copy、383mode/type与context三阶段、
normal Enforcing/second-stage、actual mounts/ueventd/vendor/APEX/原loader/early-fs/vold/fs stop，
以及genuine PID1/default protected fstab/read-only modules/boot ID稳定观察。仍无#168hardware证据。
**本轮仅主机源码检查/编译/打包，平板保持12:49恢复后的原#164，#168未刷、不自动重启、不release fs。**
不承诺距桌面百分比或工期：模块交接后还须真实QSEECom/Keymaster、data解密、regular APEX/框架、
正常display/GPU；不以擦数据/fake ready或Live列表宣称完成。

## 53. 2026-11-20 14:17–14:21：#168受控试验只刷两张，用户实测重启，0字节采集，原#164回滚待FASTBOOT

用户继续决定实机；独立verifier/358tests/371模块22320CRC/fs停点/hash再次核对。
初次preflight目标串口可见但固定query未打开、发送0字节，随后检测到2e5e4cfd FASTBOOT，
未向shell发送无身份reboot。两次核对liuqin/a/unlocked yes/is-userspace no和容量，
只flash boot_a/vendor_boot_a并普通reboot，均OKAY，latest-flash.json/141747.log记录。
无BCB/metadata/userdata/slot/policy/其他image动作，fs release未发送。

被动capture唯一reader，当前身份验证tty授单节点主机ACL后返回disconnected，console.log0字节，
原capture.json完整保存empty SHA256及host_tty_restore_error(EIO)，没有未捕获termios traceback。
USB events保存2219字节，只覆盖打开前的add/bind；读期断开事件覆盖不完整，不能推定重启根因。
未取得实际#168RAM-copy/mode-type/label/second-stage/vendor/loader证据；不能凭0字节判fix不生效。
用户“会重启”作为实际失败，停止试验，latest-normal-runtime.json明确user-observed failure/rollback pending。
原#164boot/vendor_boot两张硬编码hash已复核；现无FASTBOOT/可信shell且当前串口ACL已随节点丢失，
未再刷、无无身份reboot/提权。请求用户手动FASTBOOT后再严格身份核对只恢复原#164。

## 54. 2026-11-20 14:29–14:38：#168失败后恢复原#164，重开只读采集/Enforcing与同boot ID观察

用户手动FASTBOOT回复好了，重新核对2e5e4cfd/liuqin/a/unlocked yes/is-userspace no及
boot_a0xC000000/vendor_boot_a0x6000000，原#164硬编码hash匹配，只恢复两张并普通reboot。
latest-rollback.json/rollback-stable164-after168-20261120-142947.log记录全部OKAY；
无BCB/metadata/userdata/slot/其他image/policy/enforcement或fs release动作。
恢复对仍boot70bfcd38fdd6a3289d2d15e5b7e05663de38e686238ae155255090c477ac96cd、
vendor_boot995f80c94d7ebbabfb3b3b5eff7480f608f1435b17a99880c72d0303d3f89db7。

恢复时原capture因新ttyACL失效console_open_failed，仅读者无发送，不把errno13当开机失败。
中断后预检确认镜像已恢复、原reader已结束、目标ttyidentity仍正确，未再刷或重复reboot。
仅给当前身份核对单tty授临时主机ACL，另建新的被动resume capture，不覆写失败读者的报告。
rollback164-resume-console-20261120-143503实际368138字节，SHA256
fd72072842d477803c109efd92562b715c55fd6d6095bc52adc46aee7f9773af，0发送，60秒窗口
capture_timeout、无open_error，日志#164/26.840sEnforcing/26.958ssecond-stage，旧USB queuework
WARN仍在。capture_timeout只说明窗口结束，WARN不单独当reboot定因。

reader结束后仅固定stability两轮，身份liuqin/_a/#164/UID2000/shell/Enforcing，boot ID
8a2e4fb3-bf7d-42fd-a274-19ccee8d9749，uptime420.25->500.51秒，80.26秒观察段无重启。
每轮1131显式发送字节都是只读query，无提权/属性/mount/服务/分区命令；
session SHA256138af986c061fc3c96e0f03c75df2c356cb5df6a7b3a4460f855c4b5fdec042b及
d9dd191586c978e3ac8f664c86209d92d4c83370cb396b8d3d7078b4b8f99557，结果
rollback164-stability-result.json。pstore拒读不为空目录，原loader仍旧5.10 mdt_loader/sysstats
Exec format error，未见vold/zygote/system_server，正常Android和长期稳定不宣称成功。

先保存latest-normal-runtime.before-rollback.json再更新原#168失败报告的回滚状态；
pretrial镜像/源/358tests/hash和0字节#168采集保持原样，不把恢复#164的正文借给#168。
当前保持原#164，本轮不再刷下一包/重启/放行fs，#168单一重启原因及fix运行结果仍未知；
下一次诊断需先有可靠、有界早期日志方案与明确试验决定，不能因没日志重复盲刷。

## 55. 2026-11-20 15:03–15:07：有界分段采集器29/387测试及当前#164只读验证，换模型交接

保持原#164，不再flash/reboot/放行fs，先改主机采集缺口：#168枚举后等待ACL窗口和旧reader
首次断开即退出、读tty时未继续USB事件。新tools/liuqin/capture_usb_console_series.py只读open，
每次核对serial/port/descriptor及USB/node代际，拒已知reader/已开tty并加会话锁，分段hash/fsync。
poll观察HUP/ERR，VMIN0无data不单独当disconnect；新合法代际重连分console-NN，旧hungup代际不反复open。
总wait/read-window/bytes/segments及event/tail处理都有界，USB重连不等于kernel reboot，loss保留。
不改udev/ACL、不提供密码或任意设备命令，明确授权的sudo捕获仅为未来新node读取方案，未实机演练。

29专项synthetic tests通过、完整387tests通过。dist/diagnostics-usb-console-series-20261120保存
冻结工具/测试、unit-tests.log/full-tests.log及当前164被动实测。30.207秒、1段122字节，SHA256
7c265dce0945f7b451e8f32467a8b1102e6d1fc966ce993a3b544bcbe6773373，仅2003s附近CDC setup两行，
不是boot early log，更不是失败#168正文；host UID1000/current ACL、无open error，无explicit tty发送。
前后固定只读query同#164/liuqin/_a/UID2000/shell/Enforcing，boot ID仍8a2e4fb3-bf7d-42fd-a274-19ccee8d9749，
uptime1954.74->2154.80秒，200.06秒间隔未观察重启，不保证长期稳定或normal framework成功。
validation-summary.json明确host+current164有限范围，真实重枚举和root新节点捕获仅合成/计划，不声称已证明。

用户询问手动日志，明确同tty单reader；助手运行时不可cat/minicom/screen抢读，可看已写主机文件。
未来先启动唯一有界sudo reader确认reader_ready，再经新试验决定/身份/hash核对，只执行两分区边界。
当前没有为补日志复刷#168或创建#169，pstore拒读仍不当空目录，unknown故障不猜测改policy。

用户要求换模型，仅写PROMPT_LIUQIN_NEXT_MODEL_20261120.md及HANDOFF_LIUQIN_20261120.md，
15:07主机预检USB6-1/ttyACM0/0525:a4a7/serial正确、当前ACL rw、无reader/fd，原#164pair hash仍匹配。
交接不含凭据，未再打开设备或发送命令。历史#166/167/168失败/回滚/冻结source/测试保留，
当前#164不动；接任必须先读交接并重核现场，不因换模型放宽刷写/数据/fs/ABI边界。

## 56. 2026-11-20 23:12：回滚后恢复窄范围存储加密适配，#169 host候选已核验未刷

用户重新要求继续适配，仍保留data加密。本轮只做源码/主机测试/构建/打包，未执行设备写入或重启。
此前ufscap组合虽然能输出串口，但vold触发dm-default-key清理NULL崩溃，不能称正常启动版本。

实际修正3点：dm-default-key用`key_started`标记成功start，失败构造仅释放实际取得的设备，
不再调用尚未初始化的blk-crypto fallback；ICE resource仅对qcom,ufshc兼容`ufs_ice`，
取/放共享判断防止unacquired platform-device put；ufs-qcom传播QTI crypto初始化errno。
不额外改ICE时钟/HWKM模式/SCM，不伪造crypto支持或module-ready；USB同步flush保留。

打包工具补root/type/nlink源检查和manifest输出一致性；fs停点默认关闭，`--release-fs-guard`
为显式opt-in，本包没有使用。保留原generic init/debug ramdisk/DTB/AVB资源/加密参数，
fstab保护视图仅移除旧有3个formattable token。native ASan/UBSan覆盖错误清理/ICE引用/UFS cap，
全套411测试通过；不把没有F2FS日志误当挂载成功，也不把Keymaster分区完好当HAL可用。

全新O=/tmp/opencode/liuqin-encrypted-adapt-out-20261120，Android clang-r510928，make -j16 Image modules，
#169内核+370驱动+preserve重新编译。config c1726fb8…和Module.symvers 72b89adc…与#168逐字节一致，
370驱动22275导入CRC/layout/vermagic/0缺失依赖通过。未添加未审计QSEECom port或graphics/pstore模块。
一次20:30完成的临时构建因主机重启丢失（/tmp为tmpfs），随后恢复构建；日志和最终产物全部保存dist。

候选`dist/bringup-normal-encrypted-adapt-20261120/`：
- boot.img 54308864 B SHA256 `616d51bddae4086be79635ad1cc17c2b8205f326e3bdef249df35c6dfdcf41bf`；
- vendor_boot.selfdt.img 18046976 B SHA256 `4f8510b2073be33db3239ab3a97f9034f2ce24e55bc7c387a4315f85a39f5622`。

独立解包核对371条first-stage load无重复/378文件manifest/raw CPIO trailer与非模块原记录/
USB serial cmdline/boot init_rc参数/fs闸关闭/原boot ramdisk与DTB均通过。仅证明host候选一致性，
**未实机验证ICE profile/密钥编程、QSEECom、Keymaster、ADB、data或framework**。
本轮不刷；下一试验仍需预启动单reader确认ready、完整现场identity/slot a/unlocked/容量/hash，
只写匹配的boot_a+vendor_boot_a，不因恢复工作重新擦misc/metadata/userdata或从shellrelease。

## 57. 2026-11-21 00:36：#169失效后录像/源码收窄，#170成对checkpoint诊断包未刷

用户“查”授权离线检查；没有新设备动作。#169用户无串口/重启、root reader0字节/no_console是实机失败，
不能被host tests覆盖。原#164救援此前为先读录像暂缓，未刷。录像最后读到eUSB2步骤1–9和DWC3 hs/ss PHY/
step6成功，最终显示停在19.914024s UFS optional max-current日志；此代码return0，真实reset机制未知。

完整`source-review/REPORT.md`核查确认：UFS enable consumer clocks先于variant/ICE；profile激活之后
boot初始clear-slot会调用SCM，noretry不限制WAITQ等待；旧availability0x03/0x04不证明新版0x05/0x06。
5.10 liuqin HWKM配置不能由legacy reg别名代替，需完整资源/transport key/slot/firmware适配，未猜着改。
ELF代码段/relocation对比仅qcom_ice/ufs-qcom模块改变，但不当唯一root cause。

新增default-off/runtime只读probe_trace参数覆盖platform regulator→HBA clocks/power→variant PHY/
interconnect→ICE firmware/version→profile→初始clear-slot的entry/return。整数真实errno、bool实际supported，
void不冒充成功；没有改硬件流程、删flush/清槽、关watchdog、伪造ready或去掉加密。
native ASan/UBSanlogged/unlogged对照及CCAP mock布局纠正，417tests全绿。

全新#170 O=/tmp/opencode/liuqin-ufs-probe-trace-out-20261121，clang-r510928，make-j16 Image modules；
config c1726fb8…/symvers72b89adf…与baseline一致，371模块/370驱动22278imports CRC全匹配/0缺依赖，
所有417测试及独立解包/manifest/trace参数/fs闸关闭/原DTB/init/加密参数核验通过。
`dist/bringup-normal-ufs-probe-trace-20261121/`：boot `fdccbe16…`、vendor_boot `941f1c5a…`。
本包未刷，是定位包不是修复宣告；下一轮须新决定、单reader先ready、identity/slot a/容量/hash后成对刷，
无misc/data/keys操作或slot切换。所有日志/源snapshot/镜像在持久dist目录，不只依赖tmpfs。

## 58. 2026-11-21 09:48：HWKM受校验双MMIO及失败传播修正，#171受控试验已刷待采集

用户“继续”先做host适配，不推断刷写授权；离线ASan/UBSan直接跑production C，初始16case复现8处
source错误（非8个实机崩溃）：wrongkey/noop-success、selector不匹配、未初始化HWKM编程、BIST静默raw
降级、挂起ready残留、恢复错误ready/clock残留、rawwhilehwkm、V1cleanup覆盖programerrno。
新增测试和双映射/invalidslots/unit/keylen/TMErecv/SCMpredicate/UFSenable-resume propagation共459test绿。

ICE新增私有allocation wrapper保留exported qcom_ice原布局/API；legacy两资源分别ioremap，modern合并
mapping需足够覆盖，不将0x8000旧映射算术外扩。HWKM资源short/reversed/misaligned/overlap拒绝。
legacy_ufs_hwkm默认off/只读0400/限定qcom,ufshc ufs_ice，#171显式=0，不强改DT或投时钟。
HWKM BIST失败返回EIO不降级liveprofile，挂起/初始化/恢复ready严格失效；rawwhilehwkm拒绝；
slot/program/evict边界与已有slottranslation一致；UFS向上传ICE错误；QTIconfig需要SCM0x05/06/07真实
availability。WAITQ不猜timeout、不全局skipstartup清槽、不丢keys、不导入旧模块。

`dist/host-ice-hwkm-review-20261121/REPORT.md`及source/ref/provenance/testbefore存档，参考liuqin5.10、
cupid6.6和mainline6.17；主线wrapped有效起点固件/slot与本机不同，不偷换generate/prepare契约。
没有建立marble6.6参考，不从设备名猜SM8550接口。#169画面停住/重启真因仍未知。

全新O=/tmp/opencode/liuqin-ice-hwkm-safe-out-20261121，clang-r510928，make-j16 Image modules，#171
config c1726fb8…与symvers72b89adf…仍baseline逐字节一致，370驱动22280CRC/371模块/378manifest/
依赖0缺失/独立直接解析images和archive内容/459tests通过；原DTB/generic init/加密选项/fsclosed未变。
`dist/bringup-normal-ice-hwkm-safe-20261121/`：boot54308864B `b801d9c50dcdcbab5d945b79413187d156a01fd8c71d5bc2b840666170cd12f0`，
vendor_boot18051072B `a84f43cf615ddc51989eaec0a09dfc10ba40e138784d05430f630fbac2731fca`。

用户随后明确“直接刷入就行”，09:48只成对刷boot_a+vendor_boot_a全部OKAY，普通reboot。预root唯一
reader09:46:32 ready后核euid0/serial/port6-1/PID360254/hash，现场FASTBOOT/liuqin/2e5e4cfd/a/unlocked
yes/is-userspace no/容量匹配，postflash槽a。retry-count:a=1只是读取，未切槽或修改metadata。
未擦misc/metadata/userdata/keys或write任何其他partition；fs闸关闭，不由写入成功宣称启动成功。
证据`dist/trial171-ice-hwkm-safe-20261121-094622/`；有界readerwait300+capture240/max2进行中。
#170原定位对hash未改未刷；#164救援只核hash未刷。等待真实日志，不轮询/第二reader/盲复刷。

### #171实机结果更新：2026-11-21 09:52（失败，不被host核验覆盖）

root reader09:51:32正常到期no_console/0bytes/0segments/0open_errors，USB6-1过滤events为空；
wait300包含预刷setup，普通reboot09:48:11至到期约201.7s，capture240未开始。
09:52:08只读确认2e5e4cfd/liuqin/bootloader FASTBOOT/slot a/unlocked yes，USB18d1:d00d在7-1。
retry-count:a刷前1→postcheck4、unbootable=no仅记录，不由此解释复位机制或重复启动次数。
没有kernel checkpoint/panic/oops/watchdog，无证据定为ICE/SCM/PMIC或bootloader问题。

`trial171.../REPORT.md`/runtime-result.json/post-capture-device-status.json及原flash/capture冻结，
bundle runtime-status已改failed_trial_no_console_fastboot。设备仍#171，HWKM=0、fsclosed；
没有重复刷写、追加reboot/reader或自动救援。建议明确决定后仅恢复#164已核匹配诊断救援对，
不能因采集失败绕过ready/identity/hash、修改slotmetadata或擦misc/metadata/data/keys。

### #171照片更新：内核运行/ICE与cap返回已确认，末帧后立即重启

用户提供中途与末帧两张照片，明确末帧后就重启。已存trial171/photo-analysis/原图/hash/crop及REPORT。
中途可读#171，PMIC SID5/0x104/0x3 DONE+FAILURE→WARN/EIO与#164基线一致，后续继续到约21.06s；
不能把中间WARN栈当末次panic。末帧各regulator/clock/power/variant PHY/interconnect返回0，SCMquery
supported1，ICE v3.2.1、use_hwkm0/handle_clks0、ice返回0，最后UFS `return crypto-capabilities errno=0`，
同时USB child `Adding to iommu group10`。因此kernel入口已确认，串口0bytes不是没有kernel。

这是最后显示进度，不是复位PC/精确复位时间；按用户观察立即重启，不假定长期SCM等待。
增强predicate已查新旧命令，但keyprogram/clear未证明；HWKMmapping在use0时直接跳过；capskip也返回0，
不能据errno0说profile已建。未见variant ready/initialclear入口。下一定位窗是UFS cap之后testbus/sysfs/
thermal/cluster/QoS/IPC/minidump与并发USB DMA/IOMMU→coreprobe，不贸然删这些步骤或强启HWKM。
照片分析/服务器重启接续未执行设备命令或重复构建/刷写，原/tmp输出清空但dist镜像与证据保留。

## 59. 2026-11-21 14:11:58：#173 post-cap/USB成对定位包host核验完成，未刷

#171末帧约21.06s已读到ICE获取及crypto-capabilities返回，用户说明随后立即重启。真实复位机制未知；
此次只补尚未覆盖的UFS variant尾部testbus/sysfs/thermal/cluster/QoS/IPC/minidump与USB DMA/binding/core
成对entry/return，不重复#171刷写，不盲改清槽/时钟/看门狗/HWKM或data加密。

首次#172全量compile完成但完整Module.symvers闸拒包：dd.c 6个export CRC变化；保存log/snapshot/
rejected.symvers且未打包/未刷。actual clang/genksyms类型对照确认诊断header引of.h完整化device_node，
property.h替换仍完整化dev_dma_attr。最终matcher移至原本包含固件类型的platform.c作私有函数，
dd不引新固件头，不加export，不掩类型或压CRC。#173全量symvers逐字节恢复baseline后才打包。

`dist/bringup-normal-postcap-usb-trace-crc-safe-20261121/` 新O=、clang-r510928、make-j16，UTS#173
14:09:32；468tests、370驱动22280importsCRC/layout/vermagic/0缺依赖、371load及378manifest通过。
独立直接解析boot/vendorheaders、CPIO和payload；actual vmlinux __param确认5个trace开关0400，与cmdline匹配。
baseline config/symvers、原DTB/generic init/加密参数均未改，HWKM0/fsclosed；#170/#171原pairhash保持。
4个冻结built function剥离explicit trace后非日志语句与pretrace fingerprint一致，只证明source/controlflow
一致，不宣称hardware/timing等价。完整证据见本包independent-verification与host-postcap-usb-trace-review。

未刷产物：boot.img54312960B SHA256 `679ed1d6d2d3cad1c14847b8e0967513dca88c0378b74e2dda7599ac489de4a4`；
vendor_boot.selfdt.img18055168B SHA256 `68b360a6f413f89cf19ede55fd70c5526154b451d416cdc291da51fb3edc7e18`。
本轮无设备命令/reboot/reader/回滚或分区操作；最后live09:52FASTBOOT/slot a为历史状态，#171失败镜像仍
是最后写入包。下一试验须新的明确授权，唯一rootreader先ready、现场identity/hash/容量/slot a后只成对刷
boot_a/vendor_boot_a。无自动#164救援、切槽、misc/data/keys操作或fsrelease。

### #173受控试验更新：2026-11-21 14:27:33，写入成功，启动结果待采集

用户“刷入”明确授权后，先冻结新reader并预sudo唯一reader确认reader_ready/euid0/2e5e4cfd/USB6-1/PID208306/
sourcehash/单例锁；wait300/capture240/max2/outer570。现场bootloaderFASTBOOT/liuqin/serial/slot a/unlocked/
unbootable no/batteryok/hash/容量匹配，14:27:33只成对刷boot_a+vendor_boot_a两次OKAY，再核槽a普通reboot。
retry-count:a=3只是读，不改slotmetadata，不写misc/metadata/userdata/keys/其他partition；HWKM0/fsclosed。
证据`dist/trial173-postcap-usb-trace-20261121-142545/`，boot679ed1d6…/vendor_boot68b360a6…，
运行结果pending；host468tests/CRC/OKAY写入不当启动或ICE成功。reader已预刷约91s，不误称300s postboot；
完成自动通知，不能轮询/新增reader/盲复刷。#164救援只重核hash未刷，无自动回滚。

### #173实际结果与新授权：两段同一首次ICE eviction缺返回（2026-11-21 14:36）

reader正常segmentlimit，510896B/2段/0openerrors，原logs/hash全部保留trial173。两段均从kernel0s/#173
推进USB配置/UFS variant+hba ready，实测cap1/slots64/wrapped type2/use_hwkm0；最后initialreset返回，
initialcryptoclear进入、slot0hold返回、`enter clear-slot-scm=0`，无返回。kernel末time23.934599/25.101015s。
无hba-enable/secondstage/data，未捕最终panic/WD，最窄证据边界是qcom_ice_evict_key(0)缺返回，不由此推断
rawSMC是否进入或WAITQ断定死锁。用户停屏重启实测使#173failed，host与readerexit0不抵消。

用户随后手动进入fb并授权“待会直接测”新候选；14:34:26只读确认2e5e4cfd/liuqin/a/unlocked/bootloader
fastboot、不unbootable，retry-count7只读。rootreader已结束，无第二reader或代用户重复reboot/flash。

新#174候选显式选择legacy_ufs_hwkm=1，已有双资源/长度/重叠/versionchecks与donor HWKM preinit契约，
初始clearloop保留，但已选HWKM在真正init前由resetguard负责，postinitrealclear仍SMC/真实errno。
核心HCE PRE/POST与qcompowerup errors传播，不能PHY/ICE失败却pretendsuccess；nativeASan/UBSan验证。
479全测试绿，新O=/tmp/opencode/clang-r510928/make-j16首次构建中，产物在
`dist/bringup-normal-legacy-ufs-hwkm-20261121/`，完成后独立校验再按新授权受控双分区试验。
fsclosed/原keys与DTB/init不动，不禁WD/formatdata/伪造modulesready，不混旧5.10模块。

## 60. 2026-11-21 14:59:48：#174 legacyUFS HWKM及HCE错误传播host核验后受控刷入，采集pending

针对两段#173真实initialslot0ICEeviction缺返回，显式选择legacy_ufs_hwkm=1及已有受校验双MMIO路径，
保留原HWKM preinit resetkeytable契约，真正postinitclear仍SCM/error，保留initialclearloop；不取消加密或关WD。
核心HCE PRE/POST errors向上传递，qcompowerup失败先停止lane/ICE；新pairedICE/BIST/mode/register日志。
外层清槽日志改clear-slot-ice以免guard路径误称SMC，实际SCM内部entryreturn明确。不读/打印rawkeys。

479tests/371modules/22280driverCRC/layout/vermagic/0missingdeps/378manifest通过，独立直接解析img/CPIO/
actualparams/HWKMoption1、baselineconfig/symvers/原DTB/init/encryption保持。新O=/tmp/opencode、make-j16
clang-r510928，源/log/module/img全存dist/bringup-normal-legacy-ufs-hwkm-20261121；原failed#173/#164hash未改。
boot54312960B SHA `a36038fa25adf1045a3b1c48c4ca3484dad011a427c9f1f85507114b8c58a848`；
vendor_boot18055168B SHA `065b6012c2d3a2eafb3ddad25815bf084eba7de35da5a16e33bdf511130b5ae8`。

按用户手动入fb后“待会直接测”授权，新预唯一rootreader14:58:40ready，PID312734/euid0/serial6-1sourcehash/
lock现场核，fastboot2e5e4cfd/liuqin/a/unlocked/bootloader/battery/容量/hash一致。14:59:46-48只成对刷
boot_a+vendor_boot_a双OKAY、postslot a普通reboot。retry-count:a=7只是读，没有setactive/marksuccess/slotmeta。
未动其他partition/misc/metadata/userdata/keys/fs闸。trial174-legacy-ufs-hwkm-20261121-145822存完整证据，
运行pending，不从HWKMoption或OKAY宣称init/data成功。有界readerwait300/capture240/max2进行中；
无第二reader/轮询/追加shellquery/自动#164恢复，结束后再分析实际initclear及BIST/HCE返回。

### #174实机阶段结果：早期UFS/HWKM通过，fsclosed，Keymaster/逻辑分区加载待审（15:10）

reader单段418148B/4674lines/SHA `60a44684e72b698b83f9a8ccf1e3afde06b3a5de0d18cc9a1e5d574d68e2b480`，
USBgen7/无hangup/0openerrors，240s正常到期，日志同#174到kernel265.355589s；该观测窗未见重启，不宣称长期稳定。
64slots均返回0是选定HWKM preinit resetkeytable契约，不是64次SCMclear；initialclear26.982s返回。
实际HWKM BIST0x287匹配、registerinit/ICEstate use1/init1/version2、ICE/HCE PRE+POST/hbaenable均返回0，
随后UFSLUN/SCSI/partition枚举、33.143s secondstageinit。#173首槽窄阻塞在此运行中不再观测。

35.103911s到达INTENTIONAL fs安全停点，未release/gatepassed/F2FS，data仍未挂载解密。Keymaster39.09s起
interface not found，另有system_ext_a/product_a DM_DEV_STATUS失败及propertyfiles缺失；不能由notfound直接
断言QSEECom失败。正常imports/mount路径仍未完成，boot-hal反复退出，需先审loadedinstalledinit/分区链。
真实transportkey/contentskeyprogram、postinitSCMclear、deriveSWsecret、Keymaster/data/Android均未验证。

结果与原loghash/numberedexcerpt保存trial174/log-analysis和runtime-result，bundle状态early_storage_hwkm_init_
passed_fs_guard_closed。未复刷/新reader/新reboot/回滚/切槽/动keys，此日志review只做host读写报告。
原“待会直接测”已完成#174配对试验，不授权fsrelease或新partitionoperations；后续需新决定并保留加密。

## 61. 2026-11-21继续离线：#174恢复userland来源问题；#174B只读诊断host通过，未刷

新审raw并纠正上一节secondstage解释：#174log3646/3648 logd=/system/bin/logd onrootfs，3693/3694
hwservicemanager=recoverydomain/permissive；runtimeinitrd82576KiB，正常#16418692KiB。直接解析兩pair，
genericbootramdisk/init/firststagefstab/DTB全同，vendorcompressed只多136655B，不解释额外63884KiB。
两img没有recoveryexe、vendor只1个PLATFORMfragment：恢复资源可能由bootloader带入，但实际mode/BCB/
runtimeinitSHA及确切选择原因未知，未读取现场；不推定“清misc就好”。UFS/HWKM/BISTearlymilestone保留。

exactgenericinit普通LLVM+embeddedsymbols确认IsRecoveryMode=access(/system/bin/recovery,F_OK)，true→
normalfirststagemount跳过、ReadDefaultFstab选recoveryfstab；后续AVB可查询DMnames。ENXIO只缺matchingliveDM，
不立super损坏/crypto根因，不改原fstab/AVB。recoveryKeymasterrc没有interface、等待real listeners，不能用于
installedvendorinventory或拿version4.1/4.0直接下错。QSEECom6.6driver缺口仍在，旧shortcutport未恢复/未混bin。

新增preservemodule固定只读init/config VFS观察/有限8MiBhash/sb/mode/size/exeinode，firststage与policy-stage
分别命名，后者非secondstageexecproof；不readkeys/block/改creds/状态/挂分区/放fs。新offlineaudit和boot_route
console固定只读profile（**未执行**）准备下轮来源取证；用户态缺logs受706linesratelimit，不当absence。

`dist/bringup-normal-boot-route-observer-20261121/` #174B仍UTS#174，同精确Image/boot，复制原O到新O仅
clang-r510928/make-j16 M=编小module，无全kernel重建或覆盖原out/dist。512tests/370modulebytes22280driverCRC/
新module47imports/layout/vermagic/378manifest/371load/DTB/init/bootconfig/cmdline/fstab/fsclosed全核验。
boot54312960B SHA `a36038fa25adf1045a3b1c48c4ca3484dad011a427c9f1f85507114b8c58a848`（与#174同）；
vendor_boot18059264B SHA `3a4e9edfc14b69dfc520d60870a67fcb73cac7cda4d410fb8441f3661dac533b`。
onlyCPIOrecordchanged preserve.ko，其余401记录同；新diagnostic不改变mode，尚未刷/运行。

证据和scope详见dist/host-boot-chain-review-20261121/REPORT.md（REAportable身份notes导出、native引擎未配置，
LLVM独立静态非REAdecompile）。优先经用户选择在已有#174shell只读hash/exe/mountinfo，不需reboot；否则
新授权paired#174B+预单reader/fsclosed。此次“继续”只host工作，无newdevicecmd/reader/flash/reboot/fsrelease/
misc/metadata/data/keys/切槽，最后装机仍原#174。新trial/fs放行须新明确选择。

### 独立只读现场选择完成：USB身份过，但无shellprompt（15:59）

用户明确选只读现场后singleUSB6-1/serial0525:a4a7/ttyinode/无holder+双lock核对，只送Ctrl-U+newline2B；
8s无prompt停止，未发identity/profile，runtimeexe/hash/mountinfo/BCB仍未知，未伪造shell#174身份。
接收974388B/9526lines/SHA `b1af5932b471917ba5fb3ad5d953974375d380727fd6066ae65b0ab39ceedc23`，
kernel296..3477s队列backlog、pid275keymaster重试，noheader/prompt，不当53min新连续host观察/bootproof。
资料见host-boot-chain-review/readonly-route-20261121-155711/REPORT.md。reader正常退出，无第二reader/retry/
reboot/flash/fsrelease/keys/slotactions。#174B仍未刷，后续pairedtrial需用户新授权/手动fb，fsclosed。

### #174B新授权实机试验：16:12配对写入OK，slot a普通reboot，来源观察采集pending

用户“刷入”明确新授权后，重新hashcandidate/validator/source并读uniqueFASTBOOT。livebootloaderSS7-1/5000，
Linuxsysfs reciprocalpeer HS6-1/location0x8000000b证实同physicalport；sole reader选USB2serial6-1，
每open仍严格serial2e5e4cfd/0525:a4a7/nodegeneration。避免fastboot口直接沿用7-1漏capture。

reader16:10:46ready/euid0/PID321717，hash/singlelock/readyliveness在每write/reboot前核验；现场productliuqin/
serial/slot a/unlocked/isuserspaceno/unbootableno/batteryok/容量/hash一致。16:12:03-04只flashboot_a+vendor_boot_a，
双Sending/WritingOKAY，postslot a ordinaryreboot16:12:04return16:12:05。retrycount7只读，未setactive/slotmeta。
fsclosed/nootherpartition/misc/metadata/userdata/keys/救援，新授权不覆盖fsrelease或replay。

exactpairboota36038fa…/vendor3a4e9edf…；samekernel#174，要actualrouteobservermarkers区分#174B，
host512tests/CRC不是runtimeproof。证据trial174b-boot-route-observer-20261121-160922/plan/readerpreflight/
portpeer/intent/flashlog/result/capture。wait300/capture240/max2（outer570），arm到reboot用约78s；pending，
自动完成通知，不新reader/轮询/发shellquery/reboot/自动回滚，随后审actualinit/hash/presence/exe_match。

## 62. #174B实机：generic first-stage到installed EROFS init真实inode/hash证明，fsclosed/QSEECom链待移植

完成单段446517B/5651lines/SHA `85571e395c34028d6ca4e9bfd76a650d51e31d415331bdac8c106560bd0ea445`，
USBgen8/240sactivecapture到期/nohangup/0openerrors/0ttywrites。同#174kernel加actualobserver，末225.988s
qseecomd新start，窗口未见restart/finalpanic；日志末time不是capturedeadline，不凭静默判kernelhang。

runtime来源：firststage /init RAMFS/exe_match1/SHAa4400f3d…原generic，recovery/recfstabENOENT；
policy-stage PID1/system/bin/init EROFS/exe_match1/2888936B/SHA
`9bb24ead728c13c50a5c734e6b3f951c83c7a81d86e2f973b1a1bd4fa9cab020`与已取得installedsource逐byte同，
该activeexecutable已证不是REC。system_ext/vendorinitdirs EROFS存在、productAPEX可读，runtimeinitrd18828KiB。
32.351sEnforcing1/32.452ssecondstage/44APEXscan5bootstrap，旧system_ext/productDMerrors未见（mi_product新查另记）。
原offlineauditroute=unresolved只因依赖限流__mount文本；actualhash/inodematch独立强证据保留不修改frozenparser。
旧#174RECobservations仍正确，恢复选择ABL/BCB原因未读取/未改变，不能把observer说成forceboot修复。

64initialslotreturn0/HWKMresetguard/BIST0x287/ICEHCEUFSlun成功继续确认；realtransport/wrappedkeyprogram/
postinitSCMclear/derive/data未测。44.9355sintentionalonfs安全等待，未release/gatepassed/F2FS，不当完整Android。

**安全边界更正**：29.375-29.406s原firststage sda17 R/W mount/EXT4journalrecovery，历史device mounts=
/metadata（当前namedmountinfo未取）。早于onfs闸，因此closed不是globalpersistentzero-write屏障。
agent只直接flash两img，无format/删除keys/直接metadata或userdatawrite命令；不据此承诺metadata所有byte不变。
flash-result untouched字段只是fastbootwriter范围，runtimecaveat现已明确；后续fs/boot风险须据此向用户说明。

vendor.qseecomd真实被normalinit启动，104.971/165.331/225.762s exit255+restart，不是SCMerrno和唯一rootcause；
stagednoqseecomuserspacedriver是实际gap，IPCbridge不可代替。Keymaster旧notfound0条不是注册成功，HAL状态未知。
vold输出mi_product_a2次ENXIO，20次10unique6.6mods重复EEXIST不是全量storm，readyproperty/loaderexit未readback。
下一host审realQSEECom6.6ABI/lifecycle/installedrcVINTF/listener/firmware，不用recoveryrc冒充installedinventory，
不装old5.10binary、不假HAL或fallback去加密。原pair#174B不动，新flash/reboot/fsrelease分别需新明确授权。

原capture/hash、results/excerpts全存trial174b-boot-route-observer-20261121-160922/log-analysis和runtime-result。
本分析只host写reports，noadditionaldevicequery/reader/reboot/flash/fsrelease。源码仍未commit/push。

### 用户纠正与下一阶段

用户“继续，之前进rec是我手动进的”明确前恢复路径为用户主动选择，不是未知ABL/BCB故障；
前#174REC观测不变但其原因不再unknown。停止模式/bootloader分支，不清misc或forceboot。
当前#174B正常来源已证，下一host真正QSEECom6.6 ABI/DMA/lifecycle与Keymaster链；fs仍closed，
不由“继续”推新刷/reboot/reader/fsrelease，不改加密或删keys。
