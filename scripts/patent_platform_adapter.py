#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""patent_platform_adapter.py — 第三方专利平台统一接入层（「专利查新」技能 · 情报检索层 A3）

=====================================================================
设计目标
=====================================================================
把「佰腾 / 黑马(HimmPat) / 未来可扩展平台」的差异封装在各自的 Adapter 内，
对外只暴露统一入口：

    adapter = get_adapter("baiten", app_key=..., app_secret=...)
    result  = adapter.search(UnifiedPatentQuery(keyword="电动汽车 电池热管理"))
    for doc in result.documents:
        print(doc.title, doc.publication_number, doc.applicants)

各平台在以下四点上的差异被隔离在 Adapter 中：
    1) 请求方式      (REST 签名 / 浏览器自动化 / 企业 API)
    2) 参数映射      (统一查询 → 平台检索式/字段)
    3) 返回结果解析  (平台字段码 → 统一 PatentDoc)
    4) 异常处理      (网络/鉴权/限流/解析 统一为 PatentPlatformError 体系)

=====================================================================
已支持平台
=====================================================================
  baiten  佰腾大数据开放平台 (open.baiten.cn)
          —— 真实开放 REST API，APP_KEY + APP_SECRET 签名鉴权。
  himmpat 黑马 HimmPat (himmpat.com)
          —— 无公开 REST API，属「账号/浏览器访问型」SaaS。
             本模块提供「检索式映射 + 浏览器自动化入口」：
             · build_expression() 把统一查询翻译为国知局审查员指令兼容的检索式；
             · search() 在未配置企业 API 时返回 BrowserPlan（由 agent-browser 执行登录+粘贴检索式）。

依赖：仅 Python 标准库（urllib / json / hmac / hashlib / time / uuid / dataclasses）。
=====================================================================
"""
from __future__ import annotations

import abc
import base64
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


# ===========================================================================
# 1) 统一查询 / 返回模型
# ===========================================================================
class SortOrder(str, Enum):
    DESC = "desc"
    ASC = "asc"


@dataclass
class UnifiedPatentQuery:
    """跨平台归一化的检索请求。Adapter 负责把它映射成各平台的具体参数。"""
    keyword: str = ""                       # 关键词或检索式片段（自由文本）
    title: Optional[str] = None             # 标题限定
    abstract: Optional[str] = None          # 摘要限定
    applicant: Optional[str] = None         # 申请人/专利权人
    inventor: Optional[str] = None          # 发明人
    ipc: Optional[str] = None               # IPC 分类号
    country: Optional[str] = None           # 国家/地区（CN/US/EP/JP...），映射到各平台 source
    application_date_from: Optional[str] = None   # 申请日下界 YYYYMMDD
    application_date_to: Optional[str] = None     # 申请日上界 YYYYMMDD
    page: int = 1                           # 页码（从 1 开始）
    page_size: int = 20                     # 每页条数
    sort_field: str = "application_date"    # 统一排序字段名
    sort_order: SortOrder = SortOrder.DESC  # 降序/升序
    raw_query: Optional[str] = None         # 若平台支持原生检索式，可直传（如佰腾 queryString）


@dataclass
class PatentDoc:
    """归一化后的单条专利记录。"""
    publication_number: str = ""            # 公开号（优先）
    application_number: str = ""            # 申请号
    title: str = ""
    abstract: str = ""
    applicants: list[str] = field(default_factory=list)
    inventors: list[str] = field(default_factory=list)
    application_date: str = ""
    publication_date: str = ""
    ipc: str = ""
    legal_status: str = ""
    source_platform: str = ""               # 数据来源平台标识
    raw: dict = field(default_factory=dict)  # 平台原始字段，便于回溯


@dataclass
class UnifiedPatentResult:
    """归一化后的检索结果。"""
    platform: str
    query_sent: str = ""                    # 实际发给平台的检索式/参数摘要
    total_hits: int = 0
    cost_ms: int = 0
    documents: list[PatentDoc] = field(default_factory=list)
    warning: str = ""                       # 非致命提示（如字段缺失、降级）


# ===========================================================================
# 2) 异常体系（统一对外抛 PatentPlatformError 及其子类）
# ===========================================================================
class PatentPlatformError(RuntimeError):
    """第三方专利平台接入的统一异常基类。"""


class ConfigError(PatentPlatformError):
    """缺少必要配置（APP_KEY / APP_SECRET / 企业 API 地址等）。"""


class AuthError(PatentPlatformError):
    """鉴权失败（签名错误 / APP_KEY 无效 / 账号未登录）。"""


class RateLimitError(PatentPlatformError):
    """触发平台限流或配额耗尽。"""

    def __init__(self, msg: str, retry_after: int = 0):
        super().__init__(msg)
        self.retry_after = retry_after


class NetworkError(PatentPlatformError):
    """网络层错误（DNS / 超时 / 拒连）。"""


class ParseError(PatentPlatformError):
    """返回结构解析失败（字段缺失 / 非预期结构）。"""


class AdapterNotConfigured(PatentPlatformError):
    """Adapter 需要额外接入方式（如浏览器登录 / 企业 API）但尚未配置。"""


# ===========================================================================
# 3) 统一浏览器执行计划（供 agent-browser 消费，适配无 REST API 的平台）
# ===========================================================================
@dataclass
class BrowserPlan:
    """无公开 API 时，交给浏览器自动化执行的步骤计划。"""
    platform: str
    login_url: str
    search_url: str
    expression: str              # 已翻译好的平台检索式
    steps: list[str] = field(default_factory=list)
    note: str = ""


# ===========================================================================
# 4) 统一请求工具（带重试/退避/超时）
# ===========================================================================
TIMEOUT = 30
MAX_RETRIES = 2


def _http_request(
    url: str,
    *,
    method: str = "GET",
    headers: Optional[dict] = None,
    data: Optional[bytes] = None,
    retries: int = MAX_RETRIES,
    timeout: int = TIMEOUT,
) -> dict:
    """最小 HTTP 客户端（标准库 urllib）。返回解析后的 JSON dict。

    重试策略：仅对可重试错误（网络错误 / 5xx / 429）退避重试；
    4xx（含 401/403）立即抛出对应异常，不盲目重试。
    """
    headers = headers or {}
    last_err: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, method=method, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", "ignore")
                return json.loads(body)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")
            if e.code in (401, 403):
                raise AuthError(f"鉴权失败 HTTP {e.code}: {detail[:200]}") from e
            if e.code == 429:
                raise RateLimitError(f"触发限流 HTTP 429: {detail[:200]}") from e
            if 500 <= e.code < 600 and attempt < retries:
                last_err = e
                time.sleep(2 ** attempt)  # 指数退避 1s/2s
                continue
            raise NetworkError(f"HTTP {e.code}: {detail[:200]}") from e
        except urllib.error.URLError as e:
            if attempt < retries:
                last_err = e
                time.sleep(2 ** attempt)
                continue
            raise NetworkError(f"网络错误: {e.reason}") from e
    raise NetworkError(f"重试后仍失败: {last_err}")


# ===========================================================================
# 5) 适配器基类
# ===========================================================================
class PatentPlatformAdapter(abc.ABC):
    platform: str = ""

    @abc.abstractmethod
    def search(self, q: UnifiedPatentQuery) -> UnifiedPatentResult:
        ...

    @abc.abstractmethod
    def get_by_id(self, doc_id: str) -> PatentDoc:
        ...


# ===========================================================================
# 6) 佰腾适配器（开放 REST API）
# ===========================================================================
class BaitenAdapter(PatentPlatformAdapter):
    """佰腾大数据开放平台 (open.baiten.cn)。

    鉴权：APP_KEY + APP_SECRET，对请求参数做签名（见 _sign）。
    基础检索服务：POST，业务参数见 build_payload()。
    返回：{ qTime, totalHits, documents:[{fieldValues:{...}}], success, errorCode, msg }

    ⚠️ 签名算法说明：佰腾官方以 Java SDK (CubeClient) 下发，本模块实现「参数按 key 升序
       拼接 → HMAC-SHA1(APP_SECRET) → Base64」这一最常见开放平台签名范式作为占位。
       上线前请以官方最新 SDK / 文档核对签名串的拼接顺序与待签内容，必要时改写 _sign()。
    """
    platform = "baiten"
    BASE_URL = "https://open.baiten.cn"

    # 国家/地区 → 佰腾 source 库代码（示例，以官方文档为准）
    SOURCE_MAP = {
        "CN": 15, "US": 1, "EP": 7, "WO": 8, "JP": 3, "KR": 4,
        "GB": 2, "DE": 5, "FR": 6, "RU": 10, "CH": 11,
    }

    # 统一排序字段 → 佰腾 PatField
    SORT_MAP = {
        "application_date": "PatField.ApplicationDate",
        "publication_date": "PatField.PublicationDate",
        "application_number": "PatField.ApplicationNumber",
    }

    def __init__(self, app_key: str, app_secret: str, base_url: str = ""):
        if not app_key or not app_secret:
            raise ConfigError("佰腾适配器需要 app_key 与 app_secret")
        self.app_key = app_key
        self.app_secret = app_secret
        self.base_url = (base_url or self.BASE_URL).rstrip("/")

    # ---- 6.1 参数映射：统一查询 → 佰腾检索式 ----
    def build_query_string(self, q: UnifiedPatentQuery) -> str:
        """把统一查询翻译为佰腾 queryString（支持指令检索语法，如 ti:汽车）。"""
        if q.raw_query:
            return q.raw_query
        parts: list[str] = []
        if q.title:
            parts.append(f"ti:{q.title}")
        if q.keyword:
            parts.append(f"({q.keyword})")
        if q.abstract:
            parts.append(f"ab:{q.abstract}")
        if q.applicant:
            parts.append(f"pa:{q.applicant}")
        if q.inventor:
            parts.append(f"inv:{q.inventor}")
        if q.ipc:
            parts.append(f"ipc:{q.ipc}")
        if q.application_date_from or q.application_date_to:
            lo = q.application_date_from or "18000101"
            hi = q.application_date_to or "21000101"
            parts.append(f"ad:[{lo} TO {hi}]")
        return " AND ".join(parts) if parts else q.keyword

    def build_payload(self, q: UnifiedPatentQuery) -> dict:
        """构造基础检索服务请求体（业务参数）。"""
        sort_field = self.SORT_MAP.get(q.sort_field, "PatField.ApplicationDate")
        field_order = "FieldOrder.DESC" if q.sort_order == SortOrder.DESC else "FieldOrder.ASC"
        source = self.SOURCE_MAP.get(q.country, 0) if q.country else 0
        return {
            "queryString": self.build_query_string(q),
            "pageIndex": q.page,
            "pageSize": q.page_size,
            "apiLevel": "ApiLevel.ONE",
            "sortField": sort_field,
            "fieldOrder": field_order,
            **({"source": source} if source else {}),
        }

    # ---- 6.2 鉴权签名（占位范式，需按官方 SDK 核对）----
    def _sign(self, business_params: dict) -> dict:
        """在业务参数基础上追加开放平台公共鉴权参数并生成签名。"""
        common = {
            "appKey": self.app_key,
            "timestamp": str(int(time.time() * 1000)),
            "nonce": uuid.uuid4().hex,
        }
        all_params = {**business_params, **common}
        # 按 key 升序拼接为 key=value&key=value
        canon = "&".join(f"{k}={all_params[k]}" for k in sorted(all_params))
        sig = hmac.new(self.app_secret.encode("utf-8"), canon.encode("utf-8"), hashlib.sha1)
        all_params["signature"] = base64.b64encode(sig.digest()).decode("ascii")
        return all_params

    # ---- 6.3 返回解析：平台字段码 → 统一 PatentDoc ----
    @staticmethod
    def _map_doc(raw: dict) -> PatentDoc:
        fv = raw.get("fieldValues", raw)
        def _txt(v):
            return v if isinstance(v, str) else ("" if v is None else str(v))
        def _lst(v):
            if not v:
                return []
            return v.split(";") if isinstance(v, str) else list(v)
        return PatentDoc(
            publication_number=_txt(fv.get("pn") or fv.get("publicationNumber")),
            application_number=_txt(fv.get("an") or fv.get("applicationNumber")),
            title=_txt(fv.get("ti") or fv.get("title")),
            abstract=_txt(fv.get("ab") or fv.get("abstract")),
            applicants=_lst(fv.get("pa") or fv.get("applicants")),
            inventors=_lst(fv.get("inv") or fv.get("inventors")),
            application_date=_txt(fv.get("ad") or fv.get("applicationDate")),
            publication_date=_txt(fv.get("pd") or fv.get("publicationDate")),
            ipc=_txt(fv.get("ipc") or fv.get("ipc")),
            legal_status=_txt(fv.get("ls") or fv.get("legalStatus")),
            source_platform="baiten",
            raw=raw,
        )

    # ---- 6.4 入口实现 ----
    def search(self, q: UnifiedPatentQuery) -> UnifiedPatentResult:
        business = self.build_payload(q)
        signed = self._sign(business)
        url = f"{self.base_url}/interface/basic"
        try:
            resp = _http_request(url, method="POST",
                                 headers={"Content-Type": "application/json"},
                                 data=json.dumps(signed).encode("utf-8"))
        except PatentPlatformError:
            raise
        if not resp.get("success", True):
            raise ParseError(f"佰腾返回业务错误: {resp.get('msg')} (code={resp.get('errorCode')})")
        docs = [self._map_doc(d) for d in (resp.get("documents") or [])]
        return UnifiedPatentResult(
            platform="baiten",
            query_sent=business.get("queryString", ""),
            total_hits=int(resp.get("totalHits", 0)),
            cost_ms=int(resp.get("qTime", 0)),
            documents=docs,
        )

    def get_by_id(self, doc_id: str) -> PatentDoc:
        if not doc_id:
            raise ConfigError("doc_id 不能为空")
        business = {"docId": doc_id}
        signed = self._sign(business)
        url = f"{self.base_url}/interface/basicInfo"
        resp = _http_request(url, method="POST",
                             headers={"Content-Type": "application/json"},
                             data=json.dumps(signed).encode("utf-8"))
        if not resp.get("success", True):
            raise ParseError(f"佰腾单条查询错误: {resp.get('msg')} (code={resp.get('errorCode')})")
        return self._map_doc(resp.get("document", {}))


# ===========================================================================
# 7) 黑马 HimmPat 适配器（浏览器/账号型，无公开 REST API）
# ===========================================================================
class HimmPatAdapter(PatentPlatformAdapter):
    """黑马 HimmPat (himmpat.com)。

    现状：黑马是「账号 + 浏览器登录」型 SaaS，未提供公开 REST API。
          其检索兼容国知局审查员 S 系统指令检索（TI/AB/PA/IN/IPC/AD 等字段码）。

    本模块提供两层能力：
      (a) build_expression() —— 把统一查询翻译为 HimmPat 可粘贴的指令检索式；
      (b) search() —— 若配置了企业 API（HIMMPAT_API_BASE + HIMMPAT_TOKEN）则走企业接口；
                      否则返回 BrowserPlan，交由 agent-browser 执行「登录 → 粘贴检索式 → 取结果」。
    """
    platform = "himmpat"
    LOGIN_URL = "https://www.himmpat.com"
    SEARCH_URL = "https://www.himmpat.com/search"

    # 统一字段 → 黑马指令字段码
    FIELD_MAP = {
        "title": "TI", "abstract": "AB", "applicant": "PA",
        "inventor": "IN", "ipc": "IPC", "application_date": "AD",
    }

    def __init__(self, api_base: str = "", token: str = ""):
        self.api_base = api_base.rstrip("/") if api_base else ""
        self.token = token

    # ---- 7.1 参数映射：统一查询 → 黑马指令检索式 ----
    def build_expression(self, q: UnifiedPatentQuery) -> str:
        """生成兼容国知局审查员指令的 HimmPat 检索式。"""
        if q.raw_query:
            return q.raw_query
        clauses: list[str] = []
        if q.title:
            clauses.append(f'TI=({q.title})')
        if q.keyword:
            clauses.append(f"({q.keyword})")
        if q.abstract:
            clauses.append(f'AB=({q.abstract})')
        if q.applicant:
            clauses.append(f'PA=({q.applicant})')
        if q.inventor:
            clauses.append(f'IN=({q.inventor})')
        if q.ipc:
            clauses.append(f'IPC=({q.ipc})')
        if q.application_date_from or q.application_date_to:
            lo = q.application_date_from or "18000101"
            hi = q.application_date_to or "21000101"
            clauses.append(f"AD=[{lo} TO {hi}]")
        if q.country:
            clauses.append(f'PC=({q.country})')
        expr = " AND ".join(clauses) if clauses else q.keyword
        order = "DESC" if q.sort_order == SortOrder.DESC else "ASC"
        return f"{expr} / 排序={self.FIELD_MAP.get(q.sort_field, 'AD')} {order}"

    # ---- 7.2 入口实现 ----
    def search(self, q: UnifiedPatentQuery) -> UnifiedPatentResult | BrowserPlan:
        expr = self.build_expression(q)
        # 已配置企业 API：走私有 REST（具体路径以企业合同为准，此处给出占位实现）
        if self.api_base and self.token:
            url = f"{self.api_base}/v1/patents/search"
            headers = {"Authorization": f"Bearer {self.token}",
                       "Content-Type": "application/json"}
            payload = {"expression": expr, "page": q.page, "size": q.page_size}
            try:
                resp = _http_request(url, method="POST", headers=headers,
                                     data=json.dumps(payload).encode("utf-8"))
            except PatentPlatformError:
                raise
            docs = [self._map_doc(d) for d in (resp.get("data") or resp.get("documents") or [])]
            return UnifiedPatentResult(
                platform="himmpat", query_sent=expr,
                total_hits=int(resp.get("total", resp.get("totalHits", 0))),
                documents=docs,
            )
        # 未配置企业 API：返回浏览器执行计划
        plan = BrowserPlan(
            platform="himmpat",
            login_url=self.LOGIN_URL,
            search_url=self.SEARCH_URL,
            expression=expr,
            steps=[
                f"打开 {self.LOGIN_URL} 并使用账号密码（或 IP 登录）完成登录",
                f"进入检索页 {self.SEARCH_URL}，在指令检索框粘贴检索式：{expr}",
                "执行检索，等待结果列表加载",
                "按页码/每页参数（page=%d, size=%d）翻页采集前 N 条" % (q.page, q.page_size),
                "将列表中的标题/公开号/申请人/法律状态/IPC 回填为统一 PatentDoc 结构",
            ],
            note="黑马无公开 REST API；BrowserPlan 需配合 agent-browser 技能在已登录会话中执行。",
        )
        return plan

    def get_by_id(self, doc_id: str) -> PatentDoc:
        if not doc_id:
            raise ConfigError("doc_id 不能为空")
        if not (self.api_base and self.token):
            raise AdapterNotConfigured(
                "黑马单条查询需企业 API（HIMMPAT_API_BASE + HIMMPAT_TOKEN）；"
                "或使用 agent-browser 在 Web 端按公开号查看详情。")
        url = f"{self.api_base}/v1/patents/{doc_id}"
        resp = _http_request(url, headers={"Authorization": f"Bearer {self.token}"})
        return self._map_doc(resp.get("data", resp))

    @staticmethod
    def _map_doc(raw: dict) -> PatentDoc:
        fv = raw.get("fieldValues", raw)
        def _txt(v):
            return v if isinstance(v, str) else ("" if v is None else str(v))
        def _lst(v):
            if not v:
                return []
            return v.split(";") if isinstance(v, str) else list(v)
        return PatentDoc(
            publication_number=_txt(fv.get("pn") or fv.get("publicationNumber")),
            application_number=_txt(fv.get("an") or fv.get("applicationNumber")),
            title=_txt(fv.get("ti") or fv.get("title")),
            abstract=_txt(fv.get("ab") or fv.get("abstract")),
            applicants=_lst(fv.get("pa") or fv.get("applicants")),
            inventors=_lst(fv.get("inv") or fv.get("inventors")),
            application_date=_txt(fv.get("ad") or fv.get("applicationDate")),
            publication_date=_txt(fv.get("pd") or fv.get("publicationDate")),
            ipc=_txt(fv.get("ipc") or fv.get("ipc")),
            legal_status=_txt(fv.get("ls") or fv.get("legalStatus")),
            source_platform="himmpat",
            raw=raw,
        )


# ===========================================================================
# 8) 注册表 / 工厂
# ===========================================================================
ADAPTERS = {
    "baiten": BaitenAdapter,
    "himmpat": HimmPatAdapter,
}


def get_adapter(name: str, **config: Any) -> PatentPlatformAdapter:
    """按平台名构造适配器。config 透传给对应 Adapter 的构造参数。"""
    cls = ADAPTERS.get(name.lower())
    if cls is None:
        raise ConfigError(f"未知平台: {name}（已支持: {', '.join(ADAPTERS)}）")
    return cls(**config)


# ===========================================================================
# 9) 统一批量查询（并联多平台，单平台失败不影响其他平台）
# ===========================================================================
def search_all(query: UnifiedPatentQuery, platforms: Optional[list[dict]] = None) -> dict:
    """同时查询多个平台，返回 {平台名: UnifiedPatentResult|BrowserPlan|error}。

    platforms: [{"name":"baiten","app_key":..,"app_secret":..}, {"name":"himmpat"}]
    单平台异常被捕获并放入结果，不中断其余平台。
    """
    platforms = platforms or []
    out: dict[str, Any] = {}
    for p in platforms:
        name = p.pop("name")
        try:
            out[name] = get_adapter(name, **p).search(query)
        except PatentPlatformError as e:
            out[name] = {"error": type(e).__name__, "message": str(e)}
    return out


if __name__ == "__main__":
    # 最小自测（不联网）：仅验证参数映射与表达式生成
    q = UnifiedPatentQuery(keyword="电动汽车 电池热管理", ipc="H01M", country="CN", page=1)
    print("佰腾 queryString :", BaitenAdapter("k", "s").build_query_string(q))
    print("黑马 expression  :", HimmPatAdapter().build_expression(q))
    plan = HimmPatAdapter().search(q)
    if isinstance(plan, BrowserPlan):
        print("黑马 BrowserPlan :", plan.expression)
