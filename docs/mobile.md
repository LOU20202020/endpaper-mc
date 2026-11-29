# 移动端（Android）

> 决策见 [decisions/0014](decisions.md)。一句话：**Android 做，iOS 不做；壳参考 Pomme 的 GPL-3.0 实现，游戏逻辑用 Horizon。**

## 1. 目标与非目标

| 目标 | 非目标 |
|---|---|
| 同学在安卓手机上装 APK 就能进服、能玩 | iPhone 原生（需要 Mac + $99/年） |
| 触控可用、可自定义布局 | 手机端画质对齐桌面 |
| 首启能自己下资源，不用连电脑 | 上架任何应用商店 |
| 移动网络下延迟可接受 | 支持 Android 7 及以下 |

**判据（P5.5 的 Gate）**：**3 个同学在手机上连进来玩 10 分钟不崩**。

## 2. 两套现成素材，各有一半

| 能力 | Horizon | Pomme |
|---|---|---|
| Android 平台分支 | ✅ 11 个文件有 `target_os = "android"`（client / input / threads） | ✅ 有 `pomme-android` |
| **Android 工程壳**（Gradle + JNI） | ❌ **没有**（`packaging/` 里只有 windows / linux / macos / server） | ✅ **有**（Gradle 工程 + NDK 流程文档） |
| 触控控制 | 部分（`pad_menu.rs` 等） | 早（`input/touch.rs` 486 行，跳跃/聊天/背包按钮） |
| 渲染后端 | wgpu（vendored `wgpu-hal`，Vulkan） | wgpu + Vulkan |

**结论：壳用 Pomme 的（GPL-3.0，与我们的声明兼容），游戏逻辑用 Horizon（LGPL-3.0，也兼容）。**

> 三个第三方 Horizon 移动移植（MIT 声明，但上游是 LGPL-3.0）**只借设计、不借代码**——它们的许可状态是坏的。

## 3. 架构

```
APK (Kotlin 壳: 生命周期 / 存储权限 / 通知)
  └─ JNI
      └─ Rust cdylib (aarch64-linux-android)
          ├─ horizon-game      ← 游戏主循环（复用）
          ├─ horizon-client    ← 渲染 / 世界 / 界面
          ├─ wgpu → Vulkan
          └─ 触控层（自研，照搬第三方移植的布局设计）
```

**关键点**：`horizon-game` 是二进制入口，在 Android 上要改成 `cdylib` + `android_main`（`winit` 的 `AndroidApp` 路径）。这是 M0 的全部工作量。

## 4. 里程碑

| 阶段 | 交付 | 工时 | 判据 |
|---|---|---|---|
| **M0 能出包** | Gradle 工程 + `cargo ndk` 交叉编译 + 一个能启动的黑屏 APK | 24 h | `adb install` 成功，启动不闪退 |
| **M1 能进服** | 微软登录 + 连服务器 + 看到世界 | 32 h | 手机上看到自己的服 |
| **M2 触控可用** | 摇杆 + 视角 + 挖掘/放置 + 快捷栏 + 可编辑布局 | 40 h | 能在手机上走、挖、放、进背包 |
| **M3 性能可用** | 视距档位 + 帧率显示 + 发热控制 | 20 h | 中端机 720p 稳 30 fps |
| **M4 分发** | APK 上 OSS + 版本检查 + 安装说明 | 8 h | 同学按说明一步装好 |
| **M5 收尾** | 软键盘聊天、外接手柄、崩溃上报 | 16 h | — |
| **合计** | | **140 h** | |

> 比原来的 100 h 上调，因为**壳要从头搭**（Horizon 没有 Gradle 工程）。

## 5. 技术要点（踩过才知道的）

| 项 | 做法 |
|---|---|
| 交叉编译 | `rustup target add aarch64-linux-android` + `cargo install cargo-ndk` + NDK 27 |
| Gradle | **必须 JDK 17**（新版 AGP 不吃 JDK 21+） |
| 渲染 | Vulkan（Android 8+ 都有）；`wgpu` 用 `Backends::VULKAN` |
| 存储 | 用 **SAF**（`ACTION_OPEN_DOCUMENT_TREE`）让用户选目录，别硬编码 `/sdcard` |
| 资源 | 首启下载 Mojang 官方 assets（**约 500 MB，走官方源，不经我们**，红线不变） |
| 启动器 | **内置在同一个 APK**：登录 → 皮肤 → 服务器 → 公告 → 更新 → 进游戏（见 §10） |
| 触控布局 | 按钮**可移动、可缩放**，存到本地配置；默认给一套 6 寸屏能用的 |
| 包体 | APK 约 60 MB（不含 assets）；用 `strip` + `--split-per-abi` 只出 arm64 |
| 电量 | 省带宽 = 省电；视距档位在移动网络下自动降一档 |
| 崩溃 | 只采崩溃栈与设备型号，不上传玩家数据 |

## 6. 分发

| 项 | 做法 |
|---|---|
| 主源 | **OSS**（和桌面客户端同一个桶，`client/*.apk`） |
| 安装 | 浏览器打开链接 → 下载 → 允许"未知来源" |
| 提示 | 说明页写清：**这是自建校园服务的客户端，不是官方 Minecraft** |
| 更新 | APK 内置版本检查，读 manifest 的 `platforms.android-arm64`，变了提示重装（不做热更新，太复杂） |
| 兼容性 | Android 8.0+ / arm64（armv7 后期再说） |

## 7. 风险

| 风险 | 影响 | 对策 |
|---|---|---|
| **壳要从头搭** | M0 可能卡在 NDK/Gradle 环境 | 参考 Pomme 的 `pomme-android`（GPL-3.0，可合法借用） |
| 手机 GPU 差异大 | 花屏、闪退 | 3 台不同机型测；渲染降级开关 |
| 后台被杀 | 玩一半断线 | 前台服务 + 通知保活 |
| 触控手感 | 玩家骂 | 可编辑布局 + 默认布局做两套（手机/平板） |
| 首启 500 MB assets | 流量劝退 | 允许"从电脑拷贝 .minecraft 目录导入" |
| Google Play 政策 | — | 不上架，纯侧载 |

## 8. 与传输优化的关系

移动端让传输优化**更值钱**，三条：

1. 移动网络丢包率高 → 视距档位与 LOD 的收益放大
2. 手机 GPU 弱 → 真视距本来就该小，LOD 瓦片更关键
3. 电量 → 少传 = 省电，玩家能直接感受到

**所以 P5.5 排在 P5（传输）之后**：先让桌面端的带宽优化跑通，手机端直接继承参数。

## 10. 手机版启动器：内置在游戏 APK 里

**为什么不做独立 APK**：Android 上装两次、走两套更新、还要用 IPC 传 token 与路径——全是额外故障点。**一个 APK，前置界面就是启动器。**

### 界面流

```
启动 APK
  ↓
[1] 登录     微软 device code / 本地密码（与桌面启动器同一套 endpaper-auth API）
  ↓  pending → 群审核通过
[2] 我的皮肤  3D 预览（旋转、拖拽）、上传 PNG、classic/slim 切换
  ↓
[3] 服务器    列表（本服 / 备用服），显示在线人数与延迟
  ↓
[4] 公告      发版、停机、活动；群里同步
  ↓
[5] 更新      比对 manifest 的 platforms.android-arm64，有新版则下载并触发安装
  ↓
[6] 进游戏    token 与配置直接经 JNI 交给 Rust 入口，**不走 IPC、不落盘明文**
```

### 内部结构：一个 APK，两个 Activity

```
com.endpaper.client (一个 APK，一个签名)
├── LauncherActivity   Kotlin + Compose：登录 / 皮肤 / 服务器 / 公告 / 更新
│      ↓ 用户点「进游戏」：token 经 Intent extras + 进程内单例传入
└── GameActivity       SurfaceView → JNI → Rust：horizon-game 主循环 + Vulkan
```

- **同一个进程**，不是两个 app；启动器界面只是游戏之前的一个阶段
- token 不写文件、不跨进程，`GameActivity` 用完即丢
- 只有一处签名，覆盖安装不会因签名不符失败

| 代价 | 说明 |
|---|---|
| 只改启动器界面也要重装整包（约 65 MB） | 接受：侧载场景下做 APK 差分不划算 |
| 启动器崩溃会带走游戏 | 同一进程；界面层用异常隔离 + 兜底页 |
| 包体比纯游戏大 5–8 MB | Compose 与图标资源的代价，可接受 |

### 技术要点

| 项 | 做法 |
|---|---|
| UI 框架 | **Kotlin + Jetpack Compose**（不引 Tauri：桌面那套 WebView 在手机上更重） |
| 皮肤 3D 预览 | Compose + OpenGL（Filament 或自写最小渲染），复用 `endpaper-auth` 的 `/textures/{hash}` |
| 账号 API | 与桌面启动器**完全同一套**（契约 05），不另开后端 |
| 更新安装 | 下载 APK → `FileProvider` → `ACTION_VIEW` 触发安装；需要 `REQUEST_INSTALL_PACKAGES` |
| 令牌保管 | Android Keystore（`EncryptedSharedPreferences`），明文不落盘 |
| 离线 | 无网时显示缓存皮肤与登录态，只能进单人，不能进服 |

### 工时（并入 P5.5）

| 阶段 | 交付 | 工时 |
|---|---|---|
| L0 | 登录（微软 device code + 本地密码）+ 令牌保管 | 16 h |
| L1 | 皮肤 3D 预览 + 上传 | 10 h |
| L2 | 服务器列表 + 公告 + 延迟显示 | 8 h |
| L3 | 更新检查 + 下载安装 | 10 h |
| L4 | 打磨（引导页、错误文案、审核状态展示） | 6 h |
| **合计** | | **50 h** |

> 合计的 P5.5 从 140 h 调到 **190 h**（游戏壳 90 + 启动器 50 + 性能与收尾 50）。

## 11. 许可

| 来源 | 许可 | 用法 |
|---|---|---|
| Horizon（游戏逻辑） | LGPL-3.0 | 可用，保留 LICENSE 与 NOTICE |
| Pomme 的 Android 壳结构 | GPL-3.0 | 可参考/借用结构，注明出处 |
| 三个第三方 Horizon 移动移植 | 声明 MIT，实为 LGPL 衍生 | **只借设计，不借一行代码** |
| Mojang assets | — | 不打包、不分发，运行时从官方源下载 |
