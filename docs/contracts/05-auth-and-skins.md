# 契约 05 · 认证与皮肤（启动器内置，无独立网站）

**决策（0005）**：自建认证服务 + 自建皮肤站；**不提供网页界面**，所有交互在启动器里完成。

## 1. 目标与非目标

| 目标 | 非目标 |
|---|---|
| 同学在启动器里注册 / 登录 / 上传皮肤 | ❌ 不做网页版皮肤站 |
| 玩家 UUID、皮肤、披风由我们自己的服务决定 | ❌ 不做社交、论坛、主页 |
| 原版客户端可通过 authlib-injector 回退接入 | ❌ 不代理、不缓存 Mojang 的任何资产 |

**"不是网站"的含义**：服务端只暴露 **JSON API**（含 authlib-injector 需要的根路径元数据），**不渲染任何 HTML 页面**。人机交互全部在启动器（Tauri）内。

## 2. 组件

| 组件 | 角色 | 技术 |
|---|---|---|
| **endpaper-auth** | Yggdrasil 兼容认证 + 皮肤/披风 + 管理 API | Rust（axum）+ SQLite |
| **启动器（endpaper）** | 唯一用户界面：注册、登录、皮肤上传与预览、邀请码、管理面板 | Rust + Tauri |
| **Paper 插件** | 预登录校验 token、设置 UUID、注入 textures 属性 | Java |
| **Rust 客户端** | 直接调用 API，不需要 authlib-injector | Rust |

## 3. API

### 3.1 Yggdrasil 兼容（原版客户端走这条）

```
POST /authserver/authenticate      {username, password, clientToken?, agent}
POST /authserver/refresh           {accessToken, clientToken?}
POST /authserver/validate          {accessToken, clientToken?}      → 204 / 403
POST /authserver/invalidate        {accessToken, clientToken?}
POST /authserver/signout           {username, password}
POST /sessionserver/session/minecraft/join     {accessToken, selectedProfile, serverId}
GET  /sessionserver/session/minecraft/hasJoined?username=&serverId=
POST /api/profiles/minecraft       [{name}, ...]                     → [{id, name}]
```

`hasJoined` 返回的 `properties` 里必须带 `textures`（value + signature），原版客户端靠它显示皮肤。

### 3.2 皮肤

```
POST /api/user/profile/{uuid}/skin?model=classic|slim   (multipart PNG)
POST /api/user/profile/{uuid}/cape                      (multipart PNG)
GET  /textures/{sha256}.png                             (不变 URL，善用 CDN)
```

- PNG 校验：边长 64×64 或 64×32（旧格式），≤ 128 KB，仅 PNG
- 存储按内容寻址（sha256），同一张图只存一份

### 3.3 authlib-injector 元数据（根路径）

```json
{
  "meta": { "serverName": "endpaper", "implementationName": "endpaper-auth", "implementationVersion": "0.1.0" },
  "skinDomains": ["auth.example.com"],
  "signaturePublickey": "-----BEGIN PUBLIC KEY-----\n…\n-----END PUBLIC KEY-----"
}
```

**这是原版客户端回退路径的握手点，必须严格符合格式。**

### 3.4 管理（启动器管理员模式 / 服务端 CLI）

```
GET  /api/admin/users?status=pending   待审列表（昵称 / 首次登录时间 / IP 归属地 / 备注）
POST /api/admin/users/{id}/approve     批准（准入）
POST /api/admin/users/{id}/reject      拒绝（保留记录，防止反复申请）
POST /api/admin/users/{id}/ban         封禁
POST /api/admin/skin/review            皮肤审核（可选开关）
```

> 原来的 `POST /api/admin/invite`（生成邀请码）**已删除**——准入改用「QQ 群审核」，
> 详见 §3.4.1。

### 3.4.1 准入：QQ 群审核制（2026-11-29 定案）

**为什么不用邀请码**：码是可复制的一次性凭据，会流到群里、被转手、失效后又要重发；而「批准一个具体的微软账号」是不可转让的动作——攻击者要进服，必须真的进群、真的被管理员点过一次。

**流程**

```
① 新玩家在启动器里完成微软授权
② auth 判断：无既有账号 → 建 pending 用户，回给启动器
       { "status": "pending", "apply_no": "A7K3",
         "qq_group": "123456789", "hint": "进群报申请号" }
③ 启动器显示：申请号 + 群号 + 群问题答案（答案由管理员在服务器配置里给）
④ 玩家进 QQ 群，把申请号发到群里
⑤ 管理员在启动器管理页看到：昵称 / 申请号 / IP 归属地 / 首次登录时间 → 点「批准」
⑥ 客户端下次刷新即进入 active，可启动游戏
```

**为什么绕一道群**：群本身就是社区（公告、发版、停机通知），顺带完成"这是本校的人"的验证；申请号只是**对号用的**，不是凭证——它绑在一个已授权的微软身份上，别人捡到也用不了。

**群侧要求（由管理员维护）**

| 项 | 说明 |
|---|---|
| 群号与入群问题 | 问题必须是只有本校人知道答案的（如"东校区在哪条路"），答案写在 auth 配置里供启动器展示 |
| 群公告 | 固定一条：怎么装启动器、怎么报申请号、服务器地址 |
| 审核动作 | 批准 → 在群里回一句"通过"；拒绝 → 私聊说明原因 |
| 群没了怎么办 | 白名单可导出/导入（`GET /api/admin/users?status=active` → CSV），换群后直接批量加人，不依赖群 |

**自动化（可选，二期）**：QQ **官方机器人**（开放平台）被动收到 `@机器人 #apply A7K3` → 回执 → 管理员在启动器点批准 → 机器人私聊通知本人。一期**人肉点按钮即可**，量很小（开学首周 20–40 次）。

**这套的代价（必须承认）**

| 代价 | 后果 |
|---|---|
| 依赖腾讯的群 | 群被误封 → 审核渠道断；靠 CSV 白名单 + 备用联系渠道兜底 |
| 需要人在 | 你不在的那几天，新人进不来（可接受：本来也不是大流量） |
| 未成年人相关信息 | 群里不要收集真实姓名/手机号，只要群昵称 + 申请号 |

## 3.5 微软登录（仅身份，可选正版）

**决策**：微软账号只作**身份证明**，不校验是否拥有 Java 版；正版验证是**可选**的增强。

| 链路 | 请求的 scope | 结果 |
|---|---|---|
| **身份登录**（默认） | `openid profile email offline_access` | 拿到 `sub`，与是否买过游戏无关 |
| **正版验证**（可选） | 追加 `XboxLive.signin` → XSTS → `login_with_xbox` | 成功则标记 `verified`，可解锁官方皮肤/披风 |

**硬规则：默认流程绝不请求 Xbox scope**——大量同学的微软账号没有 Xbox 档案，一请求就卡在"创建玩家代号"。

### 流程放在服务端（不在客户端）

```
启动器 ──POST /api/auth/ms/start──► endpaper-auth ──devicecode──► login.microsoftonline.com
        ◄── user_code + verification_uri ──
同学在手机/浏览器输入码并同意
启动器 ──GET /api/auth/ms/poll────► endpaper-auth ──轮询 token──► 微软
        ◄── 登录成功 + 我们的 accessToken ──
```

好处：`client_secret` 留在服务端；`id_token` 不需要客户端验签；无跳转回调、不需要备案域名。

### 身份表

```sql
identities(
  user_id  TEXT,      -- 内部 UUID：玩家的 MC 身份就是这个，永不随登录方式变化
  provider TEXT,      -- 'microsoft' | 'local' | 'qq'
  subject  TEXT,      -- 微软 sub（稳定），不要用 email
  verified INTEGER,   -- 1 = 通过正版验证
  mc_profile TEXT,    -- 最近一次拉到的官方 profile JSON（skin/cape URL 缓存）
  bound_at INTEGER,
  PRIMARY KEY(provider, subject)
);
```

- 一个 `subject` 只能绑一个玩家（防一人多号）
- 微软账号丢失/被封：管理员 `DELETE /api/admin/identities/{id}` 解绑，玩家可用本地密码救回
- **只存 `sub` + 可选昵称，不存 email**（未成年人信息最小化）

## 3.6 皮肤来源（上传 / 官方）

**决策**：正版验证通过的玩家可以直接使用自己正版账号里的皮肤与披风。

| 来源 | 谁能用 | 图从哪来 | 属性签名 |
|---|---|---|---|
| `upload` | 所有玩家 | 我们自己的 `/textures/<sha256>.png` | 我们的 RSA 私钥 |
| `official` | **仅 `verified` 玩家** | `http://textures.minecraft.net/texture/<hash>`（**直接引用**） | 仍由我们签，URL 指向 Mojang |

### 合规原则：引用，不转发

- 官方皮肤 URL 由 `GET api.minecraftservices.com/minecraft/profile` 获得，形如 `http://textures.minecraft.net/texture/<hash>`
- **内容哈希地址、无签名、不过期**，可长期保存
- **不下载、不缓存、不转发**：客户端自己去取，等同于原版客户端行为
- 我们的签名只声明"该玩家应使用这个 URL"，不声明资产归属

### 流程

1. 正版验证成功 → 拉一次 profile → 存 `skins[0].url` / `capes[0].url` 与 `variant`
2. 玩家进服前**再刷新一次**（玩家可能在官网换了皮肤）
3. 按 `skin_source`（`upload` / `official`）构造 textures 属性并签名
4. `hasJoined` 返回到原版客户端；自研客户端直接读 URL 取图

### 细节

- 披风只有正版有：非正版玩家披风字段留空，**不要让 UI 显示"不支持披风"**
- 切换开关在启动器内，一键切换，立即生效（下次进服）
- 官方皮肤 URL 若 404（玩家删了皮肤）→ 自动回退到 `upload`，并在启动器提示

## 4. 启动器内的"皮肤站"（人机交互）

| 页面 | 功能 |
|---|---|
| 登录 / 注册 | 微软授权或本地密码；**pending 时显示申请号 + QQ 群号**，不显示"注册失败" |
| 我的皮肤 | 3D/2D 预览、上传 PNG、选 classic/slim |
| 我的披风 | 上传、开关显示 |
| 账号 | 改密码、退出、令牌刷新 |
| 管理（角色门控） | **待审列表（批准/拒绝）**、封禁、用户列表、白名单导出 |

- 预览用 webview 内的轻量渲染（three.js 或 wgpu 直出），**不打开浏览器**
- 断网时显示缓存中的皮肤与登录态，不可编辑
- 所有操作失败给明确错误码，不静默吞掉

## 5. 服务端接入

**推荐：认证在代理层做，Paper 收 UUID。**

```
客户端 ──(authenticate)──► endpaper-auth
客户端 ──(join: token)───► 代理（Rust/Velocity）
                             └─ 校验 token ──► Paper（velocity.enabled=true, secret）
```

**最简：Paper `online-mode=false` + 预登录插件。**

| 步骤 | 说明 |
|---|---|
| 客户端登录前 | 通过自定义 payload 提交 `accessToken` |
| 插件 `AsyncPlayerPreLoginEvent` | 调 `/authserver/validate` + 换 UUID |
| 校验失败 | `event.disallow(LoginResult.KICK_OTHER, "认证失败")` |
| 成功 | 设置玩家 UUID / 名称，注入 textures 属性 |
| 皮肤 | 原版客户端走 authlib-injector；自研客户端自己拉 `/textures/…` |

⚠️ `online-mode=false` 之后，**原版客户端必须装 authlib-injector**，否则无法走自建认证。

## 6. 安全

| 项 | 要求 |
|---|---|
| 密码 | Argon2id（内存 64 MB、迭代 3） |
| 传输 | 强制 TLS；HSTS；不接受明文 |
| 令牌 | accessToken 32 字节随机、服务端存哈希、TTL 24 h；refresh 14 天 |
| 限流 | 每 IP + 每账号双维度；登录失败 5 次锁定 15 分钟 |
| 注册 | **QQ 群审核制**：先建 `pending`，由管理员批准后才 `active`；不开放公开注册 |
| 日志 | 不记录明文密码、不记录完整 accessToken |

## 7. 数据最小化（未成年玩家）

- 只存：用户名、密码哈希、UUID、可选邮箱、皮肤/披风、注册时间、邀请码来源
- **不存**：真实姓名、学号、手机号、身份证、照片、地理位置
- 不提供公开用户主页、不提供社交/私信功能
- 提供"删除账号"入口（启动器内），删除即清空皮肤与令牌

## 8. 风险声明（如实记录，不再讨论）

- **自建 Yggdrasil 认证与皮肤站本身合法**：原创实现、不包含 Mojang 代码或资产（Blessing Skin 等同类型服务已存在多年）
- **用它放行未购买正版的玩家，不是 EULA 的授权**，属于自担风险的灰色做法
- 本项目采取的做法：**正版优先、自建兜底、仅校内、不收费、不对外宣传**，并在启动器首次登录时明示"本项目为校园自建服务"
- 红线不变：**不分发任何 Mojang 资产**

## 9. 里程碑

| 阶段 | 交付 |
|---|---|
| **P1（寒假）** | 注册/登录/皮肤上传 + classic/slim + 启动器内 UI；Paper `online-mode=false` + 预登录插件 |
| P2 | 披风、邀请码/封禁、authlib-injector 元数据（原版客户端回退） |
| P3 | 自研客户端原生接入（无需 javaagent）；管理面板 |

## 10. 不做什么

- ❌ 网页皮肤站（决策已定）
- ❌ 邮箱验证码注册（校园内成本高于收益）
- ❌ 第三方 OAuth 登录（引入外部依赖与隐私风险）
- ❌ 皮肤审核做成人审流水线（默认直接通过，只保留开关）
