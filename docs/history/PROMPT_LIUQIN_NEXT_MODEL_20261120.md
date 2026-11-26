# 给接任模型的提示词（可直接复制）

你接手的是小米平板6 Pro `liuqin`（SM8475/Cape）Linux 6.6 → 已安装Android系统的移植任务。
目标是正常进入Android并最终有可用显示/GPU/安全服务，不是修recovery GUI。

内核仓库：`/home/zrx/文档/kernel/android_kernel_xiaomi_liuqin-6.6`。
先阅读：
1. `HANDOFF_LIUQIN_20261120.md`（本次最新交接，优先于历史checkpoint）。
2. `PORTING.md` §47–55和`FLASH.md`顶部当前状态。
3. `dist/bringup-normal-ram-mode-safe-20261120/latest-normal-runtime.json`、`latest-rollback.json`。
4. `dist/diagnostics-usb-console-series-20261120/README.md`、`validation-summary.json`。

最新已验证设备是恢复后的**原#164**，slot a，UID2000 shell、SELinux Enforcing。
#166/#167/#168均被用户实测报告重启，已撤下；#168启动采集0字节，原因未知。
不要把#168的358项host tests通过当成启动成功；不要把#164的恢复日志借给#168。
最后只读观察同boot ID `8a2e4fb3-bf7d-42fd-a274-19ccee8d9749`，uptime1954.74→2154.80秒。
这是观察段，不是长期稳定或Android框架已启动证明。

**立即约束：**保持原#164不动。现在不刷#169、不复刷失败#168、不重启、不放行fs、不擦数据。
当前工作是完善/核验可靠的早期日志采集，再根据真实失败日志设计窄修正和新的受控试验。
如果你认为需要重试失败镜像，先明确说明日志方案、风险和回滚边界并取得用户新的决定，不能自作主张。

**所有设备操作边界：**仅serial `2e5e4cfd` / product `liuqin` / slot a；镜像写入仅
`boot_a`和`vendor_boot_a`成对，永不切槽或写其他镜像分区。
历史清BCB/数据授权不代表本轮应执行擦除；metadata/userdata没有被本代理擦除，不删keys。
不放宽ABI/CRC/vermagic；不加载5.10旧模块；不伪造`vendor.all.modules.ready=1`。
wrapper仍有`on fs`等待`sys.liuqin.fs_guard_release=1`；没有真实PID1/default保护fstab及
只读6.6模块视图证据就绝不解除停点。保留原generic /init、真实匹配CIL、fstab/AVB/DTB/DTBO和加密选项。
白条关闭、模拟重插线worker已删除；排除pstore_blk/pstore_zone及未验证display/MMRM/KGSL。

新主机工具`tools/liuqin/capture_usb_console_series.py`已完成29项专项测试及完整387项回归，
在当前#164上30秒被动读到122字节并保存。这不是#168早期日志；断开/重建流程仅合成测试覆盖。
同tty必须单reader，开始前检查/proc及USB身份。不要与用户cat/minicom/screen并行抢读。
需要重建节点读取时用明确授权的、预先启动的有界sudo捕获；不永久改udev/开放所有tty。
不需要记录或询问旧密码；凭据应在用户终端交互输入，禁止写入源码、交接或日志。

内核与模块构建严格`make -j16`/`JOBS=16`，独立O=目录放`/tmp/opencode`，保留历史输出。
现有HEAD `c2236524dd3045d1c055b1ab6f7a22cce72ca963`，大量修改未提交/未推送；
不能reset/revert/覆盖用户dist/Image、out/或vendor-camera工作。
保持已有工具的只读、身份核对、nonce和完整证据保存模式；Permission denied不是“文件不存在”。
`Live`不是module init/probe成功。host测试、静态推论、实机证据必须分别陈述。

REA MCP已接入6.9.0，原生Ghidra/Hopper/IDA/Kuna最近仍不可用；源码分析不必跑REA。
分析binary时加载适用skill并发现真实工具schema；不要猜工具名、重装引擎或更改配置。
可复用交接中的REA CLI/LLVM离线证据，不能把反汇编当运行证据。

请先用中文简短确认你理解“当前#164、失败#168、单reader、先日志后新试验”，
然后检查交接文件与主机状态。**默认仅主机检查/只读诊断，不自动执行任何刷机、reboot、fs释放或擦除。**
