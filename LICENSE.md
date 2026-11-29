# 许可

本仓库按部分分层许可。

| 部分 | 许可 | 原因 |
|---|---|---|
| `client/`（Pomme fork 及衍生） | **GPL-3.0** | 继承 [Pomme](https://pomme.rs) 的许可 |
| `plugin/`（服务端插件） | **GPL-3.0** | 与 Paper（继承 Bukkit/Spigot 的 GPL-3.0）生态一致 |
| `docs/`、`contracts/`、数据集 | **CC BY-SA 4.0** | 文档允许转载，要求署名与同样方式共享 |
| 启动器 [endpaper](https://github.com/LOU20202020/endpaper) | 沿用其原仓库许可 | 独立仓库 |

## 不含 Mojang 资产

本仓库**包含且永远不会包含**任何 Mojang 的代码或资产（`client.jar`、`assets`、`lang`、贴图、音效、数据文件）。

官方资产一律在运行时由启动器从 Mojang 官方源下载。

## 分发义务

- 分发客户端二进制时，必须同时提供对应源码（GPL-3.0 要求）
- 不得分发含反编译 vanilla 代码的 jar
- 不得以 Minecraft 之名称或官方 logo 宣传本项目

## 引用原文

Mojang EULA：

> you must not distribute anything we've made unless we specifically agree to it. By "distribute anything we've made" what we mean is: give copies of our game software or content to anyone else…
>
> Mods … something original that you or someone else created that doesn't contain a substantial part of our copyrightable code or content.

本项目只做后者。
