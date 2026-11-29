# vendor/horizon-exporters

**这是唯一一份"不在上游源码里"的必需件，所以放进了本仓库。**

## 是什么

`horizon-prepare` 在导出版本数据时会 fork 一个 JVM，运行 Horizon 自己写的 **Java 导出器**（parity oracles）：
它们加载玩家的原版 jar，把方块行为、实体属性、流体状态、datafix 表等 dump 成表格。
本目录就是这些导出器的**编译产物**（75 个 `.class` + 1 个 `manifest.json`，共约 1 MB）。

```
client/dev/horizonlab/parity/*.class    ← 跑在客户端 jar 上
server/dev/horizonlab/parity/*.class    ← 跑在服务端 jar 上
manifest.json                           ← 每个 class 的 sha256 清单
```

## 为什么必须放进仓库

1. 上游源码 `0CYBER/horizon-free` 里**只有 `mods/`（导出器源码），没有编译好的 `exporters/`**；
2. 官方 Launcher 的版本目录里有，但官方分发渠道曾整体下架过一次（auto-flagged）；
3. `horizon-prepare` 的 `--root` 要求这个目录存在，缺了直接报错。

换句话说：**丢了它，这条构建链路就得重新依赖官方安装包**。

## 出处与许可证

- 出处：官方 Launcher 安装目录 `versions/26.3/exporters/`（2026-11-29 取）
- 许可证：**LGPL-3.0**（与基座 Horizon 一致，见仓库根 `LICENSE.md` 与上游 `LICENSES/`）
- 里面**不含任何 Mojang 代码**：它只调用玩家自己提供的原版 jar（与 Horizon 自己的 `PLAY.txt` 说明一致）

## 完整性校验

`manifest.json` 里有每个 class 的 sha256，可自行核对：

```bash
python - <<'PY'
import hashlib, json, pathlib
root = pathlib.Path("vendor/horizon-exporters")
man = json.loads((root / "manifest.json").read_text())
bad = [p for p, want in man["classes"].items()
       if hashlib.sha256((root / p).read_bytes()).hexdigest() != want]
print("不一致：", bad or "无")
PY
```

## 用法

`scripts/prepare_resources.py --official-bundle` 指向官方版本目录时会优先用那里的；
在新机器上可直接把它复制成 `<root>/exporters/`：

```bash
cp -r vendor/horizon-exporters/{client,server,manifest.json} <root>/exporters/
```
