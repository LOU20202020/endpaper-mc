"""文档一致性自检：交付/交接前必须跑。

检查四类问题（都是真实踩过的）：
  1. 隐私词 —— 仓库是公开的，不得出现个人身份信息
  2. 过期事实 —— 同一数字被复制到多处后腐化（协议号、端口、许可名…）
  3. 内部链接 —— docs 里指向的文件/锚点必须存在
  4. 时间一致性 —— handoff 的"最后更新"不能早于 roadmap 的最新进展

用法：
    python scripts/doc_check.py            # 全量检查
    python scripts/doc_check.py --quiet    # 只打印问题

退出码：有 ERROR → 1；只有 WARN → 0。
新增合法例外时，加到下面的 ALLOW 里并写清理由（不要直接放宽正则）。
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys
from datetime import date

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCAN_GLOBS = ["*.md", "docs/**/*.md", "deploy/*", "scripts/*.py"]

# ── 1. 隐私词（命中即 ERROR）────────────────────────────────────────────
PRIVACY = re.compile(
    r"高三|高考|首考|英语|学生|中学|效实|学校|未成年|家长|学号|班主任|班级"
)

# ── 2. 过期事实（命中即 WARN；按文件+行号人工判断或加例外）──────────────
#    每一项：(正则, 说明)
STALE = [
    (re.compile(r"协议\s*771|协议\)?\s*771|771\)"), "协议号旧值 771（26.3 实测是 777）"),
    (re.compile(r"Pomme\s*fork.*GPL", re.I), "客户端基座已改为 Horizon（LGPL-3.0）"),
    (re.compile(r"50\s?967\s*提交"), "归档提交数应为 50 891"),
    (re.compile(r"首次\s*[~约]?\s*107\s*s"), "冷启动实测 346.6 s（107 s 是命中缓存的旧值）"),
]

#    合法例外：(相对路径子串, 该文件里允许出现的关键词) —— 写清理由
ALLOW = [
    (str(pathlib.Path("docs/handoff.md")), "771"),      # 坑表里需引用旧值才能说明症状
    (str(pathlib.Path("deploy/README.md")), "25565"),   # 说明"25565 常被其他服务占用"
    (str(pathlib.Path("docs/conventions.md")), "771"),  # 规范文档用旧值举例
    (str(pathlib.Path("docs/conventions.md")), "PRIVACY"),
    (str(pathlib.Path("scripts/doc_check.py")), "高三"),   # 本文件定义正则，必然自命中
]

# ── 3. 链接检查 ────────────────────────────────────────────────────────
MD_LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def iter_files() -> list[pathlib.Path]:
    out: set[pathlib.Path] = set()
    for g in SCAN_GLOBS:
        out.update(p for p in ROOT.glob(g) if p.is_file())
    return sorted(out)


def rel(p: pathlib.Path) -> str:
    try:
        return str(p.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(p)


def allowed(path: pathlib.Path, needle: str) -> bool:
    rp = rel(path)
    return any(sub.replace("\\", "/") in rp and kw in needle for sub, kw in ALLOW)


def check_privacy(files):
    errs = []
    for p in files:
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            m = PRIVACY.search(line)
            if m and not allowed(p, m.group(0)):
                errs.append(f"{rel(p)}:{i}: 隐私词「{m.group(0)}」: {line.strip()[:70]}")
    return errs


def check_stale(files):
    warns = []
    for p in files:
        for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for rx, why in STALE:
                m = rx.search(line)
                if m and not allowed(p, m.group(0)):
                    warns.append(f"{rel(p)}:{i}: {why} → {line.strip()[:70]}")
    return warns


def slug(heading: str) -> str:
    s = heading.strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff -]", "", s)
    return s.replace(" ", "-")


def check_links(files):
    errs = []
    for p in files:
        if p.suffix != ".md":
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for target in MD_LINK.findall(text):
            t = target.strip()
            if t.startswith(("http://", "https://", "mailto:", "MEDIA:")):
                continue
            path_part, _, anchor = t.partition("#")
            dest = (p.parent / path_part).resolve() if path_part else p
            if not dest.exists():
                errs.append(f"{rel(p)}: 链接目标不存在 → {t}")
                continue
            if anchor and dest.suffix == ".md":
                heads = [slug(h) for h in re.findall(r"^#{1,6}\s+(.+)$",
                                                     dest.read_text(encoding="utf-8", errors="ignore"),
                                                     re.M)]
                if anchor.lower() not in heads:
                    errs.append(f"{rel(p)}: 锚点不存在 → {t}")
    return errs


def check_dates():
    warns = []
    handoff = ROOT / "docs/handoff.md"
    roadmap = ROOT / "docs/roadmap.md"
    if not (handoff.exists() and roadmap.exists()):
        return ["缺少 docs/handoff.md 或 docs/roadmap.md"]
    m = re.search(r"最后更新[：:]\s*\**\s*(\d{4}-\d{2}-\d{2})", handoff.read_text(encoding="utf-8"))
    if not m:
        return ["docs/handoff.md 找不到「最后更新：YYYY-MM-DD」"]
    hs = m.group(1)
    dates = re.findall(r"20\d{2}-\d{2}-\d{2}", roadmap.read_text(encoding="utf-8"))
    if dates:
        latest = max(dates)
        if hs < latest:
            warns.append(f"handoff 最后更新 {hs} 早于 roadmap 最新进展 {latest}")
    try:
        date.fromisoformat(hs)
    except ValueError:
        warns.append(f"handoff 的日期格式不对：{hs}")
    return warns


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    files = iter_files()
    errs = check_privacy(files) + check_links(files) + [e for e in check_dates() if "找不到" in e or "格式" in e]
    warns = check_stale(files) + [w for w in check_dates() if w not in errs]

    if not args.quiet:
        print(f"扫描 {len(files)} 个文件")
    if errs:
        print(f"\n✗ 错误 {len(errs)} 条：")
        for e in errs:
            print("  ", e)
    if warns:
        print(f"\n⚠ 告警 {len(warns)} 条（逐条判断，或加进 ALLOW 并写理由）：")
        for w in warns:
            print("  ", w)
    if not errs and not warns and not args.quiet:
        print("✓ 全部通过：隐私 0 命中、无过期事实、链接可解析、日期一致")
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())
