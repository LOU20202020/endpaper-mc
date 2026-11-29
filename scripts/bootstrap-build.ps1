# bootstrap-build.ps1 —— 从零把这台机器变成"能编译 Pomme"的状态
#
# 背景：2026-11-29 在本机踩了 6 个坑，全部是环境问题（网络/工具链/缺系统工具），
#       没有一个是代码编不过。这个脚本把那 6 个坑固化掉。
#
# 用法（PowerShell，普通权限即可）：
#   .\scripts\bootstrap-build.ps1              # 完整流程
#   .\scripts\bootstrap-build.ps1 -SkipBuild   # 只装环境
#
# 前置：装好 Python 3.11+（脚本用 pip 装 cmake/ninja，免管理员）

param(
    [string]$RepoUrl   = "https://github.com/PommeMC/Client.git",
    [string]$WorkDir   = "C:\Users\82954\projects\_recon\pomme",
    [string]$Toolchain = "nightly-2026-08-21",
    [string]$Triple    = "x86_64-pc-windows-msvc",
    [switch]$SkipBuild,
    [string]$Proxy     = ""   # 例：socks5h://127.0.0.1:10808，只用于 git clone
)

$ErrorActionPreference = "Stop"
function Step($n, $msg) { Write-Host "`n[$n] $msg" -ForegroundColor Cyan }

# ---------------------------------------------------------------------------
# 坑 1：默认工具链是 gnu，Pomme 的 .cargo/config.toml 指定 msvc + rust-lld
#       gnu 缺 dlltool，windows-sys / getrandom 一类 crate 直接编不过
# ---------------------------------------------------------------------------
Step 1 "把 rustup 默认 host 切到 msvc"
rustup set default-host $Triple
rustup show active-toolchain

# ---------------------------------------------------------------------------
# 坑 2：Pomme 钉的是 nightly（SteelMC 用了 nightly 特性），stable 编不了
#       清华 TUNA 镜像不一定有这个日期，直接走官方源
# ---------------------------------------------------------------------------
Step 2 "安装 $Toolchain-$Triple"
rustup toolchain install "$Toolchain-$Triple" --profile minimal
rustup component add --toolchain "$Toolchain-$Triple" clippy rustfmt rust-src

# ---------------------------------------------------------------------------
# 坑 3：shaderc-sys 要从源码编 GLSL→SPIR-V，需要 cmake + ninja
#       用 pip 装（免管理员、不需要改系统 PATH）
# ---------------------------------------------------------------------------
Step 3 "安装 cmake / ninja（pip）"
python -m pip install --quiet --upgrade cmake ninja
$pyScripts = (python -c "import sysconfig;print(sysconfig.get_path('scripts'))")
$env:PATH = "$pyScripts;$env:PATH"
Write-Host "  cmake $(cmake --version | Select-Object -First 1) / ninja $(ninja --version)"

# ---------------------------------------------------------------------------
# 坑 4：clone 与子模块。GitHub 直连常常 fetch-pack 失败 → 用代理只跑这一步
#       注意：MSYS 风格路径（/c/Users/...）传给原生 git 会失败，必须用 C:/ 形式
# ---------------------------------------------------------------------------
Step 4 "拉取源码与 SteelMC 子模块"
if ($Proxy) {
    git -c "http.proxy=$Proxy" -c http.version=HTTP/1.1 clone --recurse-submodules --shallow-submodules $RepoUrl $WorkDir
} else {
    git clone --recurse-submodules --shallow-submodules $RepoUrl $WorkDir
}
Push-Location $WorkDir
git log --oneline -1
Pop-Location

# ---------------------------------------------------------------------------
# 坑 5：steel-utils 的 build.rs 要访问 piston-meta.mojang.com 拉版本清单
#       并下载 server jar 抽 datapack —— 构建期必须有网，且**不能设 socks 代理**
#       （它的 HTTP 客户端不支持 socks，会把 ALL_PROXY 变成致命错误）
# ---------------------------------------------------------------------------
Step 5 "确认能直连 Mojang（构建期需要）"
Remove-Item Env:ALL_PROXY,Env:HTTPS_PROXY,Env:HTTP_PROXY,Env:all_proxy,Env:https_proxy,Env:http_proxy -ErrorAction SilentlyContinue
$code = (Invoke-WebRequest -UseBasicParsing -Uri "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json" -TimeoutSec 20).StatusCode
Write-Host "  piston-meta: HTTP $code"
if ($code -ne 200) { throw "无法直连 piston-meta，构建一定失败（先解决网络，别加 socks 代理）" }

if ($SkipBuild) { Write-Host "`n环境就绪（已跳过编译）" -ForegroundColor Green; exit 0 }

# ---------------------------------------------------------------------------
# 坑 6：16 GB 内存开满并行会 OOM，限 6 路；只编客户端包（android/ios 在 Windows 编不过）
# ---------------------------------------------------------------------------
Step 6 "编译 pomme-client（首次约 20–40 分钟）"
Push-Location $WorkDir
$sw = [Diagnostics.Stopwatch]::StartNew()
$env:CARGO_BUILD_JOBS = "6"
cargo +"$Toolchain-$Triple" build -p pomme-client
$sw.Stop()
Pop-Location

$exe = Get-ChildItem "$WorkDir\target\debug\*.exe" -ErrorAction SilentlyContinue |
       Sort-Object Length -Descending | Select-Object -First 1
Write-Host ("`n编译完成，耗时 {0:N1} 分钟" -f $sw.Elapsed.TotalMinutes) -ForegroundColor Green
if ($exe) { Write-Host ("产物：{0}（{1:N1} MB）" -f $exe.FullName, ($exe.Length/1MB)) }
else      { Write-Warning "没找到 exe，检查上面的编译输出" }
