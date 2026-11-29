#!/usr/bin/env python3
"""查询 Minecraft 服务器的状态（Server List Ping）。

只用标准库，不依赖任何第三方包。既是运维脚本，也是协议的第一个可运行样例：
握手包 → 状态请求 → 读 JSON → 打印。

用法：
    python scripts/mc_slp_query.py 127.0.0.1
    python scripts/mc_slp_query.py mc.example.com -p 25565 --json
    python scripts/mc_slp_query.py 127.0.0.1 --timeout 2
"""

from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import time

# 状态查询时协议号可以随便填（服务端不会因此拒绝），这里是 26.3 的实测值
DEFAULT_PROTOCOL = 777


def encode_varint(value: int) -> bytes:
    """把整数编成 Minecraft 的 VarInt（7 位一组，最高位表示还有后续）。"""
    if value < 0:
        value += 1 << 32
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def decode_varint(read) -> int:
    """从流里读一个 VarInt，read(n) 返回 n 字节。"""
    result = 0
    for shift in range(0, 35, 7):
        chunk = read(1)
        if not chunk:
            raise EOFError("读 VarInt 时连接被关闭")
        byte = chunk[0]
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result
    raise ValueError("VarInt 超过 5 字节，数据不合法")


def encode_string(text: str) -> bytes:
    raw = text.encode("utf-8")
    return encode_varint(len(raw)) + raw


def build_status_request(host: str, port: int, protocol: int) -> bytes:
    """构造「握手 + 状态请求」两个包，一次发出。"""
    host_bytes = host.encode("utf-8")
    handshake_body = (
        encode_varint(0x00)               # packet id: handshake
        + encode_varint(protocol)
        + encode_varint(len(host_bytes)) + host_bytes
        + struct.pack(">H", port)         # 端口是 unsigned short，大端
        + encode_varint(0x01)             # next state: status
    )
    handshake = encode_varint(len(handshake_body)) + handshake_body

    status_body = encode_varint(0x00)     # packet id: status request
    status = encode_varint(len(status_body)) + status_body
    return handshake + status


def query(host: str, port: int = 25565, protocol: int = DEFAULT_PROTOCOL,
          timeout: float = 5.0) -> tuple[dict, float]:
    """发一次状态查询，返回 (json, 往返毫秒)。"""
    started = time.perf_counter()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(build_status_request(host, port, protocol))
        stream = sock.makefile("rb")

        def read(n: int) -> bytes:
            return stream.read(n)

        _length = decode_varint(read)
        packet_id = decode_varint(read)
        if packet_id != 0x00:
            raise ValueError(f"响应包 id 异常：0x{packet_id:02x}")
        json_len = decode_varint(read)
        payload = stream.read(json_len)
        if len(payload) != json_len:
            raise ValueError(f"响应被截断：期望 {json_len} 字节，收到 {len(payload)}")

    elapsed_ms = (time.perf_counter() - started) * 1000
    return json.loads(payload.decode("utf-8")), elapsed_ms


def flatten_description(desc) -> str:
    """MOTD 可能是字符串，也可能是聊天组件树，统一压成一行文本。"""
    if isinstance(desc, str):
        return desc
    if isinstance(desc, dict):
        parts = [desc.get("text", "")]
        for child in desc.get("extra", []):
            parts.append(flatten_description(child))
        return "".join(parts)
    if isinstance(desc, list):
        return "".join(flatten_description(item) for item in desc)
    return str(desc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="查询 Minecraft 服务器状态（SLP）")
    parser.add_argument("host", help="服务器地址")
    parser.add_argument("-p", "--port", type=int, default=25565, help="端口，默认 25565")
    parser.add_argument("--protocol", type=int, default=DEFAULT_PROTOCOL,
                        help=f"客户端协议号，默认 {DEFAULT_PROTOCOL}")
    parser.add_argument("--timeout", type=float, default=5.0, help="超时秒数，默认 5")
    parser.add_argument("--json", action="store_true", help="直接输出原始 JSON")
    args = parser.parse_args(argv)

    try:
        data, rtt = query(args.host, args.port, args.protocol, args.timeout)
    except (OSError, ValueError, EOFError) as exc:
        print(f"✗ 连不上 {args.host}:{args.port} —— {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    version = data.get("version", {})
    players = data.get("players", {})
    print(f"✓ {args.host}:{args.port} 在线（{rtt:.0f} ms）")
    print(f"  版本   {version.get('name', '?')}（协议 {version.get('protocol', '?')}）")
    print(f"  在线   {players.get('online', '?')}/{players.get('max', '?')}")
    motd = flatten_description(data.get("description", "")).strip()
    if motd:
        for line in motd.splitlines():
            print(f"  MOTD   {line}")
    sample = players.get("sample") or []
    if sample:
        names = ", ".join(item.get("name", "?") for item in sample[:10])
        print(f"  样例   {names}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
