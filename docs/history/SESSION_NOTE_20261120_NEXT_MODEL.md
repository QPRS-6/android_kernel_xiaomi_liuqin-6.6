# 接任模型会话记录 2026-11-20（换模型后第一轮）

## 最新实机：v42双完整OKAY/start/首次ADB采集成功；PCIe link进步但BAR阻塞WLAN

### 用户再次continue后：v43host修真实PCI窗口/音频card，v42不重放

- 看全log纠正ADSP早期cx错误：3.278s可用，29.916s实际up，30.077sAPM真实reply/apmup；
  不能把早期defer当一直没DSP而改电源/伪ready。SoundTrigger主线程阻塞下游声卡未注册路径。
- waipio card30.367sdisabledswrhaptics处理后失败，全局DAI/codec数组跨deferredprobe保留状态，
  准备privateper-cardcopy/真剩余DAI注册与cleanup，不能enabledisabledcodec/换stubcard/关ST。
- 新v43before snapshot radio review `v43-before-pci-audio-20261124/`，PCI/audiouser修改原样留证。
  原v42所有frozenimmutable，不可改来伪装后续验证；v43暂无Image/freeze/stage，当前设备ADB非fb。

- stage `dist/trial176-v42-stock-pcie-stages-20261124-113119/`实时限定身份/容量正确，
  boot_a/vendor_boot_a各一次双完整OKAY，正常start一次。ADB/root授权privilege transition成功，
  首次passive采集completed；没重启/热加载/开关radio/亮度写/清data。
- identity46.19s #176/liuqin/2e5e4cfd/_a/root/Enforcing，data/metadata已挂载；boot_completed空，
  bootanim仍running，wifi/BT/display早期dumpsys Can'tfindservice不是通过。后续boot完成未知。
- RC0真实probe9.745s/PHY9.945s/link9.971s，root0000:00:00.0和QCA6490 17cb1103已发现。
  但原DT ranges类型被解析成raw0x01000000/0x02000000 err/???，BAR没空间分配，CNSS首probe
  bogusalignment -22，回滚断电后库存retry configffff/-5，wlan18.632s仍-22但不再杀PID1。
  下一步真实PCI窗口binding parser迁移，不硬编BAR、不pci=realloc掩盖，不改冻结Image/DT。
- BT power+/dev/btpower+/dev/ttyHS0真实boundlabel，未controllerpairaudio；KTZ ID21/controller
  bound，brightness307/4095 actualraw122（43s），未系统slider全范围/光度/休眠。CPU80.8/battery27.6
  单样本不证明持续异常热。所选module RAM hashes全匹配；stockready1仅attemptcompletion。
- 新latepassive221.06s完成（runtime-late-passive-20261124-113510），boot仍空/animrunning，
  WiFi notstarted/BT OFFneverenablednotconnected，CPU最高58.1/battery29.3，不是持续异常热。
  后来targetsystem/crash/events364.79s capture在runtime-system-crash-passive-20261124-113733。
- **v42不能完成Android开机**：Watchdog实证PID1756 11:34:38.928 mainblocked82s，PID5267
  11:36:36.016 mainblocked70s被kill；主线程stack HwRemoteBinder.transact→SoundTriggerHIDL2.3
  getProperties_2_3→SoundTriggerMiddlewareService.onStart。NativeSensorService较早finished非该阻塞。
  audioHALbinderwait/AudioServerDied循环实证，更深DSP/audio原因待ANR。禁止关SoundTrigger/Watchdog绕过。
  v42已consumed，旧v41/v42所有frozen/proof/images/markers留证，后续只能新candidate新stage。
- 总结果radio review `RUNTIME-RESULT-v42.md`/`v42-runtime-evidence-summary.json`，原始logs/summary/
  manifest/proof不改。既有Watchdog ANR一次被动读完成：runtime-anr-passive-20261124-114047/
  recorded-watchdog-anr.stdout SHA `a3480b4ff46ba3f27fcbcaccd34a5fa3b8a5fcafee9aeb2f0f51150f9a912e79`。
  ANRheader主线程→audio.service_64 bindercode12 wait20.521s；identity558.89s仍boot空/animrunning。
  没额外start/热加载/trace信号/清校准/亮度写。当前v42在ADB，不是已证实新fb，不能自动重启fb刷。
- 当前无后台device采集/编译/flash，离线核对PCIrange/parser与audio证据代理尚在工作，待通知。

## 历史：v42独立验证/冻结新配对刷启动检查点（现已结束，不重放）

- v42完整proof430库存/429preservepayload/437manifest/419firstroots/11deferred/4secondrequests。
  27820实际imports/2730exports/16792Image exports/currentBTF结构+全部libbpfparse通过；编译source/
  保护metadata/preserve/touch等一致，不等于实机无线/背光功能修好。
- plan SHA `e0aee965ce8d0922b715e4d4667b3aa1a8f95d40b80dabf7ac81562d9d806c77`；
  boot54308864B SHA3e045baa…（保持原），vendor37400576B SHA
  `541a0762c8ecff311d0a1fb0a4281e9a456a0dde90d3be8127d2b22ba10c02cc`。
- `run-v42-standing.py`一次后台已启动，实时限定2e5e4cfd/liuqin/a+unlocked+bootloaderfastboot+
  192MiB/96MiB；sudo一次boot_a/vendor_boot_a各一次，双完整Sending/Writing OKAY才start一次。
  通知前不轮询/并行ADB/补刷/重放；输入源码/proof冻结不可改，旧v41消费/失败镜像仍保留。
- 后面第一次被动ADB/身份/root/log采集只在完整配对+start应答后执行，失败/不确定立即停止。
  runtime功能验收尚无，最终运输/开机结论等待新stage结果，不先称已刷/已开机。

## 当前结论：用户照片确认v41第一阶段panic；设备已由用户进入fb，准备v42

- 最新指令：`查5.10的顺序，看看能不能搬过来，设备已经进到fb,待会直接刷`，随后`continue`。
  新候选通过生产C回归、编译、整包ABI/BTF/metadata/preserve/source校验后直接配对刷，不再逐轮询问。
  新stage、实时`2e5e4cfd / liuqin / a`与容量，两分区各一次双完整OKAY才start一次；任何失败/超时/
  不确定立即停止，不重试/补刷/补启动/恢复/切槽/回滚。
- 用户panic照片radio review `panic-v41-stock-order-review01/panic-user-photo.jpg` SHA
  `b865808c9f4eef443084fbc6d1676bfdc6774038361c2ccb6d1fa3295f605e0f`：
  `wlan init failed (-22)`→必需wlan.ko加载失败→PID1 exit127→`Attempted to kill init!`。
  前面CNSS请求RC0但PCIe未probe，真实延期/电源回滚。不是已证实触摸/CRC/crypto panic；不是全dmesg。
- **v41主机校验通过但实机不能开机**。镜像、proof与消费标记保留，绝不重跑`run-v41-standing.py`。
  用户fb指令是新版本机会，不是旧attempt自动恢复授权。
- 原厂firststage无PCIe/CNSS/WLAN/BT；原vendor二阶段实际请求它们，其后台并行modprobe不保证
  hardware-ready。新打包区分RAM保留库存/firststage必需集合，二阶段真实请求，不只移除或伪ready。
  preserve仍firststage最后，复制全部合格库存；触摸/Image/config固定，安全和原HAL边界不变。
- 原厂DT14个clock名/15个旧频率，必须核对静态稀疏table，不能zip/truncate。旧pipe名
  `pcie_0_pipe_clk`、单`gdsc-vdd-supply`。6.6不同绑定且get_clk把-517变-5，v40完整log已实证。
  迁移兼容路径保留新绑定并准确传播错误，不硬编频率/假的driver_ready。
- 当前无v42镜像/冻结/flash stage；PCIe/stage修正待生产修改/测试/编译。无线、背光全范围和休眠
  功能均未实测，不标修好。下列“boot未知”“正在运行”“尚未刷”为历史检查点，以本节为准。

### v42推进检查点（未刷，后续须新final编译）

- 原厂二进制23core+2PIPE，旧freq offset8，不是本地OSS20core+1PIPE的offset4；static证据已保存。
  生产pci-msm.c已补table/pipe/单GDSC/真实1p8 rail+DT tuple/stock逐个reset脉冲和准确错误传播。
  不改原厂DT/CRC/vermagic、不忽略provider错误、不延长PHY等待冒充资源实现。
- 独立PCIe build01/02通过（/tmp/opencode/v42-pcie-build0{1,2}），currentBTF+clang-r510928、固定O/
  真实-j12。后续rail/probe清理有新增修改，必须新build，不能用旧02称final。
- host pass03 resources/power/supplies100例ASan/UBSan通过；追加源码guard/optionalreset测试
  待combined final，probe/IRQ/ICC/enum生命周期正在独立修。不是实机功能验收。
- stage只移11个reverse consumers，RAM库存430/preserve429+8resources=437，first419含preserve。
  second4真实requests QRTR-MHI同步→UCI/BT/WLAN三个原loader后台branch，覆盖全部D，无fake ready。
- 新v42 packer/verifier/flash/freeze/observer已建立，15fakeflash/12frozengate/11independentstage
  回归通过，无deviceIO。旧v41 proof/脚本/镜像/消费标记不覆盖，不重跑。
- 仍无新镜像/freeze/stage，须wholepair ABI/BTF/metadata/preserve/source/泛用CPIO校验后直接限定配对刷。

### v42最终源码冻结、打包中（未刷）

- production PCIe最新pass06=218例通过，build04最新源码325671B SHAa3146441…69e46，
  clang-r510928/新O/currentBTF/真实-j12/固定#176通过。old01/02/03产物保持不重标为final。
  新pci-msm-drv.ko1705584B SHAdc734cd0…9a46b；触摸/其他v41 radio/display字节仍固定。
- 阶段policy+handoff88例、泛用CPIO+independentstage88例；flash17/frozen14/observer8/supervisor6通过。
  flash用verified sealed memfd，identity后fastboot不重开mutablebundlepath；超时cancelmarker+group停止。
- selection `v42-source-selection.json` SHA
  `d44538b64bdfb937ce35266179b8eebe99ce28e8180a56fd4100ef8645a2d1c7`，10current+407retained。
  新hoststage/proof与54immutable旧artifact身份携带；PANIC说明账本单独新snapshot不是改旧runtime。
- 新pack01后台运行（/tmp/opencode/v42-stock-pcie-pack01），通知前不轮询/重放，不改frozeninputs。
  下一步wholepairCRC/BTF/manifest/preserve/stage/source独立验证→freeze→限定新fb配对刷各一次+start一次。
  现在无v42freeze/flashstage，无deviceIO；旧v41所有消费标记/镜像/proof保持。

## 历史实机采集：v41双OKAY+一次start，ADB65s超时已停止

- 新stage `dist/trial176-v41-radio-backlight-20261124-015753/`。实时身份限定正确、slot a、
  unlocked yes、is-userspace no；容量192MiB boot_a/96MiB vendor_boot_a正确。
- 两分区各一次完整Sending/Writing OKAY，boot SHA3e045baa…54308864B，vendor SHAe6cc8e27…
  37396480B；`fastboot reboot`一次Rebooting OKAY。不切槽/写其他分区/补刷/回滚。
- 之后第一次被动ADB wait-for-device65s超时，stdout/stderr均0B。没执行adb root、身份、
  dmesg、实际模块哈希或radio/backlight查询。runtime-root-first summary=stopped_no_retry。
  runner exit2是采集失败，不能说刷写失败；start命令应答也不能说Android完成开机。
- 所有后台任务均已结束（含flash）；本轮不自动重连/重试/额外启动/热加载/回刷。
   原v40/v41所有消费标记保留。后来用户照片确认panic并明确指示新候选fb配对刷。
- 主机安全门槛通过不等于Wi-Fi关联/BT音频/背光滑条/休眠可用。三项实机验收仍未验证。
  一次ADB超时不证明bootloop、panic或HAL根因，无法推断温度/数据挂载/Enforcing现状。

## 历史v41冻结配对实测启动检查点（现已结束，不重放）

- 独立整包验证已通过430模块/437manifest/27805导入CRC/2730真实exports/所有currentBTF。
 触摸原v40字节保持，当前Image/config unchanged、Enforcing/data/ICE/HWKM等边界不变。
- frozen v41 plan SHA `4bf50dd1f013c2baaa0667f8decd03cb07abec5dbe7aedf5fb039d5e49564166`；
  boot `3e045baab2e9bf9c0ee97863ab5d9272de43a78219320f41dadd5e13288a9cec` 54308864B，
  vendor_boot `e6cc8e27aa640980050818238517750568fe56c99e8312303e69652b66a5d22c` 37396480B。
- 已启动一次`run-v41-standing.py`后台：实时限定fastboot身份/容量，boot_a/vendor_boot_a
  各一次，双完整Sending/Writing OKAY才正常start一次；一次sudo，不重放旧stage/consumption。
  通知前不读进度文件轮询，不另跑ADB，失败/不确定立即停止，不补刷/启动/恢复/回滚。
- `RUNTIME-ACCEPTANCE-v41.md`仍全未验证；本轮硬件结论须从新stage完整结果/被动root采集取得。

## 最新 v41 主机门槛：2026-11-24（尚未刷）

- 用户允许410个旧BTF不匹配模块受控重建，独立授权另存radio review；不改原常驻授权。
  当前Image/config和v40触摸仍固定，保留旧镜像/每次失败/消费标记。
- 最新host源码测试全过：背光139（另外4档案negative controls）、BT226、UART87、CNSS59；
  实际C+ASan/UBSan，不是实机功能验收。旧失败证据不覆盖。
- display pass15、radio-final01 BT/UART、CNSS/WLAN final02编译通过。不要复用早期旧ko。
- `/tmp/opencode/v41-retained-current-btf/` 受控独立source/O构建全部410个目标；第一次缺+
  release被校验拦住，新pass02在正常KBUILD `LOCALVERSION=+`重编，不编辑模块vermagic。
  retained-external04 MMRM/audio/ext-display已编译，旧13个当前BTF通过模块不换（helper会新编）。
- `retained-rebuild-independent01.json` 已校验423个替换后的baseline实际2550 exports/26751
  imports/current133883类型BTF+全部libbpf parse，無CRC漂移/缺provider。410对应产物齐全。
- `v41-source-selection.json` SHA `427ab5817af0e2c9661f13ebbcc2e7741a5e361552d73461325ab238a81981cb`；
  9个radio/display +408受控rebuild，新inventory430/manifest437。
- v41 pack首次因decoded超过96MiB audit limit被拦住，未发包/未刷；旧work保留。
  audit加显式精确decoded长度参数（默认96MiB不改，上限256MiB），60项回归通过；
  follow-up `package-v41.py --pass-number 2` 在新pack02后台，完成通知前不轮询。
- 下一步验证完整包/manifest/helper/BTF/source与压缩哈希，再freeze；實时确认限定设备/分区
  配对刷一次且双OKAY才正常启动一次。触摸/加密data/Enforcing/热保护/原HAL结构未动。

## 当前收敛：2026-11-24，无线/背光候选尚未刷入

- 用户已手动进入fastboot并催促测试；没有本轮新flash stage/冻结计划，旧v40已消费标记保持。
- 触摸严格暂停并保持v40 SHA `979087307b78c32c05e9378d256ebe198a2b195bf5d3ddebee1e8f0f1dc3db57`；
  原v40触摸失败证据不改，不以无线/背光工作宣称触摸修好。
- radio证据中心 `dist/host-radio-qca6490-review-20261123-01/`：CNSS/WLAN pass04已完整编译，
  实际WFC QMI 0x49/FW build ID不是成功stub；UART pass03已编译。新BT retention及回滚修改
  尚需安全测试与最新源码重编，旧pass02 btpower不能装入冒充新版。
- M81单KTZ8866真实原厂LUT/enable/brightness协议已接入msm_drm。display pass13/14完整构建
  成功，`O=/tmp/opencode/radio-qca6490-pass02/out`、clang-r510928、真实`-j12`、checks未弱化。
  pass01..12旧错误保留；修类型/include顺序及ROI mode-info栈内存，不删ROI/安全/性能检查。
- 最新pass14修正零pending不被缩放覆盖、调光真实错误返回、64位缩放和LUT实际数组边界。
  生产C主机测试正在并行，验证结果不是实机验收。
- 保存的HIDL/Wi-Fi framework证据优先于旧AIDL误判；无hci0不是vendor HAL UART故障充分证据。
- 下一步整包ABI/CRC/BTF、metadata/load order、manifest-preserve与source冻结；通过后才执行新
  boot_a/vendor_boot_a各一次+一次正常启动。任何失败/不确定即停，不自动补刷/补启动/回滚。
- lights/composer最后采集失败于ADB设备消失已停止，fastboot状态不自动重放Android采集。
  全范围背光、Wi-Fi关联/数据/休眠、BT配对/音频/休眠及传感器自动亮度仍未真实验收。

## 最新新增范围：用户要求 Wi-Fi / 蓝牙与背光一起修；触摸仍暂停

- 用户 `continue` 后继续 radio 构建，接着 `现在背光也不好使，一起修了`；背光加入当前范围，
  不替换 Wi-Fi/蓝牙工作，不重启显示服务或盲写亮度/寄存器。触摸源码/固件/恢复预算不再改。
- radio pass02：CNSS2 + utils/genl/QMI 共5模块和btpower已编译成功；UART失败只是独立snapshot
  缺真实 `serial_trace.h`，非已证明驱动逻辑编不过；新pass03补header/其include路径再编，不伪trace。
- live DT匹配CSOT `bl_ctrl_external`，i2c0上 `ktz,ktz8866`@0x11；现6.6 KTZ8866禁用且上游
  compatible/供电绑定不同；现display `DSI_BACKLIGHT_EXTERNAL`分支空操作。只是明确接口缺口，
  待当前backlight/sysfs/HAL状态和本机stock外置背光协议核实后修，不套其他设备电压/芯片表。
- 新被动背光采集/构建工具都在 `dist/host-radio-qca6490-review-20261123-01/`，完成前不轮询。

## 最新任务切换：用户暂停触摸，先修 Wi-Fi / 蓝牙（QCA6490）

- 用户 `要不先暂停，先把wifi,蓝牙修好`：**触摸工作暂停**，保留 v40 源码/镜像/哈希/实测，
  本轮不再修改NT36532固件、延时、恢复预算或坐标。当前已装v40，触摸实测失败但Android完成开机。
- 新证据目录 `dist/host-radio-qca6490-review-20261123-01/`；先做短时被动radio采集，不开关/扫描/配对、
  不insmod/控制器重置/重启/清data/misc。常驻授权与no-retry/精确分区限制不变。
- 已有source/log初步：本机DT是QCA6490、CNSS平台节点存在；当前无CNSS2/WLAN模块，
  MSM_BT_POWER没启用且现有btpower只匹配wcn3990；不能直接打开这个不匹配驱动。
  本地liuqin-5.10-oss有本机QCA6490 regulator/power/CNSS2参考，可迁移源码、不能加载5.10ko。
- 已有6.6 external WLAN qcacld/fw-api/host-cmn源码，不等于可用模块；补平台API并核对QCA6490 profile。
  旧A17日志缺Wi-Fi/BT AIDL声明，但HIDL fallback尚待核实，不能直接断言HAL必须全换。
- marble/QPRS依然只作通用接口参考，不搬其驱动/DT/defconfig/HAL/root集成/打包。

## 2026-11-23 20:02 用户手动 ADB 后新 root 采集成功；v40 仍未修好触摸

- 用户 `我刚才手动adb了，你再试试` 明确要求新当前连接观察。新采集目录
  `dist/host-touch-stock510-port-review-20261123-01/runtime-current-v40-user-adb-20261123-200218/`；
  所有 ADB 命令 exit0/stdout stderr 独立保存，当前已是 uid0，无再次 adb root/重连/启动。
  **不是重放 v40 首次 observer，也没有补刷/热重载/主动固件诊断。**
- uid0/u:r:su:s0、#176、Enforcing、liuqin/2e5e4cfd/slot_a；uptime360.90→364.55s，
  boot_completed=1、bootanim stopped。之前21s空值是早期快照，并非最终开机失败。
- 装入touch SHA正是 v40 `979087307b78c32c05e9378d256ebe198a2b195bf5d3ddebee1e8f0f1dc3db57`；
  SPI/GENI绑定、touch/pen input注册；InputReader17999×28799 →1800×2880，orientation0，scale0.1，
  无 last raw pointer，不能用坐标翻转掩盖无报包。
- 缓存两次均 `loaded=0 error=-84 irq=0 panel_on=1 recoveries=2/2 valid=0 bad=3 resets=5`
  `pid5973 attempts=4 reset_frames=44 reset_streak=0/11`。**v40 未修好触摸。**
- 首个FD/首个确认FD包完全相同，attempt1、108B、前62B FD、0x50=0000、0x60=a162003220；
  与v38首FD唯一差异是0x50的7b变00，符合IRQ先于笔状态，但不能证明所有后续未发送pen。
  当前确认缓存是FD，不证明FE-AA路径在实机执行。缓存A1不能证明当前一直卡在A1。
- first_bad attempt2 是十个 FF contact status、坐标0、checksum sum=0xf4，应0x0c实0x00。
  不能当有效空点包；-74是点报EBADMSG，-84是驱动签名EILSEQ，不直接等同硬件CRC错误。
- dmesg 四次下载返回成功25.828627/26.919344/27.460315/28.006182s，匹配CSOT PID5973；
  1/2和2/2恢复27.264990/27.808997s，28.047240s最终停用。44签名与四个11包burst一致，
  但只有首/首次确认缓存，后续单包内容未知；下载/FWINFO/ReK成功不证明正常扫描。
- panel error flag25.881394s在首次下载后52.767ms/首次start log后31.198ms，随后blank/reinit；
  只是关联，不断言触摸导致显示错误。25.889159的“budget exhausted -112”也在panel_on=false时打印，
  **不是那时两次恢复已用尽**；resets5是软件恢复请求数，不是五次硬件reset证据。
- CPU56.1→54.5℃，电池30.5℃为本次短时测量；没有启动温度采样，不宣称热修好/根因。
  policy扫描仍无条目，performance默认不证明实际运行。
- 新结果已更新 `RUNTIME-RESULT-v40.md`/`FINDINGS.md`，离线
  `cached-report-analysis.json` 有每包哈希/offset/校验/启动时间线，原始summary/log不改。
  下一步复核本机stock firmware alias/级联header与CRC、TDDI显示同步；不加延时/次数、错换TM、
  翻坐标或放宽校验；目前没有v41改动或新配对刷写。

## 2026-11-23 19:56 v40 配对刷入/正常启动已确认；首次 adb root 空响应，观察停止

- 用户纠正：`指出的仓库应该是marble的，不能直接搬`。QPRS 仅作通用接口静态参考，
  **没有引入其触摸/显示/DT/defconfig/HAL/root 集成/打包配置**；本轮回到本机原厂模块。
- 找回公开原厂 `nt36532_touch.ko`，594664B，SHA
  `6260743c41349c432dd388d0367bbb430aae43be7a8a3dabd8707507d37bd24a`，
  与先前设备提取完全一致，只作静态参考、从未在 6.6 加载。
- 原厂正常 resume：下载并检查 ReK/A1 → 开 IRQ → 在 SPI mutex 外等待 35ms，再重发真实笔状态。
  **v39 A3-before-IRQ 是非原厂新增门槛且实测失败，v40 已撤掉**；不是伪造扫描 ready。
- 原厂连续 11 个 FD/FE 报告才确认恢复，任何非签名包清 streak；v40 所有签名包均跳过输入解析，
  保留首包/确认包全 108 字节缓存及生命周期最多两次恢复。确认 FE 只在已排空 IRQ 的有限 worker
  写已核实的 MCU reset `0xAA` 并等 15ms，FD 不写；无猜测 `0xa5`。
- 原厂调用 0x6a20 实际是 `release_pen_event`，不是猜测的 `nvt_all_para_recovery`。
  固定固件请求名 `novatek_ts_fw.bin` 的原厂别名关系未核实；不能凭名字断定固件错。
- 匹配仍为 **m81_42_02_0b → CSOT / m81_36_02_0a → TM**，保留硬件 CRC、级联复制、
  109 字节 SPI 请求（108 数据＋地址）、前 64 数据字节点校验及原生 17999×28799 竖屏范围。
  旧“42→TM”“对调坐标”“短暂事件即修好”的段落是已被后续证据否定的历史记录，勿沿用。
- v40 主机 100/100、实际刷写 executor fake transport 9/9；clang-r510928、新独立
  `O=/tmp/opencode/v40-stock510-flow/out`、-j12、#176。423 模块 / 430 manifest、
  26737 导入 CRC / 2550 导出 CRC 全匹配；相对 v39 仅 touch/preserve 内容变化。
  boot/Image/config/DTB/BootConfig/cmdline 和其他 CPIO 记录字节不变。
- v40 BTF 直接从当前冻结 Image 提取，base types **133883**；不要复用旧 133929-type BTF。
  `/tmp/opencode` 旧 v25/stock/DT 构建树已消失，本轮新树不依赖旧全模块 out。
- 镜像 `dist/bringup-normal-qseecom-fs-release-v40-20261123-stock510-flow/`：
  boot SHA `3e045baab2e9bf9c0ee97863ab5d9272de43a78219320f41dadd5e13288a9cec`（54308864B）；
  vendor_boot SHA `f78f70ec7786225a548a93f64501d6f61e8b9b3f79ae069097c1f11efe827fc4`（29290496B）；
  packed touch SHA `979087307b78c32c05e9378d256ebe198a2b195bf5d3ddebee1e8f0f1dc3db57`。
- 冻结计划 `dist/host-touch-stock510-port-review-20261123-01/frozen-plan-v40-standing-consent.json`
  SHA `2e3e921e16bc9b23a71176fd1dd4fb684dfc0f7d5cb2f2899d43b75a37a97d34`；
  绑定当前镜像、独立 proof、kernel.config、授权及执行器/观察器/保留 helper 哈希。
- 常驻授权下新 stage `dist/trial176-v40-stock510-flow-20261123-195610/` 已完成：实时身份
  `2e5e4cfd / liuqin / slot a / unlocked=yes / is-userspace=no` 及两容量全匹配；
  boot_a/vendor_boot_a 各一次完整 Sending/Writing OKAY，normal reboot 一次；sudo 一次。
  旧 v37/v38/v39 标记保留；v40 新 consumed/command/plan 记录不可重放。
- 首次 ADB attach 成功，uptime21.28s shell 身份为 #176、Enforcing、slot_a，
  `boot_completed` 空、bootanim running；这是启动早期快照，不证明最终开机失败。
- 随后 `adb root` 返回空 stdout/stderr，权限切换未获预期确认；observer 状态
  `stopped_no_retry`，snapshots=[]。**尚无 root 身份、触摸状态/first/confirmed 包、
  实际模块哈希、input 事件或温度数据，不能宣称 v40 修好或下载协议失败。**
- 不确定后没有重连、再次 adb root、补启动/补刷/热重载/主动固件诊断或手势压力测试。
  不自动重放 first observer；先获取用户当前可见开机/触摸观察，再界定独立被动采集。
  一次启动 CPU 峰值仍不是持续热异常/触摸根因，本轮也没有温度快照。
- 结果 `dist/host-touch-stock510-port-review-20261123-01/RUNTIME-RESULT-v40.md`；
  证据中心同目录，原始 stage/冻结证明保持不变。当前已装 v40，实际触摸未知。

## 2026-11-23 18:26–18:29 v39 已配对刷入；Android完成开机，触摸A3检查失败

- 用户 `fb` 确认fastboot；常驻授权下stage
  `dist/trial176-v39-touch-normal-run-20261123-182609/`：身份完全匹配
  2e5e4cfd / liuqin / slot a，boot_a/vendor_boot_a各一次完整Sending/Writing OKAY，
  normal reboot一次；sudo一次，实际executor fake transport 9/9通过。
  未切槽/写其他分区/清data或keys/降SELinux/热重载/补刷补启动。
- 已装touch SHAa73a7c33d8db2ed78759247cb63db916021fbe07447b2cbacad0296225842131；
  vendor_boot f2c1a2033388e72217023c5acdb19f132b2dcbd23b09c550b78fa512cb2ea336。
  touch/SPI均绑定，touch/pen input注册，kernel #176、uid0、Enforcing。
- 首次fw成功后约1.8ms出现panel error flag/blank，返回-EHOSTDOWN；
  第二次startup和两次恢复完成下载/ReK后，每次A3检查51次仍读回
  **A1 62 00 32 20**（28.123/29.209/30.296s），generic ret=-1，IRQ始终关闭。
  -1不是root权限失败；未获得有效触摸/校验异常/IRQ reset包，first_bad/reset缓存为空。
- 后续uptime204.95s只读缓存确认最终
  loaded=0 error=-1 irq=0 panel_on=0 recoveries=2/2 valid=0 bad=0 resets=3 attempts=4 pid5973。
  resets包括状态检查恢复请求，并非纯硬件reset数。
- 后续确认 **boot_completed=1、bootanim stopped**；33s初读空值不是全开机失败。
  CPU early85.6→74.8℃，later70.4℃、电池32.0℃；不把峰值当热根因，没有手势压力测试。
- 证据stage runtime-root-first/ + review runtime-late-cached-v39-20261123-182942/；
  结论 `dist/host-touch-running-review-20261123-01/RUNTIME-RESULT-v39.md`。
- **v39未修好触摸**。0.5s等候未到A3，不等于A1无限卡住：后期是缓存，
  恢复又reset，FW是否须IRQ/报告服务后才推进未知。不要盲叠延时/翻坐标。
  v39尝试不可重放，常驻授权仍有效；下一步离线级联/CRC/校准/显示同步，
  不猜0xa5、不伪ready、不跳校验、不增两次恢复上限。尚无进一步候选或设备写入。

## 2026-11-23 v38真实root证据 + v39就绪，等手动回fastboot（无需再次授权）

- 用户常驻授权后 v38 已读root缓存/dmesg：Android boot_completed=1、bootanim stopped、
  uid0/u:r:su:s0、Enforcing；touch/SPI均绑定，已装ko SHA正是v38 `8030bbf0…`。
  缓存 `loaded=0 error=-84 irq=0 recoveries=2/2 valid=0 bad=0 resets=3 attempts=4 pid=5973`。
- 首个108字节FD包：前62字节FD、offset0x50=7b00、offset0x60=a162003220；
  last_reset_state=a161003220。不能等同CRC错误/SPI比特错；v38只补邮箱未修复触摸。
  原厂11个连续FD/FE才恢复，当前第一个立即重下；候选先检查真正A3 normal run，
  不直接放宽IRQ风暴保护、不增加两次恢复上限。
- root采集dmesg分类器误将内容`error:`当ADB失败；进程exit0且1875532B全保存，
  已修正为看stderr/退出状态，无重复读取dmesg。后来只采了之前未收集的module/input/top。
- v38温度后来66.1℃(459s)、57.3℃(669s)，电池30.7/30.0℃；667% idle。
  開機82.8℃不持续在该水平，但屏幕/负载改变，不宣称热修好。policy*无条目，
  dmesg重复cpufreq policy not found，实际governor仍未知，不把performance默认当live。
- v38 root证据 `dist/host-touch-mailbox-review-20261123-01/runtime-root-v38-20261123-175437/`
  和 `runtime-policy-v38-20261123-175809/`。已读匹配CSOT vendor固件245760B，
  SHA2582cf81d6eeb69b57cb8b18b2afe683e9cd7e20ed0be390e14ed75302b0c584，
  `selected-firmware-20261123-180518/`，没有控制器/SPI命令。
- v39单一源码改动：ReK和pen mailbox后，再等真实 `RESET_STATE_NORMAL_RUN`(A3..AF)，
  才发布firmware_loaded/awake和开IRQ。现有生产函数51次/10ms有界轮询；失败IRQ off。
- v39 89/89主机生产C/static+打包回归（第一次host shim缺unlikely已留失败证据）;
  clang-r510928、独立O=/tmp/opencode/v39-touch-normal-run/out、-j12、#176。
  独立423ko/430manifest、26737imports、2550exports全部CRC/vermagic匹配；
  仅touch/preserve内容变，其他boot/Image/config/DTB/BootConfig/cmdline全不变。
- 镜像 `dist/bringup-normal-qseecom-fs-release-v39-20261123-touch-normal-run/`：
  boot3e045baa…54308864B；vendor_boot
  f2c1a2033388e72217023c5acdb19f132b2dcbd23b09c550b78fa512cb2ea336 (29286400B)。
  packed nt36532 SHAa73a7c33d8db2ed78759247cb63db916021fbe07447b2cbacad0296225842131。
  证据 `dist/host-touch-running-review-20261123-01/`。
- 验证后只读fastboot devices为空：**目前未刷v39、未启动、未热加载**；已请用户手动回fb，
  不是要新授权。用户授权常驻，不再次问刷写许可；不自动重启运行中的Android进入fb。

## 最新授权更新：读日志/限定配对刷写常驻允许，不再逐轮询问

- 用户明确 `读日志永远允许，刷些也永远允许`；覆盖此前“每轮必须再问”的授权要求。
  只读日志（含adb root）和经验证候选的 boot_a/vendor_boot_a 配对刷写常驻允许；
  不要因旧单次授权已消费而反复询问。旧标记保留，不重放旧执行脚本。
- 固定 2e5e4cfd / liuqin / slot a；不切槽、不碰其他分区/data/keys，不格式化、不降SELinux。
  每个实际刷写仍新stage/哈希/身份验证，失败/超时/不确定停止，不自动补刷/重连补启动/回刷。
- 当前先读这次Android开机的绑定、缓存触摸异常包、已有dmesg、实际policy和温度；
  不刷写、不Android重启、不热重载、不触发新的固件命令。授权细节
  `dist/host-touch-mailbox-review-20261123-01/STANDING-AUTHORIZATION.md`。

## 2026-11-23 v38 用户反馈仍无触摸；不能把开机瞬时温度当根因

- 用户反馈 `开机热一点正常，现在还是没触摸`，**v38未解决触摸**。这是用户实测结果；
  没有缓存报包证据，尚不能归因未绑定、固件/邮箱错误或恢复耗尽。
- 接受纠正：一次开机CPU温度快照不能证明持续异常发热，更不能证明触摸根因。
- 查旧v37 shell日志发现 `bringup_status: Permission denied`；v38 `touch=missing`
  同样只代表shell不可读，不能拿它推断触摸模块缺失。
- 此反馈后未发设备命令。下一步先征求一次有界只读root采集（绑定/模块、缓存状态/108字节
  异常包和已有dmesg），不再次刷写/启动、不热重载、不触发固件重下载/触摸压力测试。
  已消费的v38配对刷写授权不重用；新设备测试仍须新授权。

## 2026-11-23 17:47 v38 单次测试：配对刷入/启动确认，首次温度超停止线

- 用户新消息 `刷` 为 v38 新单次授权；不是 v37 重放。stage
  `dist/trial176-v38-touch-mailbox-20261123-174653/`。身份完全匹配
  2e5e4cfd / liuqin / slot a；boot_a/vendor_boot_a 两次完整 Sending/Writing OKAY；
  normal reboot 恰好一次。**v38 授权已消费，不补刷/补启动/重连或热重载。**
- boot `3e045baab2e9bf9c0ee97863ab5d9272de43a78219320f41dadd5e13288a9cec`；
  vendor_boot `5e030bc1c5f9960277096d2a3ab45c0a69ecbe5bea9a7130412df0aeeadde5d1`。
  未写其他分区、未切槽、未改加密/data/keys/SELinux。sudo 一次，fake transport 9/9先通过。
- 首次有界 adb attach 成功；仅一个只读快照，uptime **20.80s**，CPU zone最高
  **82.8℃**（另一区82.0℃），电池zone **29.2℃**。kernel 6.6.144-4k+ #176、Enforcing。
  bootanim running、boot_completed空；不能宣称Android全启动成功或失败。
- 触发约定 CPU 80℃停止线后**立即停止采集**；没有第二次采样、adb root、dmesg、
  policy查询或触摸手测。用户已被明确要求手动回fastboot冷却，尚未收到“回fb”确认。
- `touch=missing`是shell的`[ -r sysfs ]`检查结果，可能权限问题，不证明驱动缺失/不绑定。
  未获得触摸缓存报包，**v38邮箱修正效果未验证，发热未解决**。
- 证据 stage `runtime-first/snapshot-00.txt`/`summary.json`；结论
  `dist/host-touch-mailbox-review-20261123-01/RUNTIME-RESULT-v38.md`。
  后续只能离线分析已有证据；不得为了补日志继续在超温设备上采集，不放宽温度线。

## 2026-11-23 v38 离线候选：原厂 pen mailbox 对齐，尚未授权/实测

- 用户已回 fastboot；此轮**没有任何设备命令**。v37 授权已消费，不能用于 v38。
- 原厂 `nvt_ts_resume`/`Boot_Update_Firmware`/WDT 恢复都会 `update_pen_status(1)`；
  原厂 `0x2fc0` materialize `0x7b50`，随后写 `50 7b <实际笔状态>`。
  **参数 1 是强制重发，不是强制开笔**；enable = 蓝牙连接 && !充电 && !游戏模式。
- v38 下载并真正检查 ReK 后，先重发此邮箱命令，再发布 firmware_loaded/awake 和开 IRQ；
  去除 v37 正常启动额外的 `0x51` clear（这是邮箱子命令字节，不是 `0x60` reset state）。
  原 CRC/级联复制/校验路径、正确 CSOT、竖屏范围、108 字节点报保持不变。
- 首个 bad-checksum / reset-ESD 全 108 字节包 + 固件尝试序号、错误值缓存；
  `spi0.0/bringup_reports` 只读缓存、不增加 SPI；最新真实 reset state 5 字节也缓存。
  原厂六个签名字节可分别 FD/FE，现已识别混合情况；两次恢复上限不变。
- **这是原厂协议差异修正，不是根因已确定/触摸已修好；没有添加猜测的 0xa5 写入。**
- `/tmp/opencode/v38-touch-mailbox/out` 是独立可写 O= 克隆，无共享 inode；
  clang-r510928、-j12、#176，仅外部 touch/preserve 模块重新构建。
- 28 触摸生产 C/静态测试 + 56 打包回归 = **84/84**；独立验证
  423 模块、430 manifest、26,737 import CRC、2,550 export CRC 全匹配。
  相对 v37 仅 touch/preserve CPIO 内容变；boot/Image/config/DTB/BootConfig/cmdline不变。
- 候选 `dist/bringup-normal-qseecom-fs-release-v38-20261123-touch-mailbox/`：
  boot `3e045baab2e9bf9c0ee97863ab5d9272de43a78219320f41dadd5e13288a9cec`（54,308,864B）；
  vendor_boot `5e030bc1c5f9960277096d2a3ab45c0a69ecbe5bea9a7130412df0aeeadde5d1`（29,286,400B）。
- 证据/源码 before-final/构建/独立校验：`dist/host-touch-mailbox-review-20261123-01/`。
  `FINDINGS.md` 明确已观察/推断/未知；**未刷写、未启动、未获授权，未提交或推送。**
- 旧热日志中有 9,637 条 init syscall 失败打印，源码是无界 PID1 debug 打印；
  top 约516% non-idle、290% sys，logd 22.5%；这是潜在开销证据而非热根因证明。
  cmdline performance 默认不证明实际 policy；本轮未改 governor/调试打印/保护机制。
  发热仍未解决，不能全部归因已停用的触摸 IRQ。
- 新测试必须先新单次授权、冷却、短时读温度；建议 CPU zone >=80℃、电池>=40℃或
  快速升温/触摸恢复耗尽/传输异常立即停并让用户手动回 fb，不继续收集到过热。

## 2026-11-23 15:21 v37 实测失败：可开机，触摸保护停用，发热未解决

- 单次 stage `dist/trial176-v37-touch-csot-safe-20261123-151906/`：boot_a/vendor_boot_a
  两次均完整 OKAY；normal reboot 一次。**授权已消费，不补刷、不重启/重放、不热重载。**
- `sys.boot_completed=1`、bootanim stopped、SELinux Enforcing。
- 正确 CSOT 固件 PID 5973 下载/握手后仍出现 reset 签名；缓存状态
  `loaded=0 error=-84 irq=0 recoveries=2/2 valid=0 bad=3 resets=4`。
  -84 是本驱动给 FD/FE reset 签名赋的 EILSEQ，不能直接等同 CRC 比特错误。
- 有限恢复确实停用触摸 IRQ（计数最终 7），**这不是触摸修好**。
- 电池温度 31.6→33.0℃；CPU thermal zone 约 60–74→72–86.8℃。**发热未解决。**
  touch IRQ 已关闭，top 同时有微信/media/hwservicemanager/system_server 的高负载；
  不能把剩余发热全归因触摸，也不能据一张 top 快照认定应用是根因。
- 证据 `dist/host-touch-csot-safety-review-20261123-01/runtime-root-v37-20261123-152120/`，
  结论 `RUNTIME-RESULT-v37.md`。已停止设备端测试，请用户手动回 fastboot、断充电冷却。
- 后续先离线核对原厂 CRC reboot latch / 点报包握手；不盲写0xa5、不跳校验/伪造ready。
  新版本需要新单次授权。

## 2026-11-23 v37：修正前面的触摸误判；单次测试准备就绪

- **前面的“稳定/触摸可用”结论被后续日志否定**：v36/TM 热加载仍会每秒下载固件，
  FD 错误刷屏 + FIFO99 IRQ 线程导致明显额外 CPU 负载，用户反馈持续发热、触摸间隔很长。
- **固件映射重新核实为 42→CSOT、36→TM**：板级源码明确指出错误固件会镜像半屏。
  “TM 能短暂出事件”不证明它是正确固件。原厂 `nt36532_touch.ko` 从未 shadow 的
  vendor_dlkm_a 只读提取，SHA `6260743c…`；原厂确实读取 108 字节扩展报包。
- Android 实测 viewport 是 1800×2880 竖屏、orientation=0，不应为猜测的横屏对调 X/Y。
- v37 保留原内核/boot，触摸 IRQ 用 NO_AUTOEN 初始屏蔽，等待真实 post-unblank；
  检查下载/CRC 寄存器/REK/状态握手，保留 CRC 与 watchdog。
  FD/FE/77 到来立即屏蔽 IRQ，**整个模块生命周期最多两次恢复**，失败/用尽留 IRQ-off 错误态。
  去掉 FIFO99、每报包多行错误刷屏及 active panel 后的 engineering reset；
  `spi0.0/bringup_status` 只读缓存，不访问 SPI。
- host 75 tests + 7 flash-tool tests passed；独立 423 模块/430 manifest，26,737 导入 CRC 全匹配。
- 候选 `dist/bringup-normal-qseecom-fs-release-v37-20261123-touch-csot-safe/`：
  boot `3e045baa…`（v36 字节相同）、vendor_boot `eaed487a…`。
- 证据/脚本 `dist/host-touch-csot-safety-review-20261123-01/`。
- 用户已进 fastboot 且明确授权“分析完直接刷入测试”：只写 boot_a/vendor_boot_a 各一次、
  一次 normal start，失败不重试/不自动回刷；实际结果等待记录。

## 2026-11-23 13:35 ✅/⚠ 触摸真因：host-download 固件 + TM 型号（v34 待刷）

- v32 虽然 probe 成功、输入设备注册，但芯片是 **host-download（无 flash）** 型号，固件没下载时
  永远不产生触摸中断（IRQ 计数恒 0）。
- v33 打开固件下载后，自动选了 **csot** 固件（PID 0x5973）→ 芯片不停 `Recover for fw reset, FD`，
  驱动每 200ms 重下固件，死循环。**liuqin 的 m81_42 面板实际对应 TM 固件（PID 0x5974）**。
- 修正：42→TM、36→CSOT；resume/WDT/boot 下载前都先 `nvt_eng_reset()`（cascade 双芯片同步），
  panel unblank 后延迟 500ms 再 resume。
- 实测（热加载）：TM 固件下载成功后 `fw_ver=0x19, PID=0x5974`，无 FD 循环，`getevent` 抓到
  完整多点触控事件（ABS_MT_POSITION_X/Y、BTN_TOUCH、slot 1 双指）。息屏/亮屏后会有约 1.5s
  的恢复重试，然后稳定。
- v34：面板映射修正 + eng_reset（boot `3e045baa…`、vendor_boot `f1d68977…`）。
- 后续问题：息屏/亮屏后（panel notifier 未触发时）WDT 只重下固件无法恢复，会进入
  FD 死循环；且触摸原生坐标是 1800x2880（竖），Android 是 2880x1800（横），需要 X/Y 对调。
- v35 修正（`dist/bringup-normal-qseecom-fs-release-v35-20261123-touch-xy/`）：
  - WDT 不再在 IRQ 线程里内联下载，改为 workqueue 里做**完整重初始化**：
    `nvt_irq_enable(false)` → `ts->lock` → pinctrl active → `nvt_eng_reset()` →
    `nvt_ts_check_chip_ver_trim_loop()` → 下载 → `nvt_check_fw_reset_state(REK)`；
    注意 **必须先 disable_irq 再拿 ts->lock**，否则线程化 IRQ 等锁会造成死锁（已踩坑）。
  - 触摸 ABS_MT_POSITION_X/Y 对调（X 上限 28799、Y 17999）。
  - boot `3e045baa…`、vendor_boot `562ba055…`；CRC 全对，423/430。
- 待验证：X/Y 对调后是否还需要镜像（flip）；screen off/on 后 WDT 完整重初始化能否恢复。

## 2026-11-23 13:00 ✅ 触摸/手写笔可用（移植 pipa 的 nt36532）

- DT 最终节点是 `novatek@0`（compatible `novatek,NVT-ts-spi`，带 irq-gpio/pinctrl/panel/笔支持），
  但内核原本没有 SPI 驱动（自带的 novatek-nvt-ts 是 I2C 版）。
- 从 MiCode `pipa-t-oss` 取 `drivers/input/touchscreen/nt36532/`（nt36xxx*.c/h）移植到 6.6：
  - 修 `of_get_named_gpio_flags`（6.6 删除）、`proc_ops`、SPI `.remove` 返回值、-Werror 系列
  - DRM notifier / MIUI 特性胶水编掉；vendor 的 `touch_irq_boost`/`lpm_disable_for_dev`/
    `dsi_panel_doubleclick_enable` 空实现；`dsi_panel_lockdown_info_read` 改为可选 stub
  - 合并成单个 `nt36532.ko`
- **关键硬件差异**：liuqin DT 没有 `novatek,config-array-size`（pipa 的多面板固件表）→ 驱动 probe
  直接 -EINVAL；且默认固件是 m82（liuqin 是 m81）→ 已把 config-array 变为可选、`BOOT_UPDATE_FIRMWARE=0`
  （`nvt_update_firmware` 直接返回错误，绝不刷固件）。
- 结果（v32）：`spi0.0` 绑定 `NVT-ts`；`/dev/input/event5 = NVTCapacitiveTouchScreen`、
  `event6 = NVTCapacitivePen`；Android InputReader 识别为 KEYBOARD|TOUCH|TOUCH_MT，Enabled。
- 交付：`dist/bringup-normal-qseecom-fs-release-v32-20261123-touch2/`
  boot `1ab6b818…`、vendor_boot `d2c242c6…`；stage `dist/trial176-v32-touch2-20261123-125925/`。

## 2026-11-23 12:40 ✅ v30 电量计正常（vendor QTI 充电协议）

- 上游 `qcom_battmgr`（OSS 6.6 协议）读 liuqin ADSP 充电固件数据错乱（0V、温度当电量）；
  改为：关 `CONFIG_QCOM_PMIC_GLINK`/`BATTERY_QCOM_BATTMGR`，给 `qti_pmic_glink` 增加
  `qcom,pmic-glink` of_match（DT 节点名），走 5.10 验证过的 `qti_battery_charger`。
- 结果：`/sys/class/power_supply` = battery/usb/wireless；`dumpsys battery`：
  present=true、level=70、voltage=4039mV、temp=33.0℃、status=2(charging)、health=2、charge_counter=5193000。
- 候选 `dist/bringup-normal-qseecom-fs-release-v30-20261123-qti-charger/`
  boot `1ab6b818…`、vendor_boot `91d03fd2…`；stage `dist/trial176-v30-qti-20261123-123850/`。
- v27 失败教训：`pmic_glink_altmode` 在上游 DT 缺失时会 NULL deref（已从 Makefile 去掉，勿再编）。
- 仍缺：触控（spi0.0 未绑 fts）、蓝牙（无 hci0）、WiFi（内核无 qcacld）、相机（内核无 camera 驱动）、
  开机动画/关机花屏（桌面正常）。声音经 scrcpy 可听，扬声器待实测。

## 2026-11-23 12:22 ✅ v26 成功进入桌面（boot_completed=1）

- v25（QDSP6/APR 模块）+ v26（machine_dlkm 过滤本机不存在 codec）后：
  - `sys.boot_completed=1`、`init.svc.bootanim=stopped`
  - 声卡注册成功：`/dev/snd/controlC0` + 大量 `pcmC0D*`
  - `soundtrigger` / `soundtrigger_middleware` 服务注册，`StartSoundTriggerMiddlewareService` 不再卡死
  - 桌面/设置可正常显示；`screencap` 抓图渲染正常（设置-声音页）
- 关键结论：6.6 内核必须把 `CONFIG_SND_SOC_QCOM=m`、`CONFIG_QCOM_APR=m`、`CONFIG_SND_SOC_QDSP6=m`
  编出来（q6afe/asm/adm/core + apr），且 vendor `machine_dlkm` 的 dai link 要丢弃本机没有 enabled DT 节点的
  codec（wcd937x/swr-dmic/swr-haptics/btfmslim/ext-disp），否则声卡永久 `-EPROBE_DEFER`。
- 现状（实测）：
  - WiFi：**没有 wlan0**，内核模块里没有 qcacld/cnss2 驱动（只有 wl2866d 供电），用户态 `IWifi` 也缺 → 不可用
  - 蓝牙：用户态在（`android.hardware.bluetooth@1.0-service-qti`、`com.xiaomi.bluetooth`、`bluetooth_manager`），
    `cmd bluetooth_manager enable` 返回 Success 但 State 仍 OFF，待查（A17 期望 AIDL `IBluetoothHci`，vendor 是 HIDL 1.0）
  - 手写笔/触摸：`/dev/input/event0..7` 存在，`fts_touch_spi`+`xiaomi_touch` 已加载；`persist.stylus.palm.reject=1`
- 交付物：`dist/bringup-normal-qseecom-fs-release-v26-20261123-machine-codec-filter/`
  boot.img `d36f933b…`、vendor_boot `acd9cdfa…`；stage `dist/trial176-v26-codecfilter-20261123-121754/`。
- 待确认：花屏是否随这次进入桌面消失（截图干净不代表面板信号没问题，需用户看屏）。

## 2026-11-23 12:00 真正的启动卡点定位：内核没编 QDSP6/APR，声卡注册不了

- v24b（#176 + 关串口）刷入成功，REC 里 **adb 可用**（`2e5e4cfd recovery`），确认串口占用问题已解决。
- REC root 只读抓取结论（`dist/host-audio-core-compat-review-20261122/rec-vendor-20261123-115021/`、
  `rec-dt-debugfs-115940/`、`rec-live-20261123-115312/`）：
  - vendor 侧 HAL 都在（`android.hardware.audio.service_64`、allocator、wifi、soundtrigger impl 等）；
    `/vendor/apex` 不存在属正常（扁平 vendor）；`manifest_cape.xml`。
  - Android 正常启动下 audio HAL 报 `PAL: No audio mixer` → `/dev/snd` 只有 timer，**没有声卡**；
    audio HAL `adev_open` 失败 → 不注册 `audio.core`/`soundtrigger3` → system_server 卡
    `StartSoundTriggerMiddlewareService` → watchdog 循环。
  - 内核证据：`/sys/kernel/debug/devices_deferred` 里就是 `soc:spf_core_platform:sound`；
    `/sys/kernel/debug/asoc/dais` 只有 codec DAI（wcd938x、cs35l41 x4、lpass-cdc、stub、dummy），
    **没有任何 `msm-dai-q6-*` CPU DAI**。
  - 最终 DT（dtbo idx15=liuqin overlay）：`qcom,wsa-max-devs = 0`（WSA 宏 status=disabled），
    功放是 cs35l41（i2c 2-0040/2-0043/5-0040/5-0041，已注册为 component）；
    `asoc-codec-names` 里的 wsa-codec1/2 因 max-devs=0 不参与。
  - 配置根因：`# CONFIG_SND_SOC_QCOM is not set` 且 `# CONFIG_QCOM_APR is not set`。
- **v25 构建中**：`QCOM_APR=y`、`SND_SOC_QCOM=y`、`SND_SOC_QDSP6=y`（全部 builtin，
  olddefconfig 只把 QCOM_PDR_HELPERS/PD_MSG/QMI_HELPERS 由 m 变 y；不新增 .ko、不改 ramdisk/manifest）。
  仍用 `KBUILD_BUILD_VERSION=176`（preserve 身份检查是 `"#176 "`）。ramdisk 里的 `qmi_helpers.ko`/
  `qcom_pdr_msg.ko` 会变成 builtin 后重复加载报 EEXIST，init 跳过即可。
- 待办：v25 打包 → 校验 412 模块 CRC/镜像 → 用户授权后配对刷 → 看是否到桌面。

## 2026-11-23 11:45 v24（关串口）已配对刷入，未自动重启；等进 recovery 用 adb 抓 /vendor

- 关键结论（v20/v23 日志，多个 system_server 1361→4198→9333→10885）：主线程最后都停在
  `SoundTriggerMiddlewareDefaultHalFactory: Connecting to default soundtrigger-V2.x.ISoundTriggerHw`，
  60s 无进展被 Watchdog 杀 → 重启 → 永久循环，`sys.boot_completed` 永不置位。
  同时缺一大批 AIDL/HIDL HAL：soundtrigger3/@2.0、audio.core.IModule、audio.effect.IFactory、
  graphics.allocator.IAllocator、boot.IBootControl、media.c2.IComponentStore、wifi.IWifi、sensors@2.1；
  设备实测 `/vendor/apex` 不存在。
- **对照实验**：用户用原厂 5.10（`incoming/liuqin/boot.img` 5.10.236 + `vendor_boot.img` 352×5.10-GKI 模块）
  **完全正常进桌面** ⇒ system+vendor+/data 没问题，问题在我们 6.6 启动链。
- **串口根因**：不是 cmdline，而是内核 `CONFIG_USB_G_SERIAL=y`（老式 Gadget Serial 0525:a4a7）
  + `CONFIG_U_SERIAL_CONSOLE=y` 启动即占 UDC，Android `g1`(adb) 绑不上（rec 也用同一内核）。
- **v24 `dist/bringup-normal-qseecom-fs-release-v24-20261123-no-serial/`**（#177，`6.6.144-4k+`）：
  只改 4 行 config（G_SERIAL y→n、U_SERIAL_CONSOLE y→n、BUF_SIZE 删、F_OBEX y→n）
  + vendor cmdline 去掉 `console=ttyGS0 g_serial.*`；vendor ramdisk/lz4/14-DTB/boot ramdisk/412 模块/
  preserve manifest 与 v23 逐字节相同；412 模块 26221 条 `__versions` CRC 对 #177 `Module.symvers` 0 不匹配。
  boot.img `21dde95f…` 54,308,864B；vendor_boot `f57cd4b6…` 29,011,968B。
- 单次授权 `new-single-test-authorization-v24.md` sha `262c18a1…`；stage
  `dist/trial177-v24-noserial-20261123-114536/`：**boot_a + vendor_boot_a 各写一次均 OKAY，未自动重启**（`no_retry`）。
- 下一步：用户进 recovery（`fastboot reboot recovery` 或按键），主机 `adb devices` 应能看到；
  跑 `capture-rec-vendor.py` 只读抓 `/vendor/etc/init`、`/vendor/bin/hw`、`/vendor/etc/vintf/manifest.xml`、
  `/vendor/apex`、`mount`、`dmesg`，判定 HAL 是 vendor 本来没有还是 6.6 启动链没加载。

## 2026-11-23 11:10 v23 单次测试已启动（后台 sh_20661ddbd001zYrHqgVfdqodDT）：vendor_boot 用原厂 14-DTB 集合修花屏

- **重大定位**：原厂 `incoming/liuqin/vendor_boot.img` 的 DTB 是 **14 个 DTB 集合**，分两档：`sde-highest-bank-bit=<8 3 7 2>`(bank3/0x103e) 与 `<8 2 7 1>`(bank2/0x102e, speed-bin=0)；`initial-pwrlevel` 也不同。
  我们 v16/v20/v21 用的是**内核重建的单个 481017B DTB（bank3）**，不等于原厂任一。若本机是 bank2 档 → UBWC 配置错 → GPU 合成花屏（recovery 用原厂 DTB 选对档 → 干净）。这与用户「recovery 干净」「配置在 vendor_boot」一致。
  （另核实：该 DTB 与我们重建 DTB 的显示/GPU/DDR/时钟属性几乎全同、仅 ~22 行差异；14 个 stock DTB 之间才是 bank/pwrlevel 差异。）
- **v23 候选** `dist/bringup-normal-qseecom-fs-release-v23-20261123-stock-dtb/`：vendor_boot `9ca8c07b…`（29,011,968B）=
  原厂 14-DTB 集合 + 我们修复后的 ramdisk（fixed msm_drm + preserve 摘要）+ 我们 cmdline（串口+loglevel=4）；boot.img/Image/38 模块 byte-exact。工具链 `flash-fs-v23.py`（verify_candidate 校验 stock 14-DTB 集合、ramdisk 内 fixed 模块、cmdline、boot.img==v18）、`test_flash_fs_v23.py` 20 项 OK。
- sudo 密码已由用户改为 **123455**（原来的 0 失效）；prepare/single-test 需 root，用 `python subprocess input=b"123455\n"` 喂 `sudo -S`（shell 管道不可靠）。
- v23 stage 冻结：`dist/trial176-fs-v23-20261123-111002/`（plan_sha256 `c63174d5…`，devnum2，授权未消费）。单次测试后台运行中，后台不轮询，等完成通知。
- 预期：若花屏是 DTB bank 档位导致，换回原厂集合后应消除花屏。

## 2026-11-23 10:44 v21 单次测试已启动（后台 sh_2064a9eb6001eUet74H8y2ljSb）：降串口刷屏，消费授权→配对刷→普通启动一次

- 用户报告（v20 期间手动测试）：**现在可以进 recovery、无触摸、不重启**；用户已进 Fastboot（7-1/18d1/d00d/devnum9）并“刷入”。
- v21 stage 冻结：`dist/trial176-fs-v21-20261123-104439/`（plan_sha256 `ba5a85db…`，sole_reader=[], 授权未消费）。
- `single-test-v21.py --stage …` 已 sudo 后台启动：validate_stage + verify_candidate（含 vendor_boot 头 cmdline 校验 loglevel=4 且无 ignore_loglevel、ramdisk 内 fixed msm_drm + preserve 摘要、boot.img==v18 且 oops=panic、dsi_ctrl 源码），
  再 bootloader_usb 一致后创建 `new-single-test-authorization-consumed-v21.json`（消费授权），随后 flash executor（≤620s）+ 只读查询。
- 预期：console 变干净（INFO 刷屏消失）；启动行为与 v20 相同（是否进 rec/桌面取决于 vendor 层）。完成后用干净串口读 /proc/device-tree、DRM 模式、GPU UBWC，精确诊断花屏。
- 失败/身份不符/超时/不确定即停，不重连/不补 boot/不重放。后台不轮询。

## 2026-11-23 10:55 v21「降串口刷屏」候选就绪（仅改 vendor_boot 头 cmdline），20 项 host 测试 OK，等用户进 Fastboot 新单次授权

- 用户选择「先降串口刷屏再回来诊断花屏」。刷屏源：`arch/arm64/kernel/syscall.c` 的 liuqin 调试 `pr_info("init: syscall %d failed")` + cmdline `ignore_loglevel`。
- 方案：**纯 vendor_boot 头 cmdline 字节补丁**——把末尾 `ignore_loglevel`(15B) 同长替换为 `loglevel=4`(15B)；vendor_boot 头 cmdline 在最后解析，loglevel=4 生效 → INFO 刷屏消失，WARN/ERR 保留。不改内核/Image/模块/ramdisk/DTB。
- 候选 `dist/bringup-normal-qseecom-fs-release-v21-20261123-quiet-console/`：
  - vendor_boot.selfdt.img `e71838bf…`（23,048,192B，仅 cmdline 字段变；ramdisk/DTB/table 与 v20 byte-exact）
  - boot.img/Image/38 模块/config/symvers 与 v20/v17 byte-exact；仍含 dsi_ctrl 修复与 preserve 摘要修复
  - 独立核验全通过（PROOF `3a088706…`）
- 工具链 `flash-fs-v21.py`（verify_candidate 额外校验 vendor_boot 头 cmdline 含 `loglevel=4` 且无 `ignore_loglevel`）、`new-single-test-authorization-v21.md`（未消费）、`prepare/single-test/postquery-after-v21.py`、`test_flash_fs_v21.py` **20 项 OK**。
- 预期：下次启动 console 明显变干净 → 可干净读取 `/proc/device-tree`、DRM 模式、GPU UBWC 等，再精确诊断花屏。等用户进 Fastboot 并“刷入”，先 prepare-fs-v21.py 再 single-test-v21.py。

## 2026-11-23 10:35 本阶段已固化归档（用户选择“先固化并归档成果”）；不再刷写

- 归档总览：`dist/host-audio-core-compat-review-20261122/ARCHIVE-20261123-v20-boots-android.md`
  （结论、v20 基线 SHA、修复、证据、剩余根因、复现要点、约束遵守、后续 TODO）。
- 证据目录：`dist/host-audio-core-compat-review-20261122/archive-20261123-evidence/`
  （`v20-console-01.log`、`v20-logcat2.raw`、`v20-events.raw`、`v20-firmware-probe.raw`、`m81-panel-overlay.dtb`、`m81-panel.dts`）。
- 面板权威参数：`dist/host-audio-core-compat-review-20261122/display-panel-config/panel-m81.json`
  （1800×2880 双 DSI，120Hz，DSC 450×20/8bpp/2 slices/link）。
- 基线候选 `dist/bringup-normal-qseecom-fs-release-v20-20261123-preserve-digest/`（boot.img `717aead2…`、vendor_boot `6596bca5…`）。
- 本阶段成果：6.6 内核可启动 Android 到开机动画；UFS/super/system/vendor 挂载、SELinux Enforcing、system_server/SurfaceFlinger/BootAnimation 起来；串口 `ttyACM0` + UID2000 shell + `logcat -d` 可用。
- 剩余（独立后续阶段，见归档）：boot 未完成（FastRPC/fastrpc 节点、iorapd/audio/camera HAL 崩溃刷屏）、显示花屏（DSC/双 DSI 分割 or GPU↔SDE UBWC）、adb 不可用（UDC 被串口 gadget 占用）。
- 未再刷写/未改 data/keys；设备当前仍运行 v20（停在开机动画）。

## 2026-11-23 10:18 **重大里程碑：v20 成功启动 Android（开机动画）**，仅剩显示花屏

- v20 实机：**有 USB 串口/adb**（`liuqin: ffs adb active`），串口日志 `capture/console-01.log` 已 1 万多行、跑过 ~90s，**无 panic**。
- 日志证明整条链路通了：`Kernel 6.6.144-4k+ #176` → `init first/second stage` → `liuqin-ramdisk-preserve: actually copied and readback-verified 419 files`（**preserve 摘要修复成功**）
  → 挂载 `/metadata`、`/system`(sda17)、`/vendor`、super → SELinux **Enforcing** → `system_server`、`zygote`、`servicemanager`、`logd`、`audioserver`、`apexd`、`SurfaceFlinger(android.anim)`、`BootAnimation`。
- 显示已出画面：`SDE_FIRSTCOMMIT dsi set_mode ret=0`、`dsi-ctrl-0/1 Probe successful`、`Successfully bind display panel 'qcom,mdss_dsi_m81_42_02_0b_dualdsi_dsc_lcd_video'`。
  `dsi_panel_get_mode ... topology lm:2 comp_enc:2 intf:2`（双 DSI + 双 DSC + 视频模式）。scanout：UBWC modifier `0x500000000000001`、1856×2880、pitch7424、10-bit `AB24/XB24`。
- **UBWC/DDR 选择已正确**：`SDE_UBWC_CONFIG ddr_type=8 ... highest_bank_bit=3 swizzle=6`，`SDE_UBWC_HW static_expected=103e static_read=103e`（0x103e 正是 v14/v15 记录中 type8 的正确值；旧桩零端口会给 0x102e）。
  即前序「真实 DDR/UBWC 选择缺陷」在当前树已修好，**不是本轮花屏原因**。
- 用户报告：**有开机动画，但仍花屏**。花屏描述：**竖条噪声、完整一帧、开机动画一直在动**。
  → 整帧内容在、被纵向条带噪声污染，最像 **DSC slice 配置 / 双 DSI split 映射 / UBWC tile** 的静默不匹配。
- 已从串口核对：`SDE_FIRSTCOMMIT regdma poll ret=0 status=10000 expected=10000 error_status=0`（提交链无错误）；`dsi-ctrl` 的 -517 都是早期 deferred、后来 Probe successful。
  面板 DT 不在 vendor_boot selfdt（481017B, SHA3688ccb0…）里（只有 `sde-highest-bank-bit`/`dsc-enc`/`slice`），面板节点 `m81_42_02_0b` 不在此 DTB（应在 stock dtbo，未改动）。
- 花屏非报错型，难以仅凭日志定因；可选路径：①继续在 msm_drm.ko（及可能 msm_kgsl.ko）做受控显示实验（DSC/双DSI/UBWC tile，每次一变、各需新授权刷写）；②先验证整机其它可用性（触摸/WiFi/音频/稳定性）暂放花屏；③只读取回 dtbo 面板 DT 对照参数。
- **v20 单测首次完整成功**：`v20_pair_boot_capture_query_completed`（rc0、postquery rc0）；串口 `ttyACM0`、抓满 240s/1,544,464B（capture_timeout=主动到期）；writes_confirmed boot_a+vendor_boot_a。stage `dist/trial176-fs-v20-20261123-101308/`。
- 反编译 vendor_boot selfdt DTB：`mdss_mdp` 节点含 `sde-ubwc-version=<0x400>`、`sde-ubwc-swizzle=<0x06>`、`sde-ubwc-static=<0x01>`、`sde-highest-bank-bit=<0x08 0x03 0x07 0x02>`、`sde-dsc-enc=<0x100 0x200 0x100 0x200>`、`sde-intf-type="dp","dsi","dsi","dp"`。
  **面板节点 m81_42_02_0b 不在该 DTB（在 stock dtbo，未改）**；合成帧来自 GPU(KGSL) 写 UBWC → SDE 解码 → DSC 编码 → 双 DSI。花屏可能是 GPU↔SDE 的 UBWC 配置不一致或 DSC/双 DSI split。
- boot 状态：到 `BootAnimation` 但 ~240s 内未见 boot_completed；`iorapd` crash-loop、`vendor.camera-provider-2-7` SIGABRT、audioserver 重启、`UDC dwc3 bind -16` 循环。SELinux Enforcing 有若干 system_server 读 vendor_default_prop 的 denied。
- **串口 console 有 shell（UID2000 shell，`logcat -d` 可读）**：adb 不可用（UDC 被 `0525:a4a7 Gadget Serial` 占用，adb ffs bind -16）。
- boot 卡点（logcat + 内核）：
  - `sys.boot_completed` 空（10+ 分钟仍未完成）；`keystore2 await_boot_completed Pending 500s`；system_server 慢/重启（SystemServerTiming pid 9333 缓慢推进，pid 4198 此前已消失）；`iorapd` restarting → `sys.init.updatable_crashing=1`。
  - **DSP/FastRPC**：rpmh CX/MX regulator 都 bound；**固件并不缺失**——`adsp.mdt/adsp.b01…` 先 `Direct firmware load ... -2` 再 `Falling back to sysfs fallback` → `ueventd: found /vendor/firmware_mnt/image/adsp.mdt` **成功加载**、`remoteproc0: Booting fw image adsp.mdt`、`gpr-lite probe success`。真正的问题是 **FastRPC 设备节点/驱动**（`adsprpcd` `open_device_node failed errno 2`）与 adsp SSR/fastrpc 层，vendor 用户空间 HAL 也随之崩溃；`/dev` 无 fastrpc 节点 → `adsprpcd`/`sscrpcd`/audio HAL 每 25ms 崩溃重启，刷屏/占 CPU，拖 system_server。
  - `vendor.audio-hal`/`camera-provider` SIGABRT；图形 `IAllocator`/`media.c2` HAL 注册问题。
- 结论：内核/引导主线基本打通，但「到桌面可用」主要受 **vendor 用户空间 HAL + DSP 固件分段缺失** 阻塞，超出纯内核模块修改范围，需另议（继续查 DSP 固件/目录 vs 固化成果 vs 花屏）。串口刷屏使交互诊断困难。
- 前序资料：`dist/host-display-ubwc-review-20261122-183952/README.md`（v14/v15 DDR/UBWC 分析、0x103e vs 0x102e、v15 未刷）。`/memory/ddr_device_type=8`。
- 仍在跑的 v20 单测（后台，≤620s）会自行结束并做只读查询；**不要重启/断电**。

## 2026-11-23 10:13 v20 单次测试已启动（后台 sh_2062dbf5d0011gA4ltVlujcSE2）：preserve 摘要更新，消费授权→配对刷→普通启动一次

- 用户回“刷入”；设备在 Fastboot（7-1/18d1/d00d/devnum7，与冻结 bootloader_usb 一致）。
- v20 stage 冻结：`dist/trial176-fs-v20-20261123-101308/`（plan_sha256 `3b5daa8c…`，sole_reader=[], 授权未消费）。
- `single-test-v20.py --stage …` 已 sudo 后台启动：validate_stage + verify_candidate（含从 vendor_boot 解出 preserve 模块核对 padded 摘要、msm_drm==fixed+pad、boot.img==v18 且 oops=panic、dsi_ctrl 源码含修复），
  再 bootloader_usb 一致后创建 `new-single-test-authorization-consumed-v20.json`（消费授权），随后 flash executor（≤620s）+ postquery（只读五段）。
- 预期仍 `no_console`；核心证据=用户拍照。preserve 校验通过后 init 应继续（UFS 已就绪），可能进入 Android；若仍 panic，oops=panic 给新栈。
- 失败/身份不符/超时/不确定即停，不重连/不补 boot/不重放。后台不轮询；完成后核对 flash-result/writes_confirmed/reboot/capture。

## 2026-11-23 10:10 v19 实机结果：显示+UFS 修复成功；仅剩 ramdisk-preserve 清单旧摘要；v20 候选已就绪（20 项 host 测试 OK）

- v19 照片 OCR（`oops=panic` 屏）显示 **dsi_ctrl 修复生效**：`dsi-ctrl-0/1: Probe successful`、显示面板与 `msm_drm` 全部绑定、
  **`ufs probe ready` / `ufs platform ready` / `ufs hba ready` / `ufs variant ready`**、`geni i2c probe -> 0`、`Registered WAIPIO ICC`；**不再有 dsi_ctrl Oops**。
  （dwc3 USB 仍 `-517 at stage 5`，与本次阻塞无关。）
- 新阻塞：`liuqin_ramdisk_preserve.ko` 编译内置清单仍记**旧 `msm_drm.ko` 摘要** →
  `FAIL source size/type/digest /lib/modules/msm_drm.ko errno=-5` → `usbfail liuqin_ramdisk_preserve.ko load failed (-5)` → `init exit_group(127)` → panic。
- 定位：`tools/liuqin/module_handoff/kernel/liuqin_ramdisk_preserve.c` 的 `handoff_file{source,destination,sha256,bytes,label}`；
  清单 `sha256` 为字符串，比较用 `strcmp(hex, item->sha256)`。部署模块里旧摘要 `cd169690…` **恰好出现一次**，
  padded 修复模块 sha 为 `aaa1cb49…`（8,090,848 补零到 8,099,168），`bytes` 不变 ⇒ **同长度替换该摘要字符串即可**（等价重新生成清单）。
- v20 候选 `dist/bringup-normal-qseecom-fs-release-v20-20261123-preserve-digest/`：
  - boot.img 与 v19/v18 byte-exact（`717aead2…`，oops=panic）；Image 与 v17 byte-exact；38 模块/config/symvers byte-exact。
  - vendor_boot.selfdt.img **6596bca5…**（23,048,192B）：cpio 中 `liuqin_ramdisk_preserve.ko` 清单 `cd169690…`→`aaa1cb49…`（同长替换）；
    msm_drm.ko（fixed+pad）保持不变；DTB/其余 cpio 字节不变。
  - `package-v20-preserve-digest.py` 打包；`verify-v20.py` 独立核验全通过（PROOF `90807178…`：preserve 新摘要唯一/旧摘要 0 次/preserve==patched、
    cpio 仅 preserve 区变化、module==fixed+pad、DTB 保留、boot/Image/模块/config/symvers byte-exact）。
- 工具链 `flash-fs-v20.py`（verify_candidate 额外从 vendor_boot 解出 preserve 模块并核对 padded 摘要、md5…）、
  `new-single-test-authorization-v20.md`（未消费）、`prepare/single-test/postquery-after-v20.py`、`test_flash_fs_v20.py` **20 项全过**。
- 等用户进 Fastboot 并“刷入”：`prepare-fs-v20.py` + `single-test-v20.py`（消费新授权、配对刷一次、普通启动一次）。
  这是**最后一道门**：preserve 校验通过后 init 应继续，UFS 已就绪，可能进入 Android。`new-single-test-authorization-consumed-v20.json` 未创建。

## 2026-11-23 10:08 v19 单次测试已启动（后台 sh_20628c65f001B1bxvZRK96RqKm）：dsi_ctrl NULL-pdev 修复，消费授权→配对刷→普通启动一次→有界采集

- 用户回“刷入”；设备在 Fastboot（7-1/18d1/d00d/devnum6，与冻结 bootloader_usb 一致）。
- v19 stage 冻结：`dist/trial176-fs-v19-20261123-100742/`（plan_sha256 `b5d4fb5b…`，sole_reader=[], 授权未消费）。
- `single-test-v19.py --stage …` 已 sudo 后台启动：validate_stage + verify_candidate（proof、镜像身份、carry byte-exact v17、
  boot.img==v18 且 cmdline oops=panic、**vendor_boot 内确有 fixed 模块==fixed+pad**、dsi_ctrl 源码含修复），
  再 bootloader_usb 一致后创建 `new-single-test-authorization-consumed-v19.json`（消费授权），随后 flash executor（≤620s）+ postquery（只读五段）。
- 预期仍 `no_console`（未修串口）；核心证据=用户拍照。修复生效则不再有显示驱动 Oops、UFS 有机会绑定→分区→init 挂载；
  若仍 panic，oops=panic 会给出新调用栈。失败/身份不符/超时/不确定即停，不重连/不补 boot/不重放。
- 后台不轮询；完成后核对 flash-result/writes_confirmed/reboot/capture。

## 2026-11-23 09:20 v19 dsi_ctrl NULL-pdev 修复候选已就绪（重编 msm_drm.ko 替换进 vendor ramdisk），20 项 host 安全测试 OK，等用户进 Fastboot 新单次授权

- 用户选择“修 + 重编 msm_drm.ko + 保留 oops=panic”。已实现修复：`dsi_ctrl_dev_probe()` 在 `devm_kzalloc` 后立即 `dsi_ctrl->pdev = pdev;`，
  并删除末尾重复赋值，使 `clocks_deinit`/`supplies_deinit` 的失败清理路径都有合法 `pdev`。源码位于
  `android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm/dsi/dsi_ctrl.c`（另有既有 debugfs_create_bool 改动）。
- 重编 `msm_drm.ko`（`build-display-v19-pdevfix.py` + `resume-display-v19-pdevfix.py`，外部模块、KASAN、mmrm 符号、原 #176 BTF 基线）：
  未 strip 29,289,616B，**ABI 完全一致**（vermagic `6.6.144-4k+ SMP preempt mod_unload modversions aarch64`、layout 1408、imports 670、depends 相同、BTF base 133929）。
  遇到 `scripts/module.lds` 缺失（`make Image` 不生成）导致 `.ko` 链接失败，已生成后重链成功。
  `llvm-strip --strip-debug` 后 **8,090,848B**（≤ 部署版 8,099,168B），build-id **991628f34b2f2db4a4e6691c5227b9026861e0aa**，sha `02dde02b…`。
- 打包 v19 `dist/bringup-normal-qseecom-fs-release-v19-20261123-dsi-pdevfix/`（`package-v19-display-pdevfix.py`）：
  - boot.img 与 v18 **byte-exact**（`717aead2…`，oops=panic 保留）；Image 与 v17 byte-exact（内核 BTF 不变）；38 模块/config/symvers/utsversion/compile 与 v17 byte-exact。
  - vendor_boot.selfdt.img **79edeea8…**（23,048,192B）：**仅** cpio 内 `lib/modules/msm_drm.ko` 数据区变化（补零到原条目大小 8,099,168）；
    DTB/header/table/config 保持（DTB 因 ramdisk 尺寸变化按页对齐移位）。lz4-legacy 重压 `171dcd1e…`。
- 独立核验 `verify-v19.py` 全通过（PROOF SHA `5e6129f2…`）：boot/Image/模块/config/symvers byte-exact、vendor_boot v4 单片段、ramdisk 解压==cpio、
  DTB 保留、cpio 仅模块区变化、模块==fixed+pad、ABI 一致。
- 工具链 `flash-fs-v19.py`（verify_candidate 额外核对 vendor_boot 内确有 fixed 模块、ABI 不变量、dsi_ctrl 源码含修复、boot.img==v18 且 cmdline oops=panic）、
  `new-single-test-authorization-v19.md`（未消费）、`prepare/single-test/postquery-after-v19.py`、`test_flash_fs_v19.py` **20 项全过**。
- 等用户手动进 Fastboot 并“刷入”：先 `prepare-fs-v19.py` 再 `single-test-v19.py`（消费新授权、配对刷 boot_a/vendor_boot_a 一次、普通启动一次）。
  `new-single-test-authorization-consumed-v19.json` 未创建；无 target intent/reader/命令/刷写。

## 2026-11-23 09:12 v18 结果：oops=panic 成功拿到调用栈，定位到 msm_drm dsi_ctrl 的 NULL-pdev bug（真实根因候选）

- v18 单次测试结束：`flash_or_capture_stopped_no_postquery_no_replay`（仍 `no_console`，退出码1）；刷写/启动成功，用户拍照拿到 panic 屏。
- 照片 OCR（`oops=panic` 生效）确认完整调用栈：
  `_raw_spin_lock_irqsave+0x90/0x110` ← `devres_remove` ← `devres_release` ← `devm_clk_put` ←
  `dsi_ctrl_clocks_deinit+0x120/0x234` ← `dsi_ctrl_clocks_init+0x3cc/0x494` ← `dsi_ctrl_dev_probe+0x824/0xaa0`
  `[msm_drm …]` ← `platform_probe` ← `really_probe` ← … ← `deferred_probe_work_func`。
- **根因（源码已核对）**：`android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/msm/dsi/dsi_ctrl.c`
  - `dsi_ctrl_dev_probe()` 里 `dsi_ctrl->pdev = pdev;` 在**探测成功末尾**（约 2181 行）才赋值；
  - 但 `dsi_ctrl_clocks_init()`（约 2154）更早调用，失败走内部 `fail:` → `dsi_ctrl_clocks_deinit(ctrl)`，
    后者用 `devm_clk_put(&ctrl->pdev->dev, …)`；此时 `ctrl->pdev==NULL` ⇒ `&NULL->dev`=0x10 ⇒ `devres_lock` 在 0x318+0x10=**0x328**，与故障地址完全吻合。
  - `dsi_ctrl_supplies_deinit()` 也用 `ctrl->pdev`，同一 fail 路径同样会踩。
- **推测因果**：该 Oops 发生在 `deferred_probe_work_func`（延迟探测 worker）。v17(非致命) 时此 Oops 杀死该 kworker、中止延迟探测迭代 →
  UFS 等永远不再重试 → `vdd-hba` 永久 -517 → 无分区 → init 挂载失败 → panic。也就是说显示驱动的这个 bug 很可能就是**启动/存储失败的根因**（也可能是花屏原因）。
- **修复方案（模块级，不改内核 BTF）**：把 `dsi_ctrl->pdev = pdev;` **提前到 `dsi_ctrl_dev_probe()` 开头**（`devm_kzalloc` 之后），
  使所有错误清理路径都有合法 `pdev`；可同时修 `supplies_deinit`。只重编 `msm_drm.ko`，412 其余模块与内核 Image 不变，替换进 vendor_boot ramdisk 后重打包。
- 现有显示构建链：`dist/host-display-ubwc-review-20261122-183952/build-display-v15.py` → `build-display-v9.py`（外部模块构建 + 对原 #176 BTF/CRC/ABI 校验），
  vendor ramdisk 替换工具 `tools/liuqin/replace_vendor_ramdisk.py`；`dsi_ctrl.c` 当前仅有一处 debugfs_create_bool 改动（返回 parent）。
- 待用户决定：是否实现并构建该修复候选（模块级），以及是否保留 `oops=panic`。**当前未改源码、未构建、未刷机、未消费新授权**。

## 2026-11-23 09:06 v18 单次测试已启动（后台 sh_205f00618001NGsYQclOMnTg2Q）：oops=panic 诊断，消费授权→配对刷→普通启动一次→有界采集

- 用户回“刷入”；主机确认设备在 Fastboot（7-1/18d1/d00d/devnum5，与冻结 bootloader_usb 一致）。
- v18 stage 冻结：`dist/trial176-fs-v18-20261123-090542/`（plan_sha256 `0c84f983…`，sole_reader=[], 授权未消费）。
- `single-test-v18.py --stage …` 已 sudo 后台启动：先 validate_stage + verify_candidate（proof 字段、镜像身份、carry 与 v17 byte-exact、boot.img 实际 cmdline==含 oops=panic、payload==v17 Image、main.c 源码），
  再 `bootloader_usb` 一致后才创建 `new-single-test-authorization-consumed-v18.json`（消费授权），随后 flash executor（≤620s）+ 全退出后 postquery（只读五段 profile）。
- 预计仍 `no_console`（未修串口）；核心证据=用户拍照 panic 屏（oops=panic 让首个 Oops 直接 panic，应画出调用栈帧：`devres_add`/`xxx_probe`）。
- 失败/身份不符/超时/不确定即停，不重连/不补 boot/不重放。后台不轮询；完成后核对 flash-result/writes_confirmed/reboot/capture。

## 2026-11-23 09:20 v18 oops=panic 诊断候选已就绪（仅改 boot.img cmdline），20 项 host 安全测试 OK，等用户进 Fastboot 再新单次授权

- 用户选择：v17 确认「-517 级联 + devres_lock NULL Oops」但无调用栈后，采用 **`oops=panic` 诊断**拿首个 Oops 的调用栈。
- 候选 `dist/bringup-normal-qseecom-fs-release-v18-20261123-oops-panic/`：
  - boot.img **717aead2c16fe83005898eb2378c4b15e66159cf2e17c9c2fa584be29dc3ccd8**，
    相对 v17 仅 cmdline 末尾追加 ` oops=panic`（header 仅 11 字节不同，cmdline 偏移 0x2c）。
  - Image/vendor_boot/39 模块/config/symvers/utsversion/compile **与 v17 byte-exact**；内核 BTF 未变、412 模块 split-BTF 有效。
  - `independent-verification.json`（PROOF SHA `ec5b1ef3…`）记录 all byte-exact v17 + cmdline 变 + `touches_no_modules_or_btf`。
  - 打包脚本 `package-v18-oops-panic.py`：先用旧 cmdline 重打必须逐字节复现 v17 boot.img，再改 cmdline；核验 kernel payload/ramdisk 尾不变。
- 工具链：`flash-fs-v18.py`（verify_candidate 检查 proof 字段、镜像身份、carry 与 v17 byte-exact、boot.img 实际 cmdline==NEW、payload==v17 Image、main.c 源码）、
  `new-single-test-authorization-v18.md`（SHA `a5e58553…`，未消费）、`prepare-fs-v18.py`、`single-test-v18.py`、`postquery-after-v18.py`、
  `test_flash_fs_v18.py` **20 项全过**（含真实候选 gate + boot.img 实际带 oops=panic + 拒绝错误身份/授权/改源码 + 原 single-pair 夹具）。
- 目的：首个早期 Oops 立即变 panic，panic 屏自然画出调用栈帧（fbtext 不过滤普通帧），拍照点名驱动。
  本次已知无 USB 串口，核心证据是用户拍照。**不宣称修复/进 GUI**。
- 等用户手动进 Fastboot 并明确“刷入”：先 `prepare-fs-v18.py`（host-only 冻结 stage，需设备在 fastboot）再 `single-test-v18.py` 消费新授权、配对刷一次、普通启动一次。
  `new-single-test-authorization-consumed-v18.json` 未创建；无 target intent/reader/命令/刷写。

## 2026-11-23 08:50 v17 单次测试结果：刷写/启动成功但无串口、启动早 panic；OopS 定位到 devres_lock

- 授权 08:45 消费；`boot_a`+`vendor_boot_a` 均 `writes_confirmed`、`reboot` OKAY（`flash-result.json`）。
- **本次无串口**：`capture_status:"no_console"`、`capture_bytes:0`、`capture_segments:0`、`reader_exit:1`，
  `error:"capture failed or empty; no post-query"`。→ USB gadget console 在 init 早退出/panic 前未枚举。v16/v17 都一样。
- `single-test-result.json`：`flash_or_capture_stopped_no_postquery_no_replay`，未做 postquery（无重放）。
- 用户照片（本地 tesseract OCR，构建串 `liuqin: build Nov 23 2026 08:36:05` 与 v17 Image 内嵌串一致）确认：
  - `init: Loaded 412 kernel modules`：412 模块全加载，**module-init 错误传播修复未触发**（非 module init 问题）。
  - UFS `vdd-hba` 稳压器 `-517`(EPROBE_DEFER)：`ufs hba-regulator/platform init-hba/probe platform-init err -517`、
    `bind-driver-probe errno=-517`；i2c/geni/noc/icc/eusb2 也 `-517` 级联。
  - `partition(s) not found ... boot_a,dtbo_a,metadata,recovery_a,super,vbmeta_a,vbmeta_system_a` → `Failed to mount required partitions early`
    → `init: exit_group(127)` → `Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00`。
  - Oops：`NULL pointer dereference at 0x328`，`Internal error: Oops: 0x96000006 [#1]`，`pc/lr _raw_spin_lock_irqsave+0x90/0x110`。
- 主机分析（只读、无刷机）：
  - v17 `_raw_spin_lock_irqsave` 反汇编：`+0x90` = `casa w21,w9,[x20]`（LSE），`x20`=传入锁指针。
    故障地址 0x328 ⇒ 锁指针=0x328 = `NULL 包装体 + 0x10(dev) + 0x318(devres_lock)`。
  - BTF 递归扫描 133929 类型：能落到 0x328 的锁只有 `struct device` 内 `devres_lock`（device+0x318，包装体 dev 在 +0x10）
    或 `dma_io_tlb_lock`（device+0x2f8，包装体 dev 在 +0x30）；即某驱动用 `&NULL->dev`（dev 指针=0x10）调 `devres_*`。
  - **无调用栈**的原因：`init/liuqin_fbtext.c` 的 `liuqin_is_noise()` 丢弃 `Call trace:` 头与部分帧，且后续 `-517` 刷屏把 Oops 挤出 88 行环。
    普通调用栈帧（如 `devres_add+0x..`、`xxx_probe+0x..`）其实**不被过滤**，只是被挤掉。
- 待决：如何拿到 Oops 的调用栈点名驱动。最便宜方案 = boot.img cmdline 加 `oops=panic`（不改内核/BTF/模块），
  让首个 Oops 直接成为 panic，panic dump 自然包含其调用栈帧，拍照即可。需新单次授权后才刷。

## 2026-11-23 08:46 v17 单次测试已启动（后台 sh_205dd915a001cme1n2sj80NZZr）：消费授权→配对刷 boot_a/vendor_boot_a→普通启动一次→有界采集→只读 query

- 用户回“刷入”后，主机已确认设备在 Fastboot（7-1/18d1/d00d/devnum3，与冻结 bootloader_usb 一致）。
- stage `dist/trial176-fs-v17-20261123-084404/`（plan_sha256 7020f1a6…）冻结一致；v17 单次授权未消费、v16 已消费、19 项 host 安全测试 OK。
- `single-test-v17.py --stage …` 已 sudo 后台启动：先 validate_stage + verify_candidate（BTF byte-exact、boot/vendor 身份、carry 模块与 v16 byte-exact、main.c source SHA、授权 SHA），
  再 `observer.bootloader_usb()==frozen` 后才创建 `new-single-test-authorization-consumed-v17.json`（消费授权），随后跑 flash executor（≤620s）+ 全退出后 postquery（≤200s，只读原五段 profile）。
- 失败/身份不符/超时/不确定即停，不重连、不补 boot、不重放旧 intent/查询；采集 wait300/cap240/max1/16MiB。
- 关键观察目标：第一个真实 module init 失败的**模块名 + errno**（v17 main.c 已不再吞负 errno 标 LIVE）。
- 后台**不轮询**；完成通知后核对 flash-result/writes_confirmed/reboot/capture 与首个 module init 失败名+errno。

## 2026-11-23 09:10 v17 刷写封装与授权记录就绪；19 项 host 安全测试通过；等用户进 Fastboot 再消费新单次授权

- `flash-fs-v17.py`（真实 BTF 中性 verify_candidate：BTF byte-exact、boot/vendor 身份、carry 模块/artifact 与 v16 byte-exact、main.c source SHA、授权 SHA）。
  复用原 single-pair recipe（仅换版本标签），不调用旧 375/382 verifier。
- `test_flash_fs_v17.py` **19 项全过**（真实候选 gate + 原 single-pair 失败/身份/容量/reader/no-replay 夹具）。
- 新授权记录 `new-single-test-authorization-v17.md` 说明：候选已就绪，但**用户实际进 Fastboot 并明确刷入前不构成新单次授权**，
  `new-single-test-authorization-v17-consumed.json` 未创建，无 target intent/reader/命令/刷写。
- 等用户手动进 Fastboot 并确认后：配对刷 boot_a/vendor_boot_a 一次、普通启动一次、有界采集；
  观察首个真实 module init 失败名+errno；不宣称进 GUI/修花屏/修 panic。

## 2026-11-23 09:00 v17 候选已重建并独立核验：仅 main.c 错误传播，BTF 中性，vendor_boot/模块 byte-exact

- 全新干净构建 `make ARCH=arm64 LLVM=clang-r510928 KBUILD_BUILD_VERSION=176 -j16 olddefconfig` + `Image` 成功。
  新 **Image 52,582,912B SHA f1a4efa3de7129e463224ca7df79195097111f01e3803c82fd16ff16809a31da**（尺寸与 #176 相同，仅 main.c 体变化）。
  新 vmlinux 提取 BTF **SHA == 566877c4… / 133929 types**，与 #176 byte-exact → 412 模块 split-BTF 全部仍有效，无需重编。
- `btf_contract.extract()` 内含「必须原 #176 Image」守卫，故用同扫描逻辑的 guard-free 提取校验（未改共享工具）。
- 回退本 session 误加的 in-tree MSM_EXT_DISPLAY Kconfig/Makefile 后 `olddefconfig` 精确复现 #176 .config；`msm_ext_display.c` 保留供外部构建。
- boot.img round-trip 经 `unpack_bootimg.py` + `tools/liuqin/mkbootimg.py` 精确复现（header_version4/os12.0.0/patch2025-09/同 ramdisk/cmdline）。
  新 **boot.img 54,312,960B SHA fa90a62e95ff2ab11bd16a2072d42f33d8f16914d624fd0ca24c149d6a7a92a1**；header(4096) 与 ramdisk/cmdline 尾与 v16 byte-exact，仅 kernel payload 换。
- 新候选 **`dist/bringup-normal-qseecom-fs-release-v17-20261123-init-error-propagation/`**：
  vendor_boot.selfdt.img、vendor.ramdisk.cpio、vendor_ramdisk.lz4、kernel.config、Module.symvers、preserve+38 模块全部与 v16 byte-exact。
  `independent-verification.json` 记录 BTF byte-exact、boot header/ramdisk/cmdline byte-exact、vendor_boot/模块/config/symvers byte-exact、仅 Image+build metadata 变。
  源码唯一 delta：`kernel/module/main.c`（do_init_module 负 errno 真实传播 + failed teardown）。
- 目的：下次启动在第一个真实 module init 失败的模块处停下并打印模块名+errno（此前被吞成 0 标 LIVE），用于定位根因。
  这是诊断内核，**不宣称能进 GUI**；首个 Oops 屏幕保留仍留后续「完整重建（含模块集）」阶段。
- 主机完整回归 914 项之前已过；本阶段无新设备命令/刷写/重启/清数据。等用户手动进 Fastboot + 新单次授权后才刷 boot_a/vendor_boot_a 一次。

## 2026-11-23 08:40 用户选择“先只重建 Image（BTF 中性）”：main.c 错误传播修复的后台干净构建进行中

- 用户两次明确选择：**“重建新候选并新单次测试”** → **“先只重建 Image（BTF 中性）(推荐)”**。
  因此本候选只重建内核 Image，携带 `kernel/module/main.c` 的模块 init 错误传播修复（BTF 不变），
  不重编任何模块、不改 vendor_boot；首个 Oops 屏幕保留留待后续“完整重建（含模块集）”阶段。
- `init/liuqin_fbtext.c` 已还原到 #176 byte-exact 状态（先保存 `first-oops-preservation-01/liuqin_fbtext-with-first-oops.c`），
  以保持内核 BTF 字节不变，避免 412 模块 split-BTF 全部失效。main.c 修复保留。
- 已回退本 session 误加到 in-tree 的 `drivers/soc/qcom/Kconfig`/`Makefile` 的 MSM_EXT_DISPLAY 条目（否则 `olddefconfig` 会让 .config 与 #176 分叉）；
  `msm_ext_display.c` 保留（外部 ext-display 构建从树读取）。diff 存 `image-mainfix-01/` 记录目录。
- 构建配方照 `dist/host-qseecom-listener-review-20261121/build-full-176.py`：
  `make -C KERNEL O=OUT ARCH=arm64 LLVM=clang-r510928 KBUILD_BUILD_VERSION=176 -j16 olddefconfig` 后 `Image`。
  `rebuild-image-mainfix-01.py` 产出后校验：.config byte-exact、main.c 不变、新 vmlinux 提取 BTF SHA == 原
  **566877c4…**（不符即拒绝候选，不打包）。
- boot.img 打包参数已由 `unpack_bootimg.py` 取得：`--header_version 4 --os_version 12.0.0 --os_patch_level 2025-09`，
  同 ramdisk/cmdline（含 `androidboot.init_rc=/dev/liuqin-module-handoff/init.rc` 及 probe_trace 项）。新候选仅换 kernel payload。
- 后台 **`sh_205d4c7d1001Lj0QKaWKgf6wDc`** 正在做全量干净 Image 构建（长任务）；**不轮询**。
  完成后：BTF 校验 → 组装新 boot.img（v16 vendor_boot 与全部模块 byte-exact）→ 独立核验 → 等新单次授权才刷。
  当前无新 target intent、无刷写/重启/清 data/keys；旧失败镜像与证明未覆盖。

## 2026-11-23 01:10 v16 早期 NULL/Oops 后：失败取证、两处基座源码缺陷定位并主机修复（未重建 Image、未再刷）

- v16 实机在 USB console 出现前即 Oops/init exit127，本次单次授权已消费，无任何追加设备操作。
  详情与边界写入 `dist/host-audio-core-compat-review-20261122/v16-failed-boot-load-order-review-01/findings.md`。
  照片只有 fault VA 0x328、`_raw_spin_lock_irqsave+0x90/0x110`、Oops#1；无 task/register/call-trace/module-loading 原栈。
- 已确证取证缺口：`init/liuqin_fbtext.c` 过滤寄存器/栈/module-load，且用后续 probe 日志覆盖首个 Oops，照片无法点名犯错驱动。
  由此**不猜测**花屏/stride/时钟/GPU 或宣称已定位 panic。`-517` 在历史 v15 同样出现且随后 GCC 成功注册，不当本轮根因。
- 原基座 `kernel/module/main.c` 的 `do_init_module()` 保留一段 bring-up 代码：任何 module init 返回负值都被改成 0 并标 LIVE。
  这是真实错误传播缺陷（非 CRC 伪造），会让未初始化 provider 看似已加载；存在于保留原 #176 Image，本轮未重建。
  **已主机恢复真实负 errno 并走正常 failed-module teardown（释放 freeinit、GOING、同步、撤 exports），不发布 LIVE。**
  新增 `tools/liuqin/tests/test_kernel_module_init_failure.py` 6 生产 C 故障项通过；原 arm64 对象按归档 .cmd 原 flags 编译通过
  （对象 440960B SHA 057911f7…），未重建 Image/vmlinux/模块/打包/刷写。
- 新增首个 Oops 独立保留（`liuqin_first_oops` 64KiB、真实 kmsg 原文、marker 定位、periodic 不冒充 Oops、后续 panic 不覆盖、模块表仅屏显省略并显式标注）。
  `tools/liuqin/tests/test_fbtext.py` 增至 24 项（+3 first-Oops）全过，保留原过滤/状态板行为不变。
  仅改屏显/保留逻辑，未伪造寄存器/栈、未吞 Oops、未改 watchdog/panic、未变 SELinux/密钥。
- **完整回归 914 项 / 26.371s / OK**（原905 + 6 module-init + 3 first-Oops），`host-full-regression-v16-error-propagation-01.log`。
  全部主机；这些修复在 builtin Image 内，**需要新 Image 重建+新单次授权+完整 ABI/BTF/打包/独立核验才能实机验证，当前一律未做**。
- 保留证据：`v16-failed-boot-load-order-review-01/`（load/dep/softdep/alias 对比、原BTF 0x328 候选、历史 v15 时钟对照、
  AOSP 顺序加载 hard-reverse/softpre 模型、REA packed PAS metadata evidence）、`module-init-error-propagation-01/`、`first-oops-preservation-01/`。
  精确 panic 根因仍**未决**；无新刷/回刷/清 data/keys/metadata/misc，无 target intent。旧失败镜像/工具/证明未覆盖。

## 2026-11-23 00:24 v16 实机早期 panic，单次已消费并停止；USB console 尚未出现，不能冒称取得原始崩溃栈

- 唯一作业 **`sh_20410b727001c5uIrR8wwGdBoQ` 已自动完结 / exit1**。
  新stage `dist/trial176-fs-v16-20261123-002047/` 中 fresh getvar 全部匹配 **2e5e4cfd/liuqin/a**、unlocked yes、slot-unbootable no、retry6、battery yes、容量boota0xC000000/vendora0x6000000。
  `boot_a`、`vendor_boot_a` 两写和 ordinary `reboot` 一次均返回确认；未切槽/清理/回刷/二boot。
  reader 真实 readiness 先于任何设备命令，write前age0.2397s/boot前0.7149s。
- 用户新消息 **“panic了”**，照片源
  `/home/zrx/文档/xwechat_files/wxid_uiygtl7yb4ft22_d10e/temp/RWTemp/2026-11/339f1c32c60d72354c7ba9c58d18d96f.jpg`。
  `USER_REPORTED_PANIC.json` 保存消息/photo SHA，照片可读：
  **`Unable to handle kernel NULL pointer dereference ... 0000000000000328`**、PC `_raw_spin_lock_irqsave+0x90/0x110`、Oops #1；
  UFS `core_clk clk get failed, -517`，wait for partitions10001ms，`Failed to mount required partitions early ...`、`init: exit_group(127)`、
  **`Kernel panic - not syncing: Attempted to kill init! exitcode=0x00007f00`**。
  null/Oops可能先于partition failure，照片无完整call trace、task/register/module行，**精确犯错driver尚未知**；不把时钟defer当充分根因，不当SoundTrigger/framework栈或花屏结论。
  preserve实际复制/readback **419** files照片可见，说明RAMhandoff init执行到该处，不等所有module probe成功。
- 00:24:25仅向本stage唯一精确匹配的ownedreader **PID22508 发hostSIGINT** 保存`panic-stop-owned-reader.json`，用于failedboot不继续postquery。
  不发tty/fastboot/设备signal，不终止其他工作、不打开第二reader，不重连/重复操作。
  **capture `interrupted` / 0B / 0segment / open_errors=[]**，netlinkusb-events为空，capture-events仅ready+interrupted。
  没有console-01.log，没有原始kernel串口栈；旧v15raw不作本次v16raw。
  `single-test-result.json`确认`flash_executor_exited=True`、`postquery_attempted=False`。
- 全局 **`new-single-test-authorization-consumed-v16.json`** 已存在，绑定本stage/固定SHA，最新单次授权已消费。
  无活动devicejob/reader、无Androidprompt/freshbootid或GUI；**停在failedboot，不自动回刷v15或v16、重启、查设备或清data/keys/metadata/misc**。
- host-only比较 `v16-failed-boot-load-order-review-01/` 已保存旧/新load/dep/alias/options。
  v16新增依赖的DFS排序也改变了原375模块相对顺序（第3个旧模块已不同）：qcompas247→33、gcc-waipio87→150，ufs-qcom343→387。
  provider CRC完备及provider-before-consumer不覆盖DT时钟/软依赖/异步初始化顺序；此为实际packaging差异，**尚不能单凭顺序认定本次NULL栈根因**。
  后续只主机核初始化与DT/clock/softdeps、失败照片及更完整stack来源，保留原stage/工具/候选和所有failedbuild，不凭猜测删音频/禁watchdog/绕securechain。

## 2026-11-23 00:22 v16 唯一单次执行作业已提交；等自动完结通知，不轮询或补操作

- 唯一后台 **`sh_20410b727001c5uIrR8wwGdBoQ`** 已提交，运行新stage
  `dist/trial176-fs-v16-20261123-002047/host-tool/single-test-v16.py`。
  起始hostroot-only/19工具+plan+候选+真实proof核对后全局create-exclusive消费新授权；
  reader真ready→fresh live身份/slot/bootability/capacity→只写boota/vendora→ordinaryboot1→wait300/cap240/max1/16MiB。
  只有正常主动到期/同USB generation/flash executor全退出才自动原有五段fresh guard+nonce/boot_id/status/SHA只读query。
- **此条仅job提交状态，不提前claim两写/boot/日志/GUI完成或结果**。不得因时间流逝/用户现象推断工具结果。
  等自动通知，不poll、新reader/query、USB重连、二boot/再刷；不得修改冻结stage源码/镜像。
  期间仅主机新的saved-evidence分析器/tests/docs可做，旧main/已消费v15所有试验保持封存。
- 已提醒用户保持USB/暂勿重启，报告花屏/黑屏/动画变化/锁屏桌面；人的观察和真实driver/DSP/crypto日志区分。

## 2026-11-23 00:21 v16 新单次 stage 已冻结，主机安全测试36项通过；准备唯一一次执行

- 新 stage **`dist/trial176-fs-v16-20261123-002047/`**；plan SHA
  **7788c8f0585ea9608c8a3d46e989c1ead817d0cd2d8d5a3ffd5727218ead4f82**。
  原 single-pair recipe 只换版本/名称标签，configured SHA
  **2132abab80736a917370140c6c7fe58148eca8b53c74f478e50ebfa1e894709d**。
  新 wrapper **5f6029d5b63a7a2edf7efbfc7875c1fe0c446488a1a55d75b2c3c4b685a5644f**
  仅复用旧命令/readiness 原语，替换为真实 v16 412/419 proof 检查，未调用旧375/382 verifier/run_stage。
  原五段只读query/frame/guard工具和全部界限保持；无full-main补读、无vendor/firmware/backlight拒绝路径、无变更属性/HAL/SELinux。
- 新postquery **1c5b900d0861bc741d792549728ad89817f9f75d5a64b28efa5be092edb50387**；
  single coordinator **7b989a136d7a5c06778434f169ec1a1044cfc7c65965a7a4cf20cdd2532e4995**。
  coordinator 使用 `new-single-test-authorization-consumed-v16.json` 全局 create-exclusive marker，
  将本条新用户授权绑定唯一stage；成功或失败/不确定后均不可再launch另一stage。
  `subprocess.run` 等flash executor全退出并保存`flash_executor_exited=True`，才另只读query进程；无第二刷/boot或自动回刷。
- 主机only `test_flash_fs_v16.py` **30项 / OK**（含真实artifact/source gate+mock失败/身份/容量/reader/open/hangup/no replay）；
  `test_single_test_v16.py` **6项 / OK**（全局marker、全退出再query、失败/timeout不补操作）。
  log和result复制在stage `host-evidence/`，旧工具/旧失败/905完整suite不重放或覆盖。
- hostroot-only检查 **USB7-1/18d1:d00d/bus7/devnum2/peer location0x8000000b**，sole-reader inventory=[]。
  最后host artifact/19项stage工具/plan冻结校验通过，**此记录时无任何targetintent、ttyopen、fastboot命令/写/boot；授权尚未消费**。
  待唯一后台single-test启动；启动后不要poll/reconnect/追加reader/设备query，也不修改已冻结工具或镜像。

## 2026-11-23 00:00–00:10 最新：audio-api-08 已重建、v16 完成独立核验、905 回归通过；新单次授权未消费

- 以下是最终主机结果，**取代旧条目中“最后生命周期改动尚未重建、无新候选、完整回归未跑”的当前状态**；旧失败、源码/O/log/intent 全部保留。
  `audio-api-07`、`audio-api-08` 均 exit0/36ko；最终 `audio-api-08` 包含 LPI 真实时钟/PM 错误传播、notifier/GPR 同步、loader/SPF 等全部最新生产源码。
  `audio-api-08/result.json` SHA **506fcc01d5d380b20fc282463f286130e9f8192ee566984b5084868cf2003239**。
  host 校验 v16 build-plan 中 kernel179/audio398/display341 个源码摘要全部匹配，候选全部 artifact 摘要亦匹配。
- 新候选 **`dist/bringup-normal-qseecom-fs-release-v16-20261122-real-audio/`** 已打包并独立核验。
  实际 first-stage **412ko**、**26,221** 个导入 CRC、**2,494** 个实际模块导出、**419** 项真实编译 manifest；
  37 新模块（36 音频 + msm_ext_display），替换 Cape PAS 与 preserve，373 个旧 driver 不变。
  独立验证真实 ksymtab/CRC relocation、runtime provider 完整存在及 provider-before-consumer 加载顺序；无伪造旧 375/382 proof 字段。
  proof SHA **2268079ff3f3ad55e9bf4bbc858b8b0b6493540be250f15e133ceec016541cb6**；
  actual-exports SHA **2c1a7682cc6382e555ab771f64c9b0f76ff4e71af287bb429c73d2d44e1dcf67**。
- v16 `boot.img` **54,312,960B / 16083cb50bb785e04a93ca748bd844bd5bbbf942d6d184b02969c6299dbd24d4**；
  `vendor_boot.selfdt.img` **22,908,928B / 13f41b081bcad071e43f9cd2a4d13aba39dbd896f52a3f2551d03aa4045bea21**。
  ramdisk **72,200,780B / 3703a25a57db21042562699577a2d25bb77ddbe4869a2c53579321fb5d1a175e**；
  preserve **456,128B / 61ec3f59ca45acef4b2d0ab4f702a49039d4ec4205a3f83319eed00528b5d194**。
  原 Image **5aeaf9a9e2784d11c3e19f08c2a49a1fb7795cb99e142b02978c0969b0ba12ec**、唯一真实原 Image BTF
  **566877c4b3361c37cf3f9759a4ed6ca2a77eafca4e0334268da29761841af7d1** 不变。
  DT/header/quiet USB、GPU/display/ICE raw 记录 byte-exact，不冒称花屏或外接 DP 音频已修好。
- 完整 **905 tests / 27.051s / OK**，`host-full-regression-v16-01.log` SHA
  **52c9119c1f2f7efcba882f248a11479c72a8578895f1b9403c9f5a62dc392c3f**；result exit0 SHA
  **ea5f2ad703338d57cc100dc3379f6a876bcd7d52af4a697a1d2ce56a7ada9213**。
  新音频 DMA/SCM、loader、SWR/mixer/IRQ/thermal/compressed wire 测试包含生产 C，host 模拟仍非实际声卡/DSP/HAL 成功证明。
- 用户 **“现在我重启到fb,待会你自己刷入测试，我告诉你现象”** 授权 record SHA
  **7769cbe986379da1c7ce1eeb52d0af27aedd1ec4f7b70de251a5b031b44cfa9b**。
  新单次授权仍未消费，尚无 v16 target intent、reader、fastboot 命令、刷入/普通启动。
  host-only `host-usb-inventory-v16-20261123-000825.json` 见 **7-1/18d1:d00d/bus7/devnum2/2e5e4cfd**；
  仅 sysfs，未打开 tty、未确认 live product/slot/bootability/capacity，必须唯一有界 reader 真 ready 后才 live getvar。
- 下一步仅新 v16 wrapper/stage 适配真实 412/419 proof、固定候选 SHA 与原有安全 recipe，主机故障测试后冻结；
  不重放旧 v15/main intent、不自动 mode 切换、不清 data/keys/misc/metadata、不切 b 或恢复。
  ordinary boot 单次 `wait300/cap240/max1/16MiB`；只有正常主动到期/同 USB generation/flash executor 完全退出才 fresh nonce/boot_id/UID0or2000/Enforcing 原有有界只读查询。
  任何失败、身份不符、open failure、hangup 或结果不确定即停，无补 boot/重连/再刷。

## 2026-11-22 服务器重启后的最新主机状态：36音频模块已成功构建两轮，最后生命周期改动未重建；新测试授权尚未消费

- `dist/host-audio-core-compat-review-20261122/` 保存第二 before 全集和后续所有新独立构建。
  `audio-api-01` exit2/76编译诊断、`audio-api-02` exit2/11诊断、`audio-api-03` exit2/PRM零长payload被FORTIFY拒绝、
  `audio-api-04` exit2/仅真实外接音频符号缺失。**全部失败源码/O/log/plan/result保留，不降低checks。**
- `audio-api-05` 和 `audio-api-06` 均 exit0，**36ko**、180个新音频导出（包括extra provider记录）、
  每个导入与原 #176 或本次实际编译的provider CRC核验，原config/exports/1408layout/vermagic及Image-derived133929typesBTF保持。
  第05轮2498 imports/19728056B。第06轮包含新增的loader/GPR/SPF生命周期源码；**第06轮之后又修改notifier/GPR同步，尚未重建。**
  不能直接用第06轮源码外的新改动冒称已编译或打包，当前无新候选/镜像。
- `cape-pas-01` exit0，qcom_q6v5_pas.ko 481424B SHA **ffc1d8672e46c7147b70fb0e093d2363090f247a33a313fe44e2f6835999d8e4**，133imports、两个原导出CRC不变。
  原Cape字段逐项与stockWaipio一致，qmp_name→load_state真实映射，DT clock-names仅xo对应aggre2 optional，无猜CDSP/modem映射。
- 新 `drivers/soc/qcom/msm_ext_display.c` 从原厂f17149e0…C后端迁移，保留真实codec/interface/extcon路由，不以stub补两个符号；
  mutex/list/invalid-state在child probe前初始化，增加owned unregister避免释放codec后保留ops指针。
  `ext-display-01` exit0/4exports，`ext-display-02` exit0/5exports（新增真实unregister），header只增加声明，不改原结构。
  **当前msm_drm/GPU/原Image/DT/UBWC/crypto/fs候选文件未改变；未宣称外接DP音频运行或花屏解决。**
- 生产源码关键兼容：LPI仅公开pinctrl drvdata+owned descriptor，不混旧私有core；SWR regmap仅已核实native16/8格式、拒不支持格式，
  不再读旧私有regmap结构；WCD真实强制mask写、LEVEL初始化失败传播/原ACK保持；9个single/DAPM控件源改真实soc_mixer_control，HDMI两integer契约独立info。
  Cirrus/Awinic真实I2C/class回调；日志类型、真正fallthrough/emptydefault break；GPRflex payload[]保持24B头wire并清零真实PRM包。
- 新audio DMA-BUF importer使用unlocked/iosys_map，CPUbegin/vmap失败平衡回退、拒I/O映射，验证完整线性SG范围，真实IOVA附SID不截断。
  CMA返回真实物理地址，SCM原LPASS/ADSP_HEAP权限保持，拒将SID-taggedIOVA当物理assign；reclaim失败保留owned mapping，不吞安全错误。
  `test_audio_dma_lifecycle.py` **7生产C故障项过**，`test_audio_api_semantics.py`5和首批4共16音频项过，Cape3项过。
  完整suite自原870后仍未跑；这些host模拟不等实际声卡/DSP/HAL可用。
- loader新owned work先init再发布sysfs、cancel后shutdown only owned boots、rproc/kobject refs平衡；GPR真实SRCU/设备与模块ref、先阻止lookup再drain callback，
  同步notifier注册失败传播、child probe完成才允许callback、不重试或假ready。SPF只accept实际GET_SPF_STATE response status==1，不将basic error真值算ready；
  packet/PRM response长度边界和resource init before callback、owned退出链补齐。
  最后notifier clientmutex将PDRrelease移到notifiermutex之外，真实SSR Cape/Waipio名称lpass，未把platform rproc名字误当SSR；仍需新构建/回归验证。
- 用户报server restarted。**重启前没有活动background build/reader/设备stage**；目录核对review无targetintent。
  `/tmp/opencode`被重启清空，disk before源码/log/36ko/CapePAS/ext-display都在。先前已将本session完成的七个generated O复制完整归档到
  `archived-generated-O/` 并逐文件SHA/大小/符号链核对，original-176BTF在dist盘未丢。
  后续builder校验`audio-api-06/generated-O-archive.json`后用该archived ABI生成独立freshO，不重建原Image或改原BTF、不重放旧buildstage。
- 最新用户 **“现在我重启到fb,待会你自己刷入测试，我告诉你现象”** 的新single授权仍未消费，待最终构建、全回归、打包/CRC/manifest/镜像核验才新intent。
  当前未打开tty、发送fastboot、刷写/ordinaryboot或query；不得回刷原v15冒充修复、重放已消费logcat/补main或循环试机。

## 2026-11-22 新用户授权：手动进 Fastboot 后候选核验通过才执行新单次测试

- 用户原话 **“现在我重启到fb,待会你自己刷入测试，我告诉你现象”**。
  已答复仅新的配对刷入 boot_a/vendor_boot_a 和 ordinary boot1、有界采集；
  失败/不确定停止，无自动回刷/第二次启动。授权记录在
  `dist/host-audio-core-compat-review-20261122/new-single-test-authorization.md`。
- 尚无新候选成功构建/ABI核验/固定摘要或 target intent，没有设备操作。
  主机继续真实音频 API/IRQ/mixer/Cape ADSP 迁移；未通过核验不得刷。
  不能重放旧 v15 完整 logcat stage、补 main、切槽、清数据、禁用 HAL 或 watchdog。
  用户手动进 Fastboot，不发送旧自动 bootloader transition，保持原数据与密钥。

## 2026-11-22 补记：音频首批八文件兼容修复已完成；四项独立测试通过，尚未重建或集成

- 在 `android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/audio-kernel/` 修改八个生产源码文件：
  GPR bus remove 改为真实 6.6 void 回调，uevent 保留 const 并使用 `container_of_const`，domain 数字日志改 `%u`；
  LPI 显式 GPIO driver/pinctrl 声明、codec pinctrl consumer、machine CPU include；
  `msm_common.c` 使用 `rtd->dai_link->num_codecs`；ADSP nvmem 长度日志 `%zu`；
  CS35L41 的 c/i2c/spi 三入口显式使用 vendor 私有 `uapi/audio/sound/cs35l41.h`，不混入内核同名结构。
- `tools/liuqin/tests/test_audio_core_compat.py` 四项单独通过，包含执行实际 GPR C 回调、ASan/UBSan 及真实 void/const 函数指针匹配。
  **这些改动尚未重新音频构建，完整回归仍未重跑；不能宣称音频可用、模块可加载或新增可刷候选。**
  第一次音频失败探测 exit2/0ko 及 before 全集完整保留，不修改已执行的试验工具/intent。
- 后续仅主机迁移：LPI 改为公开 pinctrl drvdata/owned descriptor，避免旧私有 pinctrl 布局；
  codec IRQ 必须核实旧 `num_type_reg=0` 与显式 LEVEL 初始化，保留 WCD 强制 mask 写及 ACK；
  mixer callback 的 private_value 必须匹配实际 single/multi/DAPM 构造器，不以伪结构补编译。
  Cape ADSP 资源仍仅比较、未添加 match。没有新的设备查询、刷写、启动、清理或 commit/push。

## 2026-11-22 20:15最新：完整logcat试验完结，crash/system/events校验成功、main超payload上限停；已证SoundTrigger主线程阻塞→frameworkWatchdog杀system_server

- 唯一作业 **sh_2031e204f001U4Dt3ftM006jay已自动完成**，pair/captureexit0、postqueryexit1；14原始命令核boota/vendora两写+ordinaryboot1，reader真实ready先。
  single normal主动capture_timeout **1477660B SHA ca1eeb06812469d0115a2cd9d74e7a5471e9593662f20e7bc2290cee0ee3bae5**，无openerror/二segment/cleanup/slotchange/rescue。
  用户报告“还花屏”，本次仍非正常GUI。最后确认安装仍原v15（这次重新配对刷入同hash）；**本singleintent已消费，不自动重连/补main/二boot/再刷**。
- freshquery sameUSB6-1/devnum31/inode1568、UID2000/liuqin_a/#176/Enforcing、bootid
  **fd07fec2-5ece-48f2-9282-3dfe66f67da7**；session **635118B SHA bdddedf47a0a629f33ed1be26ae36bb83531cad0d47dd526423b215c2cebead9**。
  `query-result.json`stop_error **device framing operation limit failed:1**：不是ttyhangup或缺身份，main gzipbase64payload仍超过原1MiB传输限制，原完整LQEerror已保存；未补读。
- 三完整buffer已同guard/bootid/SHA/status/gzipCRC+b64/raw核：crash **348654B/2323行 SHA1e3a959dd9a23d28f410dfc72bd60f5e1e7864dcf2355eaca8ae3b003d2c7b29**；
  system **1154652B/8509行 SHA23f0ef9be66c967d5f41e8aa8bab19e0b8f4665d4f54eff84c79b65f1941d0db**；
  events **828148B/9900行 SHA57efed1fff6c1b10040ae6ce344d10f8fadd1639016c85bc3da2ac504298adeb**。
  -g main ring2MiB (22MiB readable)；不能按ringbytes推readablebytes，rawmain没取得。system/events从07-16跳11-22时钟未就绪，不认跨几月历史；跨buffer非atomic/非全部boot历史。
  新hostsavedanalyzer7tests过，`analysis-full-logcat/`核原14command/capture/frames/compressed/raw、E/F索引；没有读取device或将log文本当指令。
- **启动阻断已获直接证据**：systemlog **4606–4627** Watchdog20:00:19.483 **KILLING SYSTEM PROCESS: main blocked80s**，annotatedstack
  `HwRemoteBinder.transact → soundtrigger.V2_3.ISoundTriggerHw$Proxy.getProperties_2_3 → SoundTriggerHw2Compat → SoundTriggerMiddlewareService.onStart → SystemServer.startOtherServices`。
  system **3775–3777**19:58:38进入SoundTriggerV2.x，events **4812**watchdogblocked、**5439**system_server_start[2,157021,157021]，下一PID4205重复启动。
  这是Android framework watchdog杀/重建，不是内核panic/整机reset证明，动画仍可能连续动。
- crash **421/694/967/1198**等真实Abort message：`runtime_error: error in init audio route and audio mixer`，nativebacktrace
  **ResourceManager::ResourceManager(libar-pal.so) → pal_get_param → sound_trigger.primary.taro.so get_properties → HIDL V2_3::getProperties_2_3**。
  不再genericAIDLmissing推HAL缺失；实际旧HIDL存在且执行。首camera反复SIGABRT在CamX::HwEnvironment constructor也保存，与primarySoundTriggerblock分开。
  精确因果选段 `soundtrigger-watchdog-causal-evidence.json` SHA **27dfb99e9d1680f61565405f4e53f64ac889719e2687b6debdc6681743655344**。
  音频链不完整为真实问题，但具体mixer/card/route/DSP根分支未全验证，花屏不是此栈能解释。
- 新 **host-audio-backend-review-20261122-200849/**：audio源码before全集快照/hash，原build-vendor/pas/header快照，未动user camera改动。
  完整375packedmodules inventory确认 **machine_dlkm/q6/spf/gpr/adsp_loader/lpass/codec等18必要vendoraudio模块均未打入**，仅通用ALSAsnd/HDMI/USB和q6pas等；genericALSA初始化不是vendorcard。
  actualpackedDTB SHA3688ccb0…有 qcom,cape-adsp-pas / qcom,gpr / spf-core-platform / qcom,adsp-loader / waipio-asoc-snd，currentq6pas table没有Cape-compatible（其它Waipio不能直接假匹配）。
  原PORTING已说明audio移植未完成；这不是HAL关掉或ready伪造可修。
- 独立hostaudio build probe **clang-r510928/-j16/freshO=/tmp/opencode/liuqin-audio-backend-probe-out-20261122-200849/原133929typesBTF**，独立EXTreview盘。
  **exit2 / 0ko**，config/原exports保持；error包括cs35l41两套header混入、6.6bus/I2C回调变化、ASoC rtd->num_codecs迁移、pinctrl/gpio/cpu includes缺失、codec regmap私有字段等。
  全失败build/source/plan/result保存，无audio候选/包/设备操作，不关checks/CRC/SELinux/watchdog，不加载原5.10ko、不伪soundcard/GPR/ready。
- 当前无后台设备或build作业，用户吃饭授权不扩大重复deviceintent。下一步hostonly真实audio/DSP/codec生命周期与ABI迁移，花屏独立GPU/SSPP/decoder路径。
  任何新query/刷/ordinaryboot另明确一次批准；不得因mainlimit失败改工具后立即补同intent。原data/keys/misc/metadata保持，无commit/push。

## 2026-11-22 19:57最新：用户吃饭离开前批准新pair/普通boot/自动完整logcat取证，唯一作业已提交（等待自动通知）

- 用户要求 **“那要不取全logcat,看较高等级的error”**，先准备currentv15boot只读snapshot，未执行。
  随后转向 **“我重启进fastboot,你分析完刷入测试再自己取日志，我要吃饭去”**，明确新的一次pair/boot/autoquery授权；不授权循环刷/二boot或清data/keys。
  19:47host-onlyUSB7-1/18d1d00d/devnum21、namedops[]，无ttyopen/targetcommand。新userauthority
  **`dist/host-full-logcat-review-20261122-194021/new-pair-auto-logcat-authorization.json`**；旧preparedcurrentquery源码保存before，无targetintent。
- v15bank修复确已实机生效但花屏仍在、framework根因不足以做新guessfix，所以**本次用已独立核验原v15镜像取详细启动证据**，不是冒称新修复。
  镜像/内核/DT/GPU/ICE/SELinux/watchdog/quietUSB全保持，boota/vendora一次pair/ordinaryboot一次；不切槽/set_active/自动恢复/清misc/data/keys。
- 新complete-logcat只读工具 `full_logcat_query.py`：原5fixedquery/frame/identity helpers仍真实hash绑定，不改旧stage或工具。
  先normalcapture+samegeneration+flashexecutorfull退出核验→新唯一有界reader actualopen/inode/rdev+ready→现成prompt+freshUID0or2000/#176/liuqin_a/Enforcing/nonce/bootidguard→
  logcat -g只读sizes→**crash/system/events/main各 -d -v threadtime '*:V'（无tail/tag过滤）**，stdout gzip→base64 RAM pipeline，再原SHA/statusframes。
  不在device写文件/clearlogs/resize/changepriority、不读取deniedvendorprop/firmware/backlight/keys，不假HAL或权限升级。pipefail保留上游logcatexit，host gzipCRC/b64校验后保存原内容；E/F筛选放主机，不丢上下文。
  只能读当前ring保留历史，已覆盖的旧log不能追回；各ring顺序snapshot非atomic全bootlog。
- bounds：reader总**150秒**/hostraw16MiB/persection40秒/targetlogcat12秒(+2kill)，原frame每section payload1MiB及host解压每buffer32MiB保持限制。
  先180秒prepared后发现旧父childtimeout180需cleanupdeliveryheadroom，**在任何targetintent前**调150s，保留prepared stage
  `trial176-fs-v15-logcat-20261122-195434/PREPARED_ONLY.md`，绝无tty/devicecommand；新stage不是重放失败操作。
  17hosttests覆盖whole-ring命令/CRC/上游pipeerror/refs/samegeneration/normalcapture/prompt/errorstop/无targetmutation；原25frame tests重跑也过。
- **最终stage `dist/trial176-fs-v15-logcat-20261122-195633/`**，freezepairwrapperSHA21be90ce…/configuredrecipe
  **bf0523cbd222cff23908ef3d986f1b7440167ad4a7fe3655e6294ca74472fa0e**不改，仅换postquery固定profile，旧postquery仍SHA c9049f86…/capturehelperfca8c4…使用其normalgeneration和launch原语。
  fullquerywrapper **2fb62ea986d9b56887f2ef4e1b220dd9e81a23b7028a3403b53332266a5675f6**，原loader659935f4…，bootid从本次freshguard取不复用71cfef25。
- **唯一后台 `sh_2031e204f001U4Dt3ftM006jay` 已提交**，actualsolepassivepipe ready→live资格→twoa writes→ordinaryboot1→wait300/cap240/max1/16MiB→
  只有normaltimeout/samegeneration/flashexecutorfull退出才自动full-logcatreadonlyquery。当前仅launch，不提前claim已写/boot/取日志完成。
  **等自动通知，不poll、二reader/query/reconnect、重放mode/pair/boot。期间只可新hostsavedanalyzer/tests和文档，不修改已冻结stage。**
  用户离开不等于扩大unboundedoperation授权，失败/不确定立即stop，无第二次启动。
- 本次新完整logcat试验期间用户报告 **“还花屏”**，stage `USER_OBSERVATION.md`记录原话；仅本次画面仍损坏，不沿用上次动画一直动作本次连续动画证据。
  记录时仍待唯一 `sh_2031e204f001U4Dt3ftM006jay`自动完成通知，不poll或追加reader/query/刷写/boot。没有提前claim新pair或full日志取证完成。

## 2026-11-22 19:38补记：v15完结/两写一次boot；DDR8bank3/UBWC103e硬件读回确认，用户仍花但动画动；框架重建线索，未额外设备命令

- `sh_20301beca001brFDzRq6864dgw`已自动完结，14originalcommands核boota/vendora Sending+Writing+ordinaryboot1，reader真实ready先。
  正常主动capture_timeout，1segment **1499464B SHA8a581f7467987870754db2fa6a8dd37805a8752cd08e75ee895fbb529a4a046e**，delivered0–243.194522s不是lastPC。
- 同USB6-1/devnum30/inode1552 query freshUID2000/liuqin_a/#176/Enforcing/bootid **71cfef25-9df5-44f6-9691-7f32e47a2909**、uptime244.50，allframes/status/SHA完整；
  SF/bootanim/zygotesrunning但sys.boot_completed空；`analysis-v15/`生成、原始工具不改，oldsingle授权已消费。
- **实际configDDR8/bank3，UBWC_STATIC103e/CTRL2=2/PREDICTION1均expected/readback同**。4scanoutABGR8888→XBGR8888+modifier0500000000000001，
  buffer1856x2880/data_pitch7424/meta_pitch128/meta_size94208/data_size21381120/total21475328，fb274FE000000→FE017000，fb282FC000000→FC017000。
  数值关系相符不等allocatorbounds/GPU写/decodedpixel验证；paddedwidth1856 vs panel1800不直接算bug，无猜crop/stride。
  120→144 setmode0、SMMU2ret0/regDMA4poll0/status10000/masterVSYNC0记录全保留；不是GUI/所有frame稳定证明。
- 用户 **“还是花的，动画一直在动”** 是直接人的连续动画观察，仍花且未确认完整内容/锁屏桌面；bank缺陷非花屏充分解释。
  原dataf2fs mount21.304406/keymasterearlyBootEnded21.675398仍非wrappedkey/CEfilebytes；原data/keys/misc未清。
- 用户问“为什么不能进系统”，savedkernel出现 **vendor.audio-hal自SIGABRT4次**、ADSPbootpathwaitfailed/FastRPCmissingnode flood；
  **system_server-domainPID1290在151.275815 Binder release，156.855207起PID4183重现**支持exit/recreation，但缺触发Java/native例外/watchdog栈，不能直接归因audio或SELinux拒绝。
  `analysis-v15/boot-service-coverage-followup.json`核原SHA/lines/PIDcoverage，没有genericAIDLmissing→legacyHALabsent推断。
- 问“log和adb一样吗哪个更详细”，已解释ADB是通道，同UID+logcatbuffers/options是同logd源，kernelconsole与Androidlogd不是同集合。
  本次main/system/crash最后400只有 **64101B SHA cac75a…、19:30:52.539–.624(85ms)**被DSPerror挤；events未查，adbd=running不证明ADB已连authorized。
  没有因为问题自动追加ADB/bugreport/权限/重启。后续用户明确fullsnapshot才新执行scope；当前devicesession不动。
- **此前一次multi-file文档patch因READMEcontext不匹配失败，以上是补记，不覆盖原记录**。fullraw/analysis仍保持，更新这条确保不误报activeoldjob。

## 2026-11-22 19:26最新：用户手动Fastboot后重新批准新v15单次pair/boot，唯一作业已提交，等自动通知不轮询

- 用户新消息 **“进了，这次我能判断动画是否还在动”**，上下文按手动进Fastboot，不当AndroidGUI成功。19:17:12host-only确认
  serial2e5e4cfd USB7-1/18d1d00d/devnum20、namedreaderops[]，无ttyopen/targetcommand。
  随后question明确选择 **“批准新单次验证 (Recommended)”**；又要求 **“continue”**。这是失败mode后新单次授权，不复用19:13intent。
- 新冻结stage **`dist/trial176-fs-v15-20261122-192539/`**：serial2e5e4cfd/liuqin/a，boota+vendora配对一次/普通boot一次，
  唯一boundedreader真实pipe readiness先于任何targetcommand/liveidentity/bootability/capacity；失败、openerror、hangup或不确定即stop，不重连/retry/set_active/切b/清keys,data,misc,metadata/回刷。
  **不再自动mode切换**；失败mode `bootloader-transition-20261122-191258/`保持封存。
- v15候选未改变：boot54312960B SHA16083cb5…/vendor21372928B SHA
  **18f09da9ac4f118b079f7ea08d59ce989fa8d9fd9fb6a456c9daaa86cad79fdc**；independent375modules/23679imports/382actualmanifest保持，870hosttests。
  wrapper SHA **21be90cef7047c49eb1f801d271f43dc4e5e11526a0af14fc4f9f4750ca85818**；configuredrecipe
  **bf0523cbd222cff23908ef3d986f1b7440167ad4a7fe3655e6294ca74472fa0e**，仅3version/name字符串换，16singlepairmocktests重跑过。
  frozenimportproof5bc00233…/sharedDDRproof8eabc5a1…/independent25f7a2c2…在prepare和launch重核；保留真实DDR读取，UBWC/GPU/ICE/时序/Enforcing/quietUSB。
- **唯一后台 `sh_20301beca001brFDzRq6864dgw` 已提交**。当前仅launch，不知道已写/boot/capture结果，不claim花屏解决或GUI。
  wait300/cap240/max1/16MiB；正常主动timeout且同USBgeneration、flash executor完全退出后才自动fixedprompt/freshUID0or2000/#176/liuqin_a/Enforcing/nonce/bootid/status/SHA只读query。
  query仍main/system/crash last400 unfiltered/uptime/registry/线程，150s/4MiB；DSPflood可能挤掉graphiccoverage，不补被拒vendor/firmware/backlight或权限升级。
- 已提醒用户保持USB、不手动重启，可报告动画持续变化、花屏、锁屏桌面；人的观察与rawcallback/API/寄存器读回分开取证。
  **等自动完结通知，不poll、另reader/query、重连/二boot。期间仅主机新savedEvidence分析器/测试可做，不改已冻结stage工具。**
- 19:30独立host-only准备 `host-display-ubwc-review-20261122-183952/analyze-v15-trial.py`，新增11mocktests全过；
  原command/capture/SHAframing helpers仍hash绑定，分析器只允许完结stage，尚未检查活动stage/output。
  真实DDR/config/MMIOreadback/layout数值严格字段解析，缺失/交错不重建，matching registers及metadata地址关系不当pixel/GUI证明；
  图形logs单独记录timestamp span/400limit，年份未观测且使用固定leap占位仅算跨度。`host-saved-v15-audit-tests.log`/result保存。
- 用户在本次作业期间新报告 **“还是花的，动画一直在动”**，stage `USER_OBSERVATION.md`保存原话；
  动画持续变化是用户直接观察，不再仅旧照片/“应该”推断，但画面仍损坏，未确认正常GUI/像素/完整内容/稳定。
  此条尚未收到作业自动完成通知，不提前claim v15双写或UBWC配置已生效。仍等唯一作业，no poll/reconnect/补刷/二boot/query。

## 2026-11-22 19:14最新：用户批准v15一次，但bootloader切换前prompt交错阻断，已停止；未发modecmd、未刷、未普通boot、不重连重试

- 用户补充原文 **“应该是一直动的，但是这个动画没放全”**，保持“应该”限定：认为动画在动但内容不完整，无完整GUI/锁屏桌面/长期稳定确认。
  v14stage `USER_OBSERVATION_UPDATE.md`已记录。选择 **“刷 v15 单次验证 (Recommended)”**，review `v15-single-authorization-before-stage.json`。
  明确仅2e5e4cfd/liuqin/a boota+vendora pair一次/ordinaryboot一次/真实sole-readerfirst、必要安全mode切换，失败stop/不reconnect/retry/slotrepair/cleanup。
- 19:07 host-onlyUSB6-1/0525a4a7/devnum29、namedops[]；无newcommand。新v15pair wrapper
  `flash-fs-v15.py` SHA **21be90cef7047c49eb1f801d271f43dc4e5e11526a0af14fc4f9f4750ca85818**，仍只3旧recipeversionstrings替换、原fixedpair守卫；16mocktests过。
  额外绑定importdelta/真实sharedhelper/sourceproof，displayimports670每64B recordexact但113order变化明确报告、不改CRC/section。
- 必要mode切换新冻结stage **`dist/host-display-ubwc-review-20261122-183952/bootloader-transition-20261122-191258/`**。
  新wrapper `switch-bootloader-v15.py` SHA **ec0e5feb08eeb1b1753dc3620bf918a7448e9e0d4ffdf0e5a4be65d1fee3f729**：
  只借旧switch已测试boundednetlinkwaiter，不借旧unchecksummedguard；single hostroot reader实际open/rdev/inode+唯一generation/lock→真实readiness文件→现成prompt→
  freshSHA/nonce/bootid/status/#176/liuqin_a/UID0or2000/Enforcing后才modecmd。reader总40秒/4MiB，prompt8秒；10modeguardmocktests过。
  standing modeauthorization SHA49630c2c…保留，未改客户端权限/SELinux/属性/亮度。
- **19:13:23–31 foreground作业exit1**，实际reader-ready已确认，**仅发2B `\x15\n`探测**，8秒没有完整untouchedprompt。
  rawsession **1068469B** SHA **041940e929aac8296c5d2bf8dd7a45ca98c740fa17cd3610f203bd6d86ae3f7f**。
  `mode_command_sent=false` / outcomeuncertainfalse / partitionwrites[] / ordinarybootsentfalse；freshguard尚未发送，无mode-commandintent或getvars；v15pair stage从未创建。
  **没有把v15刷进去**；最近确认安装仍v14quiet。此次整体操作在preflight消费/停止，不自动replay原授权，下一mode/pair另获明确singleintent。
- 只做savedhostaudit `analysis-stopped/` 核SHA、2B、no mode/getvar/pair；raw里确有两段 `console:/ $ `但被注入printktimestamp内部：
  `[ 264.35console:/ $ ...` 和 `[  console:/ $ 265...`，没有合法完整边界；没有删noise/重建prompt或放松guard。
  rawdelivered251–2721秒是backlog覆盖，不是freshkernelbootid/45分钟stable或最後PC证明；不能推断设备死机或已重启。
- 已向用户说明失败stop，**不重连、不二reader、不补query/mode/flash/reboot**。若继续，需要用户手动Fastboot+新的单次授权；不得自行按键/切槽/回刷或清keys/data。
  全源码/候选/失败mode记录保留，870fullsuite、28DDRC/3recordgate/16pairguard/10modeguard均hostpass；无后台设备或nativeREA工作。

## 2026-11-22 19:00最新：v14quiet正常采集+freshquery；用户开机字样花屏，已核DDR/UBWC真缺陷并主机v15核验，未新刷/boot

- 唯一后台 **sh_202cc66b7001C3tV2iYoj074bU已自动完结**，pair/capture和postquery均exit0；两写boot_a/vendor_boot_a及一次ordinaryreboot在14原始命令中确认，
  readerpipe readiness在先，无cleanup/set_active/二boot/自动回刷。capture正常主动 **capture_timeout**，1segment **1466941B** SHA
  **b4a57955276cdb407261c92836de1598941833d401746cc97f05344233e14020**，deliveredkernel0–243.200771s；不是最后执行PC证明。
- 18:32:12–19已完成同generation **USB6-1/devnum29** nonce/SHA/status query，fresh UID2000/liuqin/_a/#176/Enforcing，bootid
  **6c441632-7f60-42a8-a87a-e0b016c384ad**，uptime **244.52**；SF/bootanim/zygotesrunning但 **sys.boot_completed空**。
  所有querysection返回0和checksummed完整，不复用旧bootid；这次授权已消费，无新设备command/query/reader，不重放。
- 用户原文 **“这次开机动画花的”**附照片：小米文字部分可见，文字区条纹噪点；不是屏幕跑码。原路径/94797B/SHA
  **aed74964e9643616e504fa0dc79b833910472e84f6c59f7dbe3522a8338e11d1**存stage USER_OBSERVATION.md，不修改/裁图/生成。
  只有单张照片，连续动画/正确pixels/GUI/稳定未证，不能确认对应哪个fb或精确内核时刻；不claim只是console关闭修好。
- 新分析器3mocktests过后 `analysis-v14-quiet/`已经生成并补README：真实GPUdevfreq initialized residentnames；SMMU API2次ret0；regDMA4次poll0/status10000；
  首masterVSYNCwaitret0/pending0；M81 **120→144** setmode0/HFP52VFP26、后workerwait/complete走完，旧DMSerror/vblankoverflow捕获0但不是全生命周期/像素正确证明。
  display_loadedexactphrase0是matcher没有匹配真实 **[drm] Initialized msm_drm at2.853131**，不是未加载。
  首4importedframesABGR8888/XBGR8888+ **0x0500000000000001 QCOMcompressed/UBWC**；131/135同fb可为split，不直接认缺陷。
- 只读图形logs **63935B** SHA dc75080e…/400records，但device18:32:36.395–36.467仅 **72ms**，大量FastRPCmissingnode/flood；不能用0graphicserror当正常。
  WCHAN全0，不能判断blocked位置；v14首原userdata f2fs mount21.377848/keymaster earlyBootEnded返回仍仅基链，不是wrappedkey/CEfile解密。
- 新hostreview **`dist/host-display-ubwc-review-20261122-183952/`**，source-before保存后仅4displayfiles改变：catalog/crtc/top/plane。
  实际v14catalog局部 **of_fdt_get_ddrtype()固定0**，原selector保留defaultbank2；实际packedDTB SHA3688ccb0…481017B
  qcom,sde-highest-bank-bit **<8 3 7 2>**，UBWC4/swizzle6/static1/macrotile1。3个旧bootedFDT同liuqin **/memory/ddr_device_type=8**，这是历史捕获不冒称fresh14查询。
  原厂5.10msm_drm SHAd2ba07fc… REA/scopedLLVM+真实ELFrelocation核读/matchmemory，catalogbank offset970，再UBWC_STATIC144 bits6:4；应103e不是102e。
  这确定移植配置缺陷，仍非花屏唯一原因/硬件readback证明。A730在实际KGSL属 **gen7_0_0**，adreno_gen7.c早旧a6xxcomment错误；type8不受删DDR4override影响，GPU不改。
- REA无deepengine，使用安装现有CLI+callerLLVM adapter，仅静态不load/execute5.10模块；首-r LTOrelocations输出达budgetprefix已保留不可用completion证据，改no-r scoped calls全完成。
  neededEvidence/历史FDT/stock4functions均export/import合并 **rea-investigation-checkpoint.json**，close_binary+reset_save已执行，无native活跃target。
- 修复使用**已存在原内核 include/soc/qcom/of_common.h**真实读取/putnode，未hardcodeDDR/bank；原selector/wildcard/lastmatch及MMIO写算法不改。
  crtc capability type7/8分别DDR4/5，missing/unrecognized报unknown；configuration printkonce，top4/4.3仅多3只读register once读回，4成功nonsecureimportedlayout日志，不读rawpixels/securebuffer、不清error、不增加MMIOwrite/假fence。
  28productionCtests/ASANUBSAN覆盖refs/absent/malformed/selector/readback103e/bound/sameaddr/aspace-prepare-layout失败，完整 **870hosttests过**。
- **v15主机候选** `dist/bringup-normal-qseecom-fs-release-v15-20261122-ddr-ubwc/`，独立fresh O=/tmp/opencode/liuqin-display-ddr-ubwc-v15-out-20261122-183952 +独立review盘EXT，clang-r510928/-j16。
  boot54312960B SHA16083cb5…/Image原5aeaf9a9…/真实BTF133929types/1408layout/vermagic保留；vendor21372928B SHA
  **18f09da9ac4f118b079f7ea08d59ce989fa8d9fd9fb6a456c9daaa86cad79fdc**，msm_drm8099168B SHAcd169690…。
  只display+matchedpreserve2cpio项变，v14GPUrawbyteexact及全部kernel/GPU/crypto原sourcecontract保留，quietheadercmdline/DT/bootconfig/initfs完全相对v14保持。
  独立 **375modules/23679importCRCs/382actualcompiledmanifest**全过；38displaygeneratedexport names/CRCs全不变。
  注意：新display imports670 name+CRC+64bytepadding每record原byteexact，但modpost顺序113变化，**__versions全节不byteexact**；firststrictgate发现后留before和比较结果，独立3tests拒绝name/CRC/padding/duplicate，未改module/CRC/sectionorder。
  independentverificationSHA **25f7a2c2e5809e6098792e8d7df3e7492bad3f166674a04d393d8741590b322f**；importdeltaSHA
  **5bc002334deabdcd4df5f2b7d33af1b882b669ab977e61aa3233c81d9309e5e1**；实际compile dependency includes原of_common+38export proofSHA
  **8eabc5a169a1186a1d35a152361a46f6298756de4aaad65e94cdb2e2b942de12**。
- **目前无v15授权或实机stage**；不能复用quiet14singleintent，下一pair/ordinaryboot另获单次明确批准。旧query范围盲被DSP flood挤，不补运行期权限/读deniedvendor/firmware/backlight。
  未commit/push/清旧stages，原data/keys/metadata/misc均保持。当前host设备状态不另查也不知道，不自动bootloader/刷/重连。

## 2026-11-22 18:28最新：用户批准v14关屏幕跑码单次对照，已提交唯一作业（等待通知，不轮询）

- 用户明确选择 **“关屏幕跑码后单次验证 (Recommended)”**，范围含制作独立v14quiet包/核验后serial2e5e4cfd/liuqin/a两分区pair一次+ordinaryboot一次。
  **没有批准其它slot/data/keys/misc/metadata/format/自动恢复**；guard失败/命令失败/不确定/hangup即停止不重放，不复用v13 intent。
- 新quietbase `dist/bringup-normal-qseecom-fs-release-v14-quiet-20261122-gpu-governor/`，boot/Image保持原#176；
  vendor_boot21372928B SHA **0a2f33e9e9e5b858ade2a4cc37a0ce80acaec8c695c0c3982f054f1d25032cb6**。
  相对verified未quietGPU v14，只删vendorheader cmdline的唯一 **console=tty0**；2048cmdline字段之外全byteexact，USBconsole/ignore_loglevel保留。
  不改fbdev/背光/PHY/timing/SELinux/crypto/watchdog；真6.6 console parser/matching C证实screenoff/USBon，8quietguard+18singlepairguards共26过。
- 独立quiet重新375modules/23679imports/382actualmanifest全核；原base/Image/DT/ramdisk/bootconfig/modules全保持，
  **vendor_boot_contract_exact=false / exact_except_approved_screen_console=true**，不把例外伪报byteexact。
  independentproof SHA8c3a553b…、importproof14734dee…、screenproof1a05bcc6…保存且重核。
- freshstage **`dist/trial176-fs-v14-quiet-20261122-182722/`**，wrapper
  **0d29831b369822339c5c70b28462f48e4aaf0339744aa02ece803ebcdae1185f**；configuredrecipe
  **3ddf6b50d6cb5950a54ad86e7627efb72075ccf70c5e24d4ba0338bf31e4f999**，仅3version/name字符串变化。
  helper只指定本次CHANGED_MODULES=GPU+preserve exactidentity，未降低375module/ABI/BTF/原export/CRC契约；另核exact2newcleanupimports/screensinglefield例外。
  prepare仅hostfb7-1/devnum19，无ttyopen/targetcommand。query工具仍已冻结sameguard/main-system-crash400/150s/4MiB/nonce/bootid/SHA，无被拒路径。
- **唯一后台 `sh_202cc66b7001C3tV2iYoj074bU` 已提交**：actualsole-readerready→liveidentity/bootability/capacity→pair→ordinaryboot，wait300/cap240/max1/16MiB。
  只有normalcapture_timeout/samegeneration/flash executor完全退出后才现成prompt/fresh#176/liuqin_a/UID0or2000/Enforcing readonlyquery。
  **这条仅记录launch，不claim已写/GUI/稳定。等自动通知，勿poll、二reader、重连或再boot/set_active。**
- 保留未quietGPUv14base/全部v13及原厂M81/原data_keys证据；关screenlog只是对照，不是成功证明。后续按完结savedEvidence核quietmarker/GPU真实init/DSI/bootcompleted。

## 2026-11-22 18:16最新：v14 GPU修复主机842tests/独立375modules+23679CRCs+382manifest通过；未刷/未启动，屏幕跑码仍未改

- 用户在v13已结束hangup后问“现在为什么进不去系统，屏幕看不到开机动画，要不要把屏幕跑码关掉”。已解释：
  v13可信prefix仅27.282404s/GPUsetup附近，不等最后PC；无freshgraphicalquery，v13M81实际切换未验证；v12早期SF/bootanimrunning但DMSprepare-22。
  screen printk和Androidbootanim不同链，关屏幕console只能消除画面占用/可能输出开销，不证明Android/显示正常。**尚未关闭任何console**。
  可另批屏幕onlyquiet对照，必须保留USBconsole/诊断/watchdog/Enforcing/crypto，不改property/亮度，不autoexecute新boot。
- 新review **`dist/host-gpu-governor-review-20261122-174538/`**：source-before含GPU/governor/core，实际devfreqadd/remove和KGSLstart/close/fault测试，
  12governorC方法+3actualadrenoprobeunwind均过；7分配点/11init-error/5module-registration故障ret保留，未注册/删除其它familygovernor。
  fullsuite先839、加实际probe3为 **842 tests**；首hostfixturecompile forward/type/static错及matcharray类型已修fixture，生产未降检查。
- 采用**resident私有governor名字**隔离不同ABI：kgsl-adreno-tz / kgsl-gpubw-mon immutable，实际原算法/SCMDCVS调用body/频率表/localprofiles不改，
  standalone6.6governors不改，避免直接mix不同layout。init统一registeronce→GMU/driver，所有error仅unwindownedresources；device初始化失败不伪GPUready。
  pwrscale实际失败早于snapshot发布，notifier/wq/devfreq/OPP/embeddeddevice错误生命周期修复、worker alive时drain再destroy；samplezero不除0、输出freq实际写。
  LLCC第二slice defer之前freedfirst清pointer避免再free，core/GMU失败传播/exitannotation纠正；不关watchdog/降SELinux/改时钟MMIO/加载5.10module。
- 新fresh O=/tmp/opencode/liuqin-gpu-governor-v14-out-20261122-174538，独立GPUsource/objecttree放review盘，clang-r510928/-j16。
  原133929types BTF/1408layout/vermagic保持；6actualGPUexportsCRC全不变。GPUimports492→494仅新增原#176 cleanup API
  `dev_pm_opp_remove_all_dynamic` **66d2fef4**、`sysfs_remove_link` **e5bfc9a4**，removed{}、changedCRC[]，不是override。
- 候选 **`dist/bringup-normal-qseecom-fs-release-v14-20261122-gpu-governor/`**：boot54312960B SHA16083cb5…、Image原5aeaf9a9…/DT原3688ccb0…不改，
  vendor_boot **21372928B SHA340972929237c414d16d1eeb57d07ec707241b7b5de1022a94f2120c6e1f9e7c**；独立375module/23679importCRCs/382actualcompiledmanifest全部核。
  只GPU+matchedpreserve两个cpio项变化，v13M81displaybyteexact保留，其它373driver/crypto/fs/route不改。no-v14targetop或后台，无新设备试验授权。
- 尚无v14runtimeclaim、GPUsecure governor实际调用结果/稳定/gui未证；resetcause也未定。v13singleapproval已消费，下一明确singlepairboot批准后才新stage执行，
  不重刷v13/重連/二reader/自动set_active或清data/keys。后续若screenquiet变体，保留这版未quietbase、只改screenconsole字段并做独立合同校验。

## 2026-11-22 17:39最新：v13配对/一次boot确认，但reader hangup停止；用户重启，未query/reconnect；新GPU governor冲突主机排查

- `sh_20299e431001hl1a5eSEZroaBU` 已17:33:48完成exit1，**无后台作业**。14原始命令独立核：boot_a/vendor_boot_a Sending+Writing均OKAY，
  ordinaryboot一次确认；reader readiness先于操作；capture305116B/1segment SHA
  **909d1982e16f7685bb91812d2a91852e1d0964d6bd846c273805860a464e63b1**，tty_hangup→segment_limit，0openerrors，restore tty EIO记录。
  `dist/trial176-fs-v13-20261122-173211/analysis-v13/`核原SHA、pair、未query；没有post-query intent，更未重复boot/flash/rescue/slotchange。
- 用户新报告 **“重启了”**；17:35:01 host-only snapshot serial2e5e4cfd Fastboot7-1/devnum19，namedoperations=[]，0devicecommands。
  原文/快照存`user-reset-after-hangup.json`。本次v13单次授权已消费，下一boot另批，不重连/自动回刷/清data/keys。
- delivered最后kernel timestamp **27.282404s**，KGSL bound GMU/SMMU后报governor msm-adreno-tz alreadyregistered / Failedtoadd=-22。
  无msm_drm loading/SMMUhandoff/firstcommit marker；这是capturedprefix coverage，**不是最后executedPC，也不能说所有display未执行**。
  无freshAndroid query/pixels/GUI/CE/wrappedkey proof，v13 M81实际切换未验证；不把零DMSerror当修复实机通过。
- SPMI0-05 transactionWARN和UFS850MHzmissing dump栈均在v12及更旧boot存在且之后继续，不作为已证resetcause，未盲改供电/时序/crypto。
- 新确认源码冲突：6.6 drivers/devfreq/governor_msm_adreno_tz.c standalone模块init先注册msm-adreno-tz；
  5.10式KGSL Makefile仍内嵌GPU私有governor再次注册同名→-EINVAL；kgsl_pwrscale_init失败enabled=false后earlyreturn泄漏wq，adreno_probe又不检查返回。
  gpubw也双份；common6.6和GPU local devfreqdata/profile定义还不同（fast_bus_hint/等待百分比和flags），不能只把duplicate -22改0。
  继续主机按真实6.6 governor API/类型/生命周期核并修，新candidate尚无；v13源码/原包/所有stages保持，noCRC/ABI伪造/性能软件fallback。

## 2026-11-22 17:33最新授权/提交：用户明确批准v13单次验证，solepair作业已提交；等待自动完成，不轮询

- 用户明确选择 **“刷 v13 单次验证 (Recommended)”**，只覆盖新stage
  **`dist/trial176-fs-v13-20261122-173211/`**：serial2e5e4cfd/liuqin/a，boot_a/vendor_boot_a一次pair+ordinaryboot一次。
  唯一boundedreader真实pipe readiness先于liveidentity/bootability/容量检查、写入及boot；任何失败/不确定/openerror/hangup停止，
  不重连/二reader/重放/v12重复试验/set_active/切b/清data_keys_misc_metadata/自动rescue。
- stage tools frozen，wrapperSHA **b13453526692451e01eaa896cca800dcc71b3d6be2d56ae34ed78e9f9e58ae10**，
  configuredrecipeSHA **5a61705b66df877c2fc81666b1965b0a71763da4cc9a94fc5b7c45c7e84bd4a6**；只3version/name字符串变更，
  importsectionbyteexact/originalM81proof gate及镜像/所有source gates已重新验证。prepare仅hostfb7-1/devnum18，不发命令/不open tty。
- **唯一后台 `sh_20299e431001hl1a5eSEZroaBU` 已提交**：same旧安全recipe wait300/cap240/max1/16MiB，sole true ready在先。
  只正常capture_timeout/单generation/flash executor full退出后才freshprompt/freshUID0or2000/#176/liuqin_a/Enforcing/nonce/bootid/SHA只读query。
  query保持150s/4MiB，main/system/crash last400 unfiltered、thread加event/commit名称，无deniedbacklight执行路径；共用postquery旧v10label不影响真实v13镜像身份。
- 此条仅记录launch，不claim已刷/boot成功/GUI/稳定。**等自动通知，不poll/另开reader/再次启动**。
  后续completed evidence analyser需保留emptycoverage限制和用户重启事实，不能仅零panic或APIret0当稳定。原data/keys均保留。

## 2026-11-22 17:24最新：v13 M81修复已827主机tests/独立375modules+23677CRCs+382manifest通过，未获/未执行新设备试验

- 新候选 **`dist/bringup-normal-qseecom-fs-release-v13-20261122-m81/`**：boot54312960B SHA16083cb5…保持，
  vendor_boot21368832B SHA **e431c182698cb9294f0d75ebb83319d64a7ee3b06302119885a0f7558bbe22ec**。
  只msm_drm+matchedpreserve两cpio项改变，原Image/DT/ramdiskroute/加密/其它373driver模块保持；不装原5.10ko。
- fresh O=/tmp/opencode/liuqin-display-m81-v13-out-20261122-163734，larger独立source/objecttree放review盘而非不足tmpfs；
  clang-r510928/-j16/originalImage提取133929typesBTF，modulelayout1408/vermagic全核。670imports **__versions全节byte-exact**，
  added[]/removed[]/changedCRCs[]，原qcom_iommu_enable_s1_translation b7a144bd保持。独立375modules/23677importCRCs/382actualcompiledmanifest全核。
  `independent-verification.json` SHA6a33c43e…；`independent-import-delta.json` SHAa5a6a6fe…。
- 原厂M81helper+modecacheerror/unwind16productionC/46faultpoints过，完整先823、后查询coverage补4tests达 **827tests** 全过；
  v13singlepair safety17+fixedquerylauncher10共27mockguards过。无新增/放宽clock/IRQ/timingwait/crypto/security/ABI，vblankoverflow仍未blindfix。
- 已修readonlylogprofile：仍仅main/system/crash，timeout8s、last400条**不tagfilter**，明确timestamp/empty/completecoveragefalse记录；
  ps线程增加crtc_event/crtc_commit/dsi_err_workq名称，不新增kernel/protectedproperty/firmware/backlight读取。
  sourceSHA **1ea1bd158ca2995403817b391fb98ae1994d511111460ccc7691e3692c7e20c1**；fixedlauncher只改exactqueryhash，
  SHA **659935f42ed4c1926c437bcbe49e59104626cf3c99ecc853a45ce9b170ca3a0d**。原旧profile和stages保留，不重放v12query。
- v13wrapper **b13453526692451e01eaa896cca800dcc71b3d6be2d56ae34ed78e9f9e58ae10**仅3处v10版本字符串转化，
  新IMAGES+originalM81proof/exactimport gate明确。所有检查host-only，17:22 hostfb7-1/devnum18，**无后台或target命令**。
  用户“继续修”不是v13一次新boot授权，需另问v13singlepair+ordinaryboot/soleboundedcapture+samegenerationreadonlyquery，不重复v12/不set_active/不切b/清data。
- 正确claim仅“原厂M81 DFPS恢复候选主机核验完成”；黑屏是否解决、reset因果/稳定、完整Android和CE/wrapped-key尚未实机验证。

## 2026-11-22 17:10主机修复进行中：原厂M81 DFPS表已严格核实，生产C 16项含46分配故障通过；未刷/启动v13

- 用户明确“继续修”；本轮只推进主机修复/构建，**未给新single trial授权**。v12失败/结束stage不重放，原data/keys不动。
- 原5.10 msm_drm ko从用户incoming vendor_boot host提取，SHA d2ba07fc…，未执行/加载。REA原metadata/默认GNU objdump失败证据已存；
  改用现有clang-r510928 LLVM18、严格4symbols GNU→LLVM拼写adapter，通过REA CLI保留4完整Evidence，非服务器重配置/下载engine。
  `stock_dfps_proof.py`正确用ELF sh_info找LTO `.rela.text.__cfi_check`，核original SHA/指令/panel-ID branch/jump table，
  M81 IDs **004d383150420200 / 004d383150360200** 的原厂full-display HFP/VFP表：
  30=498/6270,48=498/2758,50=498/2524,60=200/3148,90=500/26,144=52/26；120保留input（DT base200/26）。
  **130HFP属于邻接M80分支，不能套M81**；所有raw/filtered/REA/proof paths在review stock-module，非推算时序。
- 当前production改动仅dsi_panel_mi.{c,h}内部helper精确ID/VIDEO/dualDSCgeometry gate，get_dfps保留caps/error+generic -ENOENT路径，
  get_modes检查实际ret/全cachevalid才transfer ownership，fail cleanup shared cmd/phy和copieddynlists恰一次，dyncopyfailed清ownedptr；
  dsi_drm bool lookupfailure retfalse而非负errno→true；现有4次firstcommit log加hfp/vfp，不改wait结果/IRQ/timingengine。
  原kernel/Image/DT/PHY时序/bitclk/security/crypto/UAPI/struct/ops不改，未开放video DMS或fallback。
- 新 `tools/liuqin/tests/test_display_m81_dfps.py` **16通过**，真实C中42between-rate VRR/noDMS、originaltable比对、strictlookup、
  12plain+34dynamic分配点全部ASan/UBSan faultinject无leak/doublefree/partialcache，caperror/unsupported/genericnegative都保持。
  首fixturecompile缺named qsync type已修fixture；production未为测试伪成功。fullsuite/build/pack/independent gate尚未跑。
- **修正之前matcher怀疑**：当前actual源码在active/FPS不匹配时gotoend，所以porch赋值不会覆盖那个failure；不是新确认bug，没改matcher。
  vblank19overflow仍未确立worker等待点或reset原因，不取消preciseVSYNC/不mask错误。新review README完整解释。
  无后台/新devicequery/flash/boot、无v13packagedcandidate。下一fulltests/freshO/sourcebuild、ABI/BTF/exactimport/manifest核再另问单次测试。

## 最新进度答复：“还差多少正常能用”——尚非扫尾，不能可信估计天数/百分比

- 已跨过内核启动、原/data挂载、基础Android服务以及首帧regDMA/master VSYNC完成；**未成功亮屏进入桌面**。
  当前两大阻塞是显示刷新率/模式切换与提交生命周期，以及用户实际观察到的异常重启；不能假定各只有一个bug或同一根因。
- 桌面成功后仍需验证原CE加密文件/wrapped-key方法及触控、联网、音频等日常功能，不能用进程running或data挂载代替。
  不承诺几个版本或几小时，先核实并恢复与原厂M81一致的刷新率适配，再取得明确批准的新实机单次试验。
- 新stock module已从用户给定incoming/liuqin/vendor_boot.img在host提取，SHA
  `d2ba07fc8231c546f4d75e846e5f14b898c784e5b9447db6e32efa56d512c13e`，未加载/执行。
  REA metadata证实5.10.160；REA现无Ghidra/IDA/Kuna，默认GNU objdump不支持arm64，失败原Evidence已导出。
  使用现有clang-r510928 LLVM反汇编并保留原输出/过滤派生view，可见M81 panel IDs及原厂独立HFP/VFP分支，
  支持“移植漏M81-specific fps适配”的方向，但jump table/每rate精确值尚需完整核验，不能套用pipa或猜测时序。
  host-only ELF jump table定位脚本因elf_sections返回index而非header导致TypeError，未有设备操作或生产改动。
  当前仍无v13、无后台、未重连/再次刷/启动或清data/keys；下一先继续静态证据及生产C回归。

## 2026-11-22 16:38最新用户报告：v12现在重启了，host已Fastboot；无重连或再启动，继续主机模式路径排查

- 用户在已结束采集后新报告 **“现在重启了”**。此前“黑屏了，但是不重启”仅是早期有限观察，**v12重启问题没有修复**。
  重启发生的精确时刻、触发原因/最后PC未捕到，不能用16:22主动到期或无panic证明没有watchdog等故障。
- 16:38:01只做host sysfs/proc快照：serial2e5e4cfd，Fastboot7-1/18d1:d00d/devnum18，named operations=[]，设备命令0。
  `user-reset-after-completion.json`保存原文和快照；未开tty、未重连reader、未主动切bootloader、未flash/reboot/set_active/清理。
  v12单次intent已消费，下一次新配对/普通启动仍须另获批准。
- 首版`analysis-v12/`未改，已保存SHA；补`analysis-v12-coverage/`，13analyzer回归过，明确empty0B/无可分析图形窗口，
  zero markers不建立无错误；新增完整19次vblank overflow归类。主机源码新review `dist/host-display-mode-review-20261122-163734/`
  已存8个与v12manifest一致的source-before和stock vendor archive inventory；准备脚本因本地错用table_count key结束，未有任何设备操作。
- 新关联源码缺陷：get_modes忽略120→144 DFPS calc=-EINVAL/VFP=-494后继续发布；VRR只看HFP/VFP不同，否则mode_fixup标DMS；
  fulltimings matcher的porch赋值还能覆盖active/FPS不匹配。未盲放开video DMS/改时序，正在核原厂M81-specific fps路径。
  尚无生产修复、v13或新启动授权，不主动cleanup原data/keys。

## 2026-11-22 v12最新完成结果：首帧DMA/VSYNC真实完成，仍黑屏；模式切换DMS -22，图形日志校验成功但为空

- `sh_20255a4bd001968MMd377N3ihB` 已16:22:53自动完成exit0，**无后台作业**。新单次授权已消费，不能再刷v12或再次启动。
  `dist/trial176-fs-v12-20261122-161742/`：14原始命令独立核验，仅boot_a/vendor_boot_a两写确认、一次ordinaryboot确认；
  sole reader真实ready先于写/启动，1305807B/1segment主动capture_timeout，SHA
  `8ba45d8e075aa7b1b388092f40c058840286a0f53c223a5261930510de5229ef`；0openerrors/无hangup、不重连、无slotupdate/cleanup/rescue。
- 实机真实SMMU API两次returned0；ABGR8888+QCOM_COMPRESSED首imported FB274 prepare_planes0；四次regDMA poll全ret0/status10000。
  首VSYNC27 wait95.272553s ret0/pending0；原v11首帧DMA/VSYNC -110已跨过。不是独立SCTLR读回或可见像素成功证明。
- 第二次120→144Hz mode_changed1/active_changed0：cached_flags8(DSI_MODE_FLAG_DMS)、panel_mode1(VIDEO)，95.799637s
  command-only dsi_ctrl_host_timing_update报invalid panel mode，prepare=-22；后续123.395–244.979s共19次crtc172 vblank event overflow。
  当前继续主机源码跟踪mode_fixup/private flags/VRR/DFPS判定及event生命周期，**尚无DMS修复或v13候选**，不盲改时序/背光。
- 同USB6-1/devnum27查询guard+5sections都checksummed/status0，16:22:49–53身份UID2000/liuqin/_a/#176/Enforcing，
  boot_id `bd3f8b53-e1ec-429b-ba52-e247b74a88c6`，uptime265.74s。这个旧身份不能作为未来查询guard。
  SF/bootanim/zygote=running、composer/allocator线程存在，sys.boot_completed仍空；不能claim完整Android GUI或长期稳定。
- **display_logs.txt为校验成功的0字节**，SHA `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`。
  首版analyzer打印graphics_window_available=true只代表section存在，不代表有可分析窗口；零marker不证明atomic EINVAL或其它错误消失。
  保存首版`analysis-v12/`，另补coverage修正版；WCHAN全0无可信晚期等待点，背光拒绝路径不重读/绕过。
- 用户原文“黑屏了，但是不重启”已存USER_OBSERVATION.md，与单段主动到期一致，仅有限观察。
  原/data/keys未清；transport/wrapped-key方法和原CE文件解密仍未验证。共用postquery的v10状态名称是旧标签，实际镜像身份明确为v12。

## 2026-11-22 16:18 最新：v12明确批准的新单次pair已提交（等自动完成通知，不轮询）

- 作业等待期间用户报告“黑屏了，但是不重启”，原文记录stage `USER_OBSERVATION.md`；当前黑屏但用户未观察到再次reset。
  不把这个有限观察当长期稳定或GUI成功；保持现有sole boundedjob不变，不poll/二reader/再reboot/新query，等自动完成。
- 用户明确选择“刷 v12 单次测试 (Recommended)”后，freshstage **`dist/trial176-fs-v12-20261122-161742/`** 已冻结。
  wrapperSHA **44ed1602900d68eb4e258ff3cc98177836dbd768e370ab9d06b08d41922a34e0**，configured recipeSHA
  **468ba75ea2c63f38a4a59f9289b684a322cc087e047b0f4fdba8b0037e62da2f**；仅3处v10recipe版本/名称字符串调整，
  IMAGES明确新hash；18no-device executor/realimportproof guards过。independentproof b0a8b9cb… / importdelta7f409184…。
- 主机preparation仅fb7-1/devnum17，无reader；所有artifacts/source/import gates重核通过，未复用v11失败intent。
  唯一后台 **`sh_20255a4bd001968MMd377N3ihB`** 已提交：sole-reader真实ready→liveidentity/bootability/retry/capacity→
  一次boot_a/vendor_boot_a→一次ordinaryboot，wait300/cap240/max1/16MiB，任何openerror/hangup不重连、不query/reboot重试。
  只有正常主动到期+samegeneration、flashexecutor已退出后才fixed現成prompt/checksummed readonly图形query。
- 这里只记launch，不claim已刷/API实机返回/GUI；**等自动通知，不轮询、二reader、重复flash/reboot/set_active**。
  新user授权只覆盖这次v12，原data/keys/misc/metadata仍无主动清理，watchdog/Enforcing/crypto保持。

## 2026-11-22 16:15 最新授权：用户明确批准“刷 v12 单次测试 (Recommended)”，准备新工具/stage；尚未发送flash/reboot

- 用户已明确批准 v12新一次：serial2e5e4cfd/liuqin/current a、仅boot_a/vendor_boot_a、sole boundedreader真实ready在先，
  一次ordinaryboot，normal samegeneration capture后已有授权readonly图形查询；任何错误/hangup/不确定停止不重连/不重放。
  不set_active/不切b/不清data,misc/不回滚。此批准只覆盖将创建的v12新intent，不重用v11。
- 16:15host快照仍唯一fb7-1/18d1:d00d/devnum17，无namedop或后台reader；v12candidate已807tests/independentgate。
  当前编写v12 wrapper+mockguard测试、exact added SMMUAPI proof hash门；尚未新flash/reboot或打开tty。

## 2026-11-22 16:14 最新：v12真实early-map交接修复已807tests/独立核验，尚未授权或执行新设备测试

- 新build/package/independent gate完成，fresh O=/tmp/opencode/liuqin-display-earlymap-v12-out-20261122-160356，clang-r510928/-j16。
  原133929types BTF、modulelayout1408/vermagic/已有669importCRC全保持，真实API导出b7a144bd只新增1import，display imports=670。
- 完整 **807 tests** 通过；独立 **375modules / 23677importCRCs / 382actual compiledmanifest** 全核，仅display+preserve两cpio项变化。
  `dist/bringup-normal-qseecom-fs-release-v12-20261122-earlymap/` vendor_boot21368832B
  SHA43562c096112b32b34dc962f4ca055f6be27f42b76758e4384ae75bfb3ddbb5f；boot/Image/DT/init/fs/crypto/其它373模块不变。
  `independent-import-delta.json`严格证明added只有qcom_iommu_enable_s1_translation b7a144bd、removed[]、changedCRCs[]，不是override。
- 源码repair: successful splashidentitymap后enable actual S1 API，原ARM implementation会写真实SCTLR.M，电源/映射失败不伪成功。
  尚无实机API marker/SCTLR回读/完整GUI，late videoDMS/其它bootreset问题可能仍在；不把主机tests当运行期证明。
- 目前无后台、未刷v12、未新boot/slotupdate/清data。先明确请求**v12新的单次**a pair+普通boot+solecapture/postquery授权，
  原v11“待会直接刷入测试”只覆盖已结束那次，不能重复使用。保持原v11/stages证据，不自动重刷或恢复slot标记。

## 2026-11-22 16:10 最新：v11完成后hangup停止，diag定位真实UBWC prepare通过/IRQ已到；确认display漏结束earlymap，v12主机修复中（未刷）

- `sh_2023e3466001ZABjUVxmseS0jy`已15:54:44完成exit1；v11 boota/vendora均Sending/Writing OKAY、仅一次ordinaryboot；
  763566B/1segment SHA3be737a1…，tty_hangup→segment_limit，0openerrors、不重连/不postquery。无后台。
  用户“90秒左右黑屏，现在串口掉了，我重启进fb”，15:56 hostfb7-1/devnum17无reader，仅hostsnapshot无命令。
- `analysis-v11/firstcommit.txt`100actualmarkers：ABGR8888(34324241)+QCOM_COMPRESSED(500000000000001), planes131/135/fb274；prepare_planes0。
  worker fence_wait0 / DSI first set/prepare/enable0；display IRQ236 sources1实际约120Hz；VSYNC irq27在首wait前后均27仍超时。
  regDMA IOVAfffff000、sgnents1/orig1/len4096、attached1/coherent1、kickoff0/8B，poll-110/status0/mask10000。
  之后crtc active0/1重试、144Hz cachedflags8/DMSprepare-22；不把laterirq_idx=-22当首cause、不claimGPU/GUI/wrappedkey成功。
- 新确认源码binding遗漏：actual v11DT独立extract+SHA3688ccb0…/481017B，fdtget确有`smmu_sde_unsec_cb/qcom,iommu-earlymap`；
  ARM SMMU初始化honors该hint→delayed_s1_trans_enable→SCTLR.M不开，原display的EARLY_MAP=0调用被改成no-op。
  6.6已有真实`qcom_iommu_enable_s1_translation()`导出CRC **b7a144bd**；从未被display调用，不能靠软件domain_attached认为硬件已trans。
- 新review `dist/host-display-earlymap-review-20261122-160356/` 保存sourcebefore/packedDT proof/initial evidence；
  修改仅msm_mmu.h internalhelper声明、msm_smmu.c调用实际QCOM API、sde_kms.c successful splashidentitymap后enableS1，
  error走原unwind；不改ops ABI/UAPI/原内核/DT/timing/fence/watchdog/SELinux/crypto，不用bypass/physfallback。
- 12productionC实际displayloop+QCOM+ARM SMMU enable code tests已过（第一fixture误拿forwarddecl导致hostcompilefail，修正定义signature后过）；
  新真实API依赖令display imports669→670，计划独立核exact addedb7a144bd、无removed/changedCRC，所有其它module不变。
  v12 scripts/hostpackage/independentverifier已写，尚未build/package/flash，无v12设备授权已执行。
- 原“待会直接刷入测试”的v11单次授权已消费；最新用户只报告黑屏/手动fb，无明确下一次新启动批准。
  下一先主机build/regression/package/independent proof，再需明确批准v12单次pair+ordinaryboot；不能重复v11/自动set_active/cleardata。

## 2026-11-22 15:53 最新：v11限量firstcommit诊断候选已795tests/独立gate，用户授权单次pair作业已提交（等通知）

- 新诊断不改timing/IRQ/clock/fence outcome；实际imported framebuffer才arm，各callsite最多4次，记录原始atomic phases、
  IOVA/SG/coherence/regdma poll状态、IRQ handler/wait index、DSI实际flags/prepare返回值。不会把返回或ready/crypto结果伪造成成功。
  10productionC预算/多线程上限/worker顺序/poll错误保持测试过；完整795hosttests重验通过。
- 第一次build因msm_atomic.c缺drm_framebuffer头失败，保留原build-plan/log及旧独立O；加真实header后
  fresh `display-build2/` + new独立O_v2构建成功，原669imports/1408layout/vermagic/CRC，original133929typesBTF不变。
- v11 bundle `dist/bringup-normal-qseecom-fs-release-v11-20261122-firstcommit/` 独立375modules/23676CRCs/382actualmanifest全核，
  仍只display+preserve两cpio条目改变，其它373/boot/Image/DT/init/fs/crypto不变；vendor_boot21368832B
  SHAc7132c9247e19866041ed278975117f03636e194e3fc8ea10bd4f24639629b15；boot16083cb5…不变。
- 用户上一条“我重启到fb了，待会直接刷入测试”授权新一次diagnostic pair/ordinaryboot；不重问、不重刷相同v10。
  hostpreparation fb7-1/devnum16。fresh stage **`dist/trial176-fs-v11-20261122-155210/`**，wrapperSHA6b5af84d…
  transformed v10 safetyrecipe仅3处version/name字符串变更（codeSHA80828702…），IMAGES显式新byte/hash；15mockguard tests全过。
- 唯一后台 **`sh_2023e3466001ZABjUVxmseS0jy`** 已提交：真实sole-readerready→liveidentity/bootable/retry/容量→一次boota/vendora→ordinaryboot；
  wait300/cap240/max1/16MiB，openfailure/hangup即停，不重连/不slotupdate/不cleanup/不回滚。
  只正常主动到期且sameUSBgeneration并flash执行器退出后才fresh现成prompt/nonce/bootid/checksum图形readonlyquery。
  这里只记launch，不claim已刷/启动成功；**等自动通知，禁止轮询、二reader、重复启动**。用户被告知保持USB暂不手动重启。
- 下一自动完成后`dist/host-display-firstcommit-review-20261122-153813/analyze-v11-trial.py --stage ...`只分析完结保存证据，
  核rawpair/sha、firstcommit.txt阶段。无图形postquery时不能说EINVAL消失，无panic不能排除wdtreset；原data/keys保留。

## 2026-11-22 15:40 最新：v10已配对刷/单次启动，约90秒黑屏后串口hangup+用户重启；新单次diagnostic v11已授权准备中

- `sh_2022345db001voo54zafqveFVq`已15:26:52完成exit1：boota+vendora Sending/Writing均OKAY、只一次ordinaryboot确认。
  777336B/1segment SHA316dc22e…，实际tty_hangup（max1→segment_limit），无openerror、不重连；post-query完全未执行。
  capture最后delivered timestamp138.267439s不是最后PC。stage `dist/trial176-fs-v10-20261122-152240/`；独立analysis-v10核了14命令及rawSHA。
- 用户“这次一直跑码跑到90秒黑屏”“串口掉了，重启了”；后host7-1/fb/devnum16，无reader。
  不能claim v10 late atomic EINVAL=0（根本无图形postquery），但kernel实际进入T291 display worker/modeset；48条DSI/commit/poll timeout。
  首regDMA poll92.151895 status0 mask10000→commit timeout92.377948→irq_idx -22于92.545890；144Hz切换host视频DMS错误93.993152。
  KGSL114.436335等待真实`sde_fence:crtc172:9`，不是仅open日志推断GPU正常/失败；实际reset原因未捕到，不关watchdog。
- 用户新明确“我重启到fb了，待会直接刷入测试”：授权**下一新候选**受控a pair+一次ordinaryboot，不再重复问；
  不复用失败v10、不切b、不清data/misc、不自动set_active、任何错误/不确定停止。
- 尚无足够证据在first fault上盲改timing/IRQ/缓存，故新review `dist/host-display-firstcommit-review-20261122-153813/`
  保存source-before、initial-evidence，先做**限量诊断候选**：每callsite最多4次logging；actual atomic worker各phase返回值、
  regDMA实际IOVA/SG/coherence/poll status、IRQ handler和wait前后index、DSI pre-enable实际flags/mode/splash。
  没有修改timing/clock/IRQ配置或等待结果、没有伪造fence/crypto；新增production C预算/顺序/error-preservation测试待跑。
- 当前source有diagnostics、尚未build/package v11、尚未新刷/新启动；无后台。新授权在host-build、independentABI/BTF/image核后才执行。

## 2026-11-22 15:23 最新：v10 modifier 候选785tests/独立核验通过，用户明确批准直接刷入单次测试，作业已提交

- 作业等待期间用户新报告“这次一直跑码跑到90秒黑屏”；原文记录于stage `USER_OBSERVATION.md`。
  前段console可见、约90秒黑屏；不能推断已成功提交/背光正常/GPU正常，仍等本次自动完成，不重复启动或二reader。
- 用户先报告“我手动重启到fb了”，主机15:17快照确认 serial2e5e4cfd/7-1/18d1:d00d/devnum15，无reader。
  用户明确选择 **“刷入 v10 单次测试 (Recommended)”**，又追加“待会直接刷入测试就行”，不需要重复问同次批准。
- 19新增production C+真实6.6core/catalog测试通过；完整 **785 tests** 通过。
  独立v10 build clang-r510928/-j16/new O=、原133929types BTF；display669imports、1408layout、原vermagic/CRC全保持。
- `dist/bringup-normal-qseecom-fs-release-v10-20261122-modifier/` 独立375modules/23676importCRCs/382实际compiledmanifest全核；
  仅display+preserve两cpio条目变化，其它373模块和boot/Image/DT/bootconfig/fs/crypto不变。
  boot54312960B SHA16083cb5…；vendor_boot21364736B SHA14544fb2386a044dd723a4272da83fb82c1cc8281cb1c8595cd74dd1e3ea4cc8。
- 新stage `dist/trial176-fs-v10-20261122-152240/` 冻结executor SHAc99793da7d2f5ba0970eb2f40ac494c4642ecaf6fa77fe77a67481efb77a2239；
  13no-device guard tests过，只核bootable/retry>0/容量等，不set_active/切b/清miscdata。
- 唯一后台 **`sh_2022345db001voo54zafqveFVq`** 已提交：真实sole-reader readiness先于10livechecks→一次boota/vendora配对→一次ordinaryboot。
  wait300/cap240/max1/16MiB、openerror/hangup即停不重连。这里只记launch，不claim已写/成功；**等自动完成，禁止轮询、二reader或再重启**。
- post-query严格等flash executor退出后由新的`postquery-after-v10.py`进程执行；避免现有安全query将任何live flash-fs-*视为竞争操作。
  reader已退出、同generation、正常capture_timeout后才现成prompt/fresh#176/liuqin_a/UID0or2000/Enforcing/nonce/bootID/SHA查询。
  整体一次pipeline，不重发失败query，不降guard。postexecutor SHAc9049f86…；原querylauncher SHA1d84d1d…不变。
- 下一等通知独立核pair raw results/capture/frame/log，优先比较atomic EINVAL是否消失。现无刷后GUI、硬件wrapped-key/CE成功claim。

## 2026-11-22 15:09 最新：恢复后的 v9 单次诊断已完整完成；可信图形日志显示 atomic commit -22，主机修正 plane modifier capability

- `sh_2020bc4d4001x6M765GndaW20B` 已15:02:18自动通知exit0：仅一次ordinary reboot确认、0partition写；
  1315039B/1segment主动capture_timeout、无openerror/nohangup，已独立核byte/SHA。同generation后查询guard+5sections全SHA/status0。
- `dist/observe-v9-display-restored-a-20261122-145722/analysis-observation/summary.json` 保存独立审计，
  boot_id `fac64fbd-f264-482b-b84b-090bbf62c697`、UID2000/liuqin/_a/#176/Enforcing、uptime266.24s；
  SF/bootanim/zygote运行、registry有SF/AIDL，composer/allocator线程实际存在。sys.boot_completed仍空，非GUI成功。
- 新确定运行期失败：75KiB校验过的main/system/crash图形窗口仅约0.3秒（错误淹没最后2000条），
  composer pid1053/crtc172 1800x2880@144Hz、src1856x2880/src_format13，29条drmModeAtomicCommit errno22，
  SF pid1225 30条Invalid present fence；先定位原子提交而非背光。原/data真实挂成功；LLCC/PRIME SMMU marker保持。
  capture内DMAoverflow/DSItimeout/actualpanic无记录，仅代表此窗口，不证明长期稳定。WCHAN均0，不能认出具体等待点。
- 源码确认遗漏：sde_plane_init传NULL modifiers且无format_mod_supported；5.10空列表不拦modifier，6.6自动LINEAR列表，
  核心pixel format检查可对真实UBWC返回EINVAL。直接实机errno返回点未instrument，不能把全部黑屏机制说已修完。
- 主机review `dist/host-display-modifier-review-20261122-150825/` 已保存source-before和initial-evidence；
  修改sde_formats.{c,h}/sde_plane.c：从每pipe原catalog取unique/terminated modifier列表、exact format/modifier callback、
  virtual单独表，不放行未列组合、不丢modifier bits、不关校验、不改timing/背光/SELinux/crypto。生产C+真实6.6core回归新增待跑。
- 当前无后台作业、没有新flash/set_active/reboot。新source尚未构建/刷入，无新候选已装机；原恢复stage/失败stages保持。

## 2026-11-22 14:58 最新：同槽 a 恢复已核验，现有 v9 新单次诊断已提交（等自动完成，不轮询）

- 明确授权“恢复 a 并单次诊断”执行记录：`dist/restore-active-a-20261122-145546/`。
  14:55:47 recovery exit0：原 serial/product/current-slot=a/is-userspace=no/unlocked=yes，unbootable=yes、retry=0；
  **仅一次 `fastboot -s 2e5e4cfd set_active a` 返回 OKAY**；读回 current-slot=a / unbootable=no / retry=7。
  未发 reboot、未刷镜像、未清 misc/data、不选 b。`independent-command-audit.json`核对全部11条精确原始命令/status/读回。
- 主机第一次独立审计使用错误数组索引并本地抛错，发生在新诊断 stage 创建之前；只读保存 JSON 修正索引后审计通过，
  未重发任何设备命令，更没有第二次 set_active。失败恢复 intent 没有重放。
- 新诊断 stage `dist/observe-v9-display-restored-a-20261122-145722/` 使用原已核 SHAfca8c4fb… executor；
  原 v9 artifacts、安装历史、所有 frozen tools SHA 均核验；原 144301 失败 stage 不动。
- 唯一后台作业 **`sh_2020bc4d4001x6M765GndaW20B`** 已提交：真实唯一 reader readiness 先于普通 reboot；
  wait300/capture240/max1/16MiB；open failure/hangup即停不重连，只正常主动到期且同 generation 时做现成 prompt/#176/liuqin/_a/
  UID0or2000/Enforcing/nonce/boot_id/SHA 守卫的主/system/crash图形日志、uptime、registry、SF线程查询。
  这里只记 launch，不断言 reboot/capture/query 已完成或 Android 成功；**等自动通知，禁止轮询/并发reader/第二次启动**。
- recovery新增12mocktests，现有observe11+launcher9重验通过；没有内核/display候选改动，无 v10、无清数据、无软件加密fallback。

## 2026-11-22 14:53 最新授权：恢复同槽 a 并单次诊断；恢复命令尚未发送

- 用户在上一轮已明确选择“恢复 a 并单次诊断 (Recommended)”：先核当前槽仍为 a，单次
  `fastboot -s 2e5e4cfd set_active a`，读回 current-slot=a / slot-unbootable:a=no / retry-count>0；
  成功后才创建全新现有 v9 普通启动诊断 stage。此批准覆盖同槽启动元数据更新和一次新诊断，不覆盖 b、刷镜像或清 misc/data。
- 14:53 主机快照仅 serial 2e5e4cfd / 7-1 / 18d1:d00d / devnum14；无已命名操作或后台 reader。
  原 144301 失败 stage 保留且禁止重放。当前只编写独立 recovery executor/主机 mock tests；尚未执行 set_active/reboot。
- 不把恢复启动资格或恢复 retry count 当成 Android 成功，黑屏根因仍未证；背光拒绝路径不重读，原加密链/原数据保持。

## 2026-11-22 14:43 最新：单次v9普通启动诊断在bootability门停止；slot a已unbootable，未发reboot，需另批同槽启动元数据恢复

- 用户明确批准“单次启动诊断 (Recommended)”：不刷现有v9，唯一boundedreader先ready→一次ordinaryboot→reader结束后同generation图形查询。
  freshstage `dist/observe-v9-display-20261122-144301/`，executor SHAfca8c4fb…；11mockguards通过，无flash/erase/slotchange接口。
- 作业 `sh_201feb0e2001n3yMqeokCGsL4t`已14:43:18完成exit1：6条getvars都exit0，serial/product/slota/isuserspaceno/unlockedyes正确，
  **slot-unbootable:a=yes**（期待no）触发停止；未继续读取retry-count/battery。不是hostparser错误或kernel新崩溃。
  ordinary-reboot-intent不存在、ordinary_reboot_sentfalse、partition_writes[]、0capture、postquery未发、ownedreader已停，无后台。
- 同槽a的unbootable/retry状态可能因多次未完成启动耗尽；未用clear-misc/重刷同v9/跳过guard处理。
  AOSP标准`set_active a`会恢复a bootable/retry，当前a已active所以不切b；仍涉及boot-control元数据写，必须用户明确批准后新intent
  单次执行并readback current-slot a/unbootableno/retry>0，再newstage普通boot诊断。当前尚未批准/执行set_active。
- 此前只读framing已实质修复：设备端SHA+base64小块record、freshnonce+bootid/seq/status/digest，坏块不修补。
  14:25 readonlystage取得完整UID2000/liuqin_a/#176/Enforcing、SF/bootanim running、sys.boot_completed空；线程大输出触发外部printf ARG_MAX，
  bad checksum被拒。已改8192B emit+pipefail，256KiB externalprintf回归通过；完整host766tests通过，launcher9另过。
- 14:31 readonlystage `dist/host-display-prime-review-20261122/readonly-display-chunked-new-20261122-143102/` 5section+guard全部deviceSHA/status0
  独立raw核通过，bootid429d1884…不同前6dff723c…；发生在新boot~70s，SF/zygote尚未launch、list无SF不是永久缺失。
  原/data又挂成功，fsrelease/gate正常；backlight search被SELinux拒，只有sysfs路径没有属性读数，不重读/绕过。
- 后续主/system/crash图形log profile去掉deniedbacklight、增加uptime，工具和测试准备好，但准备时console不在停止；
  host只读后见fb7-1/18d1d00d，用户才批准上述单次boot。所有失败/prepare-stages保留，无v10/无新刷/data,misc清理。
  失败准确解释见`dist/observe-v9-display-20261122-144301/STOP.md`。下一先取得同槽恢复明确授权，不自动set_active或reboot。

## 2026-11-22 14:01 最新：v9 PRIME SMMU生效、用户黑屏；显示只读诊断被console交错阻断，未继续刷/重启

- v9唯一配对试验已13:37:49完成exit0：boota/vendora Sending+Writing确认、一次ordinaryboot，1291534B/1segment，
  SHA916e11f9…、maxlog264.361190s，tty是主动到期而非hangup；只代表本采集覆盖，无长期/完整Android成功claim。
  用户明确“这次是黑屏”，不是滚动console/灰屏。最近host USB6-1/0525a4a7。
- v9实际marker `PRIME attachment device selected: soc:qcom,smmu_sde_unsec_cb`；此前DRM DMA overflow=0、DSI/commit timeout=0、
  SF SIGABRT=0、actualpanic=0，仍不把无错误当GUI/背光正常。LLCC/原/data挂载里程碑保持。
  `boot_complete_marker`初版13都是“before boot completed”误匹配；已改matcher，真实positive=0，首版输出保留。
- 新只读查询工具`tools/liuqin/query_display_state.py`按现成prompt/#176/liuqin/_a/UID0or2000、query+passivelock、
  USBgeneration/150s/4MiB/nonce状态/任何错误停止；仅safeinitprops、ps线程、dumpsys -l、图形log窗口、class背光connector状态。
  不specificdumpsys/getService/lshal、不亮度/prop/service写、不key/firmware/protectedvendorprop读，不提权/重启/刷写。
- 第一stage `dist/host-display-prime-review-20261122/readonly-display-20261122-134748/`：2bytesprompt probe，
  noidentity/no诊断section，保存raw1073647B SHA19dd7f50…，错误超时。原始实际prompt被printk插为CR/同行，非shell缺失。
- 主机CRprompt处理已隔离修复，不改原query_usb_console固定hash；19querytests+完整726hosttests过，launcher7另过。
  第二全新stage `readonly-display-framing-fixed-20261122-135809/` 按standingquery许可重新冻结修正工具：
  276bytes(2probe+固定身份guard)，raw1103486B SHA73f7150a…；guard BEGIN插进printk行，UID2000也在kernel行中，
  device=liuqin/slot=_a/kernel#176/end在raw可见但无完整可接受nonceframe，所以guard不认成功、任何诊断section都未发。
  已正常关闭hostquery，未重放失败guard/未继续设备命令。两个stage全保留，不用拼接碎片冒充fresh完整identity。
- 当前黑屏具体根因(帧提交/背光/面板/SF等待)未证；不要因firmware directload -2认firmware缺失，ueventd已为部分请求成功加载。
  不因IAllocator AIDL名缺失认旧HIDL allocator未注册。暂不盲改DSI时序/关watchdog/降SELinux/清数据。
- 已有源码修复(v9)保留，新增只有hostreadonlyquery/parser/tests/notes；没有v10候选/新刷/新reboot，无后台作业。
  下一应先解决完整身份/输出framing再取一份可信只读display证据，或经用户明确批准单次受控诊断，不重复不确定intent。
  细节与hash见`dist/host-display-prime-review-20261122/v9-black-screen-evidence.json`、`display-guard-framing-failure.json`。

## 2026-11-22 13:32 最新：v8 LLCC/GPU deferral已跨过但仍自重启；PRIME错误设备映射已修，v9试验launch

- v8单次pair/ordinaryboot试验完成exit0(只是操作/capture结束，不是Android成功)：1543281B/2segment/hash核。
  两boot都见cape LLCC四bank+slice配置、kgsl_open_device实际用户调用、无KGSL deferred/QMP ACD失败；preserve和/data挂载保持。
  用户仍报告自动重启。无实际panic/SF SIGABRT最后原因证据；不能把kernel cmdline里的panic_on_rcu_stall当fatal。
- 新确定bug=display PRIME callback未挂接：`msm_driver.gem_prime_import`为空，6.6默认用DRM platform device直接DMA，
  composer两次WARN高RAM0x83…/0x82…超过mask0xffffffff。完整栈是generic prime importer→heap→dma_direct_map_sg。
  SDE/DSI command+commit之后反复-110，video res switch-22，重启具体触发仍未证，不称此WARN就是panic。
- 已改外部display `msm/msm_drv.c`挂callback；`msm_gem_prime.c`选择真实SDE SMMU设备，调用6.6真实drm_gem_prime_import_dev，
  保留reservation/lifecycle/error unwind，不宽mask/伪造IOMMU/软件fallback。不对foreign dmabuf priv盲cast GEM。
  17production C测试(真实6.6helper map锁/refcnt/error路径)通过；完整host707tests通过，executor11另通过。
- fresh source snapshot+O=/tmp/opencode重建clang-r510928/-j16/BTF original base；669imports/layout1408/vermagic全保持。
  v9候选`dist/bringup-normal-qseecom-fs-release-v9-20261122/` vendor_boot3960bf09…/21364736B；仅msm_drm+preserve两个cpio条目变，
  v8其它373driver字节保持、boot/Image/DT/bootconfig/fs/crypto不改；独立23676imports+382实际compiledmanifest条目全核。
- 唯一后台 `sh_201bda2c60019En1U9sh6Q6j9p` stage `dist/trial176-fs-v9-20261122-133159/` launch。
  当前仅记launch，勿claim已flash/GUI成功。等通知后`dist/host-display-prime-review-20261122/analyze-v9-capture.py`分析。
  不轮询/二reader/重刷同pair/自动回滚/清data,misc,metadata或keys。进设备前host USB仍fb7-1，slot由executorlive核。
- 所有v8 capture/首版分析保留，新分析已修cmdline误报。详见`dist/host-display-prime-review-20261122/README.md`。
  尚未对DSI timing/IRQ做workaround；v9重点验证PRIME SMMU marker/overflow消失/DSI与重启是否仍发生，crypto方法级CE仍未完成。

## 2026-11-22 13:09 最新：v7自动重启，cape LLCC布局/BTF已修；v8独立核验通过、单次配对刷入试验运行

- 用户明确“继续修，直接刷入测试”并多次手动进入fastboot；当前唯一作业
  `sh_201a897f1001pjewC5ybDPEye5`，stage `dist/trial176-fs-v8-20261122-130859/`。
  这里只记录launch，不声称flash/普通启动/GPU/GUI成功；等待自动通知，不轮询或二reader。
- 纠正前一模型结论：v7只抓13KB early printk backlog、tty随后hangup，不能定位PSCI崩溃，也不能认“瞬时问题”；
  用户连续两次报告自动重启。USB 0525:a4a7只证明console gadget，不证明Android userspace已启动。
- 实际已装DTB固定SHA3688ccb0…：`qcom,cape-llcc`/`qcom,llcc-v21`，两个named资源；5.10原厂四bank偏移
  0/0x400000/0x100000/0x500000在一个0x580000区间。6.6通用probe按独立resource枚举且读HW_INFO，
  加compatible alias不够。原厂cape MDMPNG priority/fixed与waipio不同；已用独立完整cape表，23行逐字段验证。
- 新`llcc-qcom.c`适配named资源、边界校验、四regmap、stock v21选择、bitmap31边界、真实probe日志；
  8generatedexports CRC全相同/42imports/layout1408/vermagic不放宽。重建用新小O=/tmp/opencode，clang-r510928/-j16。
- 同时纠正BTF：shared rebuilt vmlinux133928type≠装机133929type。v8 LLCC及GPU/display/MMRM BTF都按原Image
  提取未修改BTF生成（SHA566877c4…），GPU/display/MMRM只有.BTF变，代码/数据/relocations/CRC/layout相同。
- 候选`dist/bringup-normal-qseecom-fs-release-v8-20261122-v2/` vendor_boot a6f76410…/21364736B；boot/Image字节同#176。
  preserve已按新摘要重建；独立从ELF relocations验证382实际编译manifest条目，375首阶段/370driver字节保持/23676imports全核。
  690完整hosttests(含18LLCC真实C故障case)通过；另ELFguard6/executor10通过。首版v8 NOBITS误报失败包保留。
- sudo失败原因已faillock实证(12:33:32–36三个错误)，未改sudoers/ACL/锁；13:02:44过默认600s后只认证一次成功。
  不把密码写文件。失败命令/intent不重放，不重复刷相同pair，不关watchdog/SELinux/CRC，不清data/misc/metadata/keys。
- 此新试验启动前设备仍fastboot a；重启真正原因需新的fault证据，不能把主机兼容性发现直接当panic PC证实。
  详见`dist/host-llcc-reboot-review-20261122/README.md`。原/data挂载/crypto里程碑保持，wrapped-key/CE逐字节验证未完成。

## 2026-11-22 11:5x最新：v4实机debugfs修复生效(panel绑定)，新崩点=LLCC缓存-517；已优雅降级+发现一批隐性bug；v5重建中

- v4实机：**debugfs修复生效**——`Successfully bind display panel 'qcom,mdss_dsi_m81_42_02_0b_dualdsi_dsc_lcd_video'`、`bound dsi-display-primary/dp/smmu_sde/wb/sde_rscc`，
  prim_panel不再NULL。但推进到KMS又崩：`sde_cache_parse_dt:3558 failed to get system cache -517`(EPROBE_DEFER)→`catalog init failed:-22`→
  `kms hw init failed:-22`→清理路径`msm_drm_uninit`→`drm_atomic_helper_shutdown`→`sde_kms_atomic_check+0xca4`解引用`0x4ffc`→`Kernel panic kill init`。
- **根因**：`llcc_slice_getd(LLCC_DISP)`返回`ERR_CAST(drv_data)`=-EPROBE_DEFER（LLCC驱动probe未完成），`sde_cache_parse_dt`把缓存不可得当致命-EINVAL。
  **已修**：`sde_hw_catalog.c` 3处(DISP/LFT/RGT) `return -EINVAL`→`return 0`(SDE_DEBUG禁用img cache)，优雅降级。原子check崩溃是hw init失败的次生，随缓存修复应消失。
- **发现的隐性bug（一并记录，部分需后续）**：
  1) `qcom_aoss_qmp c300000.power-controller: failed to acquire ipc mailbox`（0.7s→8.6s持续，内核qcom_aoss.c）——-517级联的**深层根**（gdsc电源域/LLCC都依赖它），内核侧待查；
  2) 大量-517级联：geni_se_qup m-ahb clock、qcom-dcvs ddr/llcc/ddrqos、gdsc resources（均在17-18s后部分resolve，geni/i2c最终probe成功）；
  3) `rdbg_probe: register_smp2p_out failed rdbg_adsp/cdsp`（ADSP/CDSP未boot，可能良性）；
  4) `ramoops reserved-memory: failed -22`（无pstore DT，良性）；
  5) `block2mtd: cannot open /dev/block/sda15`（mtdoops设备，良性）；
  6) `qcom-scm scm_mem_protection_init_do: SCM call failed -5`（MEM protection未启用，可能预期）；
  7) GPU `adreno-gen7-gmu AOP mailbox init failed -12`（GPU电源，另记）。
- 本次"一并修复"落在display-drivers：debugfs(已)+cache(本次)共4文件；AOSS QMP/GPU GMU是内核侧独立项，未在本次display重建范围。
  v5重建中(job sh_201600ffa001Y1nHB0N46SzZ8V)，完成后核ABI→打包v5→刷入观察是否跨过kms hw init。原data/keys保持、data/misc未清理。
  证据：`dist/host-display-gpu-review-20261122/`（display-fixes-v5-sources.json/msm_drm-rebuild-v5.log）；完整v4日志 `/tmp/opencode/v4-console.log`(3285行)。

## 2026-11-22 11:42最新：display根因已修（debugfs wrapper return NULL→parent），v4候选已刷入一体式作业launch待结果

- v3实机根因定位为**外部 display-drivers 的 debugfs 适配 bug**：`dsi_display.c`/`dsi_ctrl.c`/`dp_debug.c` 里
  `dsi/dp_debugfs_create_bool/ulong` 包装函数 `return NULL`（因6.6 `debugfs_create_bool/ulong` 返回void），
  调用处 `IS_ERR_OR_NULL(NULL)`恒真→`PTR_ERR(NULL)=0`报"failed rc=0"→`goto error_remove_dir`删dir且不设`display->root`
  →`dsi_ctrl_drv_init(ctrl,NULL)`→`Invalid params/-22`→`component_bind_all failed:-22`→prim_panel NULL。
  另有次bug `sde_reglog_log` KASAN vmalloc越界（写size8），v4先观察是否随-22修复消失。
- **已修4个wrapper**：`dp_debug.c`(bool+ulong)、`dsi_display.c`、`dsi_ctrl.c`，`return NULL`→`return parent`；全树扫无其他同款。
- **重建 msm_drm.ko**：原走Android msm/Kbuild(LINUX_INC/CDEFINES/KERNEL_ROOT)，独立`make -C M=`需手动补：
  `KCFLAGS=-Wno-error`(CONFIG_WERROR把预存%lld/s64格式告警升级错误) + `-I drivers/clk/qcom`(clk-regmap.h) + `-I include/linux`(misc/isl97900_led.h)
  + DISPLAY_ROOT子目录include。4次迭代后 exit0，新msm_drm.ko 29229232B vermagic/layout1408/imports669不变、.BTF重生成。
- **v4候选** `dist/bringup-normal-qseecom-fs-release-v4-20261122/`：boot/Image字节同#176、371驱动byteexact、仅preserve+msm_drm变；
  msm_drm strip 8064624B sha73825255…；vendor_boot 21364736B sha3690049d…(20.4MiB/96MiB)；382manifest/375首阶段；独立核验过。
- **唯一后台v4试验** `sh_201589191001Z3UqgTDQHVuUqN` stage `dist/trial176-fs-v4-20261122-114122/` launch：realreader→freshgetvar/sha/caps→
  pair Sending/Writing→postslota→ordinaryboot1→capture。待自动结果，不轮询/二reader。观察：-22是否消失、prim_panel是否起来、KASAN是否复现。
- 证据：`dist/host-display-gpu-review-20261122/`（verify/package/rebuild-4.log/msm_drm.ko.before-debugfs-fix/display-debugfs-fix-sources.json）。
  设备现fastboot(dev5)刷前；原data/keys保持、data/misc未清理、无其他后台。672 host tests过(未变)。

## 2026-11-22 11:29最新：v3实机结果——display驱动probe成功但dsi_ctrl_drv_init debugfs -22 + sde_reglog_log KASAN越界崩，需修外部display-drivers源

- v3试验完成exit0：pair刷入OK、ordinaryboot、reader exit0、capture 280876B/3237行（v2是2064459B，说明v3启动更早就崩）。
  用户实机观察：灰屏（面板已驱动）→自重启fastboot。fastboot getvar：slota、slot-unbootable:a no、retry6（slot仍bootable未标坏）。
- **display驱动这次真的加载并probe了**：DSI PLL 0/1 register clocks成功、dsi-phy 0/1 probe成功、dsi-ctrl 0/1 probe成功。
  说明三模块(msm_drm/msm_kgsl/msm-mmrm)纳入RAM handoff有效，vendor msm_drm.ko在6.6下跑起来了。
- **崩溃根因=外部 display-drivers 源里两个bug**：
  1) `dsi_ctrl_drv_init` debugfs init 返回 -22(EINVAL)：日志 `dsi-ctrl-0: Invalid params` → `failed to init debug fs, rc=-22` →
     `dsi_display_bind ... failed to initialize ctrl[0], rc=-22` → `component_bind_all failed: -22`（prim_panel仍NULL）。另有
     `debugfs create dsi-phy-0_allow_phy_power_off failed, rc=0`（rc=0却报failed，疑似debugfs API 6.6适配的返回/日志错误）。
  2) `sde_reglog_log+0x4c/0x11c [msm_drm]` **KASAN vmalloc-out-of-bounds**（Write of size 8 at ffffffc0845e7010 by init/1）→ BUG→崩→自重启。
- GPU(msm_kgsl)已加载并bound GMU(gen7_gmu)，但 `adreno-gen7-gmu ... AOP mailbox init failed: -12`重复（GMU固件/电源，非本次崩溃点，另记）。
  crypto链/data挂载不受影响（fs闸仍release）。
- **下一步=修外部 display-drivers 源**（`android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/display-drivers/`）：
  dsi_ctrl_drv_init 的 debugfs init(-22) + sde_reglog_log 的 vmalloc越界，重建 msm_drm.ko 重打包 v4 再测。这是新源修改工作项。
  证据 `dist/trial176-fs-v3-20261122-112325/display-analysis/`（msm_drm.txt/faults.txt/kgsl.txt）。
- 设备现fastboot(slota可boot)，不自动回刷/清data/进rec。原data/keys保持，data/misc未清理，无后台任务。672 host tests已过（v3打包前）。

## 2026-11-22 11:24最新：v3(display/GPU/MMRM)已配对刷入+ordinaryboot一体式作业launch，待结果

- 用户“刷入试试吧”授权本次：v3 candidate boot_a/vendor_boot_a 配对刷入 + sole bounded reader + 一次 ordinary boot。
  `dist/host-display-gpu-review-20261122/v3-trial-authorization.json` 记录；standing query/pairedflash/自动bootloader仍有效。
- 实机stage `dist/trial176-fs-v3-20261122-112325/` 冻结 flash-fs-v3.py(SHAde4fe8b6…)+observe+两reader，候选独立核验通过
  （boot/Image同#176、vendor_boot ac3ec9c5…20.4MiB、371驱动byteexact、+3模块、375首阶段、382manifest）。11:22主机见fastboot dev4无reader。
- **只有后台v3试验** `sh_20147d160001m1AXeNRFfv2nCb` launch：realreader先ready→freshgetvar/sha/caps→pair Sending/Writing→postslota→ordinaryboot1→capture。
  此条只记launch，不提前声称display probe/GPU/composer/SurfaceFlinger/data成功。待自动通知，不轮询/开第二reader。
- 已备 display 专项分析 `analyse_display_gpu.py`（跑完capture后重析 msm_drm/kgsl/mmrm probe、prim_panel、composer SIGSEGV、SurfaceFlinger、crypto）。
  v3 fs闸仍 explicit_release（data会真实挂载）。原data/keys保持、data/misc未清理、无其他后台任务。
- 若display仍未probe或有新运行期问题，按真实日志再定下一步；不自动重刷/清data/回滚。

## 2026-11-22 11:20最新：display/GPU/MMRM已加入fs-release v3候选（主机核验通过，未刷），crypto链已通

- **crypto链已大块达成**（上一轮）：/data经原vold真实挂载成功、fscrypt XTS blk-crypto(native)、keymaster earlyBootEnded、10listener。
  transport/wrapped-key program/CE逐字节解密仍待证。GUI失败根因=display/GPU/mmrm三模块被`EXCLUDED`故意排除（文档化已知项）。
- **v3候选已产出** `dist/bringup-normal-qseecom-fs-release-v3-20261122/`，把三模块加入vendor_boot RAM handoff：
  msm_drm.ko(外部display-drivers,strip8.0M/669imports)、msm_kgsl.ko(内核树,3.6M/492)、msm-mmrm.ko(外部mmrm,0.16M/52)。
  vermagic/layout1408/导入CRC全对当前#176内核+MMRM provider解析；依赖闭包满足。softdep=msm_drm pre msm_mmrm、msm_kgsl pre nvmem_qfprom。
  kgsl旧softdep引用`qcom-arm-smmu-mod`已弃(6.6实为arm_smmu，且arm_smmu index7早已加载，非致命)。
- 关键不变量全过：boot/Image字节同#176、371既有驱动字节同、仅preserve重算(420496B/382manifest/375首阶段)、
  vendor_boot 17.3→20.4MiB(容量96MiB富余)、dtb/bootconfig不变；`EXCLUDED`去掉三模块保留msm.ko/pstore/synaptics。
  完整host **672 tests过**（EXCLUDED+tests更新）。ABI门脚本 `verify_display_gpu_abi.py`、打包 `package-fs-release-v3.py` 留于
  `dist/host-display-gpu-review-20261122/`。vendor_dlkm(27MiB)不动，模块长期留vendor_boot（原厂同法）。
- **未刷**：v3仅主机核验，display/GPU运行时(GMU固件/电源/时钟/DPU panel/composer)未验证，实机可能还有运行期问题。
  刷入需另批 sole-reader+ordinaryboot（standing query/pairedflash/自动bootloader仍有效）。原data/keys保持、data/misc未清理、无后台任务。
  下一步：要么先主机侧再核软依赖/加载顺序，要么新批一次实机验证v3 display是否probe（需新授权）。

## 2026-11-22 11:00最新：display/GPU失败根因确认为“已知的故意排除项”，非新bug；vendor msm_drm.ko+msm_kgsl.ko未进RAM handoff

- 精确定位（修正10:53初步“msm_drm=m未load”表述）：display驱动是**vendor `msm_drm.ko`**（sm8450-modules树qcom/opensource/display-drivers，
  25MB），GPU是`msm_kgsl.ko`（内核树drivers/gpu/msm，13MB），softdep `msm-mmrm.ko`。主线上游 `drivers/gpu/drm/msm/msm.ko` 是另一套驱动，
  build-vendor.sh明言“never ship the mainline DRM driver, it fights with the vendor msm_drm”，故正确不打包。
- `prepare_module_handoff.py` 第33-34 `EXCLUDED={msm.ko,msm_drm.ko,msm_kgsl.ko,msm-mmrm.ko,pstore_blk.ko,pstore_zone.ko,synaptics_tcm_reflash.ko}`。
  当前RAM handoff只含371驱动modules（含dispcc-waipio/gpucc-waipio/drm_display_helper/drm_dp_aux_bus/governor_msm_adreno_tz，但无display/GPU/mmrm主驱动）。
  build输出modules.order=375，比manifest371多4个：`msm.ko`(mainline display，不该用)、`msm_kgsl.ko`、`pstore_blk.ko`、`pstore_zone.ko`。
- 排除是**文档化已知项**：FLASH.md L280“vendor_dlkm仅27MiB，放不下msm_drm.ko(4.2M)+msm_kgsl.ko(2.3M)，模块全进vendor_boot ramdisk”；
  PORTING.md L336-353表明确 mmrm/display-drivers(msm_drm.ko 25MB)/KGSL(msm_kgsl.ko 13MB)已✅编译+vermagic一致、display-drivers已做头文件/API适配，
  vendor_dlkm.img 276MB含367模块(含这三者)已e2fsck；L366“GPU已能编译，运行期GMU固件/电源待调”。
- 结论：crypto链已通到/data真实挂载（本次核心目标达成）；完整Android启动被**display+GPU+mmrm三模块尚未纳入RAM handoff且未做运行时调通**卡住，
  属下一阶段移植工作，非回归bug、非/data损坏、非crypto问题。GUI失败链：无vendor msm_drm → 仅simpledrm → prim_panel NULL →
  vendor.qti.hardware.display.composer SIGSEGV → IComposer/default找不到 → surfaceflinger/zygote循环。
- 下一步（新工作项，非当前授权内，且需先想清vendor_dlkm 27MiB容量与模块放置）：将msm_drm.ko/msm_kgsl.ko/msm-mmrm.ko纳入交付路径并运行时调通
  （GMU固件/电源/时钟），是较大工程；是否现在做、怎么做（改vendor_boot ramdisk vs vendor_dlkm扩容）需用户决定。设备仍fastboot，不自动刷/重启。
  原encrypted data/keys保持，data/misc未清理，无后台任务。主机671tests通过，证据全保留。

## 2026-11-22 10:53最新：crypto链已通到/data挂载，GUI失败根因定位为display驱动模块未加载（msm_drm=m未load），设备现处fastboot

- fs试验后设备现处bootloader fastboot（7-1/18d1d00d/dev4，host-only观察），readonly getvar核验：serial/product/slota/isuserspaceno/
  unlockedyes/slot-unbootable:a no/retry-count:a 6/slot-successful:a no/batteryok。**slot-successful:a=no**说明Android未完成successful boot，
  slot a仍bootable未标坏；返回fastboot原因未被capture覆盖，不臆测，不因fastboot清misc或擦任何分区。
- **crypto链实质推进（核心目标已大块达成）**：33.249s release→43.456s gate passed→58.889s vold挂/dev/block/mapper/userdata→/data f2fs成功(242ms)
  →59.945s fscrypt AES-256-XTS blk-crypto(native)→60.269s keymaster earlyBootEnded；10listener(含8194)rawa0/secure_result0。data挂载为真实原vold路径证据。
  但transport-key广播/真实wrapped-key program/eviction/secret derivation/CE原文件逐字节解密仍**未逐条证实**（crypto_error_lines为空仅表示无匹配行）。
- **GUI失败根因（display/graphics，非crypto）**：`CONFIG_DRM_MSM=m`（display驱动是module），`CONFIG_DRM_SIMPLEDRM=y`（built-in）。
  kernel cmdline有 `msm_drm.dsi_display0=qcom,mdss_dsi_m81_42_02_0b_dualdsi_dsc_lcd_video`、`msm_drm.oled_wp=5a8481`（给未加载module的参数）。
  实机仅 `simple-framebuffer b8000000.framebuffer→simpledrm`，`thermal_check_panel prim_panel is NULL Failed to register for panel events`重复；
  无msm_drm/DPU/DSI probe。vendor `vendor.qti.hardware.display.composer` SIGSEGV(96.8s pid1404) →
  servicemanager `Could not find android.hardware.graphics.composer3.IComposer/default in VINTF manifest` 反复 →
  surfaceflinger/zygote/system_server restart loop；composer onrestart restart surfaceflinger循环。另 vendor.camera-provider-2-7 SIGABRT、qseelogd exit255为次级。
- manifest.json 372首阶段modules含 dispcc-waipio.ko/drm_display_helper.ko/drm_dp_aux_bus.ko/governor_msm_adreno_tz.ko，但**无 msm_drm.ko / kgsl(adreno)模块**；
  vendor modules.load仅msm_sysstats.ko（早前避免EEXIST storm只留首项）。即display(msm_drm)与GPU(kgsl/adreno)驱动模块未在首阶段加载路径，需查是否漏打包/依赖/时钟失败。
- 其它待查（非根因但记录）：后段syscall35(-16)/configfs g1 busy/-16（UDC/ADB FunctionFS）、早期syscall78(-22)、sda34 EXT4 bitmap/ENOSPC“Data will be lost”分区映射待查。
  不推为userdata损坏；不用清data/misc/擦分区“修复”。
- 主机侧：挂载matcher timing格式已修（audit_boot_chain+analyse_fs_capture），加回归fixture，full host suite **671 tests通过**；
  初版log-analysis/保留，timing-fixed重析`data_mount_call_observed=true`；旧失败包/out/work全保留，无#177、无ABI放宽。
- 下一步（新决定，不在当前授权内）：只读确认display/GPU驱动模块是否在首阶段加载清单、为何未load（缺依赖/时钟/打包），再决定修复；
  若要再ordinary boot做display诊断需新sole-reader+ordinaryboot决定；standing query/pair/自动bootloader继续有效。设备现fastboot，不自动回刷/不重启。
  原encrypted data/keys保持，data/misc未清理。无后台任务。

## 2026-11-22 10:51最新：受控fs试验完成，/data经原vold真实挂载成功，gate通过，10listener；GUI启动/transport/data仍待证

- 一体式fs试验 `sh_200fef464001uOZUqnFUQnoM6N` 10:03:58–10:08:30完成exit0：realreader先ready、freshgetvar/sha/caps、
  仅boota+vendora pair（双Sending/Writing全OKAY）→postslota→ordinaryreboot1→capture。readerPID140956 exit0，
  2064459B/32115行、0openerrors/0ttywrites、USB6-1 dev7/node1182；fastboot11/12/14意图结果全保存，无cleanup/auto救援/重放。
  **now installed = fs-release v2**（boot16083cb5…/vendor88ece46b…），不再是closed#176；slota，未切槽/写其他分区。
- 实机日志已证（timing修正后log-analysis-timing-fixed/，初版log-analysis/保留为格式漏识别证据）：
  33.249093s fs release explicitly requested → 43.456646s gate passed（旧stop marker 5424行为诊断打印）；
  58.881484s F2FS dm-51 checkpoint挂载；**58.889017s vold [libfs_mgr] __mount(source=/dev/block/mapper/userdata,target=/data,type=f2fs)=0,during time: 242 ms: Success**；
  59.785849s fscrypt AES-256-CTS-CBC、59.945227s fscrypt AES-256-XTS blk-crypto(native)；60.269/60.313s keymaster earlyBootEnded。
  单条#176banner、Enforcing、10listener accepted（原9+新增8194）rawa0/errno/secure_result0，无legacyfallback。
- **crypto_error_lines/hal_ta_error_lines/fatal_kernel_lines 在本capture为空**，但这只表示无匹配行，不证明transport-key广播/
  真实wrapped-key program/eviction/secret derivation/CE原文件解密成功；数据挂载成功≠crypto方法逐条成功。仍不claim fullAndroidboot。
- 仍待查（非/data挂载缺失）：SurfaceFlinger/zygote/system_server反复重启、composer相关onrestart失败；后段大量 syscall35(-16)
  及configfs g1 busy/-16（UDC/ADB FunctionFS）；早期syscall78(-22)；sda34 EXT4 bitmap不一致/ENOSPC/“Data will be lost”对应分区待查。
  这些不推为userdata损坏，不用清data/misc或擦其他分区“修复”。
- host parser修正：audit_boot_chain.py 与 analyse_fs_capture.py 的挂载matcher只识别`=0: Success`，漏`=0,during time: N ms: Success`；
  改为可选timing后缀并加回归fixture（boot_chain 19tests、fs_analysis 8tests过，full669 suite另后台跑）。初版`data_mount_call_observed=false`为漏识别，
  不能当未挂载；已保留旧log-analysis/，新timing-fixed输出重析。不手改symvers/BTF/ABI，无#177。
- 下一动作：按standing query许可全新只读post-fs stage核当前/data挂载/启动/服务状态与显示/UDC故障日志（不login/su/nsenter、
  不force-start HAL/服务、不读keys/DM表、不setprop/挂载/清理）。原encrypted data/keys保持，data/misc未清理。无后台任务。

## 2026-11-22 10:03最新：自动切bootloader已验证，受控fs配对/唯一reader/ordinaryboot一体式作业launch，待自动结果

- 永久自动bootloader许可下模式stage100018已10:00:36–10:01:06完成exit0：existingUID2000/#176/liuqin/_a核后
  /system/bin/reboot bootloader仅一次，tty306B/raw903B SHA54a0a73e…，独立USB7-1/18d1d00d/dev3+4getvar身份/slota/is-userspaceno。
  mode_outcome_uncertainfalse，console已闭，无partitionwrites/cleanup/fsrelease。不得重发modecmd。
- 新实机stage `dist/trial176-fs-release-20261122-100340/` 原#176bootSHA16083cb5…/vendor88ece46b…候选已核，
  本trialfsrelease/soleboundedreader/成功pair后一次ordinaryboot分别明确获批准；禁止主动清data/misc/metadata/keys/format。
  freezeexecutorSHAeadd8968…+realreaderhelperSHA8f1731de…+两fixedreader源，verification/authorityhash/host当前dev3与无namedreader记录。
- **只有后台fs试验** `sh_200fef464001uOZUqnFUQnoM6N` launch：realreader先ready、rootsole检查、freshgetvar/sha/caps→
  仅boota+vendora pair Sending/Writing检查→postslota→ordinaryreboot1→wait300/cap240/max2/16MiB capture，outer600s。
  此条只记launch，不提前声称双flash/boot/fs/data成功。每个commandintent/result都保存，新stage不重放；待自动通知，不轮询/开第二reader。
- lastinstalled目前仍按已确定历史closed#176，直到actualpairreturned记录证明新pair；runtimefsrelease/transport/wrappedkey/data待证。
  原#176内核+371drivers/加密/keys/SELinux/CRCvermagic/watchdog不改，无新#177或清分区；潜在stockfs持久写风险已披露。
  与launch无依赖的host分析可做；但capture期间不得新增ttyquery或HIDL/HAL/服务属性写。

## 2026-11-22 10:00最新：fsrelease v2独立核验通过，自动切bootloader已永久允许且新模式作业运行；尚未刷入

- 真实ABI全构建08:57结束，19064generatedexportrecords与原逐字段/完整SHA相同；BTF比原少1type，原拒绝记录保留。
  不把rebuilt-host-Image替换装机Image，不重建全kernel去消除差异。原#176Image内BTF已精确提取offset34693880/
  5813063B/SHA566877c4…/133929types，用bpftool file parse通过；不是新ELFvmlinux或手写类型，原文件/BTFid无改动。
- 第一pack被verbose"Skipping BTF" unusedbranch echo substring误拦；实际module有.BTF且同原preserve。failedbundle/out/work保留。
  修成anchored actualdiagnostic guard，8package tests通过；newv2/newO/newwork保留原#176boot/kernel+371drivers字节，
  只liuqin_module_handoff/init.rc两显式release rows+matchedpreservepayload改变，manifest只有init.rc变。
- **选中候选** `dist/bringup-normal-qseecom-fs-release-20261122-v2/` 09:28pack、09:34独立核验：
  boot54312960B SHA `16083cb50bb785e04a93ca748bd844bd5bbbf942d6d184b02969c6299dbd24d4`（与closed#176原字节同）；
  vendor18153472B SHA `88ece46b00c10c0ee9cc53e31c115790c02ba14582f013d84599126378fec79e`。
  372firststage/371drivers/22411importCRC+47preserve/19064exports/379manifest/CPIOmetadata/真实两阶段deps全过。
  新preserve.BTF字节与以前loaded#176preserve同SHA2f1b280f…，bpftool originalbase parse也独立通过，无去BTF/CRC/vermagic放宽。
  新内核#177不存在，fullkernel O用于真实ABIheaders/modpost基础，保留全失败日志，不冒充rebuiltImage同hash。
- 用户最新选择“**永久允许自动切bootloader**”，record `dist/host-fs-release-review-20261122/standing-bootloader-authorization.json`。
  查询/verifiedpair/自动模式切换均standing不逐轮问；fsrelease+soleboundedreader+successpair后一次ordinaryreboot为本trial已另明确批准。
  仍只2e5e4cfd/liuqin/a，不login/su/nsenter/切槽/写其他partition/自动回刷。本fs trial明确不清data/misc/keys/format。
- switchbootloader10mock/pairtrial15mock tests经过orphanresult/USBgeneration/0bytes regressions修复后通过，旧失败1+3保留。
  脚本已冻结新stage `bootloader-transition-20261122-100018/`，09:35与preparehost均见consoleUSB6-1/bus6dev6，尚无设备写。
  **只有模式作业** `sh_200fbdddf001KFtZ5s5MNpD9HT` 背景运行：现成prompt/#176/liuqin_a/UID0or2000guard后
  固定/system/bin/reboot bootloader只一次，独立USB+4getvar核验；结果未收到，不能提前认切fb成功/普通boot成功。
  不轮询/开第二reader/重发modecmd，await自动结果；成功且console闭后才启动预启动reader→livechecks→pairflash→ordinaryreboot。
- 当前lastinstalled仍closed#176，fsreleasecandidate未刷/未执行，原preflight#176fstab/ROview证据保持。没有新被动reader或后台kernelbuild。
  原数据/keys/misc未清理；candidate explicitrelease允许原fs动作RW持久盘风险已披露，不声称零metadatawrite或crypto成功。

## 2026-11-22 08:55最新：受控fs预检hash/ROview通过；669完整hosttests过；新O ABI重建后台中，未打包/刷写/放行

- 已批准本trial fsrelease+soleboundedreader+成功配对后一次ordinaryboot，禁止主动清data/misc/keys/format或其他擦除。
  `dist/host-fs-release-review-20261122/authorization.json`为权威记录；standingquery/pairedflash仍不逐次问。
- preflight084545 08:46:20–21 existingUID2000/#176/liuqin_a/Enforcing，5fixedsection status0，raw34767B SHA
  `fa543ed0216b18c77cf24ba901a0eecaba082f0c1ab88be53fc087e2ba352f26`、tty1992B。无fsrelease/mount/HAL/key/vendorprotectedprop/固件读。
  保存analysis完整fstab11036B SHA11720aa7…/wrapper1701B SHAf8d90d46…均与closed#176plan字节hash一致。
  两readablemountview一致，vendoroverlay和RAM/modulebind为RO/nosuidnodevnoexec；无/data mount，**metadata已RW**。
  wrappedfile/metadatakey参数保持，autoformatflags为空；不当crypto验证，详见analysis/REPORT.md。
- 完整currenthost **669tests通过**（657+preflight12真实全跑），frozenlauncher7/savedparser5/ABIhelpers4另记。
- 原#176/tmp O已不存在，dist/source/config/Image/exports保持。真实clang-r510928/-j16/newO
  `/tmp/opencode/liuqin-fs-release-abi-out-20261122` 完整Image/modules ABI重建中，job `sh_200c014dc001IIYbsr4f8tsGS9`自动完成通知。
  不轮询/重复build。新Image仅hostABI基础，最终fsreleasecandidate须保留原#176Image+371原drivers字节；
  所有19064真实modpostexports与old逐字段比较，splitBTFbase须在installedImage唯一相同，否则停止pack/保留失败，不手改symvers。
- 当前没有新候选包/刷写/reader/重启/fs放行。后续只改明确release init.rc和匹配manifest/preserve module，boot本身相同，
  同样按pairwrite规则写boota/vendora；原closedcandidate/out/fail/raw全部保留。运行时路径真实stockinit/vold，不forceHAL或fake ready。

## 2026-11-22 08:43：受控fs试验已单独明确批准；先readonly protectedview，新候选未生成/未放行

- 用户question选“批准受控fs试验 (Recommended)”明确允许：当前fstab/init/mountview只读核验；保留#176内核/原wrappedkey参数/
  密钥/SELinux/ABI，制作独立仅fsrelease候选；soleboundedrootreader先ready，standingpair许可boota/vendora slota写入后一次ordinaryboot。
  原fs动作会RW写metadata/persist/log/rescue/qmcs/userdata风险已披露；明确**禁止本试验主动清data/misc/format/删key/其他擦除**，
  不伪造ready/softwarefallback/关watchdog/切槽/自动回刷。该明确批准覆盖下方“fs未授权”的旧状态，**尚未执行放行或刷写**。
- `dist/host-fs-release-review-20261122/authorization.json` 保存新许可。原/tmp旧#176 O已不存在（不归因为agent删除），dist原pair/
  source/config/19064export记录仍在且SHA匹配；为编译新preserve module需新O真实同源码/同config ABI重建，不手写symvers/放宽CRC。
  重建只建立ABI基础，最终候选仍使用精确已实机#176 boot内核和371原匹配drivers；不冒充重建Image与原Image同hash。
- 已新增 `tools/liuqin/query_fs_preflight.py` fixed5section：id+getenforce、self/initmountinfo、protectedfstabhash/size/content、
  wrapperhash/size/content、pathlabels；未读key/vendorprotectedprop/firmware，不setprop/mount/HAL。12host mock tests已过。
  当前USB6-1/bus6dev6仍console（hostsysfs08:43观察），没有打开tty。filelauncher冻结/7hostfixtures下一步；现场预检尚未执行。
- 旧query/capture证据和全部failedstage保持；#176lastinstalled、fs仍实际closed，无新reader/reboot/flash/cleanup，未commit/push。

## 2026-11-22 02:34最新：现有#176普通启动完成，9listener再次TZ接受；四security AIDL实际列表证实，fs仍closed/crypto未证

- 新onceordinaryboot/soleboundedreader已由用户单独选择“执行一体式启动”；一体式stage
  `dist/trial176-atomic-observe-20261122-021922/` 02:19:45–46仅5getvar+一次plainfastbootreboot全exit0，
  realreaderready后age0.053459s才reboot。没有flash/erase/data或misc清理/fsrelease，不复用old失败stage。
  host exactpair/sourcehash仍#176，**没有#177或新kernel build**。重启读回不是分区hash实时回读，hostpairhash来源另记。
- readerPID10506/euid0/USB6-1 bus6dev6 inode1182于02:24:21结束0，1segment/240s主动到期/0openerrors/0ttycommands。
  raw445857B/5599lines SHA `777df2c5b2ea030683aa28600c502a6eeab928e75d88a5899f1539f1fe30af2c`。
  一条#176banner、末kernel99.301543s，不以静默/缺panic证明稳定或挂死。capture-analysis/REPORT+summary逐项核验。
- 9完整driver+SMCpairs再次accepted IDs8192/12288/11/10/28672/36864/4352/49152/45056，rawa0/errno/secure_result0，
  cmd0x72000206/arginfo0x83，无legacyfallback/unmatched/errors。map25600→28672、500/1024→4096保持。
  normalinstalledinit/hash/exeinode、36.627730sEnforcing/36.725612ssecondstage/5bootstrap/379RAM、HWKMBIST0x287保持。
  **metadata33.910085s recovery/33.919872sRW，fsstop50.846431s才拦住**，closed不是metadata零写屏障。
- reader闭后按用户standing query许可创建全新registry stage
  `dist/host-qseecom-registry-query-20261121/readonly-registry-20261122-022638/`，
  02:27:27–28 existingUID2000/#176/liuqin/_a，freshUSBdev6/node1182/solequery/rootpreflight/hash通过；
  filelauncher和4section各status0，1841Bfixedttycommands/raw36161B SHA
  `45c15dbedc927af6c0c96609c1d1372b613f31899e80503d09a276f3c0ed0dd3`；无retry/服务属性改/提权/重启刷写/清理。
- **实际dumpsys -l** listed `android.hardware.security.keymint.IKeyMintDevice/default`、
  `android.hardware.security.keymint.IRemotelyProvisionedComponent/default`、
  `android.hardware.security.secureclock.ISecureClock/default`、
  `android.hardware.security.sharedsecret.ISharedSecret/default`，另IVold/default和manager。
  不再说AIDL注册完全未知：四名字本boot此sample已见。**但不等于crypto可用/TAload/transport/wrappedkey/data解密**。
  HIDLKeymaster4.1/qseecom登记仍没list，不普通lshal/getService，不force-start。service与PID精确映射未取证。
- query发生shell {find} name=vold AVC，来自list/check引用，非vold自身crypto被拒；positiveIVold名称仍有效，不能认vold不存在。
  listreturn0≠完整可见registry。固定tagfilter logcat -b all -d -t1600 status0但0匹配threadtime记录；
  logd logdrUID2000/tail1600观察只描述本logreader，非HALstartup。空窗口不当无错误、TA已成功或全启动历史覆盖。
- 本boot当前psleaders：Keymaster434/KeyMint435/qseecomd436/QSEEComservice437/vold450，SM409/HWSM423/vndSM427。
  307parsedthreadrows，关键processSTAT S、WCHAN0→等待位置未知，不诊断deadlock或HALready，不能复用previousboot447/448/449/450归属。
- savedraw framing/status/hashes已核，analysis/REPORT+summary和10savedregistry fixturetests过（独立于657suite/两个19launcher groups）。
  原hostwrapperfail223242、nonconsoleprepare014458、readerwindow015206全保留，**当前无后台reader/query**。
- 目前无新kernel修复证据；下一受控实验若要normalinit/vold真实transport/wrappedkey/data链，须另外fsrelease决定，
  不被standingquery/pairedflash或data/misc可清理替代。可以先准备protectedview/真实fs路径核验；未授权前不setprop/挂载/data试验。
  目前保持原数据/密钥，data/misc未清理。严禁软件fallback/伪造ready/ABIpolicywatchdog放宽。所有work未commit/push。

## 2026-11-22 02:19：新的唯一reader/一次普通启动已单独批准，一体式作业启动；不重复刷#176，等待自动完成

- 用户明确选择“执行一体式启动 (Recommended)”。新stage `dist/trial176-atomic-observe-20261122-021922/`
  冻结已测SHA8f1731de…脚本、原两reader工具及#176hostpairhash，允许soleboundedreader+一次plainreboot；不flash/清data或misc/fsrelease。
- 只有一个后台作业 `sh_1ff55f2890014gYc2K10F6y92H`：同一进程hostpreflight→真实readerevent→liveidentity→一次reboot→boundedcapture。
  当时只表示作业launch；现在reboot/capture/query已完整结束，最新事实见顶部。真实intent/result逐文件保存，不重放。
  wait300/cap240/max2/16MiB，outer600s；结束自动通知，不轮询/开第二reader。capture完成且reader关闭后才按持续query许可补列表日志。
- 原015206 failedobserve和014458 rejectedprepare保留；新的query/核验配对刷入持续授权不变，不要求每次重新问。
  data/misc可清理但此次明确未选/未做；metadata及其他分区不擦、原加密数据保持，fs未放行。当前没有新kernel编译/镜像。

## 2026-11-22 02:12最新：一体式现有#176启动脚本19隔离tests通过，旧reader已结束，尚未重启/再开reader

- `observe-existing-176.py`已补固定#176 hostpair size/SHA核验、orphan intent/result拒重放、真实reader event精确转发、
  capture保存hash验证/0bytes不认成功。仅同一hostprocess内readiness→liveidentity→一次plainreboot，最大30sage/5getvar各5s，
  child productionmonitor 300wait/240cap/max2/16MiB不变。没有shell/HAL/key/flash/erase/fsrelease功能。
- 最新syntax+**19隔离tests通过**，证据 `host-observe-tests-20261122-020541/` attempt2/validated-revision；原13tests版保留。
  SHA `8f1731de28c0f7bb50ef66545b89c2af79497388f98a71a978631dcf498b7586`。
  完整suite657/registrylauncher19/此ordinaryobserve19是不同测试组，不能叠加冒充全套或实机成功。
- 旧observe stage015206完成no_console/0bytes且reboot未发；本轮未自动再执行reader/boot，没有后台。
  当前readquery/核验配对刷入持续授权无需重问；重开solepassive reader+一次ordinaryboot与fsrelease仍单独决定。
  原data/misc允许清理但未选范围、未执行；#176exactpair和完整build源码不改，没有新编译候选。

## 2026-11-22 02:06：原reader已结束0bytes/no_console且未reboot；一体式host启动脚本13mock tests过，尚未运行现场

- 01:57:40原唯一reader正常按300s wait结束，exit1/no_console/0bytes/0segments/0openerrors/0ttywrites；
  此前reboot safety guard已拒绝，ordinary-boot-result operations=[]。**没有启动#176，不能当kernel/HAL启动失败**。
  `dist/trial176-registry-observe-20261122-015206/completed-observation.json`给出原证据hash和later host check；无namedreader。
- 新host-only `dist/host-qseecom-registry-query-20261121/observe-existing-176.py` 把preflight/sole reader/readiness/identity/ordinaryreboot
  放同一进程，独占querylock并让子reader持真实passivelock。reader日志真实record_event成功后才hostpipe转发，非伪造ready；
  10s readiness限时、30s age门、只5getvar+一次plainreboot，每个intent/result新文件且超时不重放；失败只停止自己子reader。
  不flash/erase/mount/key/prop/HALcall；child复用hashfixed reader productionmonitor 300wait/240cap/max2/16MiB，不改内核。
- 13隔离mock tests（host-observe-tests-20261122-020541/）和syntax通过；不计入完整657 suite或19registrylauncher tests。
  新脚本尚未运行设备，新reader/reboot尚未再授权；已完成旧reader不自动补开，原onceordinaryreboot未发送也不据此重复整个failedstage。
  以后query/核验配对刷入持续授权，不再逐次问；data/misc可清理但范围未选/未执行，fsrelease仍未授权。

## 2026-11-22 01:57：现有#176普通启动准备被harness中断拖过reader窗口；0fastboot命令/0reboot，未补开reader

- 用户单独选择“启动现有#176 (Recommended)”允许本次soleboundedrootreader+一次ordinaryreboot，明确不重复刷入/不清data或misc/
  fsclosed。stage `dist/trial176-registry-observe-20261122-015206/` plan/frozenreader/launch全保存。
- reader01:52:40先ready；随后多次harnessinterrupt。01:56:40host readiness查PID8856/euid0、age239.526s仅剩极短窗口；
  01:57:29执行重启guard前age289.060s，超过240s安全门，保存`ordinary-boot-result.json` stopped/emptyoperations。
  **未发送新的getvar/ordinaryreboot/任何写入或清理**，不套用先前ready时间继续执行，不补开第二reader。
- 唯一reader shell `sh_1ff3d290a001c0136VAYeBZ22Y` 现已01:57:40结束；不要延时延长/重复启动。reader本身没有tty命令。
  当前#176仍fastboot的最近已核状态，不能从hostdeadline推kernel/HAL失败；registry/logquery未开始。
- 后续将ready核验/现场identity/ordinaryreboot放进一个文件式host执行单元，避免对话中断耗尽窗口，先主机隔离测试。
  当前查询/配对刷入持续授权、data/misc清理允许但本轮未选/未做；fsrelease仍未授权，真实crypto/HAL未知保持。

## 2026-11-22 01:47最新硬规则：查询/核验后配对刷入持续授权，不再逐轮问；data/misc可清理但未实施；当前fastboot a

- 用户明确“**硬规则：一直允许查询与刷入，可以清理data、misc**”。该规则覆盖此前每次query/pairedflash都须新许可的
  限制：以后bounded readonly查询和完整构建+独立核验候选的boota/vendora配对刷入按持续授权，不再为这两项重复询问。
  设备仍限定2e5e4cfd/liuqin/slot a；不切槽/自动回刷/写其他分区，不放宽ABI/SELinux/crypto/watchdog或伪造ready。
  **data/misc清理已获许可，不再声称绝对禁止**；本轮未选择清理范围/方式、未执行。清data会损失既有数据与原密钥解密
  验证，故不是自动格式化/擦整userdata；需要真正清理时先明确操作范围。metadata及其他分区不在新清理许可内。
  standalone passive reader、普通重启、fsrelease仍未从“查询与刷入”推定长期授权；这几项单独决定。
- 当前有效授权记录 `dist/host-qseecom-registry-query-20261121/standing-authorization-20261122-014706.json`；
  旧next-pair单次JSON和old no-retry记录保留为历史。新持续授权允许今后freshstage查询，不允许重放failed/uncertainstage，
  仍有唯一USB/现成prompt/#176liuqin_a/已有UID0or2000/无reader及命令status/deadline门，不login/su/nsenter或force-start。
- 在新硬规则之前用户另明确允许一次新filelauncher查询；新stage `readonly-registry-20261122-014458/`
  先freeze工具，01:44:58准备期拒绝not approved existing console USB，只有prepare-error、host-tool/query-tool，
  **无plan/runintent/ttyopen/prompt/ps/dumpsys/logcat**。不沿用该不完整stage；PREPARE-STOP.md补证，非HAL/crypto错误。
- 01:45:50 host sysfs见唯一serial2e5e4cfd/USB7-1/18d1:d00d；01:47:06依持续查询许可10条fastboot只读getvar全exit0，
  serial/product/slota/is-userspace no/unlockedyes/slot-unbootableno/retry6/batterysocyes/caps0xC000000+0x6000000。
  `fastboot-readonly-20261122-014706/` plan/operations/result保存；0partitionwrites/0reboot/0cleanup，consolequery未开始。
  **当前在bootloader fastboot不是Androidconsole**；没有原因证据，不认#176崩溃或BCB故障、不因fastboot就清misc。
- lastinstalled仍#176v2，hostkernel/imagehash保持。没有新kernel delta/build/#177候选；当前launcher19tests/完整657hosttests通过。
  9listener accepted/第一contractquery实证保持，注册列表和启动日志仍无新结果、transport/wrappedkey/data未证。
  下一合理动作是单独确认在现有#176普通启动+soleboundedreader，然后在capture结束/现成prompt后按持续query许可补注册日志，
  不为消耗刷入许可盲build/重复刷同一pair、不清data/misc、不放行fs。当前没有后台任务。

## 2026-11-22 01:32 用户追加“待会编译完直接刷入测试”：下一新候选配对刷入许可已记、未使用；当前没有新内核在编译

- 将新message按已沟通边界记为**下一完整构建+独立核验的新候选**仅boota/vendora配对刷入授权，限定serial2e5e4cfd/
  productliuqin/slota；不重刷相同#176、不切槽/写其他分区/自动回刷。当前改动仅host querylauncher，没有kernel delta或#177候选。
- 授权记录 `dist/host-qseecom-registry-query-20261121/next-pair-authorization-20261122-013214.json`。
  该message**不是失败registry query的新许可**；现场preflight/sole reader/ordinaryreboot/fsrelease仍分别确认。
  新配对刷入permission未使用，不以“待会”声称有编译后台作业，不为消耗许可而盲build/刷重复镜像。
- host launcher19 tests/完整657 tests通过，#176source/pair SHA保持；本轮无后台/设备命令，fs未放行、加密/keys不改。
  下一优先获得HAL注册/启动错误的独立单次只读新许可，再按真实结果决定是否需要新的kernel候选。

## 2026-11-22 01:29最新：registry尝试是主机包装语法失败、零tty I/O；文件launcher修复/19 tests与完整657 tests通过，未重试现场

- 用户在22:22之后单独选“允许一次列表日志查询”，限定现成prompt/唯一USB/无reader/#176+liuqin+_a+既有UID0or2000，
  一次限时dumpsys -l +相关现有logcat窗口/线程等待；不用普通lshal/getService/加密接口，不重读被拒prop/固件，
  不login/su/nsenter/改属性服务/刷写重启挂载/fsrelease；**任何错误即停、无重试**。
- `dist/host-qseecom-registry-query-20261121/readonly-registry-20261121-223242/` 于22:34:18
  host `python3 -c` wrapper整段compile报`SyntaxError: unterminated string literal (detected at line 10)`，exit1。
  错误为stream.write引号内误嵌真实newline；import/rootpreflight/ttyopen之前失败。**没有prompt probe、ps、dumpsys、logcat
  或registry raw结果**，不能当Binder/HAL/console/crypto错误。old plan/run-intent/run-result/run.log/frozen工具全保留，
  没有root-preflight.json/query目录；run-result的single_query_finished仅hostprocess返回，不是devicequery成功。
  此次许可按no-retry已停止，虽0tty I/O也**不得自动重用**；服务器restart/用户continue不替代新devicequery授权。
- 仅主机新增file式 `run-frozen-registry-query.py` 与tests。22:43首轮syntax+9 tests已过且保存；之后服务器中断无现场作业。
  新回归复现query-started-only marker及已缓存同路径module可被误接受（11 tests、2 fail），修复后扩展19 tests通过。
  拒任何已有intent/result/preflight/query-started/query，所有固定工具hash+compile先核，依赖顺序只exec刚核验codeobject，
  拒缓存module/忽略.pyc、不把stage加入sys.path。KeyboardInterrupt/异常保留uncertain/intent、不重试。
  launcher SHA `dc8bb613bd5762ac8e53157868519db1ada4a4aefc7920b6be2dbd044dd1b0e6`。
- 底层 `tools/liuqin/query_qseecom_registry.py` 未改，SHA
  `b3a4317cffe3333f0f56998030ce9445daf0438b23d060b79a48250f50929a70`；4固定section/nonce status/150s total/
  各20s、prompt8s/一次dumpsys限8s/4MiB和单reader锁不变。没有新现场stage，没有sudo或ttyopen/目标USB现场查询。
- 最新完整主机regression **657 tests通过**（先前641+registry16现在真实全套跑过），log
  `host-regression-20261122-012808.log`。dist launcher19 tests单独记，不能相加冒充676完整回归；traceparser4/savedparser10历史独立。
  #176装机仍原626test build snapshot，本轮不build/改镜像/CRC/策略/O。guard before/after全部留在
  `launcher-host-guards-20261122-012315/`，先前9tests留在`launcher-host-check-20261121-224323/`。
- `host-state-review-20261122-012808/` 保存docsbefore、oldattempt原SHA与host核验。currentkernel sources与#176 fullbuild全匹配，
  exactpair boota16083cb5…/vendora90defd84…匹配；所有fixed工具SHA一致。host /proc readable命令行未见named query/reader，
  本轮没启动后台任务；**这不是新现场root tty-holder证明**，未来新许可仍须完整核验，不套用old USBgen10现场状态。
- lastinstalled#176v2/slot a、fs未放行。9个真实listener accepted和第一contract query的进程/4rc+2xml实证保持；
  AIDL/HIDL实际注册/TAload/listenerreadyprop/transportkey/wrappedprogram/postinitclear/derive/data解密仍未证，固件及protectedprop未知。
  不能从host launcher失败推notready/服务缺失，不能用test通过代替真实TZ/HAL/crypto。metadata闸前RW/journal边界仍明确。
- 顶部状态/FLASH/PORTING/registry README已补本次失败与host-only修复。旧run记录不修改，不删除failedstage/dist/out/source。
  所有工作未commit/push。下一次现场需**新的明确单次许可+新stage+冻结filelauncher/toolhash**；不自动query/reader/刷写/reboot/fsrelease。

## 历史 2026-11-21 22:22：主机续审普通lshal可能lazy-start；当时尚未执行后来的registry host失败尝试

- 已冻结9份AOSP源码到 `dist/host-qseecom-contract-query-20261121/hal-enumeration-reference/`，
  native commit4f463a6b… / hwservicemanager5f31b063…，URL/SHA/coverage见provenance和REVIEW.md。
  **这是upstream参考不是installedAndroid17工具精确源码**，不认版本完全同；仅主机fetch，未发新设备命令。
- 普通`lshal list`即使-i/--neat/--types=binderized仍先list后对每项managerget/getDebugInfo/interfaceChain/getHashChain。
  HIDLget在list/get竞态失去服务时会ctl.interface_start；passthrough_clients debugDump过滤掉无client项，不能冒充完整binderizedlist。
  因strict readonly/no servicechange约束，不把它自动纳入下一query；更不能servicecall、cmd-w或安装helper。
- `dumpsys -l`和`cmd -l`在该参考只list/checkService现存对象并提前返回，checkService不请求startIfNotFound。
  仍可能有Binder引用/onClients/audit/log，不声称零sideeffect。拟下一另授权取bounded listonly+logcat启动注册错误+线程waitstate。
  不重读之前protectedprop/firmware失败，不提权/nsenter/改服务/fs/reboot/刷写；需新query许可，尚未执行。
- #176exactpair、内核源码/CRC与所有capture/query原hash保持；641hosttests+独立parser10tests维持。
  无后台任务，本轮所有flash/reboot/reader/前次query授权已使用，fsrelease未授权。

## 2026-11-21 22:08最新：单独只读查询完成，installed四服务rc/KeyMint VINTF/线程归属/节点权限补证；HAL注册与crypto仍未证，fsclosed

- #176已接受9个listener注册的实证保持。随后用户question明确选“允许一次只读核验”，仅fixedlist/现有prompt/
  #176+liuqin+_a+UID0or2000身份门；不授权login/su/nsenter/服务属性写/重启刷写/挂载/放行fs/keys或固件内容。
  21:50:57–21:51:12唯一root-host查询进程在existing shell UID2000/u:r:shell:s0/Enforcing完成7个section，exit0；
  USB6-1 generation10/node1255/rdev42496，单reader锁/sourcehash/身份核验。**本次tty送4670B固定命令（含2Bprobe），
  不再套用被动capture的0ttywrites描述**。无retry/后台；此次许可已使用，不延伸下一query/reboot/flash/fsrelease。
- 证据 `dist/host-qseecom-contract-query-20261121/readonly-contract-20261121-215032/`：
  raw66280B SHA `96dfd3a787b767bd1ba63866711a9d5b7a9bf8987c4f7a4f0af5de6ec2539586`，query7sections/plan/rootpreflight/
  runresult。`analysis/REPORT.md`/summary给出完整与partial覆盖；`complete-files/`4rc+2xml hash/size全核验；
  `partial-prefixes/`只3个first320片段。new fixedquery15主机mock过，最新完整641tests通过；savedparser10tests另记。
  原query初始syntaxerror发现于host未执行；失败稿保留。未修改装机内核/镜像/策略，#176仍626tests build snapshot。
- 实证T449/T459属于qseecomd TGID449/PPid1/UIDGID1000；ps见Keymaster4.1 PID447、KeyMint PID448、
  QSEECom1.0service PID450；`init.svc.qseecom-service=running`、vold/hwservicemanager=running。
  **进程存在不等于HIDL/AIDL接口已注册或TA/transport成功**，不按空serviceprop认进程没启动。
- live `/dev/qseecom` char483:0/0660/system:drmrpc/tee_device已readback；qseecom heap char248:10/248:11/0444/
  system:system/对应heaplabels。厂rc qseecomd声明userroot，当前UID1000差异记录，原因未审不当launch坏。
- 四个完整installed normalrc（非recovery/网上替代）均oninit显式start：vendor.keymaster-4-1 early_hal、
  vendor.keymint-qti early_hal、vendor.qseecomd core、qseecom-service hal；这4文件**没有listenerpropertywait**，
  不先断言二进制内部等待vendor.sys.listeners.registered或fs挡住了service启动。
  KeyMint fragment声明IKeyMintDevice/ISharedSecret/ISecureClock/IRemotelyProvisionedComponent default，配置非注册证明。
- 三个partial：init.qcom.factory.rc 320/362、init.target.rc 320/692、systemhwinit.rc320/1894，fullhash只原文件
  readback不是prefixhash。init.target可见early-fs startvold、fs mount_all--early、late-fs等待hwservicemanager.ready后
  mount_all--late，wait_for_keymaster注释行；不能用first320声称完整动作图。
- `vendor.sys.listeners.registered`、vendor.qseecomd/keymaster initprop输出空；有shell读取vendor_tee_listener_prop拒绝AVC。
  **空/deny仍unknown不是0或ready失败**。`/vendor/firmware`getattr拒绝、/odm/etc/vintf/manifest.xml拒绝/unlabeled，
  firmware清单/fullVINTF与HIDL注册仍缺；不能从路径ENOTFOUND/permission认固件或HAL不存在，不放宽policy绕过。
  readlinkPID1exe/ns无可用读回也非missing；相关mountinfo两view只读EROFS+vendorROoverlay一致，但未证namespaceinode同。
- uptime1903.14s仅一个later现场样本，不是31分钟连续稳定观测；daemon长期稳定/HALready/listenersprop、TAload、
  transportkey/realwrappedprogram/postinitclear/derive/data解密都未证。fs未放行；metadata闸前RW/journal边界保持披露。
- 下一优先有界、另授权观察HIDL/AIDL服务实际注册/启动错误和listener-ready可读证据，不直接设置ready或force-start/HALcall。
  不自动再query或改fs/刷新；旧#175/失败#176/dist/out工作全部保留，当前无后台任务，源码未commit/push。

## 历史 2026-11-21 21:29：#176实机9个listener注册被TZ接受，前4个-22已通过；当时尚无后续只读查询，fsclosed

- 唯一reader于21:23:39正常退出0，单USB generation10/6-1、240s主动到期，446902B/5608行，raw SHA
  `d822e6d4d6f8ffb0a2f2780693e362eb141c7c5eb3d113418221c5d4ddb0b637`。0openerrors/0ttywrites、无新reader或设备命令。
  只有一条#176banner，末kernel100.667659s；未见panic/reboot不当长期稳定证明，末行静默也不当hang。
- #176 31.048756s QSEE版本0x1402000、31.062976s真实QSEECom probe发布设备。
  48.532..48.829s **9个真实userspace listener注册调用的raw a0=0/errno=0/secure_result=0**，ID：
  8192、12288、11、10、28672、36864、4352、49152、45056；9对完整driver/SMC trace、0unmatched、0失败。
  全走fnid0x72000206/arginfo0x83/call_type2，smcinvoke_selected1；未触发legacy fallback，无伪造ready/HAL/crypto。
- 前#175失败的4个同ID/同userbytes本轮均被TZ接受：8192/25600→28672B、36864/500→4096B、
  49152/25600→28672B、45056/1024→4096B。新wire使用真实map分配长度，user reply边界保持。
  `listener-registration-comparison.json`给出两轮raw hash与逐项line。长度回归修正有主机失败/成功及本轮实机支撑；
  仍不倒推#175未知raw a0究竟是哪类错误，诊断限于注册元数据，不记录key/buffer内容。
- normalinstalledinit来源继续实证：generic/init hash/exeinode、installed/system/bin/init EROFS/hash/exe_match1，
  36.367170sEnforcing、36.438604ssecondstage、39.697306s5bootstrapAPEX、379RAM文件核验。
  HWKMBIST0x287/ICEuse_hwkm1初始化保留，未验证transport/真实wrappedprogram/postinitclear/derive/data解密。
- **fs闸49.430375s拦截，未放行；metadata/sda17在33.368402s journal recovery、33.378211s RW挂载**。
  closed不是metadata零写屏障。不格式化/删key/擦misc/metadata/userdata，不改原加密参数。
- 本窗无qseecomd退出或Keymaster记录；9个register accepted不等于daemon长期稳定、vendor.sys.listeners.registered
  已置位或HAL/Keymaster注册成功。T449/T459进程归属、live/dev/qseecom权限、installed完整HALrc/VINTF/firmware仍缺。
  20次modprobe-EEXIST重复attempt保留，非新CRC/ABI失败；mi_product_a ENXIO不认super损坏。
- 本轮boota/vendora/现场核验/唯一reader/一次reboot许可全部使用，无后续设备query/刷写/reboot/回刷或fsrelease授权。
  lastinstalled精确#176v2，boot16083cb5…/vendor90defd84…，sources与full-build-176 snapshot SHA再次全匹配。
- 证据 `dist/trial176-qseecom-listener-20261121-211709/` runtime-result/log-analysis/REPORT、comparison、parser4tests；
  `initial-analysis-records/`保留首次分析和pendingdocs。626hostregression（QSEECom111）与4parser测试分别记，不外推crypto。
  主机审计 `dist/host-qseecom-listener-review-20261121/`；旧#175/失败#176包/O/raw均保留，源码未commit/push。
- 下一阶段优先补installed正常HALrc/VINTF/listener进程/firmware及服务启动条件证据；不能以historicalrecoveryrc替代。
  如需现场只读读取另行请求授权，不直接放行fs、改HALready或新增刷写。当前没有运行中的后台任务。

## 历史 2026-11-21 21:19：#176 v2已成对刷入，slot a一次普通重启OKAY；当时采集中，fsclosed

- 用户“主机已经进fb了，待会编译完新boot直接刷入测试就行”授权与#176三个question明确允许分别执行：
  现场只读identity/capacity/USB、唯一有界rootreader、成功配对后一次ordinaryreboot。**本轮授权已使用，
  不延伸下一query/reader/flash/reboot/fsrelease；不自动回刷/切槽**。metadata早期RW/journal风险再次披露并确认。
- lastinstalled已是 `dist/bringup-normal-qseecom-listener-20261121-v2/` #176 pair：
  boot54312960B SHA `16083cb50bb785e04a93ca748bd844bd5bbbf942d6d184b02969c6299dbd24d4`；
  vendor18153472B SHA `90defd84985b90b6d7705798b80aeeafb688d089bea442c4c0f6182feed848a9`。
  旧#175 pair/out/raw、失败#176pack目录都保留，不能自动复刷。
- `dist/trial176-qseecom-listener-20261121-211709/` 已保存trial-plan/frozenreader/reader-preflight/
  hostUSBpeer/livepreflight/flash-intent/flash-result/flash.log。reader PID387066/euid0于21:17:37先ready，
  21:18:23现场serial2e5e4cfd/productliuqin/slota/bootloader、电量/caps/hash全核；USB7-1/6-1 reciprocalpeer同location。
  21:19:07.788..08.146仅boota+vendora双Sending/Writing OKAY；postslot a；21:19:08.162..09.316一次普通rebootOKAY。
  readerwait300/cap240/max2/16MiB，outer570；0tty命令，无第二reader。当时runtime结果未读取，现已结束见顶部。
  shell `sh_1fe415838001qBbpZyNZwmujCs` 已正常结束，勿重启reader或按旧permission新增设备查询。
- 核验后到刷前所有source/imagehash再匹配。626hosttests/QSEECom111、19064existingexports、372firststage/
  22411driverCRC+47preserve/379manifest匹配不当实机成功。新wire mapped_length与opt-in bounded trace仍需实机结果。
  fs闸closed，原encryption/keys/UFSHWKM/watchdog/ABI/DTB/normalinit不改；不是metadata零写保护。

## 历史 2026-11-21 20:23：#176 listener分配长度修正+有界raw SCM诊断已完整构建/独立核验，当时尚未刷

- 已从原厂SOURCE确认长度契约差异：原厂map返回分配长度，#175改回用户sb_size导致wire长度丢失。
  新生产C测试在原#175路径11项中3项失败，修正后11项通过；加trace后13项通过。
  **不是唯一实机根因证明**：#175没记录实际map长度/pa/rawa0，-22可能多个来源；fallback仍仅-EIO，未扩大。
- 修正仅 `__qseecom_set_sb_memory` 分离私有 `mapped_length`，SCM sb_len用真实exporter长度，
  userspace `svc->sb_length` 仍原请求边界；完整map范围u32/legacy物理范围检查，identity/连续guard保持。
  无UAPI/compat ABI/密钥格式/加密/clock/DTB/heap变化。
- opt-in `qseecom_mod.listener_trace=1` 与 `qcom_scm.qseecom_listener_trace=1` 只记listener注册参数/rawa0及
  local/final状态有效性；默认关闭，各atomic32次上限、无key/buffer/返回a2/a3内容；不改变真实调用/retry。
  8项生产SMC packing/filter/error/budget测试过。完整**626主机tests（QSEECom111）通过**，失败日志全保留。
- clang-r510928/-j16/new copied `O=/tmp/opencode/liuqin-qseecom-listener-out-20261121` 完整Image/modules#176，
  `.config`相对#175字节不变，**19064条#175existingexportrecords逐项不变**；无extra symvers/CRCoverride。
  #175旧O、fullbuild snapshot、精确pair均保留。
- 唯一选中候选 `dist/bringup-normal-qseecom-listener-20261121-v2/`：
  boot54312960B SHA `16083cb50bb785e04a93ca748bd844bd5bbbf942d6d184b02969c6299dbd24d4`；
  vendor18153472B SHA `90defd84985b90b6d7705798b80aeeafb688d089bea442c4c0f6182feed848a9`。
  372firststage/371drivers、22411CRC+47preserve、379manifest、layout1408/vermagic及真实两阶段deps全部独立读回匹配。
  原geninit/bootheader/ramdisk、DTB/bootconfig/cmdline/fstab/fsclosed和UFS/HWKMpayload字节未改；CPIOinode保留。
- 初次#176package被strictguard拦住（用了缺2条QSEEComalias的一阶段metadata生成二阶段），失败bundle和脚本snapshot
  保留；v2从正确二阶段metadata来源修复，仅两条trace options新增，不放宽guard。未刷失败包。
- 用户“主机已经进fb了，待会编译完新boot直接刷入测试就行”已记**下一核验候选boota/vendora配对刷入授权**。
  20:23仍无新设备query/reader/reboot/刷写，lastinstalled#175v2，fb状态仅用户说明；
  下一现场只读核验/sole boundedrootreader/一次ordinaryreboot分别待确认，fsrelease未授权，不切槽/自动回刷。
  metadatafirststageRW+journal在fs闸前的风险仍必须明确披露；不将closed当metadata零写。
- 主机证据 `dist/host-qseecom-listener-review-20261121/` REPORT/full-build-176/tests/packaging失败和成功；
  源码与完整产物全未commit/push。下一trial需新reader先ready，再现场serial2e5e4cfd/liuqin/a/hash/cap核验。

## 2026-11-21 19:29 最新：#175采集已结束；真实probe/normal init通过，4个listener注册SCM返回-22；仅主机继续审计

- #175唯一reader于19:18:22正常退出0，单USB generation9/6-1、240s主动到期，440459B/5557行，raw SHA
  `1ba0c84acb15be11faaa7cf5ef4e3ef8b36df13c2ccfe629107c9a2c7eb41abc`。0openerrors/0ttywrites，无后台reader。
  仅一条#175banner，末kernel时间96.967053s；采集窗未见panic/重启标记，不据末行静默认定hang或长期稳定。
- 实机26.814130s读到QSEE `0x1402000`，26.828680s**真实QSEECom probe并发布cdev成功**。
  41.900..41.947s真实userspace线程T446/T458进入注册ioctl；4项listener请求在实际SCM返回处为-22：
  8192/25600B、36864/500B、49152/25600B、45056/1024B。listener成功注册未证，live节点权限和线程进程归属未readback。
- normalroute继续有实证：generic `/init` hash/exeinode、installed `/system/bin/init` EROFS/hash/exe_match1，
  32.026654sEnforcing、32.095406ssecondstage、35.313644s5bootstrapAPEX、379RAM文件核验。
  HWKMBIST0x287及真实UFS早期初始化保持；不是transport/wrapped-key program/derive/data解密证明。
- 41.804681sfs闸拦截未放行；**metadata/sda17在29.138326s journal recovery、29.148058s RW挂载，闸前已发生**。
  不将closed或仅boota/vendora刷写范围当metadata字节零写保证，不格式化/删keys/擦misc或metadata/userdata。
- 本窗无qseecomd退出或Keymaster记录；不把“未见退出”当daemon已修、listenersregistered/HALready或长期稳定。
  原SMC raw a0未记录；-22可能由EINVAL_ADDR/ARG或其他raw错误映射，**不盲扩fallback**。
  原厂cmd0x06先试、仅-EIO才cmd0x01回退；当前ID/arginfo无改变。
- 最新“继续”只主机工作。用户追加“主机已经进fb了，待会编译完新boot直接刷入测试就行”：记录为下一轮
  **核验完成候选的boota/vendora成对刷入测试授权**，尚未使用；进入fb仅按用户说明，未发新设备查询。
  下一轮现场只读核验、唯一有界rootreader及一次ordinaryreboot仍分别确认；fsrelease未授权，无自动回刷/切槽。
- 本轮审计前已冻结docs/runtime/source/donor到 `dist/host-qseecom-listener-review-20261121/before/`。
  当前driver/SCM与#175 full-build源码SHA完全相同，镜像仍精确#175v2；现阶段尚未修改注册实参/生成下一镜像。
  下一主机优先比较原厂映射长度与当前 `svc->sb_length = listener->sb_size`，保持用户边界验证与物理连续/identity guards。
  如需新诊断仅有界listener SCM参数及原始返回，不记录密钥/缓冲内容。安装HAL/VINTF/firmware完整清单仍缺。

## 历史 2026-11-21 19:13：#175真实QSEECom v2已成对刷入并普通reboot一次，当时采集中；fsclosed

- 用户新“待会直接刷入测试就行”授权+question三项明确选允许：本轮现场只读serial/product/a/capacity/USB检查、
  sole bounded root reader、成功配对后一次普通reboot。**不延伸下一flash/reboot/query/fsrelease，不自动回刷**。
  metadatafirststageRW/journal风险已披露且用户选允许本次reboot；closed依然不是metadata零写屏障。
- 本轮装机已从#174B更新到**#175**（真实banner），候选唯一
  `dist/bringup-normal-qseecom-20261121-v2/`。boot54312960B/SHA
  `363f24b01359b2669feed30688702488e8f0638fecac34090ec70035cd9e59c5`；vendor18149376B/SHA
  `a3ccb6033a164755154f1eb23e60817c8341f2fcbacc58bf2a4ec109797e7ad9`。
  旧#174B与初版#175都保留，不能自动复刷/回滚。
- `dist/trial175-qseecom-20261121-191121/`含trial-plan/reader-launch/reader-preflight/livepreflight/flashresult/log：
  readerPID367390/euid0/先ready，19:13:50/51boota+vendora Sending/Writing OKAY，postslot仍a，
  19:13:51.092至52.246一次ordinaryrebootOKAY。readwait300/cap240/max2segments/16MiB，USB6-1；
  主机7-1bootloader与6-1HS reciprocalpeer同location现场确认，无第二reader/ttycmd。
  当时尚未读runtimeconsole结果；采集现已结束，最终结果见顶部。无postreboot设备query/新reader/flash/fsrelease。
- host完整602项通过后补真实newdependencyrows，最新**605项通过（QSEECom90项）**。原requests/DMABUF/SCM/
  owned destructor之外有listener11、app11、lifecycle13、modfd9、coherent7生产C故障tests，ASan/UBSan模拟数据。
  不是实机crypto成功。所有失败与修正日志保留于`dist/host-qseecom-abi-review-20261121/`。
- 正统Kconfigolddefconfig只CONFIG_QSEECOM n->m，clang-r510928/-j16独立copied O完整Image+modules#175，
  **19058existingexportrecords逐项unchanged**，仅actualowned+5qseecomexports；不手工覆symvers/CRC。
  package371drivers+preserve=372firststage、22409driverimportCRCs、47preserve、379manifest独立读回全部过，
  qseecom-mod依赖qcom-scm/mem_buf_dev真实两阶段row。modulelayout1408/vermagic6.6.144-4k+/modversions一致。
- 大部分strippedko字节差为NOBITS.bss后的文件offset而非payload；365existingmodules所有真实sectionpayload/size同。
  其余SCM/mem-buf真实代码变化、kheadersheader变；mem_buf/qcom_dma_heaps仅buildid变，均匹配#175。
  不用上述section对比去修改ko。保留存储HWKM源码/options/genericinit/policy/fstab/DTB/bootconfig/cmdline。
- driver依据厂5.10SOURCE（非ko）移植，显式user/kernel tagged+compat，DMA_BUF unlocked/iosys/physical验证，
  busy68calls/67delay/-EBUSY，listenerkref与真实response时序、modfdimports跨SCMpin，secureuncertain保留state。
  成功probe保持bootlifetime module ref（不热移除）；legacyFDE/PFK明确-EOPNOTSUPP，无软件fallback假成功。
- 当时未证明userspace访问；现已见真实listener ioctl，但成功注册/HAL/Keymaster/transport/wrappedprogram/derive/data仍未证；installed完整HALrc/
  VINTF/firmware现场清单仍欠，历史recoveryrc不可外推。源码全未commit/push。无新policy/HALready/slot修改。

## 2026-11-21 18:03：QSEECom主机故障测试推进；用户新“待会直接刷入测试就行”授权已记，未执行

- 新授权保留给**host核验完成后的下一次boot_a/vendor_boot_a成对候选测试**，不是把未审完驱动立即上机。
  本轮尚无新设备查询/reader/reboot/刷写，#174B仍装机，slot a不变；fsclosed，加密/keys不改。
  依既有边界，刷前现场身份/容量只读查询、唯一有界root reader及普通重启仍分别确认；不自动回刷。
- `dist/host-qseecom-abi-review-20261121/`冻结donor/before-source/public参考及
  `checkpoint-before-fault-tests-20261121-175054/`生产源码/先前ko。源码未commit/push。
- 新测试实际结果：requests9/DMABUF15/SCM7/owned-destructor8项通过ASan/UBSan，均仅synthetichost。
  SCMattempt1发现持续busy多睡及securebusy传输0的问题，生产loop已改：68次maxcall/67delay，耗尽-EBUSY；
  不重试非busyerrno，不把transport失败后的ret数组当secure成功。失败与修正后日志均保留。
- donor已有listener空链表/缺ref、modfd响应忽略update错误及load失败回滚等问题正在修，尚未完成。
  不能把以上39项host通过当Keymaster/真实/dev/qseecom/TA/transport/wrapped-key/data成功。
- drivercompile-attempt5因unusedlabel失败后已修；SCM/mem-buf之前实际6.6专项compile成功、existingexportsCRC一致。
  最新源码仍需重编：clang-r510928/-j16/独立`O=/tmp/opencode/liuqin-qseecom-abi-out-20261121`。
  仍未正统启用Kconfig/完整build/新增QSEECom镜像打包，旧512项不可外推新移植。
- 已有现代FBE/metadata逻辑仍在blk-crypto，legacy storage-global FDE/PFK明确-EOPNOTSUPP，不假清槽/ready。
  原firststage metadataRW+journalrecovery在fs闸前；closed不保证metadata零写，后续重启前必须继续披露。

## 用户纠正：之前进入rec是用户手动操作，非未知ABL/BCB故障；继续离线QSEECom移植

- 用户明确：“继续，之前进rec是我手动进的”。前#174恢复userland及82MiBinitrd观测仍是真实记录，
  但进入恢复的原因已由用户说明为手动选择，**不再列为未知bootloader故障或继续排查/改mode/清misc**。
  #174B正常installedinit inode/hash与前轮差异由用户选择的启动路径解释，observer不是修mode。
- “继续”范围：真正6.6 QSEECom/Keymaster ABI与生命周期host工作；当前#174B保持，fsclosed。
  无新reader/devicequery/reboot/flash/fsrelease授权。不格式化/删key，metadatafirststageRW风险仍注明。
- 初始sources与原厂donor/compat/现有UAPI/Makefile/Kconfig已冻结到
  `dist/host-qseecom-abi-review-20261121/`。原临时QSEEComport不在现树，不能复用其compat-ENOTTY/PFK空桩。

## 2026-11-21 16:23 最新结果：#174B正常installed init inode/hash实证，fsclosed，qseecomd退出255；metadata早期RW边界明确

- sole reader已结束无后台/新query。raw446517B/5651lines/SHA
  `85571e395c34028d6ca4e9bfd76a650d51e31d415331bdac8c106560bd0ea445`，USBgen8/6-1，240s主动到期非hangup，
  0openerrors/0ttywrites；一条#174header+实际observermarkers，末kernel225.988289s开始qseecomd pid451。
  此capture窗未见restart/finalpanic；不声称长期稳定或因末line225s静默就hang。
- **本轮normalroute已证明，不再把前#174REC结果外推本轮**：first-stage/init RAMFS/exe_match1，SHA
  a4400f3de64c620d542425c57767a679d73f12b7b6b6111529fe5926fe6d7120；system/bin/init/recovery/recfstab
  在firststageENOENT。policy-stage actualPID1/system/bin/init EROFS/2888936B/exe_match1，SHA
  `9bb24ead728c13c50a5c734e6b3f951c83c7a81d86e2f973b1a1bd4fa9cab020`与先前installed源同；policy-stage
  recovery也ENOENT、system_ext/vendorinit目录EROFS存在；不是仅pathhash，实际exeinode一起对应。
- runtimeinitrd18828KiB（前REC82576KiB），32.351sEnforcing1、32.452s normal second-stage，44APEX扫描/
  5bootstrapactivation；system_extrc执行/productAPEX可读，之前system_ext_a/product_aDMerrors未捕（vold
  新mi_product_a2次ENXIO另记）。旧offlineauditorroute=unresolved因要求被限流的__mount行；hash/inode
  booleans真，单独route-proof-validation保留强证据，未改frozen源码/expectedhash去骗绿。
- UFS/HWKM64initialreturns/BIST0x287/ICEstateinit1version2/HCEprepost/hba/UFSlun全保留；还是preinit
  reset-tableguard，不是64SCM成功。transport/realwrappedprogram/postinitclear/derive/data均未验证。
- **metadata写入风险不能再说untouched**：原firststage29.375..29.406s sda17 R/W+EXT4journalrecovery，
  historicalmount明确对应/metadata（currentnamedmountinfo未取）。fs闸44.9355s才拦onfs mount_all，
  **不是zero-write/global barrier**。没有agent直接write/format/删除keys命令，但运行原init可replayjournal。
  nofsrelease/gatepassed/F2FS，data解密未证。原flash-resultuntouched只描述hostwriter范围不当diskbyteproof。
- normalvendor.qseecomd真实启动，104.971/165.331/225.762s三次status255，随后restart（最后pid451）。
  这是processstatus非SCMerrno，/dev/qseecom未readback；#174B没有userspaceqseecomdriver仅IPCbridge，
  genuineintegrationgap但不能仅status255证明唯一rootcause。之前Keymasternotfound0条不当HAL注册成功。
- 20次6.6重复modprobe/EEXIST10modules×2，不是317模块风暴；module-readyprop/loaderexit没readback，
  不伪造ready/放宽ABI。不把clock/PMIC/syscallwarning全当本次fatal。旧QSEEComportshortcut暂未恢复。
- evidence：trial174b/runtime-result+log-analysis/REPORT/summary/boot-chain-audit/route-proof/excerpts/hashes；
  candidatebundle runtime-status更新normal_init_route_proven_fs_guard_closed_qseecomd_retries。
- lastinstalled #174Bpair boota36038fa…/vendor3a4e9edf…；只host分析/文档未再devicecmd/reboot/reader/flash。
  旧#174RECphasevalid；其原因后来由用户澄清为手动rec，不再unknown，不清misc/forceboot。
  原“刷入”已用于此pair；18:03新后续刷入授权另记顶部，仍不延伸fsrelease。
- 下一host：真实QSEECom6.6ABI/lifecycle+installedKeymasterrc/VINTF/listener/firmware。现有vendorcollection不是
  全HALinventory，recoveryrc不可替代；保持加密、不假service、审旧compat/PFK/FDEshortcut。不重刷本pair。

## 2026-11-21 16:12:05 最新：用户“刷入”新授权，#174B成对刷入并普通重启；sole root reader采集中

- 新授权仅matched#174B boot_a+vendor_boot_a/ordinaryreboot，fs仍closed，不延伸清misc/metadata/userdata/
  keys/otherpartition/fsrelease/新trial。未重复原#174失败query/启动第二reader/自动救援。
- #174Bhost512tests/370drivers22280CRC/47diagnosticimports/378manifest/371load保持，新image与所有
  source snapshots已重新hashcheck。kernel仍#174，boot54312960B/a36038fa…相同；vendor18059264B/
  `3a4e9edfc14b69dfc520d60870a67fcb73cac7cda4d410fb8441f3661dac533b`。
- 16:08读到uniqueFASTBOOT；16:12现场serial2e5e4cfd/productliuqin/current-slot a/unlockedyes/isuserspaceno/
  unbootableno/batteryok/caps boot0xC000000 vendorboot0x6000000都匹配；retry-count7只是读，未写slotmeta。
  两write16:12:03-04 Sending/Writing OKAY，postslot a ordinaryreboot16:12:04（return16:12:05）。
- 主机livebootloaderUSB3=7-1/5000，reciprocalLinuxxHCIpeer USB2=6-1/location0x8000000b已验证并存证。
  serialgadgetUSB2-only故sole reader监听6-1，不盲用7-1/猜口；每open仍严格serial/VIDPID/nodegeneration。
- 预rootreader16:10:46ready，16:11:09确认PID321717/euid0/sourcehash/singlelock；writer每次前再次核。
  wait300/capture240/max2/outer570，预reboot已用约78s，不当300postboot。
  后台shellID `sh_1fd28679c0010VwJV6VTMJ5ZRB`，**自动通知，勿轮询/新reader/发送query**。
- trial `dist/trial174b-boot-route-observer-20261121-160922/` plan/frozenreader/ready/portpeerevidence/intent/
  flashlog/result/README/capture。bundle runtime-status更新pairedflashpending。
- 运行来源/BIST/earlyUFS结果待capture；不能从#174banner或OKAY声称observer/normalboot成功。
  查看`liuqin-boot-route stage=first-stage/policy-stage` actualhash/exe_match/presence/sb/errors。
  #174之前recuserland判断保留，exactBCB/ABLreason仍unknown；#174B不forceboot/删recovery/改mode。

## 2026-11-21 15:59 最新：获单独只读授权后当前console无prompt，未发identity/profile；#174B未刷，需新trial授权

- 用户question选择“只读现场核对 (Recommended)”后15:57root现场USBgeneration/node/serial6-1/无fdholder/
  单reader双锁/hash校验通过。仅tty送2bytes Ctrl-U+newline取已有prompt；8s未prompt即stop，**没有送
  shellidentity或boot_routeprofile任何命令**。UID/kernel#174/exe/hash/mountinfo/BCB没有读到/没有独立确认。
- queryexit1/noexistingprompt；收到974388B/9526lines/SHA
  `b1af5932b471917ba5fb3ad5d953974375d380727fd6066ae65b0ab39ceedc23`。queuedbacklog kernel296.23..3477.15s，
  3178keymasterlookup(pid275)/317bootHALexit/4755fchmodEBADF；noLinuxheader/querymarkers，**不能把backlog
  算53min新连续host观察或完整#174modeidentity**。原82576K/rootfslogd/recoverydomain证据仍有效。
- 读现场目录`dist/host-boot-chain-review-20261121/readonly-route-20261121-155711/` plan/rootpreflight/frozen
  sources/queryraw/report/runresult/analysis/preservedhash；reader已退出无后台，未retry/reboot/刷/fsrelease。
- Lastinstalled仍原#174earlyHWKMpair；#174Bhost512tests/module47CRC匹配/boot同a36038fa/vendor3a4e9edf…
  **未刷/未授权**。下一需用户先手动入fb并明确pairedtrial，预soleboundedrootreaderready→livea/hash/cap→
  只成对刷两张+ordinaryreboot，fsclosed；不清misc/metadata/userdata/keys、不隐藏recovery/强制normal。
- 此newreadonlyattempt有tty2bytes，**不要沿用上一离线final-host-check“本轮未开tty”描述整次任务**；
  仅前offline阶段没有targetI/O。所有image/capture174原hash保留，源码/host证据未commit/push。

## 2026-11-21 15:57 追加授权：用户选“只读现场核对”，当前#174固定boot_route query有界执行中

- 离线报告/候选已核验完后，用question给出只读现场/paired#174B/继续离线；用户明确选择只读现场。
  仅授权fixed只读init/exe/mountinfo/bootconfig/serviceinventory，**不授权flash/reboot/挂载/改prop/
  fsrelease/清misc或keys**。前15:54final-host-check描述的是之前无devicecmd的离线阶段。
- 15:56hostsysfs新核one2e5e4cfd/0525:a4a7/GadgetSerialUSB6-1，无reader；ttyACM0新核inode1207/rdev42496。
  冻结querysource并计划`dist/host-boot-chain-review-20261121/readonly-route-20261121-155711/`。
- root-host singlequery锁+passive锁、现有fdholders/reader/sourcehash/USBgeneration再次核，然后只尝试已有
  prompt、fixedshellidentity174/liuqin/_a/UID0or2000；无prompt或身份失败停止，不登录/提权。
- query后台250sbounded shellID `sh_1fd1c7a830015v81H9OkXKw4cR`，完成自动通知，**不要轮询/新增reader**。
  当前结果pending。#174B尚未刷，lastpair仍原#174，fsclosed。

## 2026-11-21 15:47 最新：#174实机用户态为恢复路径；#174B只读来源诊断host512tests通过，未刷/未设备命令

- 用户“继续”后只做离线audit/source/test/host小模块构建。最后写入仍原#174pair，未reader/设备query/
  reboot/flash/fsrelease/清misc/metadata/userdata/keys/切槽；不沿用旧FASTBOOT或tty状态。
- **纠正15:10第二阶段解释**：#174raw3646/3648 `/system/bin/logd dev=rootfs`，3693/3694
  hwservicemanager `scontext=u:r:recovery:s0 permissive=1`；runtimeinitrd82576KiB vs正常#16418692KiB。
  再比较两张精确img：genericbootramdisk/init/fstab/DTB逐字节同，vendorcompressed仅增加136655B，
  不解释runtime额外63884KiB。两img无/system/bin/recovery、vendor只有1个PLATFORMfragment。
  **已观察恢复userland，不是正常installed init；确切ABL/BCB选择原因未读/未知**。
- exactgenericinit普通LLVM静态：IsRecoveryMode0x2e8918=access(/system/bin/recovery,F_OK)，true→
  DoFirstStageMount0x2e0f88跳normalmount返回true；ReadDefaultFstab恢复时选/etc/recovery.fstab。
  后续SetInitAvbVersionInRecovery/AVB路径仍可querynames，DM_DEV_STATUSENXIO只是缺对应liveDMobject，
  不说明super损坏/ICE故障；fstab双ext4/erofs、logical/slotselect/firststage/AVB与#164完全同，不改DM。
- 旧recoveryKeymasterrc disabled/recoverydomain/无interface行，按listeners真正property启动；能解释
  ctl.interface_start notfound（不把4.1 vs4.0直接当错）。这不是installedvendorHAL清单；仍需真实rc/VINTF。
  #174没有qseecomuserspace driver，旧临时port有compat/PFK/FDEshortcut未恢复，不混旧5.10binmodule。
- UFS/HWKM earlymilestone保留：64preinitguard/BIST0x287/ICEHCEUFSlun通过；wrappedprogram/transport/
  postinitSCMclear/derive/data/正常Android仍未验证。fs闸closed只是当前route里的等待，不是唯一normalboot卡点。
- source小变更：preservemodule fixedVFS lookup/getattr/sb/mode/size/exeinode+boundedhash≤8MiB（only init/
  config；不读block/keys、不变creds/policy/mount/state）；firststage和policy-stage分别标注，后一阶段
  不是secondstageexecproof。query_usb_console.py新boot_route固定只读profile已备，**没有执行**。
- **候选#174B仍UTS#174**：dist/bringup-normal-boot-route-observer-20261121/，复制原#174O到新O后仅
  clang-r510928/make-j16 M=编preserve（无全kernelbuild）；512tests/370drivers22280CRCs全byteunchanged，
  新module47imports/layout/vermagic匹配、378manifest/371load/原DTB/init/bootconfig/cmdline/fstab/fsclosed同。
  onlyCPIOchanged lib/modules/liuqin_ramdisk_preserve.ko。boot54312960B SHA a36038fa…与#174同；vendor_boot
  18059264B SHA `3a4e9edfc14b69dfc520d60870a67fcb73cac7cda4d410fb8441f3661dac533b`。**未刷，须新授权**。
- 主report/比较/编号runtime/源码beforeafter/静态exactbytes都在dist/host-boot-chain-review-20261121/。
  REAMCP可用portableELFnotes验证genericAPI31/installedAPI37及hash/buildid，evidence bundle导出。
  nativeGhidra/IDA/Kuna未配置，REAobjdump不支持ARM64，LLVM独立结果不是REAdecompile；无安装/改配置。
- 优先下一步：用户明确选择后在当前#174已存在shell只读核/proc/1/exe/hash/mountinfo/bootconfig，先不reboot。
  若无shell，再新授权预单rootreader→liveserial/product/a/hash/capacity→paired#174B普通reboot，fs仍closed。
  不自动force_normal_boot/删recovery/擦misc。**后台build已结束，无新reader**，源未commit/push。

## 2026-11-21 15:10 最新：#174早期UFS/HWKM初始化实机通过，未见重启，fs闸仍closed；后续Keymaster/分区导入待审

- 唯一reader已结束，无后台reader。capture_timeout是240s采集到期，不是设备hangup或启动失败。
  1段418148B/4674行/SHA `60a44684e72b698b83f9a8ccf1e3afde06b3a5de0d18cc9a1e5d574d68e2b480`，
  0openerrors，host无tty写入。USB同gen7，event只有7条add/bind无remove；kernel同#174一条bootheader，
  持续init到265.355589s，采集窗未见重启/最终panic。不是长期稳定/完整Android成功声明。
- 实机 `use_hwkm=1 handle_clks=0`、cap1/slots64/wrapped type2；initialslots0-63各返回0，
  **采用已选HWKM preinit reset-table guard，不是64次SCMclear成功**。initialcrypto返回26.98236s。
  HWKM BIST status0x287/expected0x287，ICEstate init1/version2、ICE/HCE PRE+POST/hbaenable全返回0。
  UFSprobe27.75s，SKhynixLUN/disks/partitions枚举，secondstageinit33.143342s。
- 378RAM files真实copy/readback与383types/labels验证。35.103911s明确INTENTIONAL fs safety stop，
  未gatepassed、未userdata mount/F2FS。**fsrelease没有授权也未执行**。本轮只是解析现有host日志，
  未发送新设备命令/新reader/flash/reboot/回滚/切槽/擦keys。最后写入#174原pair保留，不复刷。
- Keymaster39.09s起227次Could not find interface/default，当前未注册，但**不能直接归到qseecom失败**：
  firststage同时system_ext_a/product_a DM_DEV_STATUS ENXIO，system_ext propertyfile缺失，serviceimports/
  正常mount路径未完成；boot-hal22次退出。#174未含qseecomuserspace driver，只有qsee_ipc_irq_bridge。
  接下来先审原installed logicalpartition/init加载链及真实Keymaster/QSEECom依赖，不伪造HAL/ready。
- 尚未验证transport-key broadcast/latch、realwrappedkeyprogram、postinitSCMclear、derive sw secret、
  /data解密；日志init1只指register init，不是TMEtransport或contentskey就绪。#173窄缺返回路径已避开，
  原reset机制仍无报文，不从新throughput推断watchdog/固件确切根因。
- 最终证据：trial174/runtime-result.json、log-analysis/REPORT.md/summary.json/numberedexcerpts/hashes，
  rawcapture未改；bundle runtime-status同步early_storage_hwkm_init_passed_fs_guard_closed。
  新flash/reboot或放行fs都需新明确决定，原“待会直接测”授权已用于#174试验，不延伸到fsrelease。

## 2026-11-21 14:59:48 最新：#174显式legacy HWKM已受控成对刷入并普通重启，root单reader采集中

- #174首次构建+479tests/371modules/22280driverCRC/layout/vermagic/0deps/378manifest+独立image/CPIO/
  builtinparams/explicitlegacyHWKMoption1通过；baselineconfigc1726fb8…/symvers72b89adf…与#173逐字节一致，
  原DTB/init/encryption保留，fsclosed。新增HCEerrorchecks已证实不盖错；无globalclearbypass/关WD。
- `dist/bringup-normal-legacy-ufs-hwkm-20261121/`：boot54312960B SHA
  `a36038fa25adf1045a3b1c48c4ca3484dad011a427c9f1f85507114b8c58a848`，vendor_boot18055168B SHA
  `065b6012c2d3a2eafb3ddad25815bf084eba7de35da5a16e33bdf511130b5ae8`。
- 按用户“待会直接测”授权新trial而非复刷#173。14:59:46-48仅成对刷boot_a/vendor_boot_aSending/Writing
  均OKAY，postslot a普通reboot。现场2e5e4cfd/liuqin/a/unlocked/is-userspace no/unbootable a no/batteryok/
  capacity/hash一致；retry-count:a=7只读，未setactive/metadata/otherpartition/misc/data/keys动作。
- reader14:58:40 ready/euid0/port6-1/serial，14:59:09确认PID312734/sourcehash/singlelock，写前再核，
  wait300/capture240/max2/outer570，预刷占约66s，不当300postreboot。
  有界后台shellID `sh_1fce6688c0019Quhr4nb0DHgbU`，**不要轮询/启动第二reader/写shell命令**。
- 新证据目录`dist/trial174-legacy-ufs-hwkm-20261121-145822/` plan/readerpreflight/flashlog/result/frozen
  reader-tool/capture/README。bundle runtime-status更新paired_flash_ok_reboot_sent_capture_pending。
- 运行结果仍pending；explicitHWKMoption/flashOKAY不等于HWKM/BIST/keyprogram/data成功。原#173failed日志/
  photo/symvers拒包#172和#164rescuepair完整保留，没自动回滚。下一步等reader记录实际清槽/HCE/ICE启用。

## 2026-11-21 14:49进行中：#173实机两段均止于首次ICE清槽，#174显式legacy HWKM构建中，用户已授权下一试验

- #173实际失败，不被host468tests/readerexit0覆盖。唯一reader已结束（segment_limit，510896bytes，
  0open_errors），console-01=253016B/2944行/SHA a0d0ec208eddd743cac75fab8657ae4e66fce3d70411a0281a145c3122aa761a；
  console-02=257880B/3001行/SHA fa25889954a901b87c7699a716e600858d06b50975120753f32b17de5835f68d。
  两段均#173从0s运行、USB配置成功、UFS variant/hba ready，然后最后clear-slot-scm=0无返回，
  kernel23.934599s/25.101015s。hostfd open12.71/13.04s，不将用户约1秒观察改写为精确设备存活时间。
- 真实metadata `crypto-state cap=1 slots=64 key_types=2`，ICEv3.2.1/use_hwkm0/handle_clks0；
  startupinitialreset返回，ufshcd_hold返回（下一clear-slot-scm入口可见）。尾部testbus/sysfs/cooling/
  cluster/QoS/irq/IPC全部返回；不是这些或DWC3尚未初始化。无最终panic/Oops/WD报文，rawSMC是否进入/
  WAITQ是否SLEEP未知；最窄已证实边界是qcom_ice_evict_key(0)缺返回，不宣称完整复位机制。
- 已存trial173/log-analysis/summary.json、REPORT/tails，photo/原图rotated、runtime-result.json，bundle
  runtime-status改failed_repeated_initial_clear_slot0_no_return。rawcapture/hash保留无覆盖。
- 用户“现在我把它重启进fb,待会直接测”已明确允许下一匹配候选通过host校验后直接受控试验，
  **不是复刷失败#173**。14:34:26只读确认唯一2e5e4cfd/liuqin/a/unlocked yes/is-userspace no/unbootable a no，
  retry-count:a=7（只读），user-fastboot-ready.json存trial。设备仍#173，未代用户reboot/刷/擦。
- 下一#174选择已host验证/原厂5.10契约的`qcom_ice legacy_ufs_hwkm=1`，仅legacyqcom,ufshc/ufs_ice，
  双resource长度/重叠/version/fuses checks保留，不造DT/keys。原HWKM preinit eviction guard与donor一致，
  initialclearloop保留，真正postinitclear仍SMC+真实errno，不全局skipstartup。不formatdata/关WD/fsrelease。
- 源窄修：核心ufshcd_hba_execute_hce/ufshcd_hba_enable检查PRE/POSTreturn；qcom_hce先检查powerup
  return再lane/ICE；新ICEenable/mode/BIST/register/state成对日志，BIST实际status只读值，不取key；
  外层clear-slot标记改clear-slot-ice（避免未SMC路径名字误导），真实evict内部加ice-scm-clearpair。
  原API/布局/CRC闸不改。未在SCM加猜测timeout/forceconvention。
- 新nativeASan/UBSan HCE7测试、64slothwkm/resetguard/realclear/transport3补测；全479tests绿。
  冻结前HCE7case中3组失败(ignoredcallback)，新修全部绿；before-source/及结果存
  `dist/host-legacy-hwkm-trial-review-20261121/`。当前#173原镜像hash未改。
- 新构建**后台进行中**shellID `sh_1fce1a64f001zTDVP4LWbe7Wnm`，不要轮询。目录
  `dist/bringup-normal-legacy-ufs-hwkm-20261121/`，BUILD174，新O=/tmp/opencode/liuqin-legacy-ufs-hwkm-out-
  20261121，clang-r510928/make-j16，base#169builderhashcheck复用，全config/symversequality gate。
  初次完成后运行本包verify_independent首次直接解析/manifest/CRC/parameters/HWKMoption=1核验。
- 成功后按用户授权预单rootreaderready→重新liveidentity/a/capacity/hash→只成对刷boot_a+vendor_boot_a/
  ordinaryreboot、有界capture、不自动救援。不装未审计QSEECom、不进入/data正常boot断言。

## 2026-11-21 14:27:33 最新：用户“刷入”授权，#173成对刷写完成并普通重启，root reader采集中

- 已按最新核验#173写boot_a+vendor_boot_a，两次Sending/Writing OKAY；postflashcurrent-slot仍a，
  普通fastbootreboot14:27:33OKAY。仅此两分区，无擦misc/metadata/userdata/keys/其他镜像/切槽或fsrelease。
  #173是定位包，不宣称重启修好；HWKM=0、fsclosed、host468tests/22280CRC不代表运行成功。
- 现场serial2e5e4cfd/productliuqin/is-userspace no/unlocked yes/current-slot a/unbootable a no，
  battery-soc-ok yes，capacityboot0xC000000/vendor_boot0x6000000，imagehash679ed1d6…/68b360a6…匹配。
  retry-count:a=3只是读取，未set-active/mark-success或写slotmetadata。
- root唯一reader14:26:02ready，14:26:41确认euid0/serial/port6-1/PID208306/sourcehash/抽象锁，
  writer在两次write和reboot前又查reader存活/单实例。wait300/capture240/max2/outer570，预刷setup占约91s，
  不把300wait当300postreboot。完成会自动通知，**不要轮询/启动第二reader/发送shell查询**。
  reader shellID `sh_1fcc884fd001ux0ZSF456MXWL5`，单例采集进行中。
- 新trial：`dist/trial173-postcap-usb-trace-20261121-142545/`（plan/reader-preflight/flashlog/result/frozen
  reader-tool/README/capture），bundle runtime-status同步paired_flash_ok_reboot_sent_capture_pending。
- 原#171失败/#172host拒包证据和#170pair保留。#164救援hash重核但未写，**不自动救援**。
  运行日志/末帧是下一定位证据；若仍失败先保存，无盲复刷/关WD/去加密/擦data。

## 2026-11-21 14:11:58 最新：#173定位包完整host核验通过，未刷，无后台构建/reader

- #173首次新O=全量构建、打包、独立核验均完成，不重复#171试验或被拒#172构建。
  目录：`dist/bringup-normal-postcap-usb-trace-crc-safe-20261121/`。
  UTS：`#173 SMP PREEMPT Sat Nov 21 14:09:32 CST 2026`，clang-r510928/make-j16。
- **468tests / 370驱动22280导入CRC / layout/vermagic / 0缺依赖 / 371模块 / 378manifest**通过。
  config c1726fb8…/Module.symvers72b89adf…与baseline逐字节一致，原DTB/generic init/加密参数不变。
  actual vmlinux __param确认ufshcd_core/ufshcd_pltfrm/platform/dd/dwc3.probe_trace均存在，0400，
  与bootcmdline匹配；原matched module trace options保留，legacy_ufs_hwkm=0、fs闸closed。
- 镜像已持久保存但**未刷**：
  - boot.img 54312960B SHA256 `679ed1d6d2d3cad1c14847b8e0967513dca88c0378b74e2dda7599ac489de4a4`；
  - vendor_boot.selfdt.img 18055168B SHA256 `68b360a6f413f89cf19ede55fd70c5526154b451d416cdc291da51fb3edc7e18`。
- 仅新增UFS post-cap尾部、drivercore DMA/bind、DWC3 core的成对观察点及真实caps/slots/keytype状态，
  保留所有原硬件操作/错误/清槽/时钟/看门狗；4个built frozen function非日志语句fingerprint与pretrace一致。
  不由source fingerprint宣称时序/硬件正确。真实reset原因仍未知，#173不是修复成功声明。
- #172被完整CRC闸拒包的证据保留，6exports变化因header完整化device_node/dev_dma_attr；
  最终matcher私有实现在platform.c，dd不引新firmwaretypes，不掩__GENKSYMS__/手工CRC/放宽ABI。
  本次#173完整symvers恢复一致，不是只凭dd7/platform31局部核算放行。
- 最终记录：host-tests.log、validation-summary.json、independent-verification.json、
  builtin-parameter-evidence.json、nontrace-statement-verification.json、runtime-status.json。
  原#170/#171镜像hash均未改，#171仍是已知装机失败包；#164救援未刷。
- #171照片确认内核运行、ICEv3.2.1/get/cap返回、约21.06s末帧后立即重启，未见最终panic/WD。
  下一次仅新的明确授权后预唯一root readerready→live serial/product/slot a/hash/容量→成对刷两张。
  此follow-up没有设备命令/刷写/reboot/reader/救援/切槽/fsrelease；最后live09:52FASTBOOT/slot a仅历史。

## 2026-11-21 14:05进行中：#172被CRC闸拒包未刷，私有matcher修正后新#173全量构建

- #172 full compile成功，但全symvershash不同：6个vmlinux export均来自dd.c（device_attach/
  device_bind_driver/device_driver_attach/device_release_driver/driver_attach/driver_deferred_probe_check_state）。
  builder在打包前拒绝，noimages/noFlash；保留本目录build-failure/log/snapshot及rejected.symvers/config。
- 真正原因已用实际clangarm64flags/genksyms分型dump确认：filter引入of.h完整化device_node；改property.h
  后仍完整化dev_dma_attr enum。没有实际接口布局改变，不能手工压CRC/掩类型/放宽校验。
- 最终filter header不引of/property，仅声明private matcher，matcher实现在已有firmwareheaders的platform.c，
  dd仅enabledtrace调用。exact devname+compatible/DTguard不变，不新增export。
  actual genksyms dd7+platform31 exports全部恢复baseline CRC；host9新trace测试通过（共468，应以新日志为准）。
  比对/pp/type/versions日志都在`dist/host-postcap-usb-trace-review-20261121/`。
- 新首次#173独立全量构建已后台启动：shellID `sh_1fcb72589001Bqhpep6xlsy7Iz`；
  `dist/bringup-normal-postcap-usb-trace-crc-safe-20261121/` 新O=/tmp/opencode/liuqin-postcap-usb-trace-crc-safe-
  out-20261121、BUILD173、make-j16/clang-r510928。不得轮询，完成自动通知，仍完整baselineexport闸。
- 完成后只运行此新包verify_independent首次校验（直接image/CPIO/CRC及vmlinux actual__param name/0400），
  不跑被拒#172script、不覆盖#171data。失败/旧包hash都保存，不重复刷/重建。
- 设备仍最后09:52已知FASTBOOT/#171/slot a，未新核查/新reboot/刷写/reader。用户末帧后立即重启事实已
  更新photo REPORT/runtime-status；真实复位机制未知。#173只是追postcap与USB盲区，不当修好声明。

## 2026-11-21 13:47进行中：#172纯观察post-cap/USB盲区日志，467tests通过，首次新构建中（未刷）

- 接续服务器重启不重复#171已完成工作。照片REPORT/runtime状态已纠正：#171内核运行与cap/ICE返回
  确认，用户末帧后立即重启，不叫SCM长等。旧O=因tmpfs丢失，持久dist镜像hash核对不变。
- 仅新增观察点：UFS `crypto-state cap/slots/key_types`及variant post-cap的refclock/hostindex/testbus/
  sysfs/bussysfs/cooling/alias/cluster/QoS/irq/BER/boost/IPC/minidump/notifierentryreturn；void不假装errno0。
  drivercore exactidentity限定1d84000.ufshc/qcom,ufshc和a600000.dwc3/snps,dwc3，覆盖pinctrl/DMA/
  sysfs/pmactivate/callprobe；platform OF-DMA/default-domain；DWC3 core MMIO/supplier/reset/clock/
  id/hwparams/events/extcon/role/init/gadgetmode。默认probe_traceoff/0400，不改硬件/错误返回/流程。
- 已冻结`dist/host-postcap-usb-trace-review-20261121/before-source/`和hash；8新native/结构测试，
  4函数剥离explicitlogging后完整非日志语句hash一致，DMA实际函数ASan/UBSan off/onerrorcleanup比对。
  全套467tests绿（新测试mock曾缺platformdriver/ACPI字段已修正，真实production未改为mock）。
- 新首次构建`dist/bringup-normal-postcap-usb-trace-20261121/rebuild.py`已启动后台，
  shellID `sh_1fcaa2567001P6aqU2f53OHXQu`。不用轮询；完成自动通知。全新O=liuqin-postcap-usb-trace-out-
  20261121、BUILD172、clang-r510928/make-j16，原#169builderhash验证后复用；校验baselineconfig/symvers
  不变/370modulesCRC/371load/378manifest/closedfs、#170/#171frozenpairunchanged。
  source/log/image全在dist，拒绝覆盖，notnewHWKMpath。
- 本候选explicitflags：ufshcd_core/ufshcd_pltfrm/platform/dd/dwc3.probe_trace=1；matchedmodulestrace如#171，
  `qcom_ice legacy_ufs_hwkm=0`。新模块参数含平台与drivercore不同编译单元，需要最终build产物确认名字。
- 下一步只在构建成功后运行本包`verify_independent.py`首次独立解析；若CRC变或参数错误先停止诊断包，
  不绕过ABI/CRC或刷入。未发任何设备命令/reboot/reader/恢复/切槽/fsrelease。当前#171failed仍装机。

## 2026-11-21 13:30 接续：#171两张照片确认内核运行/ICE及cap返回，末帧后立即重启

- 用户先给中途照片、再给最后一帧，并明确“但是最后一帧就重启了”。**按用户观察是末帧后立即重启，
  不是长期停屏/已证实SCM等待**；不要沿用#169旧视频的停留时间解释#171。
- 已完成照片原字节存档/crop/OCR辅助，host/server重启后保留在
  `dist/trial171-ice-hwkm-safe-20261121-094622/photo-analysis/`；REPORT.md为最新分析。
  中途SHA bbf29cc8…显示6.6.144-4k+ #171/SM8475，因此内核入口已确认；PMIC SID5/0x104/0x3为
  DONE+FAILURE→WARN_ON→EIO，和#164同一错误；后续日志已继续，不当最终panic。
- 末帧SHA 8facb68d…：parse-regulators及各供电/时钟、interconnect/init-phy/lane-clocks均返回0。
  `ice-scm-availability supported=1`，`Found QC ICE v3.2.1`，`ice-version-fuses supported=1`，
  `ice-hwkm-mmio errno=0`，`ice use_hwkm=0 handle_clks=0`，`return ice errno=0`。
  **最后UFS行return crypto-capabilities errno=0，末行USB dwc3 a600000.dwc3: Adding to iommu group10**，
  约21.06s。这是最后显示进度不是复位PC/精确复位时刻，没有末帧后的panic/watchdog报文。
- #171增强SCM predicate在QTI配置下检查0x03/04/05/06/07，照片证实它返回true；不等于实际key
  program/clear成功。HWKM=0时mapping函数直接跳过，errno0不是HWKM成功；cap函数也允许skip返回0，
  不能仅据errno0说profile已创建。未见initial-crypto-clear/slotclear入口，不称已卡清槽。
- 缩小源码盲区：UFS cap返回之后、variant ready之前的testbus/sysfs/thermal/cluster/QoS/irq/IPC/
  minidump；同时USB child的platform_dma_configure/IOMMU→DWC3 core probe。IOMMU group10是分组编号，
  log可在driverprobe之前，不当故障代码。8个UFS尾helper与HEAD字节一致（comparison.json），不证明没bug。
  testbus非法配置分支有lock泄漏，但启动默认TSTBUS_UNIPRO合法，不能认定此分支导致本次重启。
- 服务器重启后旧/tmp/opencode build输出确已消失，#171 persist镜像hash重新核对仍正确；不重复#171
  构建/刷写/reader或设备动作。最后已知设备09:52FASTBOOT/slot a，未重查/救援。
- 下一host工作：补UFS post-cap与USB pre-probe/core成对诊断，输出真实caps/numslots/keytype（不读keys），
  保留硬件/错误/时钟/清槽/watchdog/fsclosed行为。进一步试验须新决定，不自动刷/切槽/擦data。

## 2026-11-21 09:52 最新：#171试验未达console/启动目标，当前FASTBOOT槽a，未救援

- root唯一reader09:51:32到期：`no_console`、0bytes/0segments/0open_errors，euid0；USB6-1过滤
  事件为0行，只有reader_ready。无UFS/ICE checkpoint/panic/oops/watchdog报文。
  wait300从09:46:32预reader开始，普通reboot09:48:11后实际剩约201.7秒；capture240没有启动。
- 09:52:08只读USB/fastboot现场确认2e5e4cfd/liuqin/is-userspace no/unlocked yes/current-slot a，
  FASTBOOT18d1:d00d在7-1。console仍应6-1，不能将fastboot端口当CDC新端口。
  retry-count:a从刷前1到后4、slot-unbootable:a=no，只记录读值，不从计数变化推断复位次数或机制。
- 当前#171失败镜像仍装机；试验状态`failed_trial_no_console_fastboot`，459hosttests/CRC不能抵消实机
  未达目标。没有kernel入口证据，不能断言ICE/SCM/watchdog或bootloader拒绝哪个是根因。
- 证据`dist/trial171-ice-hwkm-safe-20261121-094622/REPORT.md`、runtime-result.json、
  post-capture-device-status.json及原capture/reader/flash记录；bundle runtime-status同步失败。
- 采集已结束，无第二reader/复刷/新reboot/其他分区写入/自动救援；fsclosed、legacy_ufs_hwkm=0。
  下一步建议明确授权成对刷回#164诊断救援对（可恢复shell，不是正常Android）；或先给#171屏幕证据。
  #164 pair仍未刷，#170原定位对hash未改未刷。不修改槽metadata、不擦misc/data/keys。

## 2026-11-21 09:48 最新：#171已受控成对刷入并普通重启，root reader采集中

- 用户先“继续”，只做主机核查/窄修/459tests/全新make-j16/打包；随后明确“直接刷入就行”，
  已选择最新#171（HWKM显式off，fs闸closed）而非重复#169或自动切换#170。
- **09:48:10–12只写boot_a+vendor_boot_a均Sending/Writing OKAY，slot核对仍a，普通reboot OKAY。**
  唯一2e5e4cfd/liuqin/unlocked yes/is-userspace no，容量boot0xC000000/vendor_boot0x6000000；
  slot-unbootable:a=no、retry-count:a=1（仅读取，未修改槽元数据）。未擦misc/metadata/userdata或keys，
  未切槽/写其他分区/放行fs/加5.10模块/关watchdog。运行成功尚未确认。
- root唯一reader已在09:46:32发布reader_ready，现场09:47:31确认euid0/serial/port6-1/实际PID360254，
  两个源hash与原采集器一致；wait300s/capture240s/max2、外层570s。
  初次普通用户读取root私有capture目录权限拒绝，没有当设备失败或跳过ready；sudo只读检查确认后才刷。
- 刷写/采集证据：`dist/trial171-ice-hwkm-safe-20261121-094622/`，`trial-plan.json`、
  `reader-preflight.json`、`flash.log`、`flash-result.json`、冻结reader-tool及`capture/`。
  后台有界reader结束会通知，**不要轮询/启动第二reader**。先保留失败正文，不自动救援或复刷。
- #171 `dist/bringup-normal-ice-hwkm-safe-20261121/` 全新O=、clang-r510928，UTS
  `#171 SMP PREEMPT Sat Nov 21 09:41:42 CST 2026`。
  - boot 54308864 B SHA256 `b801d9c50dcdcbab5d945b79413187d156a01fd8c71d5bc2b840666170cd12f0`；
  - vendor_boot 18051072 B SHA256 `a84f43cf615ddc51989eaec0a09dfc10ba40e138784d05430f630fbac2731fca`。
  459tests/370驱动22280CRC/layout/vermagic/0缺依赖/371模块/378manifest/直接解析独立解包通过；
  config c1726fb8…/Module.symvers72b89adf…与基线逐字节一致，原DTB/generic-init/加密参数未改。
- 这轮实际修正（与#170纯诊断不同）：ICE/HWKM分离受长度/重叠检查的MMIOview，modern合并仍校验覆盖；
  包装私有allocation保留exported struct qcom_ice原布局；legacy_ufs_hwkm默认off/0400/仅qcom,ufshc。
  **此包modules.options明确legacy_ufs_hwkm=0，不等于HWKM已在设备启用。**
  BIST失败不静默raw降级；suspend/enable/resume正确失效ready；恢复错误及本次clock vote清理；
  非wrapped参数不能noop-success，keysize/unit/slot guard；V1cleanup保留program errno（liuqin V1 off）；
  UFS enable/resume错误向上传播不revokeliveprofile；QTIconfig SCM实际0x05/06/07也需availability。
  无猜测WAITQ timeout、无全局bootclear跳过、无rawkeys日志。
- 离线审计：`dist/host-ice-hwkm-review-20261121/REPORT.md`、before-source/、reference-provenance、
  `regression-before.log`与`reproduce_before.py`（synthetic16case8fails）；不要当8个实机崩溃。
  已参考liuqin5.10、cupid6.6、mainline6.17；没有建立marble6.6可用参考，主线上游wrapped固件/slot与liuqin
  不相同，不能照抄新generate/prepare接口。
- 原#170定位对仍逐hash未改且未刷；#164救援对重新核hash70bfcd38…/995f80c9…但没有执行救援。
  #169真实重启根因仍未知；这轮修正不宣称/data/Keymaster/Android已成功。QSEECom恢复另需审计。

## 2026-11-21 00:36 最新：用户要求“查”，完成UFS/ICE源码核查与#170诊断包（未刷）

- 本轮**离线源码/DT片段/ELF模块/视频/测试/构建**，没有发设备命令、刷写、重启、放行fs。
  #169已失败，仍保留failed状态；#164救援此前被用户请求照片/录像审查暂缓，尚未刷。
- 核查报告：`dist/trial169-encrypted-adapt-20261120-231516/source-review/REPORT.md`。
  关键结论：
  1. `vdd-hba-max-microamp` 缺失日志是optional current→max_uA=0/return0，不是fatal。
  2. UFS core先enable全部consumer时钟才调用variant/ICE，不能猜“ICE必然没时钟”。
  3. 370模块ELF executable/text relocation与baseline对比仅qcom_ice、ufs-qcom改变；
     此比较只收窄变量，不证明它们是重启根因。
  4. crypto profile激活后，boot会在HBA enable/async scan之前逐slot clear进入SCM；
     `noretry`只停止EBUSY重试，WAITQ仍可wait_for_completion，需观测实际entry/return，未证实卡此处。
  5. availability只查旧ES0x03/0x04，QTI实际清槽/编程用0x06/0x05，旧查询不证明新接口可用。
  6. 5.10 liuqin config启用HWKM，当前legacy DT未声明ice-use-hwkm。不能只把use_hwkm设true：
     旧ICE资源长度0x8000，HWKM寄存器在第二个资源（base+0x8000之后），当前单base映射覆盖不足。
     真实适配还需双资源、transport key、slot numbering及SCM匹配，仍待解决。
  7. stock entry15离线fdtoverlay报FDT_ERR_BADVALUE，只做fragment审查，不当live DT或ABL失败证明。
- 新增default-off/read-only `probe_trace` 成对诊断（纯观察，不删SCM清槽、不改时钟/HWKM或错误）：
  `include/linux/liuqin_probe_trace.h` + UFS platform/core/variant + ICE firmware/version +初始clear slot。
  void返回不伪造errno0，bool只报告supported。native ASan/UBSan测试比较logged/unlogged调用序列/
  清理/errno。测试CCAP union字节序与production不一致已纠正，生产cap逻辑没有变。
- `dist/bringup-normal-ufs-probe-trace-20261121/` 新#170全新O=、clang-r510928、make-j16 Image modules，
  **417tests/371模块/370驱动22278导入CRC/layout/vermagic/0缺失依赖/独立解包**通过。
  config c1726fb8…与Module.symvers72b89adf…仍与baseline一致。fs闸关闭、原DTB/init/加密选项不变。
  未重新加入QSEECom临时port，未加graphics/GPU/pstore。
- 本候选显式参数：boot `ufshcd_core.probe_trace=1 ufshcd_pltfrm.probe_trace=1`；
  first-stage options `ufs_qcom`, `ufshcd_crypto_qti`, `qcom_ice` probe_trace=1。
  框架默认off，不加永久property或worker。
- 未刷产物：
  - boot.img 54308864 B SHA256 `fdccbe16a25ae794dee5eddf979123558b420907b9153116269342fa3f54e9de`；
  - vendor_boot.selfdt.img 18051072 B SHA256 `941f1c5a5ae6e832d17d72ab91d817bf9c6841d6dba5a4bd14f585d6d0e72b79`；
  - UTS `#170 SMP PREEMPT Sat Nov 21 00:31:22 CST 2026`。
- 下一步只有用户新的试验决定后才能预reader/identity/slot a/hash/容量成对刷两分区；
  **#170是定位包，不是修好重启/正常启动声明**。若再失效先保全日志并回选定known pair，不能盲刷。

## 最新状态：2026-11-20 23:12，回滚后恢复主机侧适配（优先于下方历史描述）

**录像复核补充：** 用户提供 `92fdfec6816ca7756f32850bf83f92e5_raw.mp4`（8K/约30fps/25.776s，
SHA256 `548bdfc6f27552e053cf03088b8f52faf6f5b71ed89d8dcc87e067a6aede9958`），说明末尾停住后自动重启。
录像最后实际读到 eUSB2资源probe步骤1–9成功、DWC3重试的hsphy/ssphy OK与step6（core params ok），
而非永远卡在repeater。最后清晰日志为19.914024s `ufshcd_populate_vreg: unable to find vdd-hba-max-microamp`。
该代码打印后设max_uA=0并return0，不是致命errno。录像约18s起画面停住直到结束；复位转换本身未录入，
未读到最终panic/watchdog/oops，不能据屏幕末行宣称ICE/PMIC崩溃根因。
优先审查regulator parsing之后的UFS HBA/ICE/crypto初始化入口和返回，仍要分清其他并发worker影响。
完整证据在trial目录 `video-analysis/REPORT.md`/选帧与source.json。本次视频review没有刷写/重启/改代码。

**23:22–23:27 覆盖更新：#169 首次实机试验失败。** 用户报告无串口/重启；预启动root reader
正常到期，`no_console`、0字节、0段、0open_errors。23:22只读核验设备在fastboot，
serial/product/slot a/unlocked/bootloader均匹配。用户随后要求先通读照片，故**救援刷写暂缓，尚未执行**，
没有再次reboot或其他分区写入。原#164精确救援对已重新核hash但未刷。
照片review存`dist/trial169-encrypted-adapt-20261120-231516/photo-analysis/REPORT.md`：
SID5/0x104(PMIC_TYPE) transaction failed状态0x3(DONE+FAILURE)→WARN_ON→pmic-spmi probe -EIO，
不是timeout；同错误在成功到shell的#164中也出现，不能当唯一重启根因。
照片随后继续到~20.02s：repeater probe成功、UFS开始probe、USB glue到step3。
未拍到ICE profile/USB configured/最终panic或watchdog重启报文，最终故障点仍未知。
本包`runtime-status.json`和trial的`runtime-result.json`明确failed，host validation不覆盖实机失败。

**23:19 更新：用户明确要求“刷入”后已完成受控试验写入，启动结果仍待采集。**
唯一 `2e5e4cfd/liuqin/slot a/unlocked yes/is-userspace no`，容量现场核验
boot_a=0xC000000、vendor_boot_a=0x6000000。先预启动唯一 root 被动 reader，确认
reader_ready/port6-1/serial/euid0与PID，再重新核对身份和hash，成对刷入下述#169镜像，
两次Sending/Writing均OKAY，槽仍a，23:19:10普通reboot OKAY。本次未擦misc/data/keys、
未切槽、未写其他分区；fs闸关闭。当前持久证据目录：
`dist/trial169-encrypted-adapt-20261120-231516/`，`flash.log`/`flash-result.json`/
`reader-preflight.json`/冻结reader-tool与root `capture/`。采集wait300s+capture240s、
max2段，外层timeout570s。启动是否成功/ICE是否注册不能由写入OKAY推断。

- 用户先要求回滚并删除实验改动，随后重新要求“继续改，适配”；本次只进行源码、测试、构建与打包，
  **没有自动刷机、重启、擦分区、关闭 watchdog 或放行 fs**。
- 设备最后一次已知写入组合是 `boot_a`=`dd672d8aecb1701b5886652339e941798ec2e7589b4fa519035315f971062484`
  与 `vendor_boot_a`=`159b5a67ceeb42d902deb6c818c9520a474e87713a2614bcb7cbb648ca41f913`（ufscap）。
  该组合能提供诊断日志，但仍有 vold/blk-crypto Oops，**不是正常启动/长期稳定版本**；当前设备未重新核验。
- 新候选 `dist/bringup-normal-encrypted-adapt-20261120/` 已完整构建、打包和独立解包核验，**未刷**：
  - boot.img：54308864 B，SHA256 `616d51bddae4086be79635ad1cc17c2b8205f326e3bdef249df35c6dfdcf41bf`。
  - vendor_boot.selfdt.img：18046976 B，SHA256 `4f8510b2073be33db3239ab3a97f9034f2ce24e55bc7c387a4315f85a39f5622`。
  - Image：52578816 B，SHA256 `2c8f3d17c38e372fb16641950323a03493b7658d99f34478d32e280c5249cd33`，
    UTS `#169 SMP PREEMPT Fri Nov 20 23:07:02 CST 2026`。
  - `.config` SHA256 `c1726fb8e026b73569ec5b260726fc1cc704976f9a4d4c757ec4eb05b5dfae0e`；
    `Module.symvers` SHA256 `72b89adfce18affa36ae6c5f2669dc4f26549eb0313fe9b96ec6caf82430fa38`，均与 #168 基线一致。
- 采用全新 `O=/tmp/opencode/liuqin-encrypted-adapt-out-20261120`、Android clang-r510928、`make -j16 Image modules`。
  370 基线驱动重新编译，全部 ELF layout/vermagic/22275 导入 CRC/依赖验证通过；加上新 #169 preserve 共 371 模块。
  未加入 graphics/GPU/pstore/旧 5.10 模块，也未重新加入之前不完整的 QSEECom port。
- 全套 **411 tests OK**；native ASan/UBSan 覆盖 dm-default-key 生命周期、ICE 绑定/引用、UFS capability 错误传播。

### 本次窄修正

1. `drivers/md/dm-default-key.c`：增加内部 `key_started` 状态，仅在 `blk_crypto_start_using_key()` 成功后驱逐密钥。
   拒绝 wrapped key/分配失败/参数失败的清理不再访问未初始化 fallback。
   保留真实 `-EOPNOTSUPP`，不允许将 wrapped key 交给软件加密冒充硬件支持。
2. `drivers/soc/qcom/ice.c`：仅在 `qcom,ufshc` consumer 上兼容旧 `ufs_ice` resource 名。
   同一 helper 用于取得和释放，避免旧式 consumer 路径错误 `platform_device_put`。
   不额外开时钟、不修改 HWKM、寄存器序列或 SCM 调用；UFS 仍管理自身时钟。
3. `drivers/ufs/host/ufs-qcom.c`：真正传播 `ufshcd_qti_hba_init_crypto_capabilities()` 的初始化错误。
4. `prepare_module_handoff.py`：默认 fs 闸关闭；只有显式 `--release-fs-guard` 才生成放行 rc（本包未使用）。
   新增/覆盖模块检查 root UID、regular type、nlink=1、输出与 manifest 字节匹配，缺 dep 文件正常拒绝。
   `test_init_syscalls.py` 已与回滚后简单 exit 日志对齐，不重新加入 pc/lr/stack 探针。

### 对此前记录的纠正（不得继续当作既定事实）

- `ksize=100` 由 `%u` 打印，是 **100 字节**，不是 0x100/160 字节。dm-default-key 表拿到 wrapped key
  不证明 Keymaster HAL 注册成功，也不证明 QSEECom 端到端可用。
- NULL profile 与 `UFSHCD_CAP_CRYPTO missing` 有真实证据，旧 DT resource 名不匹配也已源码确认；
  但此前“立即 fastboot=ICE 时钟未开导致总线挂起”的说法没有足够证据，不能当根因。
- USB 栈快照确认 PID1 在 `flush_work` 等待，但 worker 的 `msleep(20)` 循环有 1000 次上限（约20秒）；
  不能仅凭一次快照称“永久死锁”。本包保留原同步 flush，不重复删除它或设 persist USB 属性。
- first-stage preserve 源检查要求 UID0；用主机用户 `cpio -o` 重打会产生 UID1000，之前 errno=-22
  不能直接当 digest 错误。工具现在 packing 前检查 ownership/type/links，并保留其他归档记录字节。
- 没有 `F2FS-fs` 日志可能是尚未执行到 f2fs 挂载，不能据此证明 `/data` 已兼容/已解密；仍不格式化。
- 正常 CDC 控制台端口一直按 **6-1**；host fastboot 出现在 bus7 不代表 CDC reader 应改为7-1。

### 主机重启恢复与持久化

- 一次 #169 全量构建于20:30完成，但服务器/主机重启清空 `/tmp`（tmpfs），该输出与临时日志丢失。
  源码未重复修改；23:07用新 O=恢复构建成功，全部日志/模块/manifest/CPIO/镜像存入持久 `dist/`。
- 更早输出已逐文件 hash 保存在 `dist/host-output-archive-20261120-202407/`，未删除历史源码/用户构建。
- 后续以候选目录的 `rebuild.py`、`kernel-build-result.json`、`host-tests.log`、`module-validation.json`、
  `independent-verification.json` 与 `validation-summary.json` 为准。重建脚本拒绝覆盖已有产物。
- 下一受控试验须重新授权、预启动单 reader 并确认 ready、完整身份/槽a/解锁/容量/hash核验，
  **只成对刷 boot_a+vendor_boot_a**；本包第一轮 fs 闸必须关闭。没有实机证据前不宣称 ICE/ADB/data 成功。

## 状态
- 设备原#164已恢复并确认健康：liuqin/_a/UID2000 shell/u:r:shell:s0/Enforcing。
- 本轮只做普通重启+只读采集，未写镜像/擦/切槽/放行fs/加载旧模块。

## 新证据（本轮取得）
1. **可靠早期日志采集已实机验证**：`capture_usb_console_series.py` 预启动reader→重枚举
   (gen64→65)→root新节点读取，成功。产物 `dist/early-capture-164-20261120-152902/`：
   console-02.log 371082字节/4597行，SHA256 `8b3d32fbcb111d9fd37b928a6144ed9c858d3a0ac2ddf3756c34940589b90941`。
   补上交接§55"重枚举/root仅合成测试"的缺口。
2. **5.10 vendor模块失败的精确报错**（37.98s，kcmdlinemodprobe.rc:16）：
   `module mdt_loader: .gnu.linkonce.this_module section size must match the kernel's built struct module size` →
   `Exec format error`(-8)；`liuqin: usbfail mdt_loader.ko load failed (-8)`。
   msm_sysstats.ko 同样失败。
3. 干净#164时间线：first-stage GKI模块(6lowpan…ufs-qcom/usb_bam)全部成功；
   `registered sysstats version 2`(8.648s)=6.6的msm_sysstats成功；vendor 5.10加载在37.98s失败；
   hwinfo 95.8s退出后console沉降。spmi-pmic-arb(16.79s)/workqueue __queue_work(24.80s)两处非致命WARN仍在。

## 结论
- 阻塞点仍是5.10 vendor模块(.gnu.linkonce.this_module段尺寸 vs 6.6 struct module不匹配)无法在6.6加载。
- "快修进桌面"不现实：完整链=模块交接→QSEECom/Keymaster→/data解密→APEX/zygote→display/GPU仍未解决；
  #166/#167/#168均无失败日志即重启，根因未定，盲刷=重复失败。
- 真正的加速点：现在有可靠早期采集，下一次受控试验能拿到失败正文(不再0字节)。

## 下一步（待用户决定）
A. 主机只读分析 vendor_modprobe.sh / kcmdlinemodprobe.rc 加载链，定位为何有6.6模块仍去加载5.10，
   设计最窄修正并host验证。
B. 用可靠采集重新受控试验#168(或修正后的#169)拿失败正文——需用户明确决定+完整刷写协议。

## #168 受控重试（可靠采集成功，已拿到此前缺失的失败正文）
- 只刷boot_a+vendor_boot_a(#168 hash 99ca00c3/830a2477核对OK)，预启动reader，已回滚#164。
- **产物**：`dist/trial168-capture-20261120-154848/`；console-01.log 424979字节 SHA256
  `e1a081ca8f4116769f173b8af2c2ce8b2007f0223004b6645b181d60774a118a`（真实#168启动正文）。
- **type-bit修复确认生效**：383 inode类型/权限三阶段readback全过(目录0555/文件0444)；
  SELinux标签正确(vendor_file/vendor_configs_file)；second stage 27.95s；
  apexd-bootstrap 30.51s正常扫描/system/apex(#167的/vendor/apex EACCES已消失)。
- **新失败**：32.57s起vendor loader加载所有模块全部EEXIST(-17)，因6.6 GKI模块在first-stage
  已从ramdisk加载过，重复加载→海量`liuqin: usbfail ... -17`日志风暴。
- **重启**：日志33.5s静默停止，~42s无panic/watchdog/bark报文即重启，bootloop确认(segment2)。
- **推断(未证实)**：模块交接的modules.load重列已加载的6.6模块→EEXIST→vendor.all.modules.ready
  永不置位→boot卡死→看门狗重启。真正重启报文未在console捕获，需进一步确认。
- **下一步窄修正方向**：让模块视图不再重列已加载模块，或loader把EEXIST当成功。

## 用户新指令与完整路径（2026-11-20 追加）
用户要求"一直做直到正常启动"，并明确：**不存在的自己写，参考主线6.17、cupid(小米12/SM8450)与marble(小米13/SM8550)的6.6**。

### 关键事实：6.6 vendor模块已存在
`../android_kernel_xiaomi_sm8450-modules-6.6/qcom/opensource/` 已含开源6.6 vendor模块：
- display-drivers/(msm/DPU显示+hdcp)、camera-kernel/(相机,有未提交修改)、audio-kernel/(asoc/dsp/ipc)、
  video-driver/(venus)、cvp-kernel、eva-kernel、mmrm-driver、wlan。
- 交接§5"vendor display迁移有未提交代码，能构建但未硬件probe"=这些。
- cupid(SM8450)基本就是此repo；marble(SM8550)需另取参考。

### 完整启动路径（多阶段，非一步）
1. 模块交接：修EEXIST(不重列已加载模块)，让vendor.all.modules.ready正确置位。
2. 构建并集成6.6 vendor模块(display/camera/audio/video/wlan等)进vendor_dlkm/vendor_boot。
3. genuine QSEECom/Keymaster(5.10 donor在drivers/misc/qseecom.c，需6.6 userspace接口适配)。
4. /data解密 → 完整APEX/zygote/system_server → 正常display/GPU。

### 参考点
- 主线6.17：上游drivers/gpu/drm/msm/(DPU+Adreno)、drivers/clk/qcom等。
- cupid/marble 6.6：其他小米设备6.6 kernel vendor模块(marble需获取)。

## EEXIST 窄修（源码已完成，未重打包/未刷）
改动 `tools/liuqin/prepare_module_handoff.py:make_plan()`：打包的 modules.load 从"原317模块列表"
改为 `b"msm_sysstats.ko\n"`（仅首个已加载模块）。原因：6.6 GKI 模块已在 first-stage 从 boot ramdisk
加载，vendor loader 再列 317 项→全部 EEXIST(-17) 后台风暴→boot 卡死。保留单个已加载模块使未改的
vendor_modprobe.sh 仍能 `vendor.all.modules.ready=1` 且无后台风暴。原 317 列表仍存于 vendor_source/
vendor.modules.load 供审计。
- 同步更新 `tools/liuqin/tests/test_module_handoff.py` 两处断言；387 全套测试通过。

### 打包已完成（2026-11-20 16:2x）
产物目录 `dist/bringup-normal-modload-fix-20261120/`：
- boot.img 54308864 字节 SHA256 `ce81d907d139ce434c5a8fc6d318fd0eae160234cceb5a6f777afa3da2cb4a47`
  （内核=#168 Image 75a33771…、ramdisk=debug 3c6fc6b6…、bootconfig 与#168逐字节同；hash异仅header元数据）
- vendor_boot.selfdt.img 17993728 字节 SHA256 `f0a0f88d8733d15a6ece9480510f762d35cf2801a574f6a7d533df529d424a43`
  （解包确认 vendor ramdisk 内 liuqin_module_handoff/modules.load = "msm_sysstats.ko"）
- 内核 Image 未变(#168)，HANDOFF_KERNEL_BUILD "#168"，未动 modprobe/ABI/CRC/vermagic。
- 打包命令：prepare_module_handoff.py --kernel-copy --kernel-config kernel.config --expected-build 168
  （module_dir=370原模块副本，metadata 取自 baseline168 cpio，vendor_source=readonly-rec）
  → make M=preserve-module → llvm-strip --strip-debug → pass2 --input-ramdisk baseline168 --output-ramdisk
  → lz4 -l -12 → PLATFORM_DTB=... BOOT_RAMDISK=.../boot.ramdisk.debug FORCE_NORMAL_BOOT=1 pack-liuqin.sh
- **未刷**：待受控试验（预启动reader→身份/hash核对→只刷boot_a+vendor_boot_a→reboot→采集）。

### 待执行（重刷验证，需新 session 或继续）
1. 用新 prepare_module_handoff.py 重生成 vendor ramdisk cpio（modules.load 现为单模块）。
2. 重压 lz4 → 重打包 vendor_boot.selfdt.img（boot.img 内核 Image 未变，无需重建内核）。
3. verify-images.py 重核（需同步更新其 modules.load 期望）。
4. 受控重刷 boot_a+vendor_boot_a + 可靠采集验证（预启动 reader→刷→reboot→抓）。

### 不确定点（如实）
#168 重启是"静默"的(无 panic/watchdog 报文)。EEXIST 风暴在 32.9s 结束，但重启在 ~42s，
间隔~9s；真正重启根因未 100% 证实(=EEXIST 风暴 vs fs_guard stop + watchdog 阻塞)。
本窄修消除 EEXIST 风暴是必要的，但可能不是唯一重启原因；下次有日志再证。

## 2026-11-20 16:4x 重大发现：`FORCE_NORMAL_BOOT=1` 是 init exit(127) 的真因

### 证据链
1. 刷 `dist/bringup-normal-modload-fix-20261120/`（boot ce81d907 + vendor f0a0f88d）后
   设备 panic：照片显示 `Attempted to kill init! exitcode=0x00007f00`，即 PID1 主动
   `exit_group(127)`。串口**未**枚举（reader 等满 600s），只能靠 framebuffer 取证。
2. 在内核 `arch/arm64/kernel/syscall.c` 的 PID1 exit 钩子加探针（打印用户态 pc/lr/sp +
   6 个栈字，并写入 liuqin_fb_note_fault 置顶显示），重建 Image `0cac2828…`
   （clang-r510928/clang 18，`.config`=c1726fb8…，UTS `#168 …`），只刷 boot_a 复现。
3. 探针给出：`pc=0x442048 lr=0x420adc`（`_exit(127)` 调用点 0x420ad4），panic 屏同时给出：
   ```
   init: Loaded 371 kernel modules took 15570 ms
   init: Switching root to '/first_stage_ramdisk'
   init: [libfstab]dt_fstab: Skip disabled entry for partition vendor
   init: [libfstab]ReadFstabFromDt(): failed to read fstab from dt
   init: [libfstab]ReadDefaultFstab(): failed to find device default fstab
   init: Failed to create FirstStageMount: failed to read default fstab for first stage mount
   init: Failed to mount required partitions early ...
   init: exit_group(127)
   ```
4. 对比 #168/#164/原厂镜像：`grep -c force_normal_boot` 全为 0；本轮镜像 boot=1、vendor_boot=2。
   差异来自打包时传了 `FORCE_NORMAL_BOOT=1`（pack-liuqin.sh 会写
   `androidboot.force_normal_boot=1` 进 bootconfig）。
5. AOSP `init/first_stage_init.cpp`：`ForceNormalBoot()` 为真时执行
   `SwitchRoot("/first_stage_ramdisk")`，随后 `DoFirstStageMount()` 失败即
   `LOG(FATAL) << "Failed to mount required partitions early ..."` → init 退出 → panic。
   与设备日志逐字吻合。

### 结论
- 本轮 panic **与 vendor 模块无关**；是打包参数引入的回归。
- 去掉 `FORCE_NORMAL_BOOT=1` 后 vendor bootconfig 与 #168 **逐字节相同**。
- **EEXIST 风暴是否被 modules.load 窄修消除，仍然未知**（旧 boot 未到该阶段/未采到日志）。

### 新产物
- `dist/bringup-normal-initexit-probe-20261120/`：探针内核 boot.img `0723d793…`
  （内核 0cac2828…，其余与 #168 同）。
- `dist/bringup-normal-noforceboot-20261120/`：去掉 force_normal_boot 的验证镜像
  boot.img `f2ac6aaf…` + vendor_boot.selfdt.img `2893dba8…`
  （vendor bootconfig 与 #168 逐字节同；modules.load=msm_sysstats.ko；fstab.qcom 在）。
- 16:49:03 已刷这两张到 boot_a+vendor_boot_a 并重启，reader 窗口 840s，采集中。

### 操作教训
- ACL 守护为 900s 有界；上一轮在启动前 5s 到期，导致 reader 拿到 EACCES → 误判"未枚举"。
  下次务必先开新窗口再刷，并核对 `reader_ready` 后再 `fastboot reboot`。
- 该轮回滚对仍是 #164：boot `70bfcd38…` + vendor_boot `995f80c9…`。

## 2026-11-20 17:2x–17:3x：三个打包回归全部定位，模块交接首次端到端成功

### 三个打包参数缺失（都是我这几次用新 DIST_DIR 重打包时丢的，不是代码问题）
1. `FORCE_NORMAL_BOOT=1` → 写了 `androidboot.force_normal_boot=1`，导致 init 早 `SwitchRoot("/first_stage_ramdisk")`
   后 `DoFirstStageMount()` 找不到默认 fstab → `LOG(FATAL)` → `exit_group(127)` → panic。
   **必须不带**（#168/#164/原厂镜像 `grep -c force_normal_boot` 均为 0）。
2. `USB_SERIAL_CONSOLE=1` → vendor cmdline 缺 `console=ttyGS0 g_serial.use_acm=1 g_serial.n_ports=1
   g_serial.iSerialNumber=2e5e4cfd ignore_loglevel`，表现为 serial 为空、控制台 0 字节、"黑屏"。
3. `BOOT_CMDLINE="fw_devlink=permissive androidboot.init_rc=/dev/liuqin-module-handoff/init.rc"`
   → 缺它 handoff init.rc 从不被加载，vendor overlay / 模块 bind 全不生效。

### 干净内核
- 之前 16:39 用系统 clang 23 编、16:41 切回 clang 18 只重编少数文件 → LTO 内核是混合产物，不可信。
- 已用全新 `O=/tmp/opencode/liuqin-clean-20261120` + `toolchains/clang-r510928`(clang 18) 全量重编：
  Image `2c5221a8…`，52578816 B，`.config`=`c1726fb8…`（与 #168 参考逐字节同）。

### 实机结果（dist/bringup-normal-handoff-rc-20261120，boot `3d13944a…` + vendor `8b34f596…`）
- 第一段挂载恢复：`/`,`/system_ext`,`/product`,`/vendor`,`/vendor_dlkm`,`/odm` 全部 erofs 挂上。
- second stage 27.7s；apexd-bootstrap 30.3s 完成。
- handoff：`/vendor` 只读 overlay（lowerdir=vendor-lower:vendor-original）+ `/vendor_dlkm/lib/modules`
  tmpfs bind 均生效；28.4s 打印 "requested read-only vendor overlay/module binds"。
- **原厂 loader 真实成功**：31.6s `vendor.modprobe`(pid 392) 从 `/vendor_dlkm/lib/modules/` 加载，
  27 条、0 `Exec format error`、0 `EEXIST`，32.2s `exited with status 0`；init 因而越过 `wait_for_prop
  vendor.all.modules.ready 1`。未伪造任何 readiness 属性。
- 39.6s 到达 handoff 内**有意设置的 fs 安全停点**：`sys.liuqin.fs_guard_release` 未设 → 未做 mount_all，
  `/data` 未挂载。这是设计行为，不是故障。
- 现状：init 之后以 ~60s 节奏重试 `vendor.qseecomd` 等 vendor 服务；`fchmod EBADF` 刷屏（syscall 52）很大。
  `getprop init.svc.vendor.modprobe` 显示为空是 shell 属性读权限/oneshot 语义所致，日志已证明它跑过。

### 下一步（需要用户决策，属安全策略变更）
- 当前唯一挡住 `/data`/vold/zygote/system_server 的就是这个 fs 安全停点。
- 放行方式：新一轮镜像在 handoff init.rc 的 early-init 里 `setprop sys.liuqin.fs_guard_release 1`
  （或在镜像中显式设置该属性）。这等于允许 `mount_all` 与 userdata 挂载，**必须用户明确批准**，
  且批准前应把 overlay 的 SELinux 标签/可见文件集作为证据补齐。

## 2026-11-20 17:35–17:4x：用户批准放行 fs 闸；mount_all 成功；卡点推进到 Keymaster

### 改动
- `prepare_module_handoff.py` 的 wrapper init.rc：early-init 末尾新增
  `write /dev/kmsg "fs gate RELEASED (explicit approval); mount_all may run"` +
  `setprop sys.liuqin.fs_guard_release 1`；`on fs` 保留原 gate 两行（审计标记）并在 wait 后
  新增 "fs gate passed; installed mount_all allowed"。仍**不设置**任何 readiness 属性。
- 测试：把两处 `assertNotIn("setprop", rc)` 收紧为“只允许 `setprop sys.liuqin.fs_guard_release 1`，
  且禁止出现 modules.ready 的 setprop”；`test_init_syscalls` 的 mock 补 `sp/pc/__user/get_user/
  liuqin_fb_note_fault` 并更新 3 处期望字符串。**387 项全过**。
- 模块用 clang 18 重编（preserve .ko 408304 B），vendor ramdisk 重生成、lz4、重打包。

### 产物与实机结果
- `dist/bringup-normal-fsrelease-20261120/`：boot.img `3d13944a…`（与上一轮同，cmdline 含
  `androidboot.init_rc=/dev/liuqin-module-handoff/init.rc`）、vendor_boot.selfdt.img `61a18f34…`。
- 17:35:52 刷 boot_a+vendor_boot_a 并重启；串口全文 487083 B（`liuqin-test-fsrelease-20261120`）。
- 时间线：30.9s `fs gate RELEASED`；42.6s `fs gate passed; installed mount_all allowed`；
  42.7–43.4s mount_all 挂载 metadata(sda21 ext4)/sde12/sda34/erofs sda27 等；
  43.6s init "Top-level directory needs encryption action … /data"；45.9s `vdc: cryptfs mountFstab`；
  46.9s 起 vold 每秒等待 `android.system.keystore2.IKeystoreService/default`。
- **0 条 `F2FS-fs` 错误、0 条 `Unsupported` 相关 f2fs 报错** → 再次证明“换 6.6 必须格式化 data”
  在 f2fs/压缩层面不成立（本内核已开 LZ4/LZ4HC/LZO/LZORLE/ZSTD 全算法）。
- 仍未启动：zygote/system_server（被 /data 解密阻塞）。

### 下一个真实瓦点：Keymaster / QSEECom
- keymaster@4.0 HAL 接口反复请求；`init: Too many pending control messages, dropped 'interface_start'
  for 'android.hardware.keymaster@4.0::IKeymasterDevice/default'`。
- 6.6 树里只有 `drivers/misc/qseecom_proxy.c`（`CONFIG_QSEECOM_PROXY is not set`）和
  `include/linux/qseecom_kernel.h`；**没有 /dev/qseecom 设备驱动**；371 个 6.6 模块里也没有
  qseecom 模块；原厂 5.10 列表里是 `qseecom-mod.ko`、`hdcp_qseecom.ko`（不可用）。
- 可参考源码：`../liuqin-5.10-oss/drivers/misc/qseecom.c`（9835 行）+ `compat_qseecom.c`。
- 建议路线：优先取 cupid(SM8450)/marble(SM8550) 的 6.6 内核里的 qseecom 实现（GKI 模块化版本），
  而不是直接移植 5.10 的 9835 行；拿到后按同 O=/同 config/clang18 编成模块，加入 ramdisk 加载列表，
  再验证 /dev/qseecom → vendor.qseecomd → keymaster HAL → vold 解密。

### 补充：cupid 6.6 上游核查（2026-11-20 17:5x）
- 用户提供 `cupid-development/android_kernel_xiaomi_sm8450-6.6`（分支 `lineage-24.0-6.6`）与
  `tgiraud2007/...`（同分支）。稀疏克隆后全树检索：**只有** `qseecom_proxy.c` 与
  `include/linux/hdcp_qseecom.h`、`include/linux/qseecom_kernel.h`、`include/soc/qcom/qseecom_scm.h`、
  `include/soc/qcom/qseecomi.h`、`include/uapi/linux/qseecom.h`，**没有 qseecom 主驱动**
  （`drivers/misc/Makefile` 只有 `qseecom_proxy.o`）。说明 6.6 上 qseecom 属于 Qualcomm 的 DLKM
  源码，不在 GKI 树内。
- 尝试移植 5.10 驱动的前置障碍（需处理，不能直接 copy）：
  `#include <linux/ion.h>`、`<linux/msm_ion.h>`（6.6 已移除 ION，改 dma-buf heap）、
  `<soc/qcom/subsystem_restart.h>`、`<crypto/ice.h>`、`<misc/qseecom_kernel.h>`（6.6 路径为
  `include/linux/qseecom_kernel.h`）。
- 结论：要么拿到 Qualcomm/厂商 6.6 的 qseecom 源码（最省事），要么做一次真实移植
  （ION→dmabuf heap、subsystem_restart 去掉、ICE 适配、头文件路径）；这是当前唯一关键路径，
  因为 zygote/system_server 依赖 /data 解密，而解密依赖 keymaster→qseecom。
- 又核查了 `LineageOS/android_kernel_xiaomi_sm8450`（lineage-24.0）：`drivers/misc/qseecom.c` 存在，
  但该树 `Makefile` 是 **VERSION=5 PATCHLEVEL=10**，仍是 5.10，对 6.6 无帮助（只证明公开树里
  没有现成的 6.6 qseecom）。
- 备选快路（需用户明确批准、且会丢数据）：在 overlay 的 fstab 里去掉 /data 的
  `fileencryption=...`，并格式化 /data 为**不加密** f2fs，使 vold 不依赖 keymaster 即可挂载，
  从而让 zygote/system_server 起来。代价：/data 全部数据丢失、失去加密；
  收益：绕过当前唯一硬阻塞，能尽快验证框架层。二者只能选一。

## 2026-11-20 17:4x–18:0x：用户选 A，qseecom 驱动 6.6 移植成功（已打包待刷）

### 移植结果
- 来源：`../liuqin-5.10-oss/drivers/misc/qseecom.c`（9835 行）+ `compat_qseecom.h` +
  `include/misc/qseecom_kernel.h`。
- 编译通过（`qseecom.ko`，strip 后 439888 B，vermagic `6.6.144-4k+`，导入 `DMA_BUF` 命名空间）。
- 为编译所做的 6.6 适配（均在源码内注释说明）：
  1. 去掉 `<linux/ion.h>`/`<linux/msm_ion.h>`（实际只用 dma_buf_*，无 ION 分配）；
  2. 去掉 `<soc/qcom/subsystem_restart.h>`（无实际调用）；
  3. `<misc/qseecom_kernel.h>` → 使用 5.10 的 QTI 头（6.6 的 `include/linux/qseecom_kernel.h`
     是给内核客户端用的 drv_ops 版本，语义不同）；uapi `linux/qseecom.h` 与 5.10 仅注释差异，ABI 同；
  4. `dma_buf_vmap/vunmap` 改为 6.6 的 `iosys_map`；
  5. `class_create(THIS_MODULE, x)` → `class_create(x)`；
  6. 两处 `-Wimplicit-fallthrough` 加 `fallthrough;`；
  7. 旧 ICE `qcom_ice_setup_ice_hw()` / `qcom_ice_set_fde_flag()` → 显式 warn + `-EOPNOTSUPP`
     （只影响 FDE 全盘加密路径，FBE/keymaster 不经过）；
  8. `pfk_fbe_clear_key()` → `-ENODEV` 桩（PFK 驱动不在 6.6）；
  9. 32 位 compat ioctl 未移植（`copy_in_user`/`compat_alloc_user_space` 已移除），
     `compat_qseecom_ioctl` 返回 `-ENOTTY`（keymaster HAL 是 64 位）。
- 设备树已有 `qcom,qseecom` 节点与 `qseecom_region`/`qseecom_ta_region`，可 probe。

### 打包与待验证
- `dist/bringup-normal-qseecom-20261120/`：boot.img `3d13944a…`（干净内核，未变）、
  vendor_boot.selfdt.img `17f43d44…`（vendor ramdisk 含 `lib/modules/qseecom.ko`，
  `modules.load` 第 275 行含 `qseecom.ko`；manifest 379 文件；preserve .ko 409240 B）。
- 因为 baseline 归档一致性检查，qseecom.ko 是预先并入 baseline（并补 `modules.dep` 行）后
  再走 prepare_module_handoff 的 pass2；baseline 副本在 `/tmp/opencode/baseline-qseecom.cpio`。
- 尝试过“内置”方案：`CONFIG_QSEECOM=y` 会因 `CONFIG_QCOM_SCM`（tristate 且被其他模块
  select）强制 =m 而链接失败（qtee_shmbridge/qcom_scm_qseecom_call/hyp_assign_table），
  需连锁把 SMEM/SMMU 等改成内置，改动过大，已放弃并恢复 `.config`=c1726fb8。
- 下一步：刷 boot_a+vendor_boot_a → 验证 `/dev/qseecom` 出现、`vendor.qseecomd` 启动、
  keymaster HAL 可用、vold 解密 /data。

## 2026-11-20 19:2x–19:4x：dwc3 死锁修复 + ICE 绑定修复（进展很大，但有新卡点）

### 已修好并实证
1. **PID1 卡死根因**（40s 内核转储）：`init` D 在 `flush_work(&mdwc->sm_work)`，因为
   `dwc3_otg_sm_work → dwc3_otg_start_peripheral` 的 PHY/runtime-PM `msleep` 长时间不返回。
   修复：`dwc3_ext_event_notify()` 去掉同步 flush（workqueue 本身保证同一 work 不并发）。
   修复后 PID1 42s 为 `state:R`，`vold` 正常启动。
2. **BCB**：一次 `fastboot erase misc`（用户批准）解除 recovery 循环，slot 仍 a。
3. **vold 的 blk-crypto 崩溃根因**：日志
   `mode=1 dun=4096 ksize=100 ktype=2(WRAPPED) prof=0x0 bdev=sda` → UFS 无 crypto profile；
   诊断显示 `liuqin-ufs-crypto: UFSHCD_CAP_CRYPTO missing`。
   根因：6.6 `of_qcom_ice_get()` 只认 reg 名 `"ice"` 或 `qcom,ice` phandle；liuqin DT 是旧式
   `reg-names="ufs_mem","ufs_ice","ufs_ice_hwkm"`。修复：兼容 `ufs_ice`（并同步 `qcom_ice_put`）。
4. **qseecom 移植**：编译通过并 probe，`qsee_version=0x1402000`。
5. 打包工具新增 `--extra-module`（新增/替换模块、同步 load/dep、更新 manifest、保持其他记录
   字节不变）；387 测试全绿。

### 当前卡点（本段结束状态）
- 修好 ICE 后：`dist/bringup-normal-icefix-20261120/`（boot `dd672d8a…` 不变，vendor_boot
  `bcb148c4…`，覆盖 qcom_ice/ufshcd-crypto-qti/dwc3-msm/qseecom）。启动到 ~20.7s 可见
  `ufs_qcom_ice: ICE v2.1`（注册成功），随后重启；之后多次启动**串口完全不出现**
  （无 0525:a4a7 / 无 adb / 无 fastboot）。
- 同屏还有 `pmic_arb_wait_for_done [spmi_pmic_arb]` 超时告警（此前也存在，非本次引入）。
- **USB 端口会变**：曾从 `6-1` 变成 `7-1`；采集前必须先查
  `/sys/bus/usb/devices/*/idVendor` 确定当前端口，否则 reader 完全看不到串口。

### 下一步（二分 + 可回退，设备需先回 fastboot）
1. 先把 `vendor_boot_a` 回退到 `159b5a67…`（ICE 修复前，稳定出串口、稳定卡 vold）；
2. 仅启用 qcom_ice 的 `ufs_ice` 别名（其余模块回退），判断 20s 后重启是否由该修复引起；
3. 若确认，则给 qcom_ice 加可切换开关（DT 属性/模块参数），默认关闭，保证始终能拿到串口。


### 首次实机验证（17:52 刷 vendor_boot_a `17f43d44…`，17:53–17:58 采集 `ebcc2f61…`，289380 B）
- **qseecom 内核侧成功**：
  ```
  [12.32] qseecom: loading out-of-tree module taints kernel.
  [12.35] qseecom soc:qseecom@c1700000: assigned reserved memory node qseecom_region
  [12.36] QSEECOM: qseecom_init_control: qseecom.qsee_version = 0x1402000
  [12.38] QSEECOM: qseecom_retrieve_ce_data: Device does not support PFE/FDE
  ```
  （PFE/FDE 不支持是正常；FBE 不走该路径。）
- **但本次引导在 init 第二阶段 ~27.3s 静默卡住**：最后 T1 日志是 cgroup 设置阶段
  （`cgroup: Unknown subsys name 'schedtune'`、`init: syscall 64 failed (-22)`），
  之后 3 分钟无 init/vold/keystore/keymaster 输出；未到 `on fs`/mount_all。
  上一轮（未加 qseecom.ko）同样位置能继续到 vold/cryptfs，所以这是**新增 qseecom.ko 后的回归**，
  需要排查（可能点：模块加载顺序/计数、baseline 重打包后的归档属性、qseecom 在 first-stage
  创建设备节点引发 ueventd 相关阻塞）。
- 待办：定位 27.3s 卡点（建议：下次采集时同时抓 `/proc/1/stack` 不可行——此时无 shell；
  可先用 `sysrq` 或把 init 卡点前后更多日志级别打开；也可先只回退 baseline 的 cpio 属性差异做对照）。
