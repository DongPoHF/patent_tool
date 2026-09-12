# 第三方专利平台接入参考（情报检索层 A3）

本文件定义「专利查新」技能如何对接第三方专利数据平台（如 **佰腾 / 黑马 HimmPat**），
通过**统一入口**查询各平台专利信息，并明确**请求方式、参数映射、返回解析、异常处理**四类实现要点。

实现脚本：`scripts/patent_platform_adapter.py`（仅标准库，无第三方依赖）。

---

## 一、平台接入形态概览

| 平台 | 站点 | 接入形态 | 鉴权方式 | 统一入口实现 |
|------|------|----------|----------|--------------|
| **佰腾** | open.baiten.cn | 开放 REST API | APP_KEY + APP_SECRET 签名 | `BaitenAdapter`（真实 HTTP 调用） |
| **黑马 HimmPat** | himmpat.com | 账号/浏览器型 SaaS（**无公开 REST API**） | 账号密码登录 / IP 登录；或企业私有 API | `HimmPatAdapter`（检索式映射 + 浏览器自动化 `BrowserPlan`） |

> 诚实边界：黑马 HimmPat 目前**没有面向第三方的公开 REST API**，其数据通过 Web 端（兼容国知局审查员 S 系统指令检索）访问。因此本技能对黑马的「接入」是：把统一查询翻译为可粘贴的指令检索式，并给出由 `agent-browser` 执行的浏览器自动化计划；若用户已签署企业 API 合同，则填入 `HIMMPAT_API_BASE` + `HIMMPAT_TOKEN` 走私有接口。

扩展新平台：在 `ADAPTERS` 注册表新增一项并实现 `PatentPlatformAdapter` 子类即可，对上层透明。

---

## 二、统一入口架构

```
UnifiedPatentQuery (统一查询)
        │
        ├─ get_adapter("baiten", app_key=, app_secret=)  ──► BaitenAdapter.search()
        ├─ get_adapter("himmpat")                        ──► HimmPatAdapter.search()  → BrowserPlan / 企业API
        └─ search_all(query, [{"name":..}, ..])          ──► 多平台并联（单平台失败不中断）
                        │
                        ▼
        UnifiedPatentResult / PatentDoc（归一化返回）
```

统一返回模型：

- `UnifiedPatentQuery`：`keyword / title / abstract / applicant / inventor / ipc / country / 日期区间 / page / page_size / sort_field / sort_order / raw_query`。
- `PatentDoc`：`publication_number / application_number / title / abstract / applicants / inventors / application_date / publication_date / ipc / legal_status / source_platform / raw`。
- `UnifiedPatentResult`：`platform / query_sent / total_hits / cost_ms / documents / warning`。

---

## 三、佰腾（开放 API）实现要点

### 3.1 请求方式
- 协议：HTTPS POST，Body 为 JSON。
- 端点（基础检索）：`https://open.baiten.cn/interface/basic`
- 公共参数（每次请求附带）：`appKey`、`timestamp`（毫秒）、`nonce`、`signature`。

### 3.2 鉴权与签名（⚠️ 需按官方 SDK 核对）
佰腾以 Java SDK（`CubeClient`）下发，本脚本采用开放平台最通用的签名范式作为占位：

1. 业务参数 + 公共参数（`appKey / timestamp / nonce`）合并；
2. 按 key **升序**拼接为 `k1=v1&k2=v2&...`；
3. `signature = Base64( HMAC-SHA1(APP_SECRET, 待签串) )`；
4. 随请求体一并发送。

> 上线前务必用官方最新 SDK / 文档核对：待签内容是否包含 Body 全部字段、时间戳单位、是否对 value 做 URL 编码。若不一致，改写 `BaitenAdapter._sign()`。

### 3.3 参数映射（统一查询 → 佰腾）

| 统一字段 | 佰腾参数 | 说明 |
|----------|----------|------|
| `raw_query` / `keyword` | `queryString` | 指令检索式，如 `ti:汽车`；多条件用 `AND` 连接 |
| `page` | `pageIndex` | 从 1 开始 |
| `page_size` | `pageSize` | 单页条数 |
| （固定） | `apiLevel` | `ApiLevel.ONE`（服务档次） |
| `sort_field` | `sortField` | `PatField.ApplicationDate` 等 |
| `sort_order` | `fieldOrder` | `FieldOrder.DESC` / `ASC` |
| `country` | `source` | 库代码（CN=15, US=1, EP=7, WO=8, JP=3, KR=4…） |

字段码翻译（`build_query_string`）：`title→ti:`、`abstract→ab:`、`applicant→pa:`、`inventor→inv:`、`ipc→ipc:`、日期区间→`ad:[YYYYMMDD TO YYYYMMDD]`。

### 3.4 返回结果解析
佰腾返回结构：`{ qTime, totalHits, documents:[{fieldValues:{...}}], success, errorCode, msg }`。

字段码 → `PatentDoc`（`_map_doc`）：

| 平台字段码 | 含义 | PatentDoc 字段 |
|-----------|------|----------------|
| `ti` | 标题 | `title` |
| `ab` | 摘要 | `abstract` |
| `pa` | 申请人 | `applicants`（分号拆分） |
| `inv` | 发明人 | `inventors` |
| `an` | 申请号 | `application_number` |
| `pn` | 公开号 | `publication_number` |
| `ad` | 申请日 | `application_date` |
| `pd` | 公开日 | `publication_date` |
| `ipc` | IPC | `ipc` |
| `ls` | 法律状态 | `legal_status` |

### 3.5 异常处理
- 返回 `success=false` → `ParseError`（携带 `msg`/`errorCode`）。
- HTTP 401/403 → `AuthError`（签名或密钥错误）。
- HTTP 429 → `RateLimitError`（限流/配额耗尽）。
- 5xx → 指数退避重试（最多 `MAX_RETRIES` 次），仍失败 → `NetworkError`。
- 字段缺失导致解析异常 → `ParseError`。

---

## 四、黑马 HimmPat 实现要点

### 4.1 访问方式
- **默认（无企业 API）**：返回 `BrowserPlan`，交由 `agent-browser` 在已登录会话中执行：
  登录 himmpat.com → 进入检索页 → 在指令检索框粘贴检索式 → 翻页采集。
- **企业 API（可选）**：配置 `HIMMPAT_API_BASE` + `HIMMPAT_TOKEN` 后走私有 REST（路径以合同为准，脚本给出 `/v1/patents/search` 占位）。

### 4.2 参数映射（统一查询 → 黑马指令检索式）
黑马兼容国知局审查员 S 系统指令，字段码：`TI/AB/PA/IN/IPC/AD/PC`。

`build_expression` 生成示例：
```
TI=(电动汽车) AND (电池热管理) AND IPC=(H01M) / 排序=AD DESC
```
规则：`title→TI=(...)`、`keyword→(...)`、`abstract→AB=(...)`、`applicant→PA=(...)`、`inventor→IN=(...)`、`ipc→IPC=(...)`、`country→PC=(...)`、日期区间→`AD=[YYYYMMDD TO YYYYMMDD]`，多条件 `AND` 连接，末尾追加 `/ 排序=字段 升降序`。

### 4.3 返回结果解析
- 企业 API 路径：解析 `data`/`documents` 列表 → `PatentDoc`（字段码与佰腾一致）。
- 浏览器路径：由 `agent-browser` 把列表中的标题/公开号/申请人/法律状态/IPC 回填为 `PatentDoc` 结构（脚本 `_map_doc` 同样适用）。

### 4.4 异常处理
- 未配置企业 API 且需单条查询 → `AdapterNotConfigured`（提示走浏览器或企业 API）。
- 浏览器执行失败（登录过期/验证码/改版）→ 由 `agent-browser` 层上报，技能侧降级为人工提示。
- 企业 API 的 401/429/5xx 复用与佰腾一致的异常体系。

---

## 五、通用异常分类与重试策略

| 异常类 | 触发 | 处理建议 |
|--------|------|----------|
| `ConfigError` | 缺 APP_KEY/SECRET/企业地址 | 终止，提示用户补充配置（不重试） |
| `AuthError` | 401/403、签名错、未登录 | 终止，提示核对密钥/重新登录（不重试） |
| `RateLimitError` | 429 配额耗尽 | 提示升级套餐/稍后重试；带 `retry_after` |
| `NetworkError` | DNS/超时/拒连/5xx | 指数退避重试（1s/2s），仍失败终止 |
| `ParseError` | 返回结构异常/业务 `success=false` | 记录原始响应，提示用户核对字段或平台变更 |

统一 HTTP 客户端（`_http_request`）已内置：仅对可重试错误（网络/5xx）退避重试；4xx 立即抛对应异常，避免无效重试。多平台并联（`search_all`）时单平台异常被捕获进结果字典，不中断其余平台。

---

## 六、调用示例

```python
from patent_platform_adapter import get_adapter, UnifiedPatentQuery, search_all

q = UnifiedPatentQuery(keyword="电动汽车 电池热管理", ipc="H01M", country="CN", page=1)

# 单平台（佰腾，需真实密钥）
adp = get_adapter("baiten", app_key="你的APP_KEY", app_secret="你的APP_SECRET")
res = adp.search(q)
print(res.total_hits, [d.publication_number for d in res.documents])

# 黑马（无企业 API → 返回 BrowserPlan，交给 agent-browser）
plan = get_adapter("himmpat").search(q)
print(plan.expression)   # 可粘贴的检索式

# 多平台并联
out = search_all(q, [
    {"name": "baiten", "app_key": "K", "app_secret": "S"},
    {"name": "himmpat"},
])
```
