# 运维手册（最小版）

> 只写四件事：**备份、恢复演练、重启、事故处理**。其余等真出问题再补。

## 0. 约定

| 项 | 约定 |
|---|---|
| 目录 | `/srv/endpaper/`（macOS：`~/endpaper/`） |
| 子目录 | `mcdr/`（MCDR 根：`server/` `config/` `plugins/`）、`auth/`（endpaper-auth）、`backup/`（PB 库与快照） |
| 密钥 | systemd `EnvironmentFile` 或 `~/.env`，**不进 git、不进备份** |
| 时区 | 服务器统一 `Asia/Shanghai` |

## 1. 备份架构：四层，按「能恢复多快」设计

**核心原则：备份的形式由 RTO（恢复时间）决定，不是由便宜决定。**

一个 120 GB 的世界，从家宽网络拉回来要 **9 小时**。灾难现场等 9 小时，等于没有备份。所以云不是主力，**本地冗余 + 离线盘才是主力**。

| 层 | 介质 | 挡住哪种故障 | RPO | RTO | 成本 |
|---|---|---|---|---|---|
| **L0 冗余** | 双盘 RAID1 / btrfs raid1 | **单盘损坏（最高频，占七成以上）** | 0 | 0 | 一块 4 TB ≈ 600 元 |
| **L1 快照** | 本地文件系统快照 | 误删、炸档、腐竹、插件崩坏 | 1 小时 | **秒级** | 0 |
| **L2 离线** | 移动硬盘，每周拷，异地存 | 勒索、误删、整机烧毁/被盗 | 7 天 | **1 小时** | 一块 4 TB ≈ 500 元 |
| **L3 云端** | 阿里云 OSS，**只镜像当前世界** | 家里与学校同时没了 | 1 天 | 小时级 | 119 元/年 |

**关键改变：云端不存世界历史。** 历史在 L1（秒级）、灾难靠 L2（1 小时）、云只做最后一道保险——既不花几十 GB 存重复副本，也不让恢复等半天。

### 1.0 先估体积（决定盘要多大）

世界体积几乎由**预生成半径**决定（含下界/末地/插件 +30%，按 3 MB/region）：

| 预生成半径 | 见方 | 世界体积 |
|---|---|---|
| 5 000 m | 10 km | 1.5 GB |
| 10 000 m | 20 km | 5.8 GB |
| 15 000 m | 30 km | 13 GB |
| 20 000 m | 40 km | 23 GB |
| 30 000 m | 60 km | 52 GB |

**长跑服还要乘 2–5 倍**（玩家自由探索 + 建筑 + 实体/箱子数据），两年下来 **30–120 GB 是常态**。

> 结论：预生成半径是成本开关（差 9 倍）。校园服钉在 **R = 5 000–10 000 m**，到边界用世界边界提示引导，而不是无限扩张。

### 1.1 L0：双盘冗余（先做这个）

```bash
mkfs.btrfs -m raid1 -d raid1 /dev/sdb /dev/sdc
mount /dev/sdb /srv
btrfs filesystem usage /srv

# 每月一次，查静默坏块
btrfs scrub start -B /srv
```

**为什么先做 L0**：单盘坏是最常见的故障。600 元消掉七成风险，比任何云、任何脚本都划算。

### 1.2 L1：本地历史备份（**用现成的，别自己写**）

MC 社区早有成熟实现，而且把一致性做对了。**定案：MCDR + PrimeBackup**（QuickBackupM 已进入维护模式，PB 是它的接替者，LGPL-3.0，2026-11 仍在更新）。

**它做对的五件事（我上一版全都没写对）**

| # | 做法 | 为什么关键 |
|---|---|---|
| 1 | `save-off` → `save-all flush` → **等 stdout 匹配 `Saved the game`**（超时 10 分钟）→ 才复制 → `save-on` | 不靠固定等待。大服 flush 要几秒，抢跑就拿到撕裂世界 |
| 2 | 忽略 `session.lock` | Windows 下服务端占着这个锁，不排除会**直接备份失败** |
| 3 | **回档前自动备份当前世界** | 回错了还能退回来 |
| 4 | 槽位 + `delete_protection` 秒数（默认 5 槽：0/0/0/3 小时/3 天） | 防止手动备份把重要老档冲掉 |
| 5 | 内容哈希池 + CDC 分块 + pack 文件（PB）；QBM 是整份复制 | 大世界只存变化的数据，空间按增量走 |

```bash
# 服务器侧（MCDR 插件，游戏内 !!pb 操作）
# config/PrimeBackup/config.json 关键项
turn_off_auto_save      = true
commands.save_all_worlds = "save-all flush"
saved_world_regex       = ["Saved the game", "Saved the world", "System chat: Saved the game"]
save_world_max_wait     = "10m"
ignore_patterns         = ["session.lock"]
```

**兜底：btrfs 快照（块级，和 PB 互补）**

PB 是文件级去重；btrfs 快照是块级 COW。两者并存：PB 给「可浏览的历史版本 + 游戏内回档」，btrfs 给「整盘秒回」。

```bash
# 每小时，在 PB 备份完成后顺手打一个（此时世界已停写）
btrfs subvolume snapshot -r /srv/endpaper/paper/world /srv/snap/world-$(date +%Y%m%dT%H)
find /srv/snap -maxdepth 1 -name 'world-*' -mtime +2 -exec btrfs subvolume delete {} +
```

> 只在 `save-off` 窗口内打快照。**没有 MCDR 的确认机制时，宁可少打，也不要打撕裂的快照。**
> `.mca` 是整文件更新的：硬链接只能省下没动过的 region，动过的整文件（8 MB/个）要重拷——所以硬链接方案只在没有 btrfs 时退化使用。

### 1.3 L2：每周离线盘（最被低估的一层）

```bash
# 每周日 04:00，插上移动硬盘
rsync -a --delete /srv/endpaper/paper/world/    /media/usb/world/
rsync -a           /srv/endpaper/paper/plugins/ /media/usb/plugins/
sqlite3 /srv/endpaper/auth/data.db ".backup /media/usb/auth.db"
sync && umount /media/usb      # 拔盘带走
```

- **物理离线是唯一不怕勒索、误删、账号被盗的介质**
- 每学期带一份到学校或亲戚家（异地）——家里失火也不丢

### 1.4 L3：云端只镜像当前状态

```bash
# 每天 03:30
rclone sync /srv/endpaper/paper/world oss-crypt:endpaper/world \
       --transfers 4 --checkers 16 --bwlimit 8M --max-age 7d

# 轻资产（几十 MB）保留 30 天历史
rclone copy /srv/endpaper/auth/data.db oss-crypt:endpaper/auth/data-$(date +%F).db
rclone delete --min-age 30d oss-crypt:endpaper/auth
```

- `--bwlimit 8M`：**备份不许吃玩家上行**。MC 每人才 30–80 KB/s，备份跑满会让所有人卡到掉线
- `--max-age 7d`：只传 7 天内动过的 region；一年没动过的区域传一次就永久跳过
- 云端**不做世界历史**：要回档去 L1/L2，不给 OSS 交钱存 30 份世界

### 1.5 首次全量只做一次

| 世界 | 30 Mbps | 50 Mbps | 100 Mbps |
|---|---|---|---|
| 30 GB | 2.3 h | 1.4 h | 0.7 h |
| 60 GB | 4.6 h | 2.7 h | 1.4 h |
| 120 GB | 9.1 h | 5.5 h | 2.7 h |

之后每天增量只有变化过的 region（实测 200 MB–2 GB），`--bwlimit 8M` 下一晚上传完。

### 1.6 备份范围

```
世界文件夹（level-name）· server.properties · 插件配置（plugins/*/config）
· auth 的 SQLite（含密码哈希，必须加密）· manifest.json
```

### 1.7 为什么直接用 MCDR 生态，而不是自研运维外壳

| 维度 | 自研（Rust 外壳） | MCDR + PrimeBackup |
|---|---|---|
| 一致性（停写确认） | 自己解析 stdout / RCON，要处理超时、乱码、多世界 | 现成，`saved_world_regex` + 10 分钟超时 |
| 历史版本 | 自己设计槽位与保护策略 | 槽位 + `delete_protection`；PB 用 PBS 式 prune |
| 去重 | 自己接 restic 或写 CDC | 哈希池 + CDC + pack 文件，专为 MC 优化 |
| 回档安全 | 自己实现确认/回滚 | 倒计时确认 + 自动 pre-restore 备份 + 回收站回滚 |
| 查看备份内容 | 只能 tar 解开 | FUSE 挂载 / 独立 CLI（不依赖 MCDR） |
| 开发成本 | 2–4 周 | 0（装插件 + 配 config） |
| 中文社区 | 只有我们 | TIS 出品，教程与答疑多 |

**代价**：服务端进程被一层 Python 外壳包着（故障面角 +1），与"全 Rust"的叙事有轻微妥协。但客户端、传输层、auth 仍然是自己的 Rust 代码，MCDR 只负责"管进程 + 管备份"。

**自研的部分收窄为一段搬运**：PB 备份库 → 离线盘（`rsync`）→ OSS（`rclone`），这段没有任何现成轮子覆盖。

### 1.8 装法（MCDR ≥ 2.12.0，PB 要求）

```bash
# 1. 独立 venv，不污染系统 Python
python3 -m venv /srv/endpaper/mcdr-venv
/srv/endpaper/mcdr-venv/bin/pip install -U pip mcdreforged

# 2. 初始化目录（生成 server/ config/ plugins/ logs/）
cd /srv/endpaper/mcdr && /srv/endpaper/mcdr-venv/bin/mcdreforged init

# 3. 放服务端与插件
#    server/paper.jar           Paper 本体
#    server/start.sh            java -Xms6G -Xmx6G <Aikar flags> -jar paper.jar nogui
#    plugins/PrimeBackup.mcdr   PB 插件包（.mcdr 后缀）
#    config/PrimeBackup/config.json   按 1.2 的关键项配置

# 4. 备份库放到 RAID1 卷上（别放在 server/ 里，避免被回档连带覆盖）
#    backup_root = /srv/endpaper/backup/pb
```

**systemd 托管**

```ini
[Unit]
Description=endpaper MCDR (Paper + PrimeBackup)
After=network-online.target

[Service]
Type=simple
User=mc
WorkingDirectory=/srv/endpaper/mcdr
EnvironmentFile=/srv/endpaper/mcdr.env
ExecStart=/srv/endpaper/mcdr-venv/bin/mcdreforged start
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**PB 计划任务**（config 里配，别用外部 cron，否则绕过一致性时序）

```json
"scheduled_jobs": {
  "enabled": true,
  "jobs": [
    { "name": "hourly",  "crontab": "5 * * * *",  "comment": "自动" },
    { "name": "daily",   "crontab": "30 3 * * *",  "comment": "每日" }
  ],
  "prune": { "enabled": true, "crontab": "0 4 * * *" }
}
```

**注意**：装上 MCDR 后，重启 / 公告 / 控制台命令都走 MCDR（`!!MCDR` 或控制台），不要再另开 tmux 或 RCON——两条控制路径会打架。

### 1.9 备份到底都落在哪（目录地图 + 找回路径）

```
/srv/endpaper/                        ← RAID1（btrfs，2×4 TB → 可用 4 TB）
├── mcdr/
│   ├── server/world/                 ← 唯一的「活世界」，玩家正在玩的这一份
│   ├── server/plugins/               ← 插件与其配置
│   ├── config/PrimeBackup/config.json
│   └── plugins/PrimeBackup.mcdr
├── auth/data.db                      ← 账号库（含密码哈希）
└── backup/                           ← 所有备份，且**不能放在 server/ 下**
    ├── pb/                           ← PB 去重库（pack 文件 + 数据库）
    ├── snapshot/world-YYYYmmddTHH/   ← btrfs 快照（48 小时）
    └── export/endpaper-YYYY-MM-DD.tar.zst   ← 每月一份自包含包
```

| 位置 | 谁写入 | 保留 | 120 GB 世界的实际占用 | 角色 |
|---|---|---|---|---|
| `mcdr/server/world/` | 服务端 | 唯一一份 | 120 GB | 玩家在玩的 |
| `backup/pb/` | PB 计划任务（每小时） | PBS 式 prune（日 7 / 周 4 / 月 3） | **≈150–200 GB** | **日常回档主力** |
| `backup/snapshot/` | btrfs（PB 完成后顺手打） | 48 小时 | 日增量 ×2 ≈ 2–5 GB | 块级秒回 |
| 移动硬盘 `/media/usb/endpaper/` | 每周 rsync | 滚动 4 周 | 库副本 + 4 份 export ≈ 500 GB | 整机灾难 |
| OSS `endpaper/world/` | 每天 rclone | 1 份镜像 | 120 GB | 两地同时出事 |

**磁盘预算**（4 TB 可用）：活世界 120 + PB 库 200 + 快照 5 + 每月 export 150 ≈ **475 GB**，余量 3.5 TB——真正该担心的是世界无限膨胀，不是备份。

### 找回路径：丢了什么就去哪拿

| 事故 | 从哪一份拿 | 怎么拿 |
|---|---|---|
| 炸了主城、误删建筑 | `backup/pb/` 最近一份 | 游戏内 `!!pb` 选备份 → 倒计时确认（回档前自动备份当前世界） |
| 世界损坏（region 报错） | `backup/snapshot/` | `btrfs subvolume snapshot snapshot/world-<时间> \ 新目录` |
| PB 库本身坏了 | 移动硬盘 | `rsync -a /media/usb/endpaper/pb/ /srv/endpaper/backup/pb/` |
| 整机烧毁 / 硬盘全坏 | 移动硬盘 | 拷回 → 起服，**1 小时量级** |
| 家里与学校同时没了 | OSS | `rclone copy oss-crypt:endpaper/world /srv/endpaper/mcdr/server/world -P` |
| 世界目录被 `rm -rf` | OSS 或 PB | 同上，**别在生产目录上直接恢复** |

### 三条铁律

1. **`backup/` 不能放在 `server/` 里面**——回档时会被连带覆盖，`rsync --delete` 也可能顺手删掉
2. **PB 的 pack 文件不许手工动**，要搬就整库搬（`rsync -a`）
3. **恢复永远先回到临时目录或新世界名**，起服验证过再替换生产

## 2. 恢复演练（每季度）

**没演练过的备份 = 没有备份。**

| 场景 | 从哪恢复 | 目标时间 |
|---|---|---|
| 误删建筑 / 装置炸档 | L1 快照 | **< 5 分钟** |
| 世界损坏（region 报错） | L1 → 不行用 L2 | < 1 小时 |
| 整机烧毁 / 硬盘全坏 | L2 离线盘 | 拷回 + 起服 **< 1 小时** |
| 家里与学校同时没了 | L3 云端 | 半天 |

```bash
# L1 回档（btrfs：秒级，不占额外空间）
btrfs subvolume snapshot /srv/snap/world-20261129T18 /srv/endpaper/paper/world-restore

# L2 恢复（离线盘，1 小时量级）
rsync -a /media/usb/world/ /srv/endpaper/paper/world/

# L3 恢复（云端，最慢的一层）
rclone copy oss-crypt:endpaper/world /srv/endpaper/paper/world -P --transfers 8
```

**判据**：用副本起一次服（换端口 25566），登录验证出生点坐标、背包、领地、`/tps`。

**做不到就改流程，别改判据。**

## 3. 滚动重启

```bash
# MCDR 控制台直接转发命令给服务端（不要再另开 tmux/RCON）
say 服务器 60 秒后重启
save-all flush
stop                      # 优雅停服；systemd 按 Restart 策略处理
# 需要主动重启就直接 systemctl restart mcdr
```

验证：

```bash
ss -tlnp | grep 25565            # 端口起来了
python3 scripts/mc_slp_query.py 127.0.0.1   # MOTD / 在线数
!!MCDR status                     # MCDR 侧确认进程与插件正常
```

> 两条控制通道（MCDR 控制台 + tmux/RCON）同时存在会互相干扰，装 MCDR 后只留 MCDR。

## 4. 监控（三条就够）

| 指标 | 命令 | 阈值 |
|---|---|---|
| TPS / MSPT | `spark tps` 或 `/tps` | TPS < 19 告警 |
| 磁盘 | `df -h /srv` | 剩余 < 15% 告警 |
| 出口带宽 | `vnstat -i eth0 -m` | 月流量异常翻倍要查 |

外加：`curl -sf http://127.0.0.1:8080/health` 探 auth 存活。

## 5. 事故处理

| 症状 | 先看什么 | 处理 |
|---|---|---|
| 崩溃循环 | `journalctl -u paper -n 100` | 回滚插件/配置；世界问题用 L1 快照 |
| 世界损坏（region 报错） | 日志里的 chunk 坐标 | 停服 → L1/L2 恢复 → 找触发装置 |
| auth 打不开 | `curl /health`、`journalctl -u auth` | 重启；SQLite 锁查残留进程 |
| 连不上 | `ss -tlnp`、防火墙 | 放行 `25565/tcp`、`19132/udp` |
| **单盘报错** | `dmesg`、`btrfs scrub status` | 换盘 → `btrfs replace start`（RAID1 期间服务不停） |
| 证书过期 | `openssl s_client -connect host:443` | `acme.sh --renew`；到期前 14 天加提醒 |
| 备份任务失败 | rclone 日志 | 单独 grep `ERROR`；密钥失效最常见 |

## 5.1 硬盘故障处置

### 先分清是"盘坏"还是"线坏"

| 证据 | 结论 |
|---|---|
| `dmesg` 出现 `blk_update_request: I/O error` + SMART `UDMA_CRC_Error_Count` 在涨 | **多半是 SATA 线/接口/供电**，先换线换口，别急着判盘死刑 |
| SMART `Reallocated_Sector_Ct`、`Pending_Sector_Ct` 涨 | 盘在坏，**立刻准备换**，别等它彻底死 |
| `btrfs device stats /srv` 出现 read/write/corruption 计数 | 该设备有问题，把它换掉 |
| `dmesg` 大量 ata 超时、盘掉线又回来 | 线或盘，按上面两条区分 |

```bash
sudo smartctl -a /dev/sdb | grep -E 'Reallocated|Pending|CRC|Health'
sudo btrfs device stats /srv
sudo dmesg -T | grep -iE 'I/O error|ata[0-9]' | tail -20
```

### 场景 A：一块盘坏（RAID1，**服务不停**）

```bash
# 1. 确认阵列还在、只是降级
btrfs filesystem show /srv

# 2. 换盘（有背板可热插；否则关机换）
#    新盘容量 ≥ 旧盘

# 3. 用 replace 重建（拷的是"已用数据"，不是整盘 4 TB）
btrfs replace start 1 /dev/sdd /srv        # 1 = 坏盘的 devid
btrfs replace status /srv                  # 进度，期间服务照常跑

# 4. 收尾
btrfs device stats /srv                    # 计数应清零
btrfs scrub start -B /srv                  # 校验一遍
```

**重建时间取决于已用空间**：475 GB @120 MB/s ≈ **70 分钟**（不是 4 TB 的 9 小时）。期间写入变慢一点，TPS 通常无感。

### 场景 B：两块盘都坏 / 阵列起不来

**不要试图修复**，重建比抢救快：

```bash
mkfs.btrfs -m raid1 -d raid1 /dev/sdb /dev/sdc
mount /dev/sdb /srv
rsync -a /media/usb/endpaper/pb/     /srv/endpaper/backup/pb/
rsync -a /media/usb/endpaper/world/  /srv/endpaper/mcdr/server/world/
# 再补 auth/data.db 与插件配置，起服验证
```

耗时：格式化 5 分钟 + 拷 500 GB ≈ **1.5 小时**。

### 场景 C：只剩一块盘，能不能先跑

```bash
mount -o degraded /dev/sdb /srv       # 能起，但已无冗余
```

能跑，但此刻任何一次写坏就全没。**优先换盘，不要在这个状态下跑满一周。**

### 三条硬规则

1. **RAID1 不是备份**——误删、勒索、逻辑损坏会同时写进两块盘，L2/L3 照旧必须做
2. 新盘容量 ≥ 旧盘，型号可以不同（btrfs 不挑），但**别买和现有盘同批次**，同批次常同寿命
3. 每季度 `btrfs scrub`，静默坏块靠它早发现（btrfs 有校验和，RAID1 下能自动用另一份修）

> 建议加一块**冷备盘**（同容量，600 元，不过电放着）。真坏盘时不必等快递，当天就能换。

## 6. 成本

| 项 | 金额 | 说明 |
|---|---|---|
| 4 TB HDD × 2（RAID1） | 1 200 元 一次性 | L0，消掉七成故障 |
| 移动硬盘 4 TB | 500 元 一次性 | L2，物理离线 |
| 冷备盘 4 TB（推荐） | 600 元 一次性 | 坏盘当天能换，不等快递 |
| OSS 500 GB 存储包 | **118.99 元/年** | L3，只存当前世界（≤500 GB 都够） |
| 电费（N100 12 W） | 56 元/年 | 浙江一档 0.538 元/度 |
| **合计** | **1 700 元 一次性 + 175 元/年**（含冷备盘 2 300 元） | |

**对比纯云方案**：一次性 0 元、每年 119–691 元，但整机毁掉时 RTO **9 小时**。多花的硬件钱买的是"1 小时就能重新开服"。

> 世界超过 500 GB 时：先删无用 region（`region/` 里 mtime 一年以上且无玩家足迹的），再考虑 1 TB 档。删比买便宜。

## 7. 待补（还没写）

- 版本升级流程（MC 大版本时先升谁）
- 密钥轮换（RSA 皮肤签名、velocity secret）
- 毕业交接清单
