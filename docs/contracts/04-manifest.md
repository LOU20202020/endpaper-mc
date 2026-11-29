# 契约 04 · manifest（分发唯一真源）

**问题**：四个组件（客户端 / 传输扩展 / 启动器 / 服务端插件）各有版本流，没人定义"哪一套组合是合法的"。第十天就会出现"同学客户端是新版、插件是旧版、字段对不上"。

**规则：启动器只认 manifest，不认任何组件自称的版本。**

## 1. 文件

```
https://<你的域名>/manifest.json
```

```json
{
  "schema": 1,
  "channel": "stable",
  "updated": "2026-12-01T12:00:00Z",

  "mc": {
    "version": "26.3",
    "assetsUrl": "https://piston-meta.mojang.com/.../26.3.json"
  },

  "client": {
    "version": "0.3.1",
    "url": "https://endpaper.oss-cn-hangzhou.aliyuncs.com/client/endpaper-client-0.3.1-win-x64.zip",
    "mirrors": [
      "https://github.com/LOU20202020/endpaper-mc/releases/download/v0.3.1/endpaper-client-0.3.1-win-x64.zip"
    ],
    "sha512": "…",
    "size": 41943040,
    "platforms": {
      "win-x64":     { "url": "…/client/endpaper-client-0.3.1-win-x64.zip",   "sha512": "…", "size": 41943040 },
      "linux-x64":   { "url": "…/client/endpaper-client-0.3.1-linux-x64.tar.zst", "sha512": "…", "size": 45000000 },
      "android-arm64": { "url": "…/client/endpaper-client-0.3.1-android-arm64.apk", "sha512": "…", "size": 62914560 }
    },
    "platforms_note": "桌面走启动器；Android 直接下 APK 侧载（同学在手机浏览器打开 OSS 链接即可）；iOS 暂不提供"
  },

  "protocol": {
    "proto": 1,
    "capabilities": ["zstd-v1", "chunkcache-v1", "budget-v1"]
  },

  "server": {
    "paper": "26.3",
    "plugin": { "version": "0.3.1", "sha512": "…" }
  },

  "fallback": {
    "vanilla": true,
    "note": "扩展不可用时自动走原版路径"
  }
}
```

## 2. 启动器校验顺序

1. 拉 manifest → 校验 JSON schema
2. 比对本地客户端版本与 `sha512`；不一致则下载（支持增量）
3. 校验 `protocol.proto` 与服务端一致；不一致则**拒绝启动并提示更新**
4. 校验 MC 版本与 `mc.version` 一致
5. **任何一步失败 → 给明确错误，不静默降级**

## 3. 版本策略

| 规则 | 说明 |
|---|---|
| 客户端与插件**同号** | `0.3.1` 同时指客户端与插件，减少组合爆炸 |
| `proto` 是整数，只在**不兼容**时 +1 | 兼容扩展靠 capability 名，不靠 proto |
| manifest 不可变 | 每次发布新增文件（`manifest-0.3.1.json`），`manifest.json` 只做指针 |
| 回滚 = 改指针 | 出问题 30 秒回滚到上一个 manifest |
| 强制更新窗口 | 客户端启动时检查；落后 > 2 个版本必须更新 |

## 4. 分发：玩家从启动器进来，启动器从三处拿货

**原则：GitHub 是仓库，不是门面。玩家永远只看到启动器。**

```
同学 ──► 启动器（一次，群里给链接 / 网盘 / Release）
          │
          ├─ ① 拉 manifest（几 KB，阿里云 OSS，国内毫秒级）
          ├─ ② 下载客户端（首选 OSS 镜像，失败回退 GitHub Release）
          ├─ ③ 下载官方 assets（piston-meta.mojang.com，只给 URL 不转发）
          └─ ④ 启动客户端 → 连服
```

| 产物 | **主源（玩家实际走）** | 归档 | 理由 |
|---|---|---|---|
| `manifest.json` | **OSS**（几 KB） | 仓库内 `manifest/` | 必须最快最稳；放 GitHub 在国内会拖慢每次启动 |
| 客户端 zip（约 40 MB） | **OSS** | GitHub Release | 国内直连几 MB/s；GitHub 只做合规门面与长期存档 |
| 启动器 exe（10–30 MB） | **OSS** | GitHub Release | 同上 |
| 官方 assets | Mojang 官方源 | ❌ 不许镜像 | 合规红线：不转发任何 Mojang 资产 |

> **顺序很重要**：`url` 指向国内可用的 OSS，`mirrors` 放 GitHub。
> GitHub 的 Release 资产走 `release-assets.githubusercontent.com`，国内实测 **300 秒超时**（本人 2026-11-29 亲测），不能当主源。

### OSS 做主源的三个现实条件

| 条件 | 说明 |
|---|---|
| **不需要备案** | 用默认域名 `*.oss-cn-hangzhou.aliyuncs.com` 直接下 zip 完全合规；备案只在绑自定义域名做网页时才需要 |
| **bucket 公共读** | 同学不带任何凭据，必须公共读；只放 zip 与 json，没有敏感内容 |
| **成本可忽略** | 40 MB × 300 次 = 12 GB，外网流出 0.5 元/GB ≈ **6 元/年** |

### 防刷（公共读必须配的护栏）

公共读 bucket 最怕被脚本刷流量。三道：

| 护栏 | 做法 |
|---|---|
| 日流量告警 | OSS 控制台设每日 50 GB 告警，被刷当天就知道 |
| 单文件体积固定 | 只允许 `client/*.zip` 与 `manifest*.json` 两种前缀，别放别的东西 |
| 可选：私有 + 预签名 | 若真被刷，改成私有 bucket，manifest 里放 7 天有效的签名 URL（需要一个小 API 生成） |

### 成本测算（阿里云 OSS 华东1，2026 口径）

外网流出 **忙时 0.5 元/GB、闲时 0.25 元/GB**；存储 0.12 元/GB/月；GET 约 0.01 元/万次。

单次下载 40 MB = 0.039 GB：

| 场景 | 流量 | 费用（忙时） |
|---|---|---|
| 一轮发版，200 人更新 | 7.8 GB | **3.9 元** |
| 全年累计 1 000 次下载 | 39 GB | **19.5 元** |
| 全年 2 000 次（一年发 6 版） | 78 GB | **39 元** |
| **续传失效，每人重下 3 次** | 234 GB | **117 元** |
| **被脚本刷到 1 TB** | 977 GB | **488 元** |

存储（保留 10 个历史版本）≈ 0.4 GB ≈ **0.05 元/月**；请求费可忽略。

**三条结论**：

1. **正常使用是 20–40 元/年**，不是几十上百——量小，单价不吓人
2. **断点续传做对与否差 3 倍**（39 元 vs 117 元），这是最容易被忽略的一笔
3. **唯一的爆点是被刷**：公共读 bucket 必须配日流量告警

### 什么时候该换方案

| 年流量 | 做法 |
|---|---|
| < 100 GB | OSS 按量，几十元，**别折腾** |
| 100–500 GB | 买 OSS 外网流出流量包（比按量便宜） |
| > 500 GB | 上 CDN（回源只算一次）或换 Cloudflare R2（出流量 $0，但国内速度不稳、需绑卡） |
| 被刷 | 立刻转私有 bucket + 7 天预签名 URL + 单 IP 限速 |

### 下载器必须满足的四条

| 规则 | 说明 |
|---|---|
| **HTTP Range 分片 + 断点续传** | 校园网断流是常态，不能一次失败就从头下 |
| **sha512 校验后原子替换** | 下到 `*.partial`，校验通过才改名，避免半截文件被当成完整版 |
| **镜像竞速** | 同时探测主源与镜像的 1 KB 延迟，选快的；失败自动换 |
| **失败提示要具体** | "下载失败（OSS 403）" 而不是 "更新失败" |
| 客户端体积 | 只装自有二进制；**assets 不打包**，走官方源 |

### 启动器怎么发（第一次的那一下）

| 渠道 | 适用 | 注意 |
|---|---|---|
| GitHub Release 页面链接 | 公开、可追溯 | 国内直接下 10–30 MB 通常可接受 |
| 班群 / 校内网盘 | 最快传到同学手里 | 杀软可能误报（未签名 exe），准备一句解释 |
| OSS 镜像短链 | 群里贴一个短链 | 最顺手，成本几分钱 |

## 5. 不做什么

- ❌ 客户端内置服务器地址（地址也进 manifest）
- ❌ 允许"版本不一致也能连"（会变成无尽的兼容补丁）
- ❌ 把 manifest 托管在自己的游戏服务器上（一台机器挂了全站连不上）
