# 本地开服（P0 阶段）

目标：在这台机器上把 **Paper 26.3** 跑起来，自己能进（官方客户端或我们的 Rust 客户端），并可用 `scripts/mc_slp_query.py` 验证状态。

## 前置

| 项 | 要求 | 检查 |
|---|---|---|
| Java | **25**（Paper 26.3 最低要求；Java 21 只能跑 1.21.x） | `java -version` |
| 内存 | 4 G 可用（`-Xmx4G` 起） | `wmic ComputerSystem get TotalPhysicalMemory` |
| 端口 | 25566/TCP 未被占用（25565 常被别的服务占） | `netstat -ano \| grep 25566` |

## 步骤

```bash
# 1. 建运行目录（不入库，已在 .gitignore）
mkdir -p run/server && cd run/server

# 2. 取 Paper 26.3 build 265（2026-11-29 实测通过的那一份）
#    API：https://fill.papermc.io/v3/projects/paper/versions/26.3/builds/latest
#    实测 sha256：2c64cbdd19625acd8a9d3a726801b47e01269dbcbf70b4d1c63367a3987004dc
curl -L -o paper.jar <downloads.server:default.url>
sha256sum paper.jar   # 必须与上面一致

# 3. 复制模板
cp ../../deploy/start.bat.example start.bat
cp ../../deploy/server.properties.example server.properties

# 4. 接受 EULA（首次启动会生成，必须手改否则立刻退出）
echo "eula=true" > eula.txt

# 5. 启动
./start.bat          # Windows
```

看到日志里出现 `Done (xx.xxx s)! For help, type "help"` 即开服成功。

## 验证

```bash
python scripts/mc_slp_query.py 127.0.0.1 -p 25566
# ✓ 127.0.0.1:25566 在线（3 ms）
#   版本   Paper 26.3（协议 777）
#   在线   0/20
```

进游戏：地址填 `127.0.0.1:25566`（本机）或局域网 IP（同学）。同学连进来前需要把防火墙放行 25566/TCP。

## 首次启动会产出的两个东西

| 产物 | 位置 | 用途 |
|---|---|---|
| `mojang_26.3.jar` | `run/server/cache/` | Paper 从 Mojang 拉的原版服务端 jar；**也是 `horizon-prepare --server-jar` 要的那个文件**（也可从 `26.3.json` 的 `downloads.server.url` 直接下载） |
| 世界 | `run/server/world*` | 不入库；有玩家建设内容后要单独备份 |

## 实测记录（2026-11-29，本机 i7-12800HX / 16 GB / Windows 11）

| 项 | 结果 |
|---|---|
| JDK | Temurin **25.0.5.1**（清华 TUNA 镜像，Adoptium 官方源被墙，300 s 超时） |
| Paper | **26.3 build 265**，sha256 与官方公布一致 |
| 首次启动 | 40.0 s（paperclip 先拉 `mojang_26.3.jar`，约 1 分钟） |
| 端口 | 25565 被本机 `pumpkin`（PID 18688）占用 → 测试用 **25566** |
| 协议号 | **777**（26.3 实测，不是猜的） |
| SLP 验证 | `✓ online (297 ms) · Paper 26.3 (777) · 0/20 · endpaper test server` |

复现命令：

```bash
python scripts/mc_slp_query.py 127.0.0.1 -p 25566
```

## 已知要点

- **Java 版本是最常见的失败原因**：26.3 要 Java 25，用 21 会直接报 `UnsupportedClassVersionError`
- `-Xmx` 不要超过物理内存的 60%，否则系统换页会让 TPS 崩
- 启动参数用 Paper 官方推荐集（见 `start.bat.example` 注释），比 Aikar 旧版参数更贴合 26.x
- 首次启动会生成世界，CPU 占用高是正常的；第二次启动就快
