#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""smartlib_example.py — SmartLib 开放平台调用示例（「专利查新」技能 · 学术检索引擎 A2）

本脚本演示「专利查新」技能中 **SmartLib 付费路径**的完整调用链路：
    初始化配置 → 申请 consume_token → 检索 / 详情 / 下载 / 配额 / 引文 / 关键词扩展。

=====================================================================
前置依赖（Prerequisites）
=====================================================================
1. 运行环境   Python >= 3.8（本脚本只用标准库 urllib / json / argparse，**无需 pip 安装任何第三方包**）
2. 鉴权       环境变量 `SMARTLIB_API_KEY`（必需）——SmartLib 开放平台分配的 API Key
3. 端点       环境变量 `SMARTLIB_BASE`（可选，默认 https://openapi.vipslib.com/v1）
4. 邮箱       合法邮箱（必需）——用于 `/consume` 计费归因与 `/quota` 查询；**禁止臆造邮箱**
5. 计费       每次调用计费接口前必须先 `/consume` 换取一次性 consume_token（token 短时有效，一次一用）
6. 配额       免费额度约 100 次检索 + 10 次下载 / 月；耗尽后需在平台升级套餐
=====================================================================
用法（Usage）
=====================================================================
    # 无 Key 时自动进入 dry-run，仅打印将要发出的请求（可直接验证链路，不需联网）
    python smartlib_example.py --email you@example.com --q "电池热管理"

    # 配置 Key 后真正调用
    export SMARTLIB_API_KEY=sk-xxxxxxxx
    export SMARTLIB_BASE=https://openapi.vipslib.com/v1    # 可选
    python smartlib_example.py --email you@example.com --q "电池热管理" --limit 10

    # 常用子命令
    python smartlib_example.py --email you@example.com --quota
    python smartlib_example.py --email you@example.com --cmd expand --q "电池热管理"
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

# ---------------------------------------------------------------------------
# 1) 初始化配置（Initialization）
# ---------------------------------------------------------------------------
# 作用：集中读取端点与鉴权信息。端点可用 SMARTLIB_BASE 覆盖，默认指向官方地址。
# 说明：API Key 从环境变量读取而非硬编码，避免密钥泄漏进代码/版本库。
DEFAULT_BASE = os.environ.get("SMARTLIB_BASE", "https://openapi.vipslib.com/v1").rstrip("/")
API_KEY = os.environ.get("SMARTLIB_API_KEY", "").strip()
TIMEOUT = 30  # 秒


class SmartLibError(RuntimeError):
    """统一封装网络/HTTP/鉴权错误，便于调用方捕获。"""


def _post(path: str, payload: dict, *, api_key: str | None = None, timeout: int = TIMEOUT) -> dict:
    """底层 POST 封装：自动附加 Bearer 鉴权头并解析 JSON。

    作用：所有 SmartLib 接口统一走这里，避免重复写请求头/异常处理。
    前置依赖：调用前须已配置 API Key；否则抛 SmartLibError。
    """
    key = api_key or API_KEY
    if not key:
        raise SmartLibError("未设置 SMARTLIB_API_KEY 环境变量，请先配置鉴权后再调用计费接口。")
    url = f"{DEFAULT_BASE}{path}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:  # 4xx/5xx
        detail = e.read().decode("utf-8", "ignore")
        raise SmartLibError(f"HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:  # DNS/超时/拒连
        raise SmartLibError(f"网络错误: {e.reason}") from e


# ---------------------------------------------------------------------------
# 2) 核心接口的典型调用方式（Core API）
# ---------------------------------------------------------------------------
def consume(api: str, email: str) -> str:
    """[计费前置] 为一个计费接口申请一次性 consume_token。

    参数：
        api    : 目标接口路径，如 "/search"、"/detail"、"/download"
        email  : 用户真实邮箱（计费归因，必有）
    返回：consume_token 字符串。
    """
    resp = _post("/consume", {"api": api, "email": email})
    return resp["consume_token"]


def search(
    q: str,
    email: str,
    *,
    q_en: str | None = None,
    lang: str = "both",
    types: list[str] | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    limit: int = 30,
    offset: int = 0,
    sort: str = "relevance",
    core_journal_first: bool = True,
    rerank: bool = True,
) -> dict:
    """[文献检索] 中英文双语检索，支持文献类型/年份/排序/核心期刊优先。

    前置依赖：先 /consume 换 token，再带 token 调用 /search。
    返回：命中列表与总数（具体字段以平台返回为准）。
    """
    token = consume("/search", email)
    body = {
        "consume_token": token,
        "q": q,
        "q_en": q_en,
        "lang": lang,                      # zh | en | both
        "type": types or ["journal", "patent", "conference", "thesis", "standard"],
        "year_from": year_from,
        "year_to": year_to,
        "limit": limit,
        "offset": offset,
        "sort": sort,                      # relevance | date | citation
        "core_journal_first": core_journal_first,
        "rerank": rerank,
    }
    return _post("/search", {k: v for k, v in body.items() if v is not None})


def detail(item_id: str, email: str, id_type: str = "doi") -> dict:
    """[文献详情] 按 DOI / PMID / 内部 ID 获取单条文献完整元数据。"""
    token = consume("/detail", email)
    return _post("/detail", {"consume_token": token, "id": item_id, "id_type": id_type})


def download(item_id: str, email: str, fmt: str = "pdf") -> dict:
    """[全文下载] 获取临时下载 URL（约 30 分钟有效）。中文期刊全文仅此路径可下。"""
    token = consume("/download", email)
    return _post("/download", {"consume_token": token, "id": item_id, "format": fmt})


def quota(email: str) -> dict:
    """[配额查询] 查询该邮箱的剩余检索/下载次数。此接口不计费，无需 consume_token。"""
    return _post("/quota", {"email": email})


def citations(item_id: str, email: str, direction: str = "both", depth: int = 2) -> dict:
    """[引文追溯] direction: forward(被引) | backward(引用) | both。"""
    token = consume("/citations", email)
    return _post("/citations", {"consume_token": token, "id": item_id, "direction": direction, "depth": depth})


def expand(q: str, email: str, lang: str = "both") -> dict:
    """[关键词扩展] 返回中英同义词 + 上位词 + 下位词 + 分类号建议。"""
    token = consume("/expand", email)
    return _post("/expand", {"consume_token": token, "q": q, "lang": lang})


# ---------------------------------------------------------------------------
# 3) dry-run：无 Key 时打印将发出的请求（便于验证链路，无需联网/计费）
# ---------------------------------------------------------------------------
def _dry_run(email: str, q: str, limit: int) -> None:
    print("[dry-run] 未检测到 SMARTLIB_API_KEY，仅打印将要发出的请求：\n")
    print(f"  Base : {DEFAULT_BASE}")
    print(f"  Auth : Authorization: Bearer $SMARTLIB_API_KEY\n")
    print("  # 1) 申请 consume_token")
    print(f'  curl -X POST "{DEFAULT_BASE}/consume" \\')
    print('       -H "Authorization: Bearer $SMARTLIB_API_KEY" -H "Content-Type: application/json" \\')
    print(f'       -d \'{{"api": "/search", "email": "{email}"}}\'')
    print("\n  # 2) 凭 token 检索")
    print(f'  curl -X POST "{DEFAULT_BASE}/search" \\')
    print('       -H "Authorization: Bearer $SMARTLIB_API_KEY" -H "Content-Type: application/json" \\')
    print(f'       -d \'{{"consume_token": "...", "q": "{q}", "lang": "both", "limit": {limit}}}\'')
    print("\n配置 SMARTLIB_API_KEY 后重跑本脚本即可真实调用。")


# ---------------------------------------------------------------------------
# 4) 完整可运行的最小示例（Minimal runnable example）
# ---------------------------------------------------------------------------
def minimal_example(email: str, q: str, limit: int) -> None:
    """最小闭环：配额查询 → 关键词扩展 → 检索 → 打印 top 命中。"""
    print(f"[1/4] 查询配额 ... ({email})")
    try:
        print("      ", json.dumps(quota(email), ensure_ascii=False))
    except SmartLibError as e:
        print("       配额查询失败：", e)

    print(f"[2/4] 关键词扩展 ... ({q})")
    try:
        exp = expand(q, email)
        print("      ", json.dumps(exp, ensure_ascii=False)[:300], "...")
    except SmartLibError as e:
        print("       扩展失败：", e)

    print(f"[3/4] 检索文献 ... ({q}, limit={limit})")
    try:
        res = search(q, email, limit=limit)
        items = res.get("results") or res.get("data") or []
        print(f"       命中 {res.get('total', len(items))} 条，返回 {len(items)} 条")
    except SmartLibError as e:
        print("       检索失败：", e)
        return

    print("[4/4] Top 命中预览：")
    if not items:
        print("       （无结果，字段名可能随平台版本不同，请按返回结构解析）")
    for i, it in enumerate(items[:limit], 1):
        title = it.get("title") or it.get("name") or "(无标题)"
        year = it.get("year") or it.get("pub_year") or ""
        doi = it.get("doi") or (it.get("externalIds") or {}).get("DOI", "")
        print(f"  {i:>2}. {title}  [{year}]  {doi}")


def main() -> int:
    ap = argparse.ArgumentParser(description="SmartLib 开放平台调用示例（专利查新 · 学术检索）")
    ap.add_argument("--email", required=True, help="真实邮箱（计费归因，必填）")
    ap.add_argument("--q", default="电池热管理", help="检索关键词（默认：电池热管理）")
    ap.add_argument("--limit", type=int, default=10, help="返回条数（默认 10）")
    ap.add_argument("--cmd", choices=["search", "quota", "expand", "citations", "download"],
                    default="search", help="要演示的接口")
    ap.add_argument("--id", dest="item_id", default=None, help="citations/download 用的文献 ID")
    ap.add_argument("--dry-run", action="store_true", help="强制只打印请求，不实际调用")
    args = ap.parse_args()

    if args.dry_run or not API_KEY:
        _dry_run(args.email, args.q, args.limit)
        return 0

    try:
        if args.cmd == "quota":
            print(json.dumps(quota(args.email), ensure_ascii=False, indent=2))
        elif args.cmd == "expand":
            print(json.dumps(expand(args.q, args.email), ensure_ascii=False, indent=2))
        elif args.cmd == "citations":
            if not args.item_id:
                ap.error("--cmd citations 需要 --id")
            print(json.dumps(citations(args.item_id, args.email), ensure_ascii=False, indent=2))
        elif args.cmd == "download":
            if not args.item_id:
                ap.error("--cmd download 需要 --id")
            print(json.dumps(download(args.item_id, args.email), ensure_ascii=False, indent=2))
        else:
            minimal_example(args.email, args.q, args.limit)
    except SmartLibError as e:
        print(f"[错误] {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
