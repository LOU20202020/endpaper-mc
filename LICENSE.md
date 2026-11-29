# 许可

本仓库按部分分层许可。

| 部分 | 许可 | 原因 |
|---|---|---|
| 客户端（基于 **Horizon** 的 fork 及衍生） | **LGPL-3.0** | 继承 [Horizon](https://github.com/0CYBER/horizon-free)（ADR 0013）；源码镜像见 `horizon-src-archive` |
| `vendor/horizon-exporters/` | **LGPL-3.0** | Horizon 自写的 Java 导出器的编译产物，同样 LGPL |
| `plugin/`（服务端插件） | **GPL-3.0** | 与 Paper（继承 Bukkit/Spigot 的 GPL-3.0）生态一致 |
| `docs/`、`contracts/`、数据集 | **CC BY-SA 4.0** | 文档允许转载，要求署名与同样方式共享 |
| 启动器 [endpaper](https://github.com/LOU20202020/endpaper) | 沿用其原仓库许可 | 独立仓库 |

> 历史说明：ADR 0003 最初按 Pomme（GPL-3.0）定的分层；ADR 0013 把基座换成 Horizon（LGPL-3.0）后，客户端衍生部分的许可随之改为 LGPL-3.0。以本文件为准。

## 不含 Mojang 资产

本仓库**包含且永远不会包含**任何 Mojang 的代码或资产（`client.jar`、`assets`、`lang`、贴图、音效、数据文件）。

官方资产一律在运行时由启动器从 Mojang 官方源下载。

## 分发义务

- 分发客户端二进制时，必须同时提供**完整对应源码**，包括我们对 Horizon 的修改（LGPL-3.0 要求）
- 保留上游版权声明与许可文本（`LICENSES/`、`vendor/*/README.md`）
- 不得分发含反编译 vanilla 代码的 jar
- 不得以 Minecraft 之名称或官方 logo 宣传本项目

## 引用原文

Mojang EULA：

> you must not distribute anything we've made unless we specifically agree to it. By "distribute anything we've made" what we mean is: give copies of our game software or content to anyone else…
>
> Mods … something original that you or someone else created that doesn't contain a substantial part of our copyrightable code or content.

本项目只做后者。
