# liuqin 6.6 刷机说明（官方 HyperOS + 6.6 内核）

> **2026-11-22 11:20：display/GPU/MMRM已加入fs-release v3候选（主机核验通过，未刷）。**
> v3 `dist/bringup-normal-qseecom-fs-release-v3-20261122/` 把msm_drm.ko/msm_kgsl.ko/msm-mmrm.ko放进vendor_boot ramdisk（长期归宿，vendor_dlkm 27MiB不搬）。
> boot/Image/371驱动字节同#176；vendor_boot 17.3→20.4MiB(96MiB内)；ABI vermagic/layout/import全对，672 host tests过。未实机验证display运行时。

> **2026-11-22 10:51：受控fs试验完成，/data经原vold真实挂载成功，gate通过；显示/UDC/sda34故障与transport/data仍待查。**
> nowinstalled=fs-release v2（boot16083cb5…/vendor88ece46b…）；双Sending/Writing OKAY、postslota、ordinaryboot1、reader exit0/2064459B/0ttywrites。
> 实机43.456646s gate passed、58.889017s vold __mount /dev/block/mapper/userdata→/data f2fs=0,during time 242ms、fscrypt XTS blk-crypto(native)、10listener含8194。
> 挂载成功≠crypto方法逐条成功；SurfaceFlinger/zygote重启、syscall35(-16)/configfs g1、sda34 EXT4 bitmap/ENOSPC待查，不推userdata损坏、不清data/misc。
> 初版host解析漏timing格式，已修matcher并重析，旧分析保留；671完整hosttests过。

> **2026-11-22 10:03：自动bootloader完成核验，受控fs试验一体式后台作业启动；actualflash/capture结果待自动通知。**
> stage `dist/trial176-fs-release-20261122-100340/` pair16083cb5…/88ece46b…，sole reader→freshidentity/hash/caps→paironly→postslota→ordinaryboot1。
> 本trialfsrelease/reader/ordinaryboot已明确批准；不清data/misc/keys/format/其他partition/切槽/自动回刷，capture期间不新增设备命令。
> launch本身不是flash/fs/data成功；待真实intent/result，不轮询或重放。旧日志/failedout/package均保留。

> **2026-11-22 10:00当前：fsrelease v2独立核验通过、未刷；自动切bootloader已永久批准，新模式作业等待自动结果。**
> candidate `dist/bringup-normal-qseecom-fs-release-20261122-v2/` boot16083cb5…原字节同/vendor88ece46b…；372modules/22411+47CRC/379manifest原BTF全核。
> 原#176kernel+371drivers/crypto/fstab/ABI不改，only wrapper显式release+matchedpreserve；不是#177，failedBTF/false-echo包全保留。
> 查询/核验pair/自动bootloader standing许可；本trial fsrelease/soleboundedreader/ordinaryboot已明确批准，不清data/misc/keys/format，不切槽/自动回刷。
> 当前只有transitionjob在运行，未认成功/未设备刷写，不轮询或重发；通过后readerready先于freshidentity/hash/caps和pairflash。

> **2026-11-22 08:55：本次受控fsrelease/sole reader/普通boot已明确批准；只读protectedview核验通过，尚未刷或放行。**
> fstabh11720aa7…/wrapperf8d90d46…与closed#176完整字节匹配，ROvendor/RAM/modulemountview一致，无/data mount，metadata仍已RW。
> 669完整hosttests过；原/tmpO不在，newO真实ABI重建后台中（不轮询），pack须保留原#176Image/371drivers，只改initrelease+matchedpreserve。
> 本trial禁止主动清data/misc/keys/format；原加密/SELinux/ABI/watchdog不改，fs放行需候选核验和实机日志，不能从批准就认crypto成功。

> **2026-11-22 02:34当前：现有#176已普通启动一次，9listener再次accepted；四security AIDL实际list已证，仍未放行fs。**
> 不新编译/重刷/清data或misc；reader退出0、445857B/5599lines/SHA777df2c5…；normalinit/Enforcing/bootstrap/HWKM保持。
> 后续standingquery读取fixeddumpsys/logs/ps全status0，UID2000/#176/liuqin/_a，raw36161B/SHA45c15dbe…、tty1841B。
> IKeyMintDevice/IRemotelyProvisionedComponent/ISecureClock/ISharedSecret default实际列出，不仅VINTF声明；**不当TA/transport/data成功**。
> HIDL登记仍未知，logcat所选窗口0记录/WCHAN0不当没错误或死锁；voldfind AVC是queryshell而非voldcrypto失败。
> 无后台，无新flash/cleanup；fsrelease仍单独授权，metadata33.91s闸前RW/journal，closed非零写屏障。
> 证据 `dist/trial176-atomic-observe-20261122-021922/capture-analysis/REPORT.md` 及registry022638/analysis/REPORT.md。

> **2026-11-22 02:19：新一次现有#176观测已批准并启动一体式后台作业，结果待自动完成通知。**
> 新stage `dist/trial176-atomic-observe-20261122-021922/`，只sole bounded reader+一次ordinaryreboot；不刷相同pair/不清data或misc/fs不放行。
> 本条仅记录launch，不提前认reboot/正常启动/crypto成功；reader结束前不启动consolequery或第二reader，不轮询或重放intent。
> 之后按持续query授权取得固定列表日志，不再为query/配对刷入逐轮询问。

> **2026-11-22 02:06状态：现有#176普通启动尚未执行，reader等待到期0bytes/no_console，非kernel启动失败。**
> 前置reader被多次harness中断拖过ready窗口，重启guard在任何getvar/reboot前停；0写入/0cleanup，旧reader已结束无后台。
> 新一体式host启动脚本更新后syntax+19mock tests过（旧13版保留），未运行现场，不自动补开reader；query/pairedflash持续授权规则见下。

> **2026-11-22 01:47当前硬规则覆盖历史授权限制：查询与核验后boota/vendora配对刷入持续允许，不再逐轮询问。**
> 用户“硬规则：一直允许查询与刷入，可以清理data、misc”；仍限定2e5e4cfd/liuqin/slot a，不切槽/写其他分区/自动回刷。
> data/misc允许清理但本轮未选范围、未实施；不等于自动format/全擦userdata/misc，metadata及其他分区不在许可内。
> 普通重启、sole passive reader和fs放行仍单独决定。当前fastboot只读身份/caps通过，#176已装机，无新内核编译/刷写。
> registry新stage准备期因非consoleUSB拒绝，0tty命令；10getvar只读全OK，没重启/清理，不能认#176故障或BCB坏。
> 以后freshstage按持续查询授权，仍错误停/不重放failed或uncertain操作；原加密数据暂保持，见standing-authorization-20261122-014706.json。

> **2026-11-22 01:32授权更新：用户“待会编译完直接刷入测试”已记下一新核验候选boota/vendora配对刷入许可，未使用。**
> 限定2e5e4cfd/liuqin/slot a；当前仅hostlauncher修复，没有新内核编译或新镜像，不重刷相同#176。
> 不是registry重试许可；新现场preflight、唯一reader、ordinaryreboot和fs放行仍分别确认，不切槽/写其他分区/自动回刷。

> **2026-11-22 01:29最新：registry尝试未进入设备I/O；host包装语法失败已停，无自动重试。**
> 11-21 22:34:18 `python3 -c`整段compile失败/exit1，未import/ttyopen/prompt/ps/dumpsys/logcat；不能当HAL或console错误。
> failedstage `dist/host-qseecom-registry-query-20261121/readonly-registry-20261121-223242/` 原记录完整保留。
> filelauncher补拒query-started重放与缓存导入，19隔离tests通过；当前完整host657tests通过，二者分别记录，无新build。
> **新现场查询必须重新明确授权+新stage**；原query/reader/配对刷写/普通reboot许可不能继承，fs未放行。
> lastinstalled仍#176v2/slot a，host pair/sourcehash匹配；9listener accepted证据保持，HAL注册/TA/transport/wrappedkey/data仍未知。
> 本轮0新增目标命令，无sudo/ttyopen/后台任务。原加密/keys/ABI/watchdog保留，closed仍非metadata零写屏障。

> **2026-11-21 22:08最新：#176之后单独授权的一次只读查询已完成；无再刷写/重启/fs放行。**
> existing UID2000/#176/liuqin/_a/Enforcing身份通过，7固定sections，raw66280B/SHA96dfd3a7…，tty送4670B固定命令。
> qseecomd449/T459归属、Keymaster447/KeyMint448/QSEEComservice450及/dev/qseecom 0660 system:drmrpc/tee_device已实证。
> installed4rc+2xml完整hash核验、3rc只first320；protectedlistenerprops和firmware/部分VINTF被shell拒绝，空值不认notready。
> **仍未证HIDL/AIDL注册、TA/transport/wrappedprogram/data成功**。许可已使用，无后台或自动追加查询；lastpair仍#176v2。
> 证据 `dist/host-qseecom-contract-query-20261121/readonly-contract-20261121-215032/analysis/REPORT.md`；原加密/fsclosed保持。

> **2026-11-21 21:29最新：#176 v2采集已结束，9个真实listener注册被TZ接受；fs闸仍关闭。**
> boot`16083cb5…`/vendor`90defd84…`，21:19:07–09仅boota+vendora Sending/Writing全OKAY。
> readerPID387066/euid0先ready后核serial2e5e4cfd/liuqin/a/hash/caps，USB7-1/6-1peer一致；无第二reader/tty命令。
> 本轮逐项权限已使用，不延伸下一query/reader/flash/reboot/fsrelease，不自动回刷；fsclosed、原加密/keys保持。
> reader退出0，446902B/5608行、USBgen10、0ttywrites；9次fnid0x72000206/arginfo0x83 raw_a0=0/errno=0/secure_result=0。
> 原4项失败同请求已通过，实测map长度25600→28672、500/1024→4096；不触发legacy fallback。
> normalinit/Enforcing/5bootstrap/UFSHWKM保留，**不当daemon稳定/HAL/Keymaster/transport/data成功**。
> metadata/sda17在33.368402s recovery、33.378211s RW，fs闸49.430375s才拦截；closed非零写屏障。
> 无后台reader/新增设备命令；下一查询、刷写、reader、reboot和fs放行需分别新授权。
> 证据 `dist/trial176-qseecom-listener-20261121-211709/`；旧#175/失败#176package均保留。

> **2026-11-21 20:23：#176主机构建/独立核验完毕，尚未刷，lastinstalled仍#175v2。**
> 唯一候选 `dist/bringup-normal-qseecom-listener-20261121-v2/`，boot`16083cb5…`/vendor`90defd84…`。
> 626hosttests、19064exportsunchanged、372firststage/22411CRC+47preserve/379manifest通过；
> 修原listener mapped allocation wire长度，保持用户边界，新增opt-in32次有界raw SCM诊断，未扩大-EIO fallback。
> 原加密/keys/UFSHWKM/watchdog/ABI/DTB/init/fsclosed不变。metadatafirststage可能闸前RW/journal，非零写屏障。
> 用户新下一配对刷入授权未使用；现场只读核验、唯一reader、一次ordinaryreboot仍分别待确认，fsrelease未授权。

> **2026-11-21 19:29最新：#175真实QSEECom v2采集已结束；probe/正常init通过，4个listener注册SCM返回-22。**
> 用户分别批准现场只读核验/sole boundedreader/reboot；Sending/Writing双OKAY。新boot`363f24b0…`、
> vendor`a3ccb603…`，唯一候选`dist/bringup-normal-qseecom-20261121-v2/`；旧#174B/初版175保留不可自动复刷。
> 605hosttests/QSEECom90、19058existingexportsunchanged、372firststage/22409importCRCs/379manifest通过。
> fsclosed，保留原加密/keys/watchdog/ABI/DTB/正常init；metadatafirststageRW+journal风险已再次明确告知。
> reader已退出0，440459B/5557行、USBgen9、240s主动到期、0ttywrites。26.828680s真实QSEECom发布设备；
> 真实userspace注册8192/36864/49152/45056均在SCM返回处失败-22；**不当listener/HAL/Keymaster/data或长期稳定成功**。
> normalinstalledinit/Enforcing/bootstrap/UFS保留；metadata/sda17已在fs闸前journal recovery和RW挂载，不声称零写。
> #175本轮许可已使用，无postreboot设备命令。用户新“待会编译完新boot直接刷入测试”仅下一核验候选配对刷入，
> 下一现场只读核验/唯一reader/一次普通reboot仍分别确认，fsrelease未授权；不自动回刷。证据`dist/trial175-qseecom-20261121-191121/`。

> **用户最新纠正：之前rec是手动进入，非未知bootloader恢复故障。**
> 不再追ABL/BCB选择或建议清misc。当前#174B normalinit已证，继续host QSEECom/Keymaster适配；
> fsclosed，未新增设备命令/reboot/刷写/放行。任何新试验仍需新授权，保留原加密和密钥。

> **2026-11-21 #174B结果：正常installed init真实inode/hash通过，fs闸仍关闭。**
> generic/init=a4400f3d…，policy-stage installed/system/bin/init=9bb24ead…/EROFS/exe_match1，
> 两阶段recoveryENOENT，normalEnforcing/secondstage/bootstrap/UFSHWKMBIST通过；不当fullAndroid/data成功。
> qseecomd三次退出255，真正6.6userspace驱动缺口仍在，不能从status推SCMerrno/Keymaster注册。
> **原firststage sda17(metadata) R/W+EXT4journalrecovery在fs闸之前，closed不保证metadata零写。**
> 无agentformat/删key/直接metadatawrite，但不能声称所有persistentbytesuntouched。新fsrelease需另授权。
> lastpair仍#174B boota36038fa…/vendor3a4e9edf…，无postcapturedevicecmd/reboot/flash/新reader。
> 证据`dist/trial174b-boot-route-observer-20261121-160922/log-analysis/REPORT.md`；旧#174恢复route是前轮事实。

> **2026-11-21 16:12:05最新：用户“刷入”后#174B已成对刷入，slot a普通reboot，采集中。**
> boot_a=`a36038fa…`（仍kernel#174），vendor_boot_a=`3a4e9edf…`，两次Sending/Writing OKAY。
> sole rootreader/euid0/PID321717/sourcehash/锁先ready再write；liveidentity/capacity/hash/postslot全匹配。
> bootloader7-1 USB3和serial6-1 USB2 reciprocalpeer已实证，reader监听6-1，无第二reader。
> fsclosed，不写otherpartitions/清misc/data/keys/切槽/自动救援。运行来源结果pending，不能从OKAY认正常boot。
> 证据`dist/trial174b-boot-route-observer-20261121-160922/`。结束自动通知，不轮询/追加query/reboot。

> **2026-11-21 15:59：单独获选只读现场后，console无shellprompt；停止，#174B仍未刷。**
> USB6-1/serial/node/单reader校验通过，只发Ctrl-U+newline2bytes，未发identity/profilecommands。
> 排队日志974388B保留，不把kernel296..3477sbacklog算53min连续host观察；exe/hash/BCB仍未知。
> 下一#174Bpairedtrial仍需新授权+用户手动入fb，rootsole reader先ready+liveidentity/a/hash/capacity，
> 只boot_a/vendor_boot_a+ordinaryreboot，fsclosed；没有自动新flash/reboot/清misc或data/keys。

> **2026-11-21 15:47 audit纠正：#174进的是恢复userland，不是installednormalinit。**
> rootfslogd/recoverydomainhwservicemanager和82576KiBinitrd已见；genericboot/fstab/DTB与正常#164同。
> 保留原HWKM/UFS/BISTmilestone，fs仍closed，但先查ABL/runtimeinit来源；不由ENXIO认super损坏。
> 新#174B只读来源observer512tests/370drivers22280CRCs/47newimports/378manifest核验通过，**未刷**：
> `dist/bringup-normal-boot-route-observer-20261121/`，boot仍a36038fa…，vendor_boot=`3a4e9edf…`。
> 下一优先明确选择只读现场核对、不需先reboot；新pairedtrial/fsrelease均需新授权。“继续”不授权刷/
> 变mode/清misc/删recovery/动keys。本轮无devicecommands/reader/flash/reboot。详见host-boot-chain-review报告。

> **2026-11-21 15:10 最新结果：#174早期UFS/HWKM初始化实机通过，fs闸仍关闭。**
> 单段418148字节持续到kernel265.36s，240s采集正常到期，无观测重启；64初始slot返回（HWKMresetguard），
> BIST0x287匹配，ICE/HCE/UFS成功并进second-stage。**不代表真实密钥编程、/data解密或正常Android启动。**
> fs安全停点已到达未放行，Keymaster未找到且system_ext/product映射导入问题仍待审。证据：
> `dist/trial174-legacy-ufs-hwkm-20261121-145822/log-analysis/REPORT.md`。本轮未新增设备命令/重启/刷写/
> reader/回滚；下一分区试验或fsrelease须新明确授权，不从原“直接测”延伸。

> **2026-11-21 14:59:48 最新：#174已受控成对刷入并普通重启，采集中。**
> boot_a=`a36038fa…`，vendor_boot_a=`065b6012…`，两次Sending/Writing OKAY，slot核对仍a。
> 新候选479tests/CRC/独立核验通过，**legacy_ufs_hwkm=1、fsclosed**；只按原HWKM初始keytable契约，
> 不global skip真实清槽。reader先ready/euid0/6-1/serial/hash/唯一PID后写，现场identity/capacity/hash匹配。
> 证据：`dist/trial174-legacy-ufs-hwkm-20261121-145822/`。启动/HWKM/BIST结果待采集，未写其他分区/
> 擦misc/data/keys/切槽/自动救援。reader结束自动通知，不轮询或开第二reader。

> **2026-11-21 14:49最新：#173实机失败，两段510896字节均在首槽ICE eviction缺返回。**
> USB已配置、UFS variant/hba ready、profile cap1/64slots/wrapped，但use_hwkm0；最后
> `enter clear-slot-scm=0`，无最终panic/WD。证据trial173/log-analysis/REPORT.md；不复刷失败#173。
> 用户已手动进fb并指令“待会直接测”，下一#174 legacyHWKM=1/HCE真实错误传播候选正host构建，
> 通过独立校验后仍须唯一rootreader先ready+liveidentity/a/hash/容量，只写匹配两张。fs闸保持closed，
> 无切槽/misc/data/keys/自动救援；该授权不允许复刷#173或格式化data。

> **2026-11-21 14:27:33 最新：用户“刷入”授权，#173已成对刷入并普通重启。**
> boot_a=`679ed1d6…`、vendor_boot_a=`68b360a6…`，Sending/Writing均OKAY，postflash槽仍a。
> 唯一root reader/euid0/serial/port6-1/PID与hash先ready后才写；运行结果采集中，不宣称正常启动。
> 证据：`dist/trial173-postcap-usb-trace-20261121-142545/`。HWKM0/fsclosed，未擦misc/data/keys，
> 未切槽/写其他分区/自动救援。不要新增reader或盲复刷；采集结束自动通知。

> **2026-11-21 14:11:58 最新host候选：#173定位包已完整核验，未刷。**
> `dist/bringup-normal-postcap-usb-trace-crc-safe-20261121/`：boot=`679ed1d6…`，vendor_boot=`68b360a6…`。
> 468tests/371模块/22280导入CRC/378manifest/独立镜像及实际参数核验通过，baseline config/symvers不变。
> #173只补UFS post-cap和USB绑定/core观察点，不宣称重启修好；HWKM=0、fs闸closed。
> #172已被CRC闸拒包未刷；#171实机失败仍保留。此轮无新设备动作，下一试验须新的明确授权及完整安全检查。

> **2026-11-21照片更新：#171内核运行已确认，最后一帧后用户观察立即重启。**
> 末帧ICE v3.2.1/get/capability query均返回，最后UFS为`return crypto-capabilities errno=0`，
> 同时USB child `Adding to iommu group 10`（约21.06s）。无最终panic/reset报文，不能说卡在已返回的ICE。
> 照片分析见trial171/photo-analysis/REPORT.md。reader仍0字节，不等于kernel未运行。
> 本轮照片/服务器重启恢复没有新设备操作，失败#171不复刷，fsclosed/HWKM0/槽a保持原边界。

> **2026-11-21 09:52 最新：#171试验失败，设备只读确认回到FASTBOOT，槽仍a。**
> root reader到期`no_console`/0字节/0段/0open_errors，无内核checkpoint或reset报文。
> `dist/trial171-ice-hwkm-safe-20261121-094622/REPORT.md`/runtime-result记录失败；不由459tests/CRC
> 宣称正常启动。此次仅补只读状态检查，未复刷、未新增reader/重启/切槽、未自动#164救援。
> 当前仍装#171，HWKM开关0、fs闸closed；#164救援成对恢复待明确决定，不碰misc/metadata/data/keys。

> **2026-11-21 09:48 最新：用户“直接刷入就行”授权，#171已成对刷入并普通重启。**
> boot_a=`b801d9c5…`，vendor_boot_a=`a84f43cf…`，均Sending/Writing OKAY，槽核对仍a。
> 预启动唯一root reader/euid0/port6-1/serial核对ready后才刷，运行结果采集中，不宣称正常启动。
> 证据：`dist/trial171-ice-hwkm-safe-20261121-094622/`。459tests/22280CRC/独立核验通过，
> **legacy_ufs_hwkm=0、fs闸关闭**；无切槽/misc/metadata/data/keys/其他分区写入。
> #170定位对仍原hash未改，#164救援未刷。不要轮询或新增reader，不自动复刷失败包。

> **2026-11-21 00:36 最新：#170 UFS/ICE checkpoint诊断包已host核验，未刷。**
> `dist/bringup-normal-ufs-probe-trace-20261121/` boot=`fdccbe16…`，vendor_boot=`941f1c5a…`，
> 417tests/CRC/依赖/独立解包通过；fs闸关闭，纯诊断，不宣称重启修好。
> #169实机无串口/重启失败仍保留；救援尚未执行。用户本轮“查”期间没有设备动作。
> 将来仍要新试验决定、root单reader先ready、完整现场身份/槽a/容量/hash，只成对刷两张，不碰misc/data/keys。

> **23:22 实机更新：#169 失败。** 用户报告无串口/重启；root reader到期0字节/no_console。
> 设备只读核验在FASTBOOT/slot a，当前仍装#169；用户要求先审照片，#164救援尚未刷。
> 照片PMIC WARN同样出现在#164基线中，最终重启原因未确认。证据见trial目录的`runtime-result.json`
> 与`photo-analysis/REPORT.md`；不要把下方OKAY写入/host tests当成正常启动成功。

> **2026-11-20 23:19 当前设备：** 用户授权后已成对刷入 #169 encrypted-adapt，boot_a=`616d51bd…`、
> vendor_boot_a=`4f8510b2…`，发送/写入及普通reboot均OKAY，slot仍a；fs闸关闭。root reader已先就绪，
> 启动结果待采集，不能当正常开机。日志在 `dist/trial169-encrypted-adapt-20261120-231516/`。
> 本次未擦misc/data、未删keys、未切槽或写其他分区。

> **2026-11-20 23:12 更新（优先于下方历史描述）：** #169 主机候选
> `dist/bringup-normal-encrypted-adapt-20261120/` 已构建/411测试/模块CRC/独立解包核验，**未刷**，fs闸关闭。
> 本轮无设备操作；设备最后已知为ufscap诊断组合，不是已正常开机版本。完整状态见
> `SESSION_NOTE_20261120_NEXT_MODEL.md` 顶部和 `PORTING.md` §56。
> 将来仍须新试验决定、预启动单reader确认ready、现场身份/slot a/解锁/容量/hash核对；只写匹配的
> **boot_a + vendor_boot_a**，不擦misc/data、不切槽、不自动放行fs。下方旧四分区示例不执行。

> **2026-11-20 当前刷入包：** 原#164镜像对，#168用户实测重启失败后14:29已仅恢复boot_a/vendor_boot_a。
> 新FASTBOOT身份/槽a/解锁/容量及原pair hash均重核，无切槽/BCB/数据擦除或其他镜像写入。
> 最新失败记录 `dist/bringup-normal-ram-mode-safe-20261120/latest-normal-runtime.json`；不复刷#168、不擦data、不放行fs。
> #166/#167用户实测重启后均已撤下；恢复只写boot_a/vendor_boot_a，无BCB/数据擦除/切槽/其他镜像操作。
> 最新恢复存 `dist/bringup-normal-ram-mode-safe-20261120/latest-rollback.json`，不复刷失败#166/#167/#168包。
> 当前只读query确认#164/liuqin/_a/UID2000/Enforcing和console shell，同boot ID连续420.25→500.51秒。
> 观察期未见重启，不代表长期稳定；正常Android框架仍未启动，原模块交接等待未解决。
> 15:03新主机分段采集器29专项/387全套测试和当前#164只读实测完成，前后同boot ID1954.74→2154.80秒。
> 122字节只是当前#164 CDC消息，不是#168早期日志；真实重枚举/root新node采集尚未实测，不因此复刷#168。
> 换模型先读根目录`HANDOFF_LIUQIN_20261120.md`与`PROMPT_LIUQIN_NEXT_MODEL_20261120.md`；无后台reader，#164不动。
> **最新失败测试包：** `dist/bringup-normal-ram-mode-safe-20261120/` #168，host核验/358tests通过不抵消用户重启实测。
> 保留inode类型并普通VFS读回383对象；371模块/22320CRC/0缺失依赖，原370模块字节与#167相同。
> vendor cpio仅变preserve模块，原init/policy/fstab/AVB/DTB/bootconfig和fs停点不变；#168运行正文未取得，已撤下。
> 恢复日志368138字节已保存；首次ACL拒开不是设备失败，未因此重刷/重启。当前#164不动，不放行fs。
> **最新失败测试包：** `dist/bringup-normal-usb-uevent-safe-20261120/` #167，12:42曾只刷两张，用户随后确认重启。
> 相对#166仅两处USB事件dev生命周期guard，配置不变；371模块/22319CRC/0缺失依赖/333tests通过。
> #167实测RAM复制378/初次policy有效标签读回383/Enforcing/second-stage，但ueventd和bootstrap APEX访问vendor遭拒。
> 用户重启为实际失败，host核验不抵消失败；README/runtime审计和原pretrial核验均保留，**当前#164不动**。
> USB/RPMh/看门狗及只读保护namespace仍未证实；初次标签读回不保证后续overlay标签，单一重启原因仍未定。
> 前包照片已确认 SimpleDRM/fbdev ready，1800×2880、stride7200、WB RAM；
> 原先无 adb 是 liuqin_replug 触发的 USB diag cookie NULL panic，不是显示初始化失败。
> 当前包保留“无定时模拟重插线”与cookie检查、XBGR8888/RGB 转换和关闭的白条诊断；
> 用户已转为优先正常系统；回收启动BCB已授权清前2048字节，metadata/userdata未擦除。
> 已只读取得正常 system_a/system_ext_a 的真实 init、配置和匹配 userdebug 策略；
> 原始20条 boot ramdisk记录不变，只添加临时 debug 输入。最新正常启动90秒无ADB/USB枚举。
> 21:22 再次连接的是 recovery #163、slot a，不是正常系统；没有可读旧 pstore 日志。
> #165内核相比#164仅新增TMPFS_XATTR；disabled static UMH不变，交接改为受限的第一阶段VFS RAM复制。
> #166配置与#165相同；make -j16、324宿主测试、371模块/22319导入CRC匹配，g_serial用于串口验证。
> 串口日志已保存375KB：正常分区挂载、真实SELinux编译/加载、second-stage及bootstrap APEX已过。
> 已见logd/servicemanager/console，但没有完整Android开机证据；已定位到vendor.all.modules.ready等待。
> 已只读取得完整实际vendor loader/load/blocklist/dep；首请求msm_sysstats，旧deps才先碰到mdt_loader。
> 已撤下#167保留原loader/request list，原拟通过只读tmpfs模块视图和双lower vendor overlay保护fstab。
> **#167候选有意on fs停止在原mount_all之前；实际导入/保护视图待实机，绝不从shell盲目放行。**
> #167有normal Enforcing实测但无namespace/ready证据；旧直接fstab-file bind候选从未刷入，权限核对后撤下。
> 05:43已枚举目标ttyACM0，但新节点临时ACL失效，capture仅报告open errno13，未读到运行正文。
> 需主机重新临时授权该节点；这不是设备boot失败证据，不为ACL再次刷机或放行fs。
> 05:46已保存311KB正常日志，second-stage/Enforcing过，但UMH被static空路径禁用，交接实际未执行。
> 旧“helper completed”不能当成功；暂无shell prompt，仅同步2字节，没有发送查询正文/放行fs。
> #165核验后已由用户手动进FASTBOOT，重新核对目标/槽a/解锁再刷两张，09:06均OKAY。
> 本轮无BCB操作/数据擦除/切槽/其他镜像写入；实际RAM复制及正常启动阶段尚待有界只读日志。
> 09:11#165目标ttyACM0已枚举，旧临时ACL随节点重建失效，capture仅open errno13，无正文。
> 当前只需主机重新临时授权ttyACM0，不按键/重插/重启/重刷，也不放行fs。
> 09:14#165已实机确认RAM复制/读回378文件及normal Enforcing/second-stage，但暂无rc/shell/ready/vold证据。
> 新同#165标签恢复包307测试/22314CRC核验后，用户手动FASTBOOT，重新核对目标/槽a/解锁，09:47已刷两张。
> 本轮初次policy标签/normal rc/loader/vold运行证据仍待日志；无BCB/数据操作，不从shell放行fs。
> 09:49目标ttyACM0已枚举，临时ACL随节点重建失效；仅需主机重新授权当前节点，不重启/拔线/刷机。
> 09:51实际日志299KB已保存：更早RPMh batch超时BUG杀ICC锁owner，UFS随后KASAN；未到本轮policy标签验证。
> #166完整batch/request lifetime补丁仅host核验过；实机bootloop不能说RPMh/USB已修好，旧包已撤下保留审计。
> 照片另见legacy g_serial调用未初始化Android事件work的WARN和watchdog日志，已加dev生命周期guard。
> USB事件guard已编进#167，保留日志未见旧queuework WARN，但用户重启；已恢复#164，不盲刷或放行fs。
> 主机termios清理异常处理和固定vendor_access只读query已修/340tests通过，不是内核新构建或设备提权。
> #164原ueventd.rc可读，原/vendor/apex为ENOENT；本次PID1 mountinfo可读但其ns/readlink仍失败，#167保护未证明。
> 后续已复现RAM保存模块set_mode丢S_IFMT类型位，窄修源码保留原类型和0444/0555；9测试/全套350tests通过。
> 原窄修仅编译的45CRC检查保留；#168新增普通getattr读回后46CRC匹配，实机用户确认重启，已撤下。
> 不把保留的失败#167当修正包；#168的vendor读取/APEX/loader/namespace及停止重启仍待实机证据。
> 真实apexd.rc规定bootstrap失败重启bootloader，与#167拒读链吻合，但最终exit status和修正实机仍待证明。
> 正常Android未确认，请不要把编译/策略复制/显示Logo当成已可用成品。
> 本轮仅更新 `boot_a` / `vendor_boot_a`。平台 DTB 只改 /chosen 六项属性，
> 其他分区、原厂 DTBO 不刷，不切槽；后续额外BCB动作必须使用已记录的明确授权和备份验证。
> 本包继续保留原厂 first-stage fstab / AVB 资源，并默认移除自动格式化标志。
> #167候选模块集为370原模块+1临时交接模块，排除会写dtbo_b的pstore/blk及未验证vendor display/GPU。
> 请以交接、采集诊断和#168/#167失败包README/runtime计划、`PORTING.md` 第 21–55 节为准；下方的 89 个模块及
> first-stage 模块缺失等描述是早期 bring-up 记录，不代表当前状态。
> **下方早期四分区刷写命令不是本轮操作方案；当前仅允许 boot_a + vendor_boot_a。**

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
