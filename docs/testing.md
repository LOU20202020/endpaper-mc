# 测试与验证（本地分层 CI）

> 决策见 [decisions/0008](decisions.md)。一句话：**日常靠 L1+L2，发版/周末跑 L3，云端 L4 只当环境差异侦探。**

## 为什么是"分层"而不是"一套 CI"

单人项目，最大风险不是"测得不够"，是**测试体系变成第二个项目**。所以按"多久跑一次"分层，每层只解决一类问题：

| 层 | 内容 | 时长 | 触发 | 解决什么 |
|---|---|---|---|---|
| **L0** | `cargo fmt --check` | 10 s | 保存时 | 格式噪音 |
| **L1** | + `cargo clippy` | 1–3 min | `git pre-commit` | 可疑写法、常见 bug |
| **L2** | + `cargo test` | 5–15 min | `git pre-push` | 逻辑回归 |
| **L3** | + 场景对拍 + 单人模式 + 打包 | **40–90 min** | 发版前 / 每周 | **静默回归**（渲染、区块、实体） |
| **L4** | GitHub Actions 只跑 `cargo check` | 5 min（云端） | 每次 push | 环境差异（本地能编、别处编不过） |

**L1/L2 是肌肉记忆，L3 是体检，L4 是异地会诊。**

## 各层命令（基于 Pomme 自带 justfile）

```bash
# L0
just ci-fmt

# L1
just ci-fmt && just ci-lint

# L2
just ci-fmt && just ci-lint && just ci-test

# L3（顺序执行，红了就停）
just ci-fmt
just ci-lint
just ci-test
just ci-singleplayer
just ingame-server      # 起测试服
# 另开一个终端：跑 tools/ingame-test 的 110 个场景，比对行为基线
# 最后打包 + 生成 sha512
```

> `just` 是 Pomme 仓库自带的任务运行器（`justfile` 283 行）。没装：`cargo install just`。

## 为什么 L3 必须存在

传输层改动**不会崩，只会"看起来有点怪"**：

| 改动 | 坏了的样子 | 冒烟能发现吗 | L3 能发现吗 |
|---|---|---|---|
| 压缩参数 | 进服正常，区块缺块/光照错乱 | ❌ | ✅ |
| 区块缓存 | 一切正常，但某些区块永远旧 | ❌ | ✅ |
| 实体跟踪 | 远处实体不刷新、穿模 | ❌ | ✅ |
| 粘包/分包 | 偶发断连 | ❌（碰运气） | ✅ |

L3 用的是 Pomme 已有的 **110/111 场景基线**——同一世界、同一操作、比对行为与画面。**建一次，之后每次改动都白拿。**

## 本地全套测不到的四件事

| 盲区 | 后果 | 对策 |
|---|---|---|
| 跨平台编译 | Linux/macOS 编不过不知道 | 只发 Windows 就先不管；以后加交叉 `cargo check --target` |
| 干净环境 | 本地旧依赖/多装 SDK 掩盖问题 | 每季度删 `target/` 跑一次冷编译 |
| GPU 差异 | 4070 能跑，同学老卡可能花屏 | 找 2 个同学当野生测试机 |
| 真实网络 | 本机 0.1 ms，现实 20–80 ms | 用热点/frp 做一次远程实测 |

## 构建前置（一次性，换机器才需要重做）

`scripts/bootstrap-build.ps1` 把 2026-11-29 踩过的六个坑固化下来：

| 坑 | 真实原因 | 脚本怎么处理 |
|---|---|---|
| 默认工具链是 gnu | Pomme 指定 msvc + `rust-lld`；gnu 缺 dlltool | `rustup set default-host ...-msvc` |
| 上游钉 nightly | SteelMC 用 nightly 特性，stable 编不了 | 装 `nightly-2026-08-21`（官方源，镜像可能没有） |
| `shaderc-sys` 找不到 cmake | 要从源码编 GLSL→SPIR-V | `pip install cmake ninja`（免管理员） |
| clone 失败 | GitHub 大文件通道不稳 | 可传 `-Proxy` 只给 git 用 |
| `steel-utils` 拉不到 Mojang 清单 | **设了 socks 代理，而它的 HTTP 客户端不支持** | 编译前清空 proxy 环境变量 |
| 16 GB 内存 OOM | 默认并行过猛 | `CARGO_BUILD_JOBS=6` |

**额外事实**：`steel-utils` 在**构建期**会访问 `piston-meta.mojang.com`、下载 26.3 的 bootstrap jar 并抽出 datapack/翻译——所以**首次编译必须有网**，而且这些文件只用于生成数据表、**不分发**（红线未破）。

## 机器要求

| 项 | 需求 | 本机 |
|---|---|---|
| CPU | 8 核起 | i7-12800HX 16T ✅ |
| 内存 | **12 GB 可用**（编译 + 测试服 + 客户端） | 16 GB ⚠️ 跑 L3 前关浏览器 |
| GPU | Vulkan 可用 | RTX 4070 Laptop ✅ |
| 磁盘 | 30–60 GB（`target/` 会长很大） | 719 GB ✅ |

## 每次交付的固定动作（补第 5 条）

原 roadmap 有四条：更新契约 / 更新 decisions / 打 tag / 更新 README 状态。新增：

5. **跑 L1+L2**；若本次动了传输层、渲染或协议 → **跑 L3**

## 待写

- `scripts/ci-local.sh --fast|--full`：一条命令跑完对应层，输出"哪层红了、耗时多少"
- `.githooks/pre-commit`（L1）与 `pre-push`（L2），随 fork 一起提交
- GitHub Actions 的 30 行 `cargo check`（L4）
