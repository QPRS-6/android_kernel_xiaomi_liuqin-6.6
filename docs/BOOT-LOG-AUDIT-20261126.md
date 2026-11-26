# 开机全量日志审计（v03，2026-11-26）

## 采集

- 设备：`2e5e4cfd` / `liuqin` / slot `_a` / `6.6.144-4k+ #176`。
- 一次普通重启（未刷写），adb 上线后立即抓取；`reboot-capture/full-boot.txt`
  从 `[0.000000] Booting Linux` 开始，共 **14774 行**，boot_completed 用时 60s。
- 重启后 `getenforce` = **Enforcing**。
  `/proc/cmdline` 仍带 `androidboot.selinux=permissive enforcing=0`，但该
  cmdline 没有把运行时拉回 permissive；为消除歧义，`pack-liuqin.sh` 已改为
  默认 enforcing 并从 stock cmdline/bootconfig 中删除这些 token。
- 旧环只到 10.58s，本次抓到了 0–10s 的早期启动段。

## 已修复（源码，待重新构建/刷入验证）

| # | 现象 | 根因 | 修复 |
|---|------|------|------|
| 1 | 410 行 `liuqin-init-trace` 刷屏 | `probe_trace` 钩子被 cmdline 打开 | `liuqin_probe_trace.h` 改为编译期 no-op，移除 `probe_trace` module param；`pack-liuqin.sh` 不再依赖这些参数 |
| 2 | 10 次 `remove_proc_entry` WARNING | `nvt_flash_proc_init()` 无条件删除不存在的 `/proc/NVTSPI` | 只在 `NVT_proc_entry != NULL` 时删除 |
| 3 | 反复 `devfreq 1d84000.ufshc: dvfs failed (-22)` + `dump_stack` | `core_clk_unipro` 的 850 MHz 不在 DME 表内，函数返回 `-EINVAL` | 未知 max_freq 只提示一次并返回 0，不再让整个 clock scale 失败，也不 dump stack |
| 4 | `Unbalanced enable for IRQ 334/335/336`（3 次） | `wcd_enable_irq()` 对 `request_threaded_irq()` 已启用的 IRQ 再次 `enable_irq()` | `wcd_enable_irq/disable_irq` 先检查 `irqd_irq_disabled()`，避免重复 enable/disable |
| 5 | `CAM-HFI: hfi_send_freq_info: HFI interface not setup` | ICP 时钟先于 HFI 接口初始化，debug 频率通知误报 | `g_hfi == NULL` 时返回 0 并降为 debug；HFI 建立后仍会发送 |
| 6 | 多条 `msm_vidc_query_ctrl: get_ctrl failed` | 用户态查询未暴露的可选 V4L2 control，返回 `-EINVAL` 是正常结果 | not-found 日志降为 low，保留返回值 |
| 7 | `cvp_dsp_send_hfi_queue: DSP HFI queue released` | HFI 初始化早于 DSP 队列分配 | 该“未分配”路径降为 `CVP_DSP`，重发路径的真实错误仍保留 |
| 8 | `register_kretprobe failed at functionfs_bind/ffs_closed -2` | 6.6 中符号被内联/静态化，可选 kprobe 不存在 | `-ENOENT` 降为 debug，其它错误仍报错 |
| 9 | 13 次 `sde_rsc: invalid rsc resource disable call` | probe 在 `resource_refcount` 未增加时就调用 deinit/disable | `sde_rsc_deinit()` 仅在 refcount > 0 时 disable |
| 10 | 默认 `SELINUX_PERMISSIVE=1`、`CONSOLE_TTY0=1` | 构建脚本默认生成 permissive + 屏幕 console 的镜像 | 默认改为 enforcing、`CONSOLE_TTY0=0`；默认 `loglevel=3 quiet`；从 stock cmdline/bootconfig 删除 `console=ttyMSM0`、`androidboot.selinux=permissive`、`enforcing=0` |

## 仍存在、需要 DT/硬件或策略处理（未在本次代码修复中掩盖）

1. **PMIC SPMI 超时**：`spmi-1: 0x5 0x104 transaction failed` →
   `pmic-spmi: probe of 1-05 failed with error -5`，随后
   `spmi-temp-alarm` 的 `pm8450@7`/`pmr735a@4` 都 `-EINVAL`。
   这会让部分 PMIC 子设备（温度告警/传感器）缺失；不是日志级别问题，
   需要核对 5.10/6.6 的 SPMI 地址、PMIC 型号和 DT 节点。
2. **qcom_aoss_qmp** `failed to acquire ipc mailbox` 连续 40 次；
   `liuqin: usbfail qcom_aoss.ko load failed (-17)` 是用户态模块加载器
   重复加载已存在模块。前者需核对 AOSS QMP mailbox 依赖是否最终 probe；
   后者应从 module handoff 列表去掉重复项（EEXIST 不是驱动错误）。
3. **DSI clocks 错误路径**：`devm_clk_put` WARNING 来自
   `dsi_ctrl_clocks_deinit()` 的 probe 失败清理。显示最终能 probe，
   但这是资源引用计数错误路径，需单独审计（未在本轮一并改，避免影响显示）。
4. **DP aux**：`drm_dp_aux_register` WARNING；liuqin 不使用 DP 输出，
   属于未使用连接器的 probe 噪声，需在 DP 节点/驱动里禁用。
5. **ramoops**：`reserved-memory:ramoops_region` 节点缺失，
   但平台 ramoops 仍注册成功（`0x400000@0xa7000000`）；不是 pstore 失效。
6. **block2mtd**：cmdline 仍请求 `/dev/block/sda15`，该设备在 1s 时还不存在。
   属于旧 cmdline 遗留；新的 `pack-liuqin.sh` 不再生成该参数。
7. **AVC**：1099 条 denial，主要是 `system_server`/应用对
   `default_android_service` 的 `find`，以及相机应用读 `libmialgoengine.so`。
   `getenforce` 已是 Enforcing；若要让严格模式完全无 denial，需要补
   vendor sepolicy，而不是改内核。
8. **DEBUG kernel banner**：当前 #176 配置带 DEBUG 标记；发布版可后续评估，
   不影响功能。

## 结论

本轮把“我们代码里能确定的日志/清理 bug”改掉了，尤其是 410 行 trace、
触摸 proc 警告、UFS -22 刷屏、音频 IRQ 警告、相机/视频/EVA 误报和
RSC 清理警告。PMIC/SPMI、AOSS mailbox、DSI devm_clk_put 和 SELinux
策略属于下一层问题，需要单独证据和 DT/策略改动，不能用降日志级别掩盖。

## 后续验证：首屏偶发灰屏（2026-11-26）

v03 与 release 都会偶发“第一屏整屏变灰再恢复”，系统进入后完全正常。
用同一个 release Image 构建了仅关闭 `CONFIG_DRM_SIMPLEDRM` / `CONFIG_FB_SIMPLE`
的测试 boot，灰屏**仍然存在**，因此不是 simpledrm 清屏/退出造成的。

剩余最可能来源是 vendor `msm_drm` / DSI panel 初始化时的 panel reset 或
backlight 交接。该路径属于冻结的 vendor display 模块，本轮不为外观问题修改，
也不通过关闭 ESD/背光/显示保护来掩盖。结论：属于 6.6 显示交接的既有外观
问题，不是 release 回归，不影响启动和系统使用。
