"""一次跑通"从 Horizon 源码到可运行资源"的 prepare 链路。

背景（2026-11-30 实测）：`horizon-prepare` 只负责**从你已有的游戏文件里导出数据表**，
它不下载游戏、也不会自己去找导出器源码。这条链路有四个必需件，缺一个就失败：

  1. 本机 Minecraft 安装（versions/<ver>/<ver>.json + <ver>.jar + libraries/**）
     —— 用 scripts/make_mc_install.py 造
  2. prepare 的 root 目录里要有 research-lock.json / exporters/ / mods/
     —— mods/ 必须是**与 Rust 源码同一提交**的那份，官方安装包里的旧版不产
        fluid_state_definitions，会让客户端崩在 waiting for world resources
  3. research-lock.json 里钉住的 <ver>.json 哈希（Mojang 会重发 json，
     不在白名单里就报 "is not a <ver> version file Horizon knows"）
     —— 本脚本把 pinned json 直接存成 <root>/.local/minecraft/<ver>/manifest.json
  4. JDK（导出器是 Java 写的，fork 出 JVM 跑 Mojang 自己的逻辑）

用法（在源码根目录或任意位置均可）：
    python scripts/prepare_resources.py \
        --source  C:/Users/<u>/projects/_archive/horizon-src-head/horizon-src-archive-main \
        --root    C:/Users/<u>/projects/_recon/hzroot \
        --java-home C:/Users/<u>/Apps/jdk25 \
        --server-jar C:/Users/<u>/projects/endpaper-mc/run/server/cache/mojang_26.3.jar \
        --official-bundle C:/Users/<u>/AppData/Roaming/horizon-launcher/versions/26.3

产物：<root>/.local/horizon-client/<ver>/  → 传给 horizon-client 的 --resources
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.request

urllib.request.install_opener(
    urllib.request.build_opener(urllib.request.ProxyHandler({}))
)

PISTON = "https://piston-meta.mojang.com/v1/packages/{sha1}/{ver}.json"


def sha1_of(path: pathlib.Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def copy_missing(src: pathlib.Path, dst: pathlib.Path, what: str) -> None:
    if dst.exists():
        print(f"  ✓ {what} 已存在")
        return
    if not src.exists():
        raise SystemExit(f"✗ 缺少 {what}：{src} 不存在（用 --official-bundle 指官方版本目录）")
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    print(f"  + {what} ← {src}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="Horizon 源码目录（含 crates/ mods/ research-lock.json）")
    ap.add_argument("--root", required=True, help="prepare 的 root（产物写 <root>/.local）")
    ap.add_argument("--java-home", required=True)
    ap.add_argument("--server-jar", required=True, help="服务端 jar（导出 datafix/注册表用）")
    ap.add_argument("--minecraft-dir", default=None, help="默认 %%APPDATA%%/.minecraft")
    ap.add_argument("--official-bundle", default=None,
                    help="官方 Launcher 的版本目录，用来补 exporters/")
    ap.add_argument("--prepare-exe", default=None,
                    help="默认 <source>/target/debug/horizon-prepare.exe")
    ap.add_argument("--complete", action="store_true",
                    help="传 --complete（需要 assets 索引，通常不必）")
    args = ap.parse_args()

    source = pathlib.Path(args.source)
    root = pathlib.Path(args.root)
    bundle = pathlib.Path(args.official_bundle) if args.official_bundle else None
    exe = pathlib.Path(args.prepare_exe or source / "target/debug/horizon-prepare.exe")
    for p, what in [(source, "源码目录"), (pathlib.Path(args.java_home), "JDK"),
                    (pathlib.Path(args.server_jar), "服务端 jar"), (exe, "horizon-prepare")]:
        if not p.exists():
            raise SystemExit(f"✗ {what} 不存在：{p}")

    lock_src = source / "research-lock.json"
    lock = json.loads(lock_src.read_text(encoding="utf-8"))
    mc_info = lock["minecraft"]
    ver = mc_info["version"]
    pinned = mc_info["manifest_sha1"]
    print(f"目标版本 {ver}，research-lock 钉住的 json sha1 = {pinned[:16]}…")

    print("① 备齐 root 的三样必需件")
    root.mkdir(parents=True, exist_ok=True)
    copy_missing(lock_src, root / "research-lock.json", "research-lock.json")
    copy_missing(source / "mods", root / "mods", "mods/（必须来自同提交源码）")
    vendored = pathlib.Path(__file__).resolve().parent.parent / "vendor/horizon-exporters"
    if bundle is not None:
        copy_missing(bundle / "exporters", root / "exporters", "exporters/")
    elif vendored.exists():
        dest = root / "exporters"
        dest.mkdir(parents=True, exist_ok=True)
        for name in ("client", "server", "manifest.json"):
            src = vendored / name
            if src.is_dir():
                shutil.copytree(src, dest / name, dirs_exist_ok=True)
            else:
                shutil.copy2(src, dest / name)
        print(f"  + exporters/（仓库 vendor/ 内备份）")
    else:
        copy_missing(source / "exporters", root / "exporters", "exporters/")

    print("② 检查本机 Minecraft 安装")
    mc_default = pathlib.Path(os.environ.get("APPDATA") or pathlib.Path.home() / "AppData/Roaming") / ".minecraft"
    mc_dir = pathlib.Path(args.minecraft_dir) if args.minecraft_dir else mc_default
    vjson = mc_dir / "versions" / ver / f"{ver}.json"
    vjar = mc_dir / "versions" / ver / f"{ver}.jar"
    if not vjson.exists() or not vjar.exists():
        print(f"  ✗ {mc_dir} 下缺 {ver}.json 或 {ver}.jar")
        print("    先跑：python scripts/make_mc_install.py --version " + ver)
        return 1
    actual = sha1_of(vjson)
    print(f"  本机 json sha1 = {actual[:16]}… ；与锁定值一致：{actual == pinned}")

    print("③ 让 prepare 接受本机的版本 json")
    # Horizon 在 research-lock.json 的 accepted_manifest_sha1 里钉住"它认得的" json。
    # Mojang 会重发 json（已遇到两次），重发版的 libraries 坐标都可能变，
    # 所以**优先用它自己那份本机 json**（libraries 也是按它下的），把它加进白名单；
    # 只有当 prepare 仍然拒绝时，才退回"下载 pinned json"那条路。
    manifest = root / ".local" / "minecraft" / ver / "manifest.json"
    lock_path = root / "research-lock.json"
    if actual != pinned and manifest.exists():
        manifest.unlink()  # 别让旧 pinned 版本干扰（它的 libraries 与本机不一致）
    lock_doc = json.loads(lock_path.read_text(encoding="utf-8"))
    accepted = lock_doc["minecraft"].setdefault("accepted_manifest_sha1", [])
    if actual != pinned and actual not in accepted:
        accepted.append(actual)
        lock_path.write_text(json.dumps(lock_doc, ensure_ascii=False, indent=2), encoding="utf-8")
        print("  + 本机 json 的 sha1 已追加进 accepted_manifest_sha1")

    print("④ 跑 prepare（首次 ~1–2 分钟，含 90 s 的 block behaviour 导出）")
    cmd = [str(exe), "--prepare", "--server-jar", str(pathlib.Path(args.server_jar)),
           "--java-home", args.java_home, "--root", str(root)]
    if args.complete:
        cmd.insert(2, "--complete")
    rc = subprocess.call(cmd)
    if rc != 0:
        # 退回方案：用锁里钉住的那份 json（需要 libraries 也齐全）
        print("  第一次失败，改用 pinned manifest.json 重试一次")
        manifest.parent.mkdir(parents=True, exist_ok=True)
        data = urllib.request.urlopen(
            urllib.request.Request(PISTON.format(sha1=pinned, ver=ver),
                                   headers={"User-Agent": "endpaper"}), timeout=60).read()
        manifest.write_bytes(data)
        print(f"  + 已下载 pinned manifest.json ({len(data)//1024} KB)")
        rc = subprocess.call(cmd)
    if rc != 0:
        print(f"✗ prepare 退出码 {rc}")
        return rc

    res = root / ".local" / "horizon-client" / ver
    beh = res / "block-behaviours.json"
    print("⑤ 校验产物")
    if not beh.exists():
        print(f"✗ 没有 {beh}")
        return 1
    has_fluid = "fluid_state_definitions" in beh.read_text(encoding="utf-8", errors="ignore")
    size_mb = sum(f.stat().st_size for f in res.rglob("*") if f.is_file()) // (1024 * 1024)
    print(f"  block-behaviours.json 含 fluid_state_definitions：{'✅' if has_fluid else '❌（mods/ 版本不对）'}")
    print(f"  资源目录：{res}（{size_mb} MB）")
    print(f"\n启动客户端：\n  horizon-client --resources \"{res}\" "
          f"--server 127.0.0.1:25566 --name RustTest --render-distance 6")
    return 0 if has_fluid else 1


if __name__ == "__main__":
    raise SystemExit(main())
