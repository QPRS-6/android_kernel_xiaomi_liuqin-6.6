# 触控笔 v03 实机结果（已刷入）

## 结果

- 刷入：`dist/bringup-liuqin-pen-20261126-03/vendor_boot.selfdt.img`
  - SHA `fc40c35a377404619b1b234af8561518455f7aff19740eae98ca2455f3d0b744`
- 运行模块：
  - `nt36532.ko` `6a3e035d…`
  - `xiaomi_touch.ko` `27771868…`
- 笔状态：
  - `/sys/class/touch/touch_dev/pen_connect_strategy` = **1**
  - `.../spi0.0/pen_enabled` = **1**
  - 触摸：`valid=13903 bad=0 resets=0`
- HAL：
  - `15:31:00.099 TouchFeatureV2: setModeValue id:0, mode:20036, value:1`
  - 此后**没有** `setTouchMode failed`（失败集中在 15:30:07 之前的 14/100/103/105/1116/1028 触摸特性）
  - `PencilEngine_Posture: Enable stylus posture`
- `event6` 抓包（180s，用户实际绘画）：
  - 48 笔，中位 **421 ms**，最长 **4137 ms**，>500 ms 的笔 22 个
  - 单笔最多 **992 个包**
  - 修复前同一支笔为 30–70 ms/笔、约每 1.15 s 一闪
- 侧键：用户实测可用；走 BLE HID（`Xiaomi Smart Pen Keyboard`），本轮**没有**改
  NVT 的 `BTN_STYLUS` 上报，避免重复按键。

## 明确未处理

- **插电时屏幕中间断触**：用户确认是原厂既有问题，不是本次移植回归。
  本轮没有改触摸调参、频率跳变、充电噪声阈值，也不声称修好。
- 笔的电量上报：原厂驱动同样标注为 TBD，未实现。
- 橡皮/`BTN_TOOL_RUBBER`：原厂代码中被注释，未启用。

## 已知边界

- 当前 v03 在打开会请求 stylus posture 的应用（实测 `com.miui.creation`）时
  由 `20036` 启用笔；重启后若未打开这类应用，笔可能保持关闭。
- 另有一条“`mode 20` 连接即启用笔”的实验改动（v05 源码构建），
  未刷入、未实机验证；不替代当前 v03。

## 回滚

- v68 基础：`bef6ddffc3169c1d1831df46de9a9537ac4d57f42b839abee41a77473733213f`
- 刷入前笔实验包：`5943bbd9e1e8b436aa803c9418a9dc1a7b2a1ae2d7c3e19acd8a50ac7a8d58f4`
