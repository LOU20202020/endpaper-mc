# 接手手册（handoff）

> 最后更新：**2026-11-30 00:40**（Asia/Shanghai）。写给"下一个接手这个项目的人和 AI"：
> 读完这份文档，你应该能在一台新机器上把项目跑回同一状态，并知道下一步做什么。

---

## 0. 现在到哪了（一句话）

**从源码自己编译的客户端，已经连上了自己开的 Paper 服务器。**
`2026-11-30 00:12:16`，服务器日志：`RustTest joined the game`，`entity id 698`。

| 里程碑 | 状态 | 证据 |
|---|---|---|
| Paper 26.3 能跑 | ✅ | `Done (38.620s)`，SLP 实测**协议 777**（`scripts/mc_slp_query.py`） |
| 客户端能进服（官方构建） | ✅ 23:49 | `LOU joined the game`，`entity id 5` |
| **客户端能进服（我们的源码）** | ✅ **00:12** | `RustTest joined the game`，`entity id 698` |
| 资源由我们自己的 prepare 生成 | ✅ | `scripts/prepare_resources.py` 校验 `fluid_state_definitions` |
| release 构建 | ❌ | 目前只有 debug（246 MB，帧数低） |
| 裁剪（目标 < 20 crate） | ❌ | 仍是 74 个 crate 原样 |
| 手机端（单 APK） | ❌ | 设计已完成，未动手 |
| 认证 / 皮肤站 | ❌ | 契约已写（`docs/contracts/05`），未实现 |

---

## 1. 五条不能违反的约束

1. **不打包任何 Mojang 资产**（`client.jar` / `assets` / 语言 / 贴图 / 音效）。一律运行时从官方源下载；库里只放自己写的东西。
2. **不叫 Minecraft、不用官方 logo、不收费**。对外叫 `endpaper`，素材自己造。
3. **仓库里不写任何个人身份信息**，提交信息同样不要。历史提交已为此重写为单一起点，不要回退这件事。
4. **编译与游戏不能同时跑**。本机 16 GB 内存，`rustc` 峰值 5.8 GB，会让 Paper 30 秒答不上 keepalive 而踢人（`kicked due to keepalive timeout`）。
5. **许可证**：基座是 Horizon（**LGPL-3.0**），改动与分发都受其约束；`mods/` 下的 Java 导出器同理。源码头保存在 `horizon-src-archive` 仓库里，别丢。

---

## 2. 新设备要装什么

| 依赖 | 版本/说明 | 用途 |
|---|---|---|
| Rust | `rustup` + **nightly-x86_64-pc-windows-msvc**（含 clippy/rustfmt/rust-analyzer/rust-src） | 编客户端 |
| JDK | **25**（Temurin 即可） | prepare 的 Java 导出器 |
| Python | 3.10+ | 仓库里的脚本 |
| git / gh | gh 已登录账号 `LOU20202020` | 推送（直连不稳时见 §5） |

```bash
rustup toolchain install nightly-x86_64-pc-windows-msvc \
  --component clippy,rustfmt,rust-analyzer,rust-src
```

---

## 3. 目录约定（**这些都不在仓库里**，因为体积大或被许可证约束）

| 路径（相对 `~/projects`） | 是什么 | 体积 | 丢了怎么办 |
|---|---|---|---|
| `_archive/horizon-src-head/horizon-src-archive-main/` | Horizon 源码快照（`0CYBER/horizon-free` @ `d7eb6fc8`） | 209 MB | clone 仓库 `LOU20202020/horizon-src-archive`（690 MB，含 **50 891** 个上游提交） |
| `_archive/horizon-src-archive.git/` | 完整镜像仓库 | 636 MB | 同上仓库重新 clone |
| `_recon/hzroot/` | prepare 的 root（`research-lock.json` / `mods/` / `exporters/`）与产物资源 | 约 1.2 GB | `scripts/prepare_resources.py` 重新生成 |
| `%APPDATA%/.minecraft/` | 最小 Minecraft 26.3 安装（json + jar + libraries） | 约 300 MB | `scripts/make_mc_install.py` 重新下载 |
| `%APPDATA%/horizon-launcher/versions/26.3/` | **官方包**，提供 `exporters/`（Java 导出器） | 1.3 GB | 重装官方启动器；`exporters/` 不在上游源码里，是本仓库链路唯一"外部输入" |
| `run/server/` | Paper 服（jar + 世界 + 配置），被 `.gitignore` 排除 | 数百 MB | 重新下 `paper.jar`（26.3 build 265，sha256 `2c64cbdd…7004dc`，步骤见 `deploy/README.md`） |
| `_recon/pomme/` | **回退基座** Pomme（ADR 0013 保留的另一条路），`target` 约 3.9 GB | 大 | `git clone https://github.com/PommeMC/Client` 后按 `docs/research/client-selection.md` 重建 |

> 服务器世界（`run/server/world*`）没有备份：目前只是出生点附近被走过的一小块。
> 等到有人真的在里面盖东西，再把它放进 L2/L3 备份（ADR 0010）。

---

## 4. 复现四步（从零到"客户端站在服务器里"）

```bash
# 0) 拿到源码快照（本仓库里没有，体积/许可证原因）
git clone https://github.com/LOU20202020/horizon-src-archive.git
# 或解压 _archive/horizon-src-head/（同一内容）

# 1) 编 prepare 与客户端（首次约 12 分钟；内存紧时先把游戏关掉）
cd <源码目录>
rustup run nightly-x86_64-pc-windows-msvc cargo build -p horizon-prepare -p horizon-client

# 2) 造一份本机 Minecraft 26.3（Horizon 不下载游戏，只读你已有的）
python scripts/make_mc_install.py --version 26.3

# 3) 生成配套资源（空目录冷启动 ~346 s；命中缓存 ~25–40 s）
python scripts/prepare_resources.py \
  --source  <源码目录> \
  --root    ~/projects/_recon/hzroot \
  --java-home C:/Users/<u>/Apps/jdk25 \
  --server-jar ./run/server/cache/mojang_26.3.jar \
  [--official-bundle "%APPDATA%/horizon-launcher/versions/26.3"]

# --server-jar 的来源：Paper 首次启动时会从 Mojang 拉一份原版服务端 jar 到
#   run/server/cache/mojang_26.3.jar；若还没有，先按 deploy/README.md 跑一次 Paper，
#   或从 versions/26.3/26.3.json 的 downloads.server.url 直接下载。
# --official-bundle 可省略：仓库 vendor/horizon-exporters/ 已备份了 exporters/。

# 4) 进服
<源码目录>/target/debug/horizon-client.exe \
  --resources "C:/Users/<u>/projects/_recon/hzroot/.local/horizon-client/26.3" \
  --server 127.0.0.1:25566 --name RustTest --render-distance 6
```

服务器侧（另一个终端，**先把编译停掉**）：

```bash
cd run/server && ../../Apps/jdk25/bin/java.exe -Xms4G -Xmx4G -XX:+UseCompactObjectHeaders \
  -XX:+AlwaysPreTouch -jar paper.jar --nogui
# 就绪标志：Done (xx xs)；随后 python scripts/mc_slp_query.py 127.0.0.1 -p 25566 应报协议 777
```

---

## 5. 四个坑（都实际踩过，按出现顺序）

| 现象 | 原因 | 解法 |
|---|---|---|
| `Missing … versions/26.3/26.3.json` / `Horizon does not download the game` | prepare 不下载游戏，只读本机安装 | `scripts/make_mc_install.py` |
| `26.3.json is not a 26.3 version file Horizon knows (sha1 …)` | Mojang **重发过** 26.3 的 json，不在 `research-lock.json` 的 `accepted_manifest_sha1` 里 | 把 pinned json 存成 `<root>/.local/minecraft/26.3/manifest.json`（脚本已自动做，可直接按哈希下：`piston-meta.mojang.com/v1/packages/<sha1>/26.3.json`） |
| 客户端崩在 `waiting for world resources`，报 `fluid_state_definitions Missing` | 用了**官方安装包的旧 `mods/`**；它不产这个键 | 换成**与 Rust 源码同一提交**的 `mods/`。该键是 `block-behaviours.json` 里的**字段**，不是单独文件 |
| `curl: (23) client returned ERROR on write` | curl 写某些目录被拒（Desktop / Roaming） | 用 Python 下载（脚本都是）；并显式禁用代理 |
| `Missing …/libraries/org/lwjgl/lwjgl-freetype-3.4.3.jar` | 下载脚本只取了 `downloads.artifact`，漏了 `downloads.classifiers`（平台 natives） | `make_mc_install.py` 已同时下 artifact + classifiers |
| 同一个 `3.4.3` 的 json，一处要 `lwjgl-freetype:3.4.3`、一处要 `3.4.3-mojang-2.15.0` | **Mojang 重发 json 时连 libraries 坐标都会变**（锁里"只有 assetIndex 不同"的说法已过时） | `prepare_resources.py` 优先用本机 json 并把它的 sha1 追加进白名单；只有 prepare 仍拒绝才退回 pinned json |

**外网相关**：`git push` 直连经常 `Connection was reset`。三条路，按优先级：
1. `python scripts/push_api.py --repo LOU20202020/endpaper-mc`（走 api.github.com，通常可用；只从 git 对象取内容，能保证远端 tree 与本地一致）
2. 开代理后 `git -c http.proxy=socks5h://127.0.0.1:10808 push`
3. 手动 blob→tree→commit→ref（不要从工作区读文件，会带 CRLF 使远端 tree 与本地不一致——踩过）
**代理残留会更糟**：Windows 系统代理（`HKCU\…\Internet Settings\ProxyEnable`）指向已关闭的本地代理时，浏览器和 Python 全部断网——用完代理务必确认 `ProxyEnable=0`。

**本机特有的一条坑（不是 git 的错）**：这台机器的 Git/gh 是随应用以 MSIX 别名安装的，
**Python 脚本无法 spawn `git` / `gh`**（`PermissionError: [WinError 5] 拒绝访问`，`cmd /c` 和 PowerShell 也一样）。
所以 `scripts/push_api.py` 在 bash 终端里会直接失败，但**在 Hermes 的 `execute_code` 里可以正常跑**（那边 PATH 不同）。
换到正常安装 Git 的机器上则没有这个问题。真要手动推时，也可以只用 `gh api` 的 blob→tree→commit 流程。

---

## 6. 文件地图

| 文件 | 内容 |
|---|---|
| `README.md` | 项目定位与合规红线 |
| `docs/handoff.md` | **本文件**，接手先读 |
| `docs/conventions.md` | **写文档/记进度/写 ADR 的规矩**（单一事实来源表、状态四档、交付前自检） |
| （验证记录） | 2026-11-30 00:52：**空目录 + 仓库 vendor 导出器**从零跑通，冷启动 346.6 s，产出 43 个资源文件，客户端 `VerifyBot` 进服（`entity id 1497`）。本手册的复现路径据此验证过一遍。 |
| `docs/decisions.md` | ADR 0001–0016：基座选择、分发、服务器系统、群互通、测试分层、视距、资源方案 |
| `docs/contracts/01–06` | 能力协商 / 服务端边界 / 缓存索引 / 分发清单 / 认证与皮肤 / QQ 桥 |
| `docs/roadmap.md` | 阶段与工时、**进展表与实测数据** |
| `docs/mobile.md` | 单 APK 目标、多版本运行时、APK 体积估算 |
| `docs/research/client-selection.md` | 为什么选 Horizon（含手机端四仓库调查） |
| `docs/architecture.md`、`docs/runbook.md`、`docs/testing.md`、`docs/cost.md` | 架构 / 运维 / 测试分层 / 成本 |
| `scripts/make_mc_install.py` | 造最小 Minecraft 安装 |
| `scripts/prepare_resources.py` | 跑通 prepare 链路并自检产物 |
| `scripts/doc_check.py` | **文档一致性自检**：隐私词 / 过期事实 / 坏链接 / 日期 |
| `scripts/push_api.py` | `git push` 被 reset 时用 API 推送，并保证远端 tree 与本地一致 |
| `scripts/mc_slp_query.py` | 服务器状态查询（协议号是版本判断依据） |
| `scripts/qqbot_probe.py` | QQ 官方机器人压测探针（默认干跑） |
| `deploy/` | 服务端配置模板与启动脚本示例 |

---

## 7. 下一步（按顺序，带判据）

| 顺序 | 任务 | 完成判据 |
|---|---|---|
| **1** | **release 构建 + 局域网试玩**：`cargo build --release -p horizon-client`，给同学一个 `启动.bat`（`--server <局域网IP>:25566 --name XX`） | **2 个人进来站 10 分钟不崩** ← 这是"项目值不值得做"的真实判据 |
| 2 | **裁剪**：74 → 45（第一阶段）→ < 20（P3 Gate），每删一批 `cargo check` | 编译时间下降、`cargo check` 通过、客户端仍能进服 |
| 3 | **手机端**：`cargo-ndk` + `aapt2`，单 APK 同时装启动器与客户端 | 手机上能进同一台服 |
| 4 | **认证 / 皮肤**：`docs/contracts/05` | 离线名之外的登录，皮肤能在客户端里改 |

**顺序不要打乱**：裁剪应该在有人真的玩过之后再动（反馈决定删什么）；手机端建立在桌面链路稳定之上。

---

## 8. 待决策（写在 ADR 末尾，动手前先定）

- **ADR 0017（未决）**：传输层是否上 QUIC（契约已写，未定）
- 云主机/服务器硬件与采购时机（`docs/decisions.md` 0009 定的是 Debian + btrfs raid1）
- 分发桶（OSS）是否现在建（0002/0010：主源 OSS，GitHub 仅归档）
- 群互通上线形态（0011 定 McQQBot，D 档实时聊天默认关）

---

## 9. 怎么确认"没坏"（三条验收命令）

```bash
python scripts/mc_slp_query.py 127.0.0.1 -p 25566     # 期望：协议 777
python scripts/prepare_resources.py --source … --root …  # 期望：含 fluid_state_definitions ✅
# 客户端进服后期望服务器日志出现：<name> joined the game
```

---

## 10. 外部资源与出处

| 东西 | 出处 |
|---|---|
| 基座源码 | `0CYBER/horizon-free` @ `d7eb6fc8`（LGPL-3.0）；镜像在 `LOU20202020/horizon-src-archive` |
| Paper 服务端 | `fill.papermc.io`（下载后记 sha256，见 `docs/roadmap.md`） |
| 游戏文件 | Mojang 官方：`piston-meta.mojang.com`（版本元数据）、`piston-data.mojang.com`（jar） |
| JDK | Temurin 25（本机曾从清华 TUNA 镜像下） |
