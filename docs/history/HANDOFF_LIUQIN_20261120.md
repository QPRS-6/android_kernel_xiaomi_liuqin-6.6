# liuqin 6.6 → Android 接任交接

**交接时间：2026-11-20 15:07（CST）。**
本文件整合当前状态；历史checkpoint、各目录pretrial文件和早期刷机示例只作历史参考。
不包含任何密码/令牌。用户要求换模型，本轮到此停止设备工作，没有后台采集/查询读者。

## 1. 先记住结论

- 设备已在14:29恢复**原#164正常启动诊断镜像对**，不是stock成品，不是recovery。
- #166/#167/#168用户均实测报告重启，均已撤下。**不得把失败包重新当作硬件验证通过的包。**
- #168 host核验及358tests通过，但启动采集0字节；不能确定其失败位置或类型位修正的实际效果。
- 新分段主机采集器已29专项/387全套测试通过，在现有#164上读到了122字节。
  它解决了一部分采集设计缺口，**没有捕获#168故障，也没有实机验证重枚举采集**。
- 下一步先可靠采集早期失败证据，再设计窄修正/下一受控试验。**现在不再刷、重启、擦除或放行fs。**

## 2. 路径、源码和构建约束

- 外层工作区：`/home/zrx/文档/kernel`（外层不是Git仓库）。
- 内核仓库：`/home/zrx/文档/kernel/android_kernel_xiaomi_liuqin-6.6`。
- HEAD：`c2236524dd3045d1c055b1ab6f7a22cce72ca963`；修改**未提交、未推送**。
- 检查适用AGENTS.md；本轮扫描内核树未找到，不代表未来没有新增指令。
- 必须`make -j16` / `JOBS=16`，独立O=和工作目录优先放`/tmp/opencode`。
- 工具链：`../toolchains/clang-r510928/bin`、`../toolchains/local/bin`，ARCH=arm64、LLVM=1。
- 原`out/`、用户tracked `dist/Image`/`dist/kernel.config`、所有历史构建、用户vendor-camera
  和其他dirty changes保留；不得reset、revert、clean或覆盖不是自己创建的工作。
- 模块仓库：`../android_kernel_xiaomi_sm8450-modules-6.6/`；vendor display迁移有未提交代码，
  虽能构建但未硬件probe，不入当前诊断镜像。
- 5.10真实donor：`../liuqin-5.10-oss/`；stock镜像：`../incoming/liuqin/`。

## 3. 设备和刷写红线

唯一设备：serial **`2e5e4cfd`**、product **`liuqin`**、slot **a**。

- 镜像写入仅成对`boot_a` / `vendor_boot_a`，每次重核serial/product/current-slot/unlocked/
  bootloader模式/容量/hash；永不切槽，不刷DTBO/vbmeta/vendor_dlkm或槽b。
- 最近容量：boot_a `0xC000000`，vendor_boot_a `0x6000000`，需现场重核，不硬当永远相同。
- `pack-liuqin.sh` / `pack.log`尾部仍打印通用四分区命令，**绝不是当前授权操作方案**。
- 历史用户曾授权临时调试ADB和清misc/metadata/userdata；实际代理未擦metadata/userdata。
  当前不进行任何数据/keys操作，不以“曾授权”盲擦或解释启动失败。
- 已实施的BCB清理是早先受控操作：备份32768字节，仅写0..2047、fsync、确认其余snapshot不变。
  本轮不重复BCB操作；任何未来操作仍须明确决定及同样保护。
- 原generic `/init`、20条原boot记录、25条debug记录、真实匹配system_ext userdebug CIL、
  stock first-stage fstab/AVB公钥/DTB/DTBO/bootconfig/加密选项保留。fstab仅去3个formattable token。
- 不加载安装的5.10模块，不绕过ABI/CRC/vermagic。旧模块magic为`5.10.160-gki-gd28eeb36ae86`。
- 不手工设置`vendor.all.modules.ready=1`；原producer输出也不等于所有module probe成功。
- 交接wrapper的`on fs`等`sys.liuqin.fs_guard_release=1`仍保留；没有真正PID1/default namespace
  受保护fstab和只读6.6模块视图证据，**绝不release**。从shell强放行不允许。
- 白条关闭，`liuqin_replug`模拟重插线worker删除。排除pstore_blk/pstore_zone（配置目标dtbo_b），
  未验证display/MMRM/KGSL不入包。不关watchdog、不fabricate RPMh completion。

### 原 #164 精确回滚对

目录：`dist/bringup-normal-usb-console-20261119/`。

| 对应分区 | 文件 | 字节数 | SHA256 |
| --- | --- | ---: | --- |
| boot_a | boot.img | 54308864 | `70bfcd38fdd6a3289d2d15e5b7e05663de38e686238ae155255090c477ac96cd` |
| vendor_boot_a | vendor_boot.selfdt.img | 17920000 | `995f80c94d7ebbabfb3b3b5eff7480f608f1435b17a99880c72d0303d3f89db7` |

已于15:07再次在主机核对hash；此时没有再次flash或reboot。

## 4. 最新已验证运行状态（不要当长期保证）

- Kernel：`6.6.144-4k+ #164 SMP PREEMPT Thu Nov 19 21:32:27 CST 2026`。
- USB端口`6-1`、CDC ACM `0525:a4a7`、`/dev/ttyACM0`，交接时主机ACL读写可用。
  USB node会重建，旧ACL不跨重启。15:07主机预检没有active reader或open tty fd。
- UID2000，`u:r:shell:s0`，Enforcing；不su/nsenter、不向PID1 root路径借权限。
- Boot ID：`8a2e4fb3-bf7d-42fd-a274-19ccee8d9749`。
- 恢复后初次观察uptime420.25→500.51s；最新诊断前后1954.74→2154.80s，
  同boot ID、Enforcing。这些观察段未重启，不保证长期稳定；最后采样不是当前实时读数。
- 正常second-stage/logd/servicemanager/console已出现，但未证明vold/zygote/system_server推进。
  #164原loader仍遇到5.10 mdt_loader/sysstats Exec format error，模块等待未完成。
- 原#164仍有legacy USB queuework WARN；它在可持续运行的观察段也出现，不能作为唯一重启原因。
- 最近#164的PID1 mountinfo可读，而`readlink /proc/1/ns/mnt`失败；不推定namespace都相同。
  `/data`目录存在于system视图但已查询shell/PID1 mountinfo未见/data mount，不等于解密成功。
- pstore目录读取被SELinux拒绝，不是空目录/没有panic。不要把denied属性的空值当不存在。
- g_serial占用UDC，所以同时ADB不应期待；不能将无ADB当内核未启动。

## 5. 已有底层进度与未完成关卡

已有实机证据：Cape GPIO211个、GENI/RPMh/UFS/USB基础、QMP保留173条初始化写，
SimpleDRM原生1800×2880、stride7200、WB/cache writeback及真实XBGR8888转换，
原正常分区挂载、真实split SELinux编译/加载/Enforcing、second-stage及5个bootstrap APEX。
Logo/内核文本不等于Android桌面显示。保留引导资产和错误返回，不用假provider。

尚需：可靠模块交接 → genuine QSEECom/Keymaster → /data解密 → 完整APEX/zygote/system_server →
正常display/GPU与持续稳定。QSEECom donor在5.10 `drivers/misc/qseecom.c`，尚未完成6.6 userspace接口适配。
不能可靠估算百分比/工期，不是“再刷一张就能进桌面”。

### 正常 loader 事实

真实只读来源：`dist/bringup-normal-readonly-rec-20261119/normal-vendor-files-20261119-230428/`。
loader SHA256 `389d551584b569fab32321bbb6156ed000c1bab3c94b02f57bc23233039532b8`。
原list317行，blocklist后315请求/308 unique；首请求msm_sysstats，旧dep才先命中mdt_loader，
6.6真正sysstats依赖qcom_dma_heaps。`/vendor/lib/modules`是`/vendor_dlkm/lib/modules`链接。
原脚本仅要求first module成功，背景尝试wait后不核对每个exit就发布ready；缺失请求必须明示。

## 6. #165/#166/#167/#168关键历史

| 包 | 实际结论 |
| --- | --- |
| #165 TMPFS_XATTR/标签 | 确认378文件RAM copy；后续标签包23.563s RPMh batch超时BUG杀ICC mutex owner，UFS随后KASAN UAF，需分清继发链 |
| #166 RPMh-safe | 完整batch、async heap ownership、timeout IRQ detach、真实ETIMEDOUT等17 native tests过；用户实测bootloop，11:51恢复#164，唯一原因未定 |
| #167 USB-uevent-safe | 两处opts->dev生命周期guard；333host tests/22319CRC过；实机378copy/383有效标签/Enforcing/second-stage过，随后vendor EACCES/用户重启，12:49恢复#164 |
| #168 RAM-mode-safe | 类型位修正+普通VFS type/mode读回；358host tests/22320CRC过；14:17试验后用户重启，capture0字节，14:29仅恢复原#164；运行根因未知 |

### #167真实拒读/关机链

原日志315644字节，SHA256 `c17274711860ea71e9e93197323f48c346d39b0a8f7e7b9333f750eb88ff235b`。
28.949s copy378；31.670s policy notification；root/wrapper从tmpfs恢复vendor_file/vendor_configs_file，
31.824s383context有效读回；32.356sEnforcing；32.400ssecond-stage。
33.594s只到“requested mount”输出，**不是实际mount成功证明**。
33.964s `/vendor/etc/ueventd.rc` EACCES；34.401sbootstrap `/vendor/apex` EACCES，随后SCSI sync，
58.481sUSB pullup0。实际安装apexd.rc有`reboot_on_failure reboot,bootloader,bootstrap-apexd-failed`，
强支持APEX失败后的init重启链，但未捕获#167最终exit status，不宣称唯一故障。
原#164 ueventd.rc可读且vendor_configs_file；原/vendor/apex为ENOENT而非EACCES。

### 已复现的类型位 bug（host证实，不代表#168运行已修好）

`tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c:set_mode()`原将裸0444/0555直接交给
notify_change，setattr_copy整体赋inode->i_mode，清掉S_IFREG/S_IFDIR。
#167同一RAM根ino10 AVC class由dir变file吻合；context读回不证明类型正确。
窄修按正常chmod在inode lock内计算`(mode & S_IALLUGO) | (inode->i_mode & ~S_IALLUGO)`。
#168追加普通vfs_getattr检查383对象，拒缺mask/错误type/mode/真实EACCES；3阶段first-stage-complete、
policy-before-labels、policy-after-labels，通知仍一次NOTIFY_DONE，不改policy/credential/LSM。
当前source SHA256 `b733b7f3a506fdacd4750a7c07de8ca20e99a779754a2e4b614ff8bc01bf068a`。

CRC：370原模块22274；#167 preserve45→总22319；#168 preserve46（新增vfs_getattr CRCe11b030a）→总22320。
#168的370原模块字节与#167相同，cpio仅preserve module一个record改变。
旧source/compile-only初修/source168分别冻结；verifier不能用当前演进源码冒充旧镜像构建。
`kernel/module/main.c`继承的init失败→warn/Live容错未改，Live不证明module init/probe成功。

另一个旧坑：CONFIG_STATIC_USERMODEHELPER=y且PATH=""令call_usermodehelper成功no-op。
当前交接是first-stage固定普通VFS RAM copy，无userspace helper，不把旧“helper completed”当成功。

## 7. 当前主机采集器：已完成与边界

新源：`tools/liuqin/capture_usb_console_series.py`，29专项tests和387全套tests已过。
诊断归档：`dist/diagnostics-usb-console-series-20261120/`。

- serial/VID/PID/port/busnum/devnum/node每次open前后重核；只读fd、无shell写、不开全局udev/ACL。
- poll持续记录USB事件和每段opened/first-data/closed时间；VMIN0无data不单独当disconnect。
- 新合法USB/node代际分`console-01.log`等，每段bytes/hash/fsync；旧hungup实例不循环重开。
- 等待≤600s、捕获总窗口≤600s、最多8段、16MiB；event/tail batch有界，不能无限bootloop采集。
- /proc检查其他已知reader/tty fd，加会话锁；不能抵抗用户另起特权串口程序，所以人工必须单reader。
- netlink coverage明确best-effort，loss保留；USB重连不是kernel reboot证据。
- SIGINT关闭并保留已采片段。主机termios.error不继承OSError，现清理都分别捕获并保留错误。
- 当前测试用现有ACL、host UID1000，没有sudo/重启/重插线，**重新枚举/root启动仍未实机测试**。

### 本次实测

`readonly-identity-before/`与`readonly-identity-after/`：#164/shell/Enforcing/同boot ID，
1954.74→2154.80s（200.06s间隔）。读者之间没有并行。
`passive-current164/`：30.207s有界捕获，1段122字节，SHA256
`7c265dce0945f7b451e8f32467a8b1102e6d1fc966ce993a3b544bcbe6773373`。
仅两条2003s左右CDC setup日志，不是早期启动，更不是#168日志；无open errors。
最新USBdevnum63，ttyACM0临时ACL可用，未来必须重核，不硬编码node代际。

下次明确决定试验时：先启动唯一的有界sudo被动reader，看到reader_ready，再执行已核验且获决定的
双分区试验；禁止等重启后再临时授权而错过窗口。口令只用户终端交互输入，不能复制旧凭据。
不用cat/minicom/screen和采集器并行；用户可看已写的主机文件，不抢读设备。
**上述是未来方案，不是当前授权复刷失败#168或自动新包。**

## 8. 重要文件索引

- 总证据：`PORTING.md`（已追加§55），`FLASH.md`顶部；旧下方四分区方案不执行。
- 当前#164：`dist/bringup-normal-usb-console-20261119/`（精确pair）。
- 最新#168失败及14:29回滚：`dist/bringup-normal-ram-mode-safe-20261120/`，
  `latest-normal-runtime.json` / `latest-rollback.json` / `rollback164-stability-result.json` / `validation-summary.json`。
  恢复日志368138字节SHA256 `fd72072842d477803c109efd92562b715c55fd6d6095bc52adc46aee7f9773af`。
  `normal-console-20261120-141723/`0字节；`rollback164-resume-console-20261120-143503/`才是#164正文。
- #168冻结host构建：`/tmp/opencode/liuqin-ram-mode-safe-out-20261120/`和`...-build-20261120/`。
- #167失败：`dist/bringup-normal-usb-uevent-safe-20261120/`，`vendor-overlay-review.md`、
  `ram-mode-fix-review.json`、`bootstrap-contract-review.json`及`followup-mode-fix/`保留历史。
- #166失败：`dist/bringup-normal-rpmh-safe-20261120/`；#165：`dist/bringup-normal-ramdisk-labels-20261120/`。
- 原loader/fstab/module输入：`dist/bringup-normal-readonly-rec-20261119/normal-vendor-files-20261119-230428/`。
- 新采集测试：`tools/liuqin/tests/test_usb_console_series.py`；RAM mode17测试：`test_ram_preserve_mode.py`。
- CIL SHA256：`218df634f12534feb8f130757b08cc6b931733fd29dff342c8dda6ad588999e4`。
  安装系统报告Android17/SDK37及Xiaomi fingerprint是声明，不是经过认证的系统来源。

## 9. REA状态

REA MCP6.9.0已接入，最近binary_session closed/no cleanup pending；原生Ghidra/Hopper/IDA/Kuna不可用。
分析native时先用适用skill及工具发现，不猜schema，不反复doctor/setup，不为本任务自行安装引擎。
已有CLI：`/home/zrx/.npm/_npx/9b9809298fe40d2c/node_modules/.bin/rea`（PATH未必能直接rea）。
MCP默认GNU objdump不支持AArch64；单进程REA_OBJDUMP_COMMAND=/usr/bin/llvm-objdump离线检查成功。
未改工具配置、未执行system-init目标。保留Evidence：

- 父`ev_a4f24eadff707ddc2d24270b9875b21e46d6b60b181bd2a9a41fde379ee814d0`；
  summary`ev_b91a1e000aaee18dee14527b7c8c80fc49df7b9767c07b9a5dfa982487212271`。
- Bundle：`/tmp/opencode/liuqin-vendor-init-rea-llvm-20261120/evidence-bundle.json`。
- Binary：`dist/bringup-normal-policy-20261119/system-init-static-evidence/system-init.elf`，SHA256
  `9bb24ead728c13c50a5c734e6b3f951c83c7a81d86e2f973b1a1bd4fa9cab020`。
- 反汇编：SelinuxRestoreContext/dev flags0，recursive flags4为/dev/block与/dev/dm-user，
  不证明有递归整个/dev覆盖RAM标签。动态path调用未展开；静态不是运行成功。

## 10. 接任第一轮建议（默认不变更设备）

1. 读本文件、prompt、PORTING§47–55及最新失败/恢复/采集summary，保留历史差异。
2. 主机上检查当前USB身份/ACL和/proc，确认没有reader，不打开第二个tty消费者。
3. 核对诊断目录SHA256SUMS；需要重跑测试用`TMPDIR=/tmp/opencode python3 -m unittest discover -s tools/liuqin/tests -v`。
4. 如果只做采集验证，保持#164不重启，用新目录、固定identity query及有界被动series。
   如果用户手动读，先停止/确认助手reader结束，只有一方负责读取和交回全目录。
5. 优先验证预先启动/root权限和真正重枚举的捕获设计。没有新失败正文就不猜测改policy或造#169。
6. 未来如需新试验，说明必须证据/时间窗/风险/恢复，取得新的明确决定，才仅两分区操作。
   仍保留fs停点，不能盲放行；用户看到bootloop即停止、保留日志、核对FASTBOOT恢复原#164。

没有证据的问题保持“未知”。换模型是交接，不是放宽权限或继续设备动作的授权。
