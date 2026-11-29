# 契约 03 · cache-index（第五个组件）

**问题**：客户端一旦缓存区块，系统里就出现一类全新的权威数据——**谁拥有哪个版本的哪一块**。它需要持久化、跨重启、可校验、可失效，**不属于"插件的一个功能"，而是一个独立子系统**。

## 1. 数据模型

```sql
-- 每块一行
CREATE TABLE chunk_index (
  world_id     TEXT    NOT NULL,   -- 世界 UUID（+ 种子）
  cx           INTEGER NOT NULL,   -- 区块 x
  cz           INTEGER NOT NULL,   -- 区块 z
  content_hash BLOB    NOT NULL,   -- 32B：方块+群系+方块实体+光照
  version      INTEGER NOT NULL,   -- 单调递增，每次内容变化 +1
  dirty_since  INTEGER,            -- 非空表示待重算
  updated_at   INTEGER NOT NULL,
  PRIMARY KEY (world_id, cx, cz)
);

-- 每玩家一行（只记摘要，不记全量）
CREATE TABLE player_cache (
  player_uuid  TEXT PRIMARY KEY,
  cache_seed   TEXT NOT NULL,      -- 客户端命名空间
  last_sync    INTEGER,
  verified_at  INTEGER,            -- 最近一次抽检通过时间
  fail_count   INTEGER DEFAULT 0
);
```

## 2. 生命周期

| 事件 | 动作 |
|---|---|
| 服务启动 | 打开索引；校验 `schema_version`；不匹配则重建 |
| 世界重置 / 换种子 | 清空该 `world_id` 全部行，提升 `epoch` |
| MC 版本 / 序列化格式变化 | 更换索引文件前缀（`index-<mcver>-<schemahash>.db`） |
| 方块变化 | 标 `dirty_since`，异步重算，写回 `content_hash` + `version+1` |
| 玩家上线 | 读 `player_cache`，要求客户端上报 have-list |
| 抽检失败 | `fail_count+1`；超过阈值 → 该玩家降级为全量模式 |

## 3. 一致性规则

1. **哈希必须包含光照**：区块包带光照，光照依赖邻居块；只哈希方块会漏光
2. **脏标记优先于缓存**：`dirty_since` 非空时绝不允许命中
3. **增量哈希**：以 section 为单位维护哈希，再合成区块哈希，避免每次全块重算
4. **抽检**：每 N 分钟随机抽 3–5 块要求客户端回报哈希，失败即失效

## 4. LOD 瓦片索引（与区块缓存分开管理）

LOD 瓦片是**静态**的（世界不改就不变），所以它比区块更好做：内容寻址、可 CDN、可永久缓存。

```sql
CREATE TABLE lod_tile (
  world_id    TEXT    NOT NULL,
  epoch       INTEGER NOT NULL,   -- 世界改动导致重建时 +1
  level       INTEGER NOT NULL,   -- 细节层：4 / 8 / 16（每 level 格合并 1 个）
  tx          INTEGER NOT NULL,   -- 瓦片 x（每片 tile_span=64 列）
  tz          INTEGER NOT NULL,
  sha256      BLOB    NOT NULL,   -- 瓦片文件哈希（内容寻址）
  bytes       INTEGER NOT NULL,
  built_at    INTEGER NOT NULL,
  source_hash BLOB    NOT NULL,   -- 生成时依赖的 region 摘要，用于判断是否需要重建
  PRIMARY KEY (world_id, epoch, level, tx, tz)
);
```

| 项 | 规则 |
|---|---|
| 生成 | **离线**：Chunky 预生成后用转换器批量产出，不在运行期算 |
| 存放 | OSS/CDN；**不进服务器上行** |
| 失效 | region 摘要变化 → 标脏 → 下次离线重建 → `epoch` +1 |
| 与区块缓存的关系 | 完全独立：区块会变（版本号），LOD 基本不变（epoch） |
| 一致性 | LOD 允许落后（远处地形旧一点无感）；接缝处由客户端做过渡 |
| 成本 | 静态文件，命中 CDN 后服务器零流量 |

## 5. 存储

- 首选 **SQLite**（单文件、事务、易备份）；量大再换 RocksDB
- 与世界文件同盘会互相拖慢 → **放独立 NVMe** 或独立目录并限速写入
- 每小时随世界一起备份（不含玩家 have-list，那部分可重建）

## 6. 与 anti-xray 的冲突（必须显式声明）

anti-xray 会在每次发送时对同一块做不同混淆 → **哈希不稳定 → 缓存彻底失效**。

**规则：同一世界只能二选一。**
- 生存世界：开 anti-xray，关缓存
- 创造 / 小游戏 / 建筑世界：关 anti-xray，开缓存

这个开关必须写在世界配置里，不能在运行期切换。

## 7. 不做什么

- ❌ 把索引放在内存里（重启即失忆，等于没做）
- ❌ 客户端自己写索引（必须服务端权威）
- ❌ 用区块坐标当唯一键（跨世界会串）
