# 契约 01 · 能力协商（Capability Negotiation）

**目标**：同一份代码支持"原版行为"与"优化行为"，不写两套协议。

## 1. 握手

在登录阶段（Login Success 之后、进入 Play 之前）通过自定义 payload 通道交换：

```json
// C2S  客户端 → 服务端
{
  "proto": 1,
  "capabilities": ["zstd-v1", "chunkcache-v1", "budget-v1", "lod-v1"],
  "cache_seed": "a3f9c1d2",          // 客户端缓存命名空间（防串服）
  "max_view": 12,
  "lod": { "levels": [4, 8, 16], "max_radius": 512 }   // lod-v1 时必带
}

// S2C  服务端 → 客户端
{
  "proto": 1,
  "enabled": ["chunkcache-v1", "lod-v1"],   // 服务端实际接受的能力
  "cache_index_epoch": 17,                  // 服务端索引代数，变了客户端需全清
  "lod": {                                  // lod-v1 被启用时才有
    "index_url": "https://endpaper.oss-cn-hangzhou.aliyuncs.com/lod/{epoch}/index.bin",
    "tile_url":  "https://endpaper.oss-cn-hangzhou.aliyuncs.com/lod/{epoch}/{level}/{x}_{z}.bin",
    "epoch": 3,                             // 世界改动导致瓦片重建时 +1
    "tile_span": 64                         // 一个瓦片覆盖的列数（64×64）
  }
}
```

## 2. 规则

| 规则 | 说明 |
|---|---|
| **未知能力必须忽略** | 不得因对方多报而断连 |
| **能力名带版本**（`zstd-v1`） | 格式变就换版本，不复用旧名 |
| **为空即原版** | `capabilities: []` 或未握手 → 服务端按原版路径发送 |
| **能力协商失败不阻断登录** | 降级为原版，只记日志 |
| **服务端优先** | 客户端报的能力，服务端可只启用子集 |

## 2.1 `lod-v1`：远处地形由 CDN 补，不由服务器发

**为什么它必须是一个"能力"而不是默认行为**：连别人的服务器时，我们既拿不到 LOD 数据，也不该多发请求——所以它天然适合走能力协商。

| 项 | 规则 |
|---|---|
| 数据来源 | **静态瓦片**，由离线工具从 region 预计算；不放服务器上行 |
| 传输 | 客户端直接向 `tile_url` 拉（OSS/CDN），可永久缓存（内容寻址） |
| 服务端职责 | 只在握手里给 `index_url` / `tile_url` / `epoch`，**不发瓦片本体** |
| 失效 | 世界改动 → 离线重建 → `epoch` +1；客户端发现 epoch 变化即清本地瓦片 |
| 连别人的服 | 能力未启用 → LOD 通道关闭，客户端行为等同原版（远处就是看不见） |
| 降级 | 瓦片拉取失败 → 只是"远处不显示"，不影响正常游玩 |

**收益的量级**：真视距 5–6 解决"近处带宽"，LOD 解决"远处视野"。LOD 瓦片体积相对区块是**百倍量级**的下降，且完全不占用服务器上行。

详见 [decisions/0012](../decisions.md) 与 [contracts/03](03-cache-index.md)。

## 3. 客户端实现约束

- 收发代码**只有一条路径**，扩展点用 `if caps.contains(..)` 分支
- 不允许 `if server == "minecraft" { ... } else { ... }` 这种按地址分流的写法
- 所有扩展能力必须有"关闭即原版"的等价路径，用于故障回滚

## 4. 回滚

| 情况 | 动作 |
|---|---|
| 扩展导致崩溃 | 该能力在服务端 `enabled` 中移除，客户端自动走原版路径 |
| 客户端版本不匹配 | 服务端强制只启 `proto` 相同的能力 |
| 缓存索引损坏 | 提升 `cache_index_epoch`，所有客户端全清 |

## 5. 最小实现（P3 前）

只要实现 `proto` 字段与空能力集即可——**能力协商是第一个要落地的契约，因为它在第一天就决定了协议层的形状。**
