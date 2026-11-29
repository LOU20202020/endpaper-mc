"""用 GitHub API 推送当前分支（直连 `git push` 被 reset 时的兜底方案）。

背景：本机到 github.com:443 经常 `Connection was reset` / `Failed to connect`，
但 `gh api`（api.github.com）通常可用。手动走 blob→tree→commit→ref 容易出错，
尤其是**从工作区读文件会带 CRLF**，导致远端 tree 与本地不一致（踩过）。

所以本脚本只从 **git 对象**（`git cat-file`）取内容，保证：
   远端 tree == 本地 tree（脚本会校验，不一致就报错退出）。

用法：
    python scripts/push_api.py --repo LOU20202020/endpaper-mc
    python scripts/push_api.py --repo ... --dry-run
    python scripts/push_api.py --repo ... --message "覆盖提交信息"   # 默认用本地 HEAD 的
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 失败：{r.stderr.decode(errors='ignore')[:300]}")
    return r.stdout.decode()


def git_bytes(*args: str) -> bytes:
    r = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 失败：{r.stderr.decode(errors='ignore')[:300]}")
    return r.stdout


def gh(method: str, path: str, payload=None):
    cmd = ["gh", "api", "-X", method, path.lstrip("/")]
    data = None
    if payload is not None:
        cmd += ["--input", "-"]
        data = json.dumps(payload)
    r = subprocess.run(cmd, input=data, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"gh api {method} {path} 失败：{r.stderr[:400]}")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--branch", default=None, help="默认当前分支")
    ap.add_argument("--message", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    branch = args.branch or git("rev-parse", "--abbrev-ref", "HEAD").strip()
    local_tree = git("rev-parse", "HEAD^{tree}").strip()
    message = args.message or git("log", "-1", "--format=%B").strip()
    who = git("log", "-1", "--format=%an|%ae|%aI|%cn|%ce|%cI").strip().split("|")

    entries = []
    for line in git("ls-tree", "-r", "HEAD").splitlines():
        meta, path = line.split("\t", 1)
        mode, typ, sha = meta.split()
        if typ == "blob":
            entries.append((mode, sha, path))
    print(f"分支 {branch} | 文件 {len(entries)} | 本地 tree {local_tree[:10]}")

    remote = gh("GET", f"repos/{args.repo}/git/ref/heads/{branch}")
    remote_sha = remote["object"]["sha"]
    remote_commit = gh("GET", f"repos/{args.repo}/git/commits/{remote_sha}")
    if remote_commit["tree"]["sha"] == local_tree:
        print("远端 tree 已与本地一致，无需推送")
        return 0
    if args.dry_run:
        print(f"[dry-run] 将把 {remote_sha[:8]} 推进到本地 HEAD 的 tree")
        return 0

    new = []
    bad = 0
    for mode, sha, path in entries:
        raw = git_bytes("cat-file", "-p", sha)
        got = gh("POST", f"repos/{args.repo}/git/blobs",
                 {"content": base64.b64encode(raw).decode(), "encoding": "base64"})["sha"]
        if got != sha:
            bad += 1
            print(f"  ⚠ blob 校验不一致: {path}")
        new.append({"path": path, "mode": mode, "type": "blob", "sha": got})
    if bad:
        print(f"✗ {bad} 个 blob 不一致，停止")
        return 1

    tree = gh("POST", f"repos/{args.repo}/git/trees", {"tree": new})["sha"]
    if tree != local_tree:
        print(f"✗ 远端 tree {tree[:10]} != 本地 {local_tree[:10]}，停止")
        return 1

    commit = gh("POST", f"repos/{args.repo}/git/commits", {
        "message": message, "tree": tree, "parents": [remote_sha],
        "author": {"name": who[0], "email": who[1], "date": who[2]},
        "committer": {"name": who[3], "email": who[4], "date": who[5]},
    })
    gh("PATCH", f"repos/{args.repo}/git/refs/heads/{branch}", {"sha": commit["sha"]})
    print(f"✓ 已推送 {remote_sha[:8]} → {commit['sha'][:8]}；tree 与本地一致")
    print("  本地提交号会与远端不同（内容相同）。下次联网时：")
    print(f"  git fetch && git reset --hard origin/{branch}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
