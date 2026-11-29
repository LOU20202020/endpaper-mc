# 客户端基座选型研究（2026-11-29）

> **2026-11-29 更新：结论已改。** 基座从 Pomme 改为 **Horizon**（ADR 0013）。
> 改判依据是三条新证据：技术代差、手机端有 3 个可用移植、源码已可完整存档。
> 本文保留原推理过程，它是"当时为什么选 Pomme"的完整记录，也是这次改判的对照材料。

> 结论：**基座继续选 Pomme**；Horizon 技术更强但当前不可作为基座，降级为「设计参考 + 源码存档」。
> 本文记录证据与判断，也记录我的信心水平和改判条件——以后想翻案，先读这一页。

## 1. 问题

「客户端必须是我自己的、Rust 重写」这条已经定死（用户原话：**「不行，客户端要是完全是我自己的，我要rust重构」**）。

那么只剩一个问题：**从哪个成熟实现出发**。可选：

| 候选 | 形态 |
|---|---|
| Pomme（`PommeMC/Client`） | Rust + Vulkan 完整客户端，GPL-3.0 |
| Horizon（`horizon-rust/horizon`） | Rust 完整客户端，LGPL-3.0 |
| azalea | 协议 + 世界模型的库，无渲染/UI |
| 从零写 | — |

## 2. 硬事实（可复核）

### 2.1 Pomme

| 项 | 值 | 取证方式 |
|---|---|---|
| 星数 / 许可 | 287★ / GPL-3.0 | GitHub API |
| 节奏 | **28 个 release，基本每周一版**（0.2.2 → 0.2.13） | `/releases` |
| **跨版本能力** | **被提交记录证明** | 见下 |
| 工作区 | ~18 个 crate：`pomme-protocol` / `-client` / `-auth` / `-install` / `-relay` / `-singleplayer` / `-block` / `-item` / `-registry` / `-text` / `-dirs` / `-gpu-allocator` / `-android` / `-ios` + `tools/{blockgen,ingame-test,protogen,typegen}` | `Cargo.toml` |
| 完成度（自报） | 场景 110/111、截图 91/281、实体 75/157、方块实体 6/26、界面 13/21 | 官网/README |

**跨版本证据（原始提交）**：

```
2026-11-21  make 26.3 the native version (#1013)
2026-11-17  Claim the core pack on 26.3 (#964)
2026-10-26  load chunks from servers older than 1.21.5 (#782)
2026-10-26  translate 26.1 items through the 26.2 item grammar (#791)
2026-09-05  support joining 1.20.6 servers (#497)
2026-09-04  support joining 1.21 to 1.21.3 servers (#495)
```

**两周前它刚做完 26.2 → 26.3 的迁移。** 这正是 fork 它能买到的东西：一个每两周替你吃一次版本迁移的上游。

### 2.2 Horizon

| 项 | 值 | 取证方式 |
|---|---|---|
| 星数 / 许可 | **11 935★** / LGPL-3.0 | 组织仓库列表（缓存） |
| 建仓 | 2026-10-03（两个月） | GitHub API |
| 工作区 | **76 个 crate** + `launcher/` + `mods/` + `xtask/` | `Cargo.toml` |
| 能力 | 281 个差分 harness、vendored `wgpu-hal`+`naga`、mimalloc、`horizon-perf*`、`horizon-server`、`horizon-bots`、`horizon-anticheat`、完整 mod 体系（含 WASM 运行时） | 仓库结构 |
| **当前状态** | **5 个仓库全部 404**（`horizon` / `-mods` / `-server` / `-plain` / `-atlas`），官网 `playhorizon.dev` 仍在且仍写 "free, open source" | 逐个 API + curl 404 |

**下架原因**：无官方声明。团队一名成员在 X 称组织被 GitHub **自动风控误判（auto-flagged）**、已申诉；`github/dmca` 仓库无记录；主开发自 2026-11-09 起社交媒体静默。→ 最可能是误判，但**未定案**。

**未解风险**：社区曾开 issue #1555 质疑其 "clean-room" 声明与实际反编译痕迹的落差；仓库内有 `docs/cleanroom/` 自证材料。

## 3. 纯技术对比

| 维度 | Pomme | Horizon | 判定 |
|---|---|---|---|
| 工作区规模 | ~18 crate | **76 crate** | Horizon |
| 协议分层 | 独立 `pomme-protocol` | 独立 `horizon-protocol`，且被 `horizon-server`/`bots`/`relay` 共用 | 打平（各有取舍） |
| Mod 体系 | 无 | 完整（api/host/runtime/wasm/macros/`cargo-horizon-mod`） | Horizon |
| 性能工程 | 用上游 wgpu 原样 | vendored 渲染后端 + 分配器 + 性能框架 + 热点标注 | Horizon |
| 测试与回归 | `ingame-test` + 场景 110/111 | **281 差分 harness** + Python 对拍 | Horizon |
| 服务端 | 无 | `horizon-server` + `bots` + `anticheat` | Horizon |
| 跨版本证据 | **1.20 → 26.3，含 11 月刚完成的 26.2→26.3** | 仅 26.3（建仓两个月） | **Pomme** |
| 上游可用性 | 正常维护，每天提交 | 404，申诉中 | **Pomme** |
| 代码来源 | 18 人 / 931 commits，人工痕迹明显 | 2 个月 / 76 crate，`AGENTS.md`/`CLAUDE.md` 齐备，提交信息自嘲 AI | 未定 |
| 许可 | GPL-3.0 | LGPL-3.0（对 fork 更友好） | Horizon |

**纯技术结论：Horizon 高一个量级。**

## 4. 为什么仍然选 Pomme

选基座的标准不是性能，是**可持续性**。三道硬门槛：

| 门槛 | Pomme | Horizon |
|---|---|---|
| **① 源码归属干净完整** | 上游健在，GPL-3.0 链条完整 | 主仓库 404，只能从第三方 fork 取；**许可证声明指向不存在的上游** |
| **② 有跨版本迁移的证据** | 有，且是两周前刚做的 | 无（只做过 26.3） |
| **③ AI 改得动的规模** | 18 crate，可整体装进上下文 | 76 crate，协议被 5 个消费方共用，爆炸半径大 |

外加两条软理由：

- **规模匹配（YAGNI）**：Horizon 的 mod 体系/WASM 运行时/服务端/shaders 我们一个都不需要，但每一个都会变成维护责任与攻击面。我们要的差异只有**传输层 + 分发**。
- **可逆性**：Pomme → 将来换基座代价可控；Horizon → 深入后会被 76 crate 锁死。

> 一句话：**Horizon 是更好的作品，Pomme 是更好的起点。**

## 5. 我的信心水平（不许事后找补）

| 判断 | 信心 |
|---|---|
| Horizon 5 个仓库 404、源码只能从 fork 取、76 crate | **99%**（本人逐个 API/curl 复核） |
| Pomme 有跨版本迁移能力，且在持续跟版本 | **95%**（有提交号） |
| Pomme 补实体/界面的工作量 = 3–6 个月 | **50%**（缺口数字是上游自报，未独立验证，实际可能翻倍） |
| 「76 crate 的 AI 生成代码更难改」 | **60%**（未实测；反例：它的测试与基准密度可能让纪律更好） |
| Horizon 上游会申诉成功并恢复 | **40%** |
| 整体选型结论正确 | **70–75%** |

**并且我有前科**：立项时只评估了 Pomme，漏掉了 11.9k★ 的 Horizon。

## 6. 改判条件（写死，避免口头翻案）

| 触发 | 动作 |
|---|---|
| **Gate 0：Pomme 本机编译不过** | 立刻重开选型，Horizon fork 进入候选 |
| Pomme 编译通过但观感/帧数明显差 | 保留传输层计划，重估「体验基线」 |
| Horizon 恢复公开，**且**出现跨版本迁移提交 | 认真重评，不再以「上游不稳」为由否决 |
| 目标改成「只要高性能客户端、不改协议」 | Horizon 直接胜出，本结论作废 |

**优先级**：先做 Gate 0（clone Pomme + `cargo build`），结果出来再谈其他。三种结果各自对应上面三行。

## 7. 侦察清单（只取设计，不并代码）

| 目标 | 位置 | 用途 |
|---|---|---|
| 差分对拍框架 | `tests/test_anchor_parity.py`、`fixture_support/`、`fixtures/`、`java/` | 测试策略（⑥）的 B 方案范式 |
| 实体遮挡 / 粒子剔除 | `benchmarks/entity-occlusion`、`benchmarks/particle-culling` | 传输与带宽优化的真实收益基线 |
| 服务端横向对比 | `benchmarks/server-vs-pumpkin-2026-10-31.json` | Rust 服务端可行性参考 |
| mod 扩展设计 | `crates/horizon-mod-host`、`crates/horizon-hooks`、`horizon-mod-api-gen` | 生态扩展的正规形状 |
| clean-room 自证 | `docs/cleanroom/` | 我们要规避的法律风险清单 |
| 反作弊 × 带宽 | `docs/anticheat.md` | anti-xray 让区块变大的老问题 |
| 资源本地构建 | 项目主页说明 | 「用玩家自己的正版文件在本地生成资源」比 Pomme 口径更干净 |

## 8. 源码存档

**存档位置**：`github.com/LOU20202020/horizon-src-archive`（只读 fork，705 MB，LGPL-3.0）

| 项 | 值 |
|---|---|
| 来源链 | `horizon-rust/horizon`（已 404）→ `0CYBER/horizon-free`（保留历史）→ 本存档 |
| 存档 HEAD | `d7eb6fc8b327` · 2026-11-24 · "launcher: sync with upstream main (539 commits, 0.2.37)" |
| 纪律 | 只读；不合并任何代码到 endpaper（GPL-3.0 ↔ LGPL-3.0 不混用）；引用设计时注明出处 |
| 说明文件 | 仓库根目录 `ARCHIVE-NOTICE.md` |

## 9. 待办

- [ ] **Gate 0**：Pomme 在本机 Windows + Vulkan 编译通过（这是唯一能证伪上面全部判断的动作）
- [ ] 侦察页：把第 7 节的六项读成结论，写入 `docs/references/horizon-recon.md`
- [ ] 每月 1 分钟检查 `horizon-rust/horizon` 是否恢复

## 10. 补充：Horizon 的手机端情况（2026-11-29 查）

上游工作区 76 个 crate 里**没有** android / ios——手机端全部来自第三方移植：

| 仓库 | ★ | 声明许可 | 平台 | 状态 |
|---|---|---|---|---|
| `Rayan-XOO/horizon` | 99 | MIT | Android 8.0+ / arm64 + armv7 | v0.4.7，有 Release 与下载量，当天仍在更新 |
| `GoyDevv/Horizon-Android` | 92 | MIT | Android | v1.0.0，触控**可编辑**，支持原生 `.hmod` 模组，有 Discord |
| `shopifygav222/horizon-pocket-edition-ios` | 25 | MIT | iOS / iPadOS 16+ | "Native. No Java, no emulation."，触控可移动可缩放，支持手柄/键鼠/光影 |
| `nobuildersnotools/horizon-web` | 34 | LGPL-3.0 | 浏览器（WASM + WebGPU） | 可作为 iPhone 的绕路方案，性能未验证 |

**三个观察**

1. **手机跑 Java 版已被证明可行**——三个独立移植都在跑 26.3
2. **许可有瑕疵**：三个移动移植都声明 MIT，但上游是 LGPL-3.0，不能单方面改许可 → 只借设计，不借代码
3. **上游死了、生态还活着**：fork 群仍在维护发版，说明需求真实

**对 Pomme 的意义**：Pomme 的 Android 端口在**同一个仓库里**（`pomme-android` + 共享 `pomme-client`），随上游维护，可持续性更好；代价是完成度低（`input/touch.rs` 仅 486 行）。Horizon 移植那边已有可用的触控布局，**值得借的有三样**：按钮可移动可缩放、手柄/键鼠外接、应用内下载游戏文件。
