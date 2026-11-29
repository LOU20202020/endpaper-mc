"""造一份最小的 Minecraft 安装，供 horizon-prepare 使用。

Horizon 不分发游戏文件：`horizon-prepare` 要求本机已经有一份对应版本
（versions/<ver>/<ver>.json + <ver>.jar + libraries/**），否则报
"Missing ... 26.3.json" / "Horizon does not download the game"。

本脚本从 Mojang 官方源下载：
  - versions/<ver>/<ver>.json      （piston-meta 版本清单里的 url）
  - versions/<ver>/<ver>.jar       （json.downloads.client，带 sha1 校验）
  - libraries/**                   （json.libraries[].downloads.artifact）
不下载 assets（prepare 用 --assets-dir 指已有资源可省 ~465 MB；
缺 assets 时 prepare 会提示语言包未导入，用 `horizon-prepare languages` 补）。

用法：
    python scripts/make_mc_install.py                # 默认 26.3，装到 %APPDATA%/.minecraft
    python scripts/make_mc_install.py --version 26.3 --minecraft-dir D:/mc

注意：Windows 上 urllib 会读注册表里的系统代理，代理残留会导致
ECONNREFUSED 127.0.0.1:10808 —— 本脚本显式禁用所有代理。
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import pathlib
import sys
import urllib.request

# 显式禁用代理（环境变量 + Windows 注册表）
urllib.request.install_opener(
    urllib.request.build_opener(urllib.request.ProxyHandler({}))
)
UA = {"User-Agent": "endpaper-prepare-bootstrap"}
MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"


def get(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_to(url: str, dest: pathlib.Path, want_sha1: str | None = None,
             retries: int = 3) -> str:
    if dest.exists() and dest.stat().st_size > 0:
        if not want_sha1 or hashlib.sha1(dest.read_bytes()).hexdigest() == want_sha1:
            return f"skip {dest.name}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, retries + 1):
        try:
            data = get(url)
            if want_sha1 and hashlib.sha1(data).hexdigest() != want_sha1:
                return f"SHA1-MISMATCH {dest.name}"
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(data)
            tmp.replace(dest)
            return f"ok   {dest.name} ({len(data) // 1024} KB)"
        except Exception as exc:  # noqa: BLE001
            if attempt == retries:
                return f"FAIL {dest.name}: {exc}"
    return f"FAIL {dest.name}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="26.3")
    ap.add_argument("--minecraft-dir", default=None,
                    help="默认 %(default)s（即 %%APPDATA%%/.minecraft）")
    ap.add_argument("--no-libraries", action="store_true",
                    help="只下 version json + client jar")
    args = ap.parse_args()

    mc = pathlib.Path(args.minecraft_dir or
                      pathlib.Path(os.environ["APPDATA"]) / ".minecraft")
    ver = args.version
    vdir = mc / "versions" / ver

    manifest = json.loads(get(MANIFEST_URL))
    entry = next((v for v in manifest["versions"] if v["id"] == ver), None)
    if entry is None:
        print(f"✗ 版本清单里没有 {ver}", file=sys.stderr)
        return 1

    vjson = vdir / f"{ver}.json"
    print(fetch_to(entry["url"], vjson, entry.get("sha1")))
    meta = json.loads(vjson.read_text(encoding="utf-8"))

    jobs: list[tuple[str, pathlib.Path, str | None]] = []
    client = meta.get("downloads", {}).get("client")
    if client:
        jobs.append((client["url"], vdir / f"{ver}.jar", client.get("sha1")))
    if not args.no_libraries:
        for lib in meta.get("libraries", []):
            downloads = lib.get("downloads", {}) or {}
            # artifact（普通 jar）+ classifiers（平台专属 natives，缺了 prepare 会报
            # "Missing .../lwjgl-freetype-3.4.3.jar" 之类）
            candidates = []
            if downloads.get("artifact"):
                candidates.append(downloads["artifact"])
            candidates.extend((downloads.get("classifiers") or {}).values())
            for art in candidates:
                if art.get("path"):
                    jobs.append((art["url"], mc / "libraries" / art["path"],
                                 art.get("sha1")))

    print(f"要下载 {len(jobs)} 个文件 → {mc}")
    ok = fail = 0
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        for res in pool.map(lambda j: fetch_to(*j), jobs):
            if res.startswith(("FAIL", "SHA1")):
                fail += 1
                print("  ", res)
            else:
                ok += 1
    print(f"完成：成功 {ok} / 失败 {fail}")
    print(f"assets 索引：{meta.get('assetIndex', {}).get('url', '?')}")
    return 0 if fail == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
