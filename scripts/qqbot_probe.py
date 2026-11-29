#!/usr/bin/env python3
"""QQ 官方机器人压测探针 —— 把契约 06 §12 的"待测"换成数字。

只做三件事：拿 token、量延迟、找限流边界。默认**干跑**，不会发任何消息。

准备（环境变量，别写进仓库）：
    QQBOT_APPID=你的AppID
    QQBOT_SECRET=你的AppSecret
    QQBOT_GROUP_OPENID=群里发 @机器人 抓到的 group_openid

用法：
    python scripts/qqbot_probe.py                 # 干跑：只检查凭据与连通性
    python scripts/qqbot_probe.py --confirm       # 真发：跑完整压测（会在群里产生消息）
    python scripts/qqbot_probe.py --confirm --burst 20 --interval 0.5

注意：
- 压测会真的往群里发消息，**先在沙箱群跑**，别在人多的正式群刷。
- 「全量群消息」是否到达，脚本测不了（要有事件监听），见 §12 第 4 项的手工确认。
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request

TOKEN_URL = "https://bots.qq.com/app/getAppAccessToken"
API_BASE = "https://api.sgroup.qq.com"


def post(url: str, payload: dict, headers: dict | None = None, timeout: float = 15.0):
    body = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "ignore")
            return resp.status, raw, (time.perf_counter() - started) * 1000
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "ignore")
        return exc.code, raw, (time.perf_counter() - started) * 1000
    except OSError as exc:
        return 0, f"network error: {exc}", (time.perf_counter() - started) * 1000


def get_token(appid: str, secret: str) -> tuple[str | None, str]:
    status, raw, _ = post(TOKEN_URL, {"appId": appid, "clientSecret": secret})
    if status != 200:
        return None, f"取 token 失败 HTTP {status}: {raw[:200]}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None, f"token 响应不是 JSON: {raw[:200]}"
    token = data.get("access_token")
    expires = data.get("expires_in", "?")
    if not token:
        return None, f"响应里没有 access_token: {raw[:200]}"
    return token, f"token 获取成功（有效期 {expires} 秒）"


def send_group_message(token: str, group_openid: str, text: str, msg_id: str | None = None):
    url = f"{API_BASE}/v2/groups/{group_openid}/messages"
    payload = {"content": text, "msg_type": 0}
    if msg_id:
        # 被动回复：带上 msg_id 与递增 msg_seq，不占主动配额
        payload["msg_id"] = msg_id
        payload["msg_seq"] = int(time.time() * 1000) % 100000
    return post(url, payload, {"Authorization": f"QQBot {token}", "X-Union-Appid": ""})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="QQ 官方机器人压测探针")
    parser.add_argument("--confirm", action="store_true", help="真的发消息（默认干跑）")
    parser.add_argument("--burst", type=int, default=10, help="连续发送条数，默认 10")
    parser.add_argument("--interval", type=float, default=1.0, help="两条之间的间隔秒，默认 1.0")
    parser.add_argument("--text", default="[probe] endpaper 压测消息", help="消息正文")
    args = parser.parse_args(argv)

    appid = os.environ.get("QQBOT_APPID", "").strip()
    secret = os.environ.get("QQBOT_SECRET", "").strip()
    group = os.environ.get("QQBOT_GROUP_OPENID", "").strip()

    missing = [k for k, v in (("QQBOT_APPID", appid), ("QQBOT_SECRET", secret),
                              ("QQBOT_GROUP_OPENID", group)) if not v]
    if missing:
        print(f"✗ 缺少环境变量：{', '.join(missing)}", file=sys.stderr)
        return 2

    print(f"AppID: {appid}  群: {group[:8]}…")
    token, message = get_token(appid, secret)
    print(("✓ " if token else "✗ ") + message)
    if not token:
        return 1

    if not args.confirm:
        print("\n干跑结束。加 --confirm 才会真的往群里发消息。")
        print(f"计划：连发 {args.burst} 条，间隔 {args.interval}s，预计 {args.burst * args.interval:.0f}s")
        return 0

    print(f"\n开始压测：{args.burst} 条，间隔 {args.interval}s —— 会真的发进群里")
    latencies: list[float] = []
    ok = 0
    fail = 0
    first_fail_at: int | None = None

    for index in range(1, args.burst + 1):
        status, raw, ms = send_group_message(token, group, f"{args.text} #{index}")
        if 200 <= status < 300:
            ok += 1
            latencies.append(ms)
            print(f"  {index:>3}  ✓ {ms:6.0f} ms")
        else:
            fail += 1
            if first_fail_at is None:
                first_fail_at = index
            print(f"  {index:>3}  ✗ HTTP {status} {raw[:120]}")
        if index < args.burst:
            time.sleep(max(args.interval, 0.0))

    print("\n=== 结果 ===")
    print(f"成功 {ok} / 失败 {fail}")
    if latencies:
        latencies.sort()
        print(f"延迟 p50 {statistics.median(latencies):.0f} ms · "
              f"p95 {latencies[int(len(latencies) * 0.95) - 1]:.0f} ms · "
              f"max {latencies[-1]:.0f} ms")
    if first_fail_at:
        print(f"首次失败出现在第 {first_fail_at} 条 → 可用速率约 "
              f"{first_fail_at / max(args.interval * first_fail_at, 1e-6):.1f} 条/秒以内")
    else:
        print("本轮未触发限流：可尝试加大 --burst 或减小 --interval 继续探边界")
    print("\n把这几个数填进 docs/contracts/06-qq-bridge.md §12 的实测清单。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
