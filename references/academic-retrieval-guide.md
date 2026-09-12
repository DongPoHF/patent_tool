# 全球学术文献检索参考手册

本文件为 `global-biblio-base-yan` 技能提供检索策略、数据源 API、同义词扩展、引用规范等参考信息。

## 一、检索策略选择决策树

```
用户意图
  ├─ 课题立项 / 综述 / 领域全景 ────→ 宽检索（高查全）
  ├─ 验证已知论断 / 精确找一篇 ────→ 窄检索（高查准）
  └─ 日常检索 / 泛查 ────────────────→ 平衡策略（默认）
```

## 二、免费公开数据源 API 速查

### 1. Semantic Scholar（推荐，无 key，限速 ~100 req/5min）

```
GET https://api.semanticscholar.org/graph/v1/paper/search
  ?query={URL编码关键词}
  &limit=30
  &offset=0
  &fields=title,authors,year,abstract,citationCount,venue,externalIds,openAccessPdf,publicationDate
```

返回字段：
- `paperId` — 内部 ID
- `externalIds.DOI` / `externalIds.PubMed` / `externalIds.ArXiv`
- `openAccessPdf.url` — OA PDF 链接（如有）
- `citationCount` — 引用数

向后追溯引文：

```
GET https://api.semanticscholar.org/graph/v1/paper/{paperId}/citations?limit=50&fields=title,authors,year
```

### 2. Google Scholar（无 API，WebFetch 抓取）

```
https://scholar.google.com/scholar?q={关键词}&hl=zh-CN&as_sdt=0,5&as_ylo=2020&as_yhi=2026
```

注意：Google Scholar 会按 IP 频次限流，失败时回退到 Semantic Scholar。

### 3. Crossref（推荐，DOI 元数据权威）

```
GET https://api.crossref.org/works
  ?query.bibliographic={关键词}
  &rows=30
  &filter=from-pub-date:2020-01-01,until-pub-date:2026-12-31
  &sort=relevance
```

返回完整 DOI 元数据（标题、作者、期刊、卷期页、年、引用列表）。

### 4. PubMed（生物医学限定）

```
GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi
  ?db=pubmed
  &term={关键词}
  &retmax=30
  &retmode=json
  &sort=relevance
```

获得 PMID 列表后用 `esummary.fcgi?db=pubmed&id=...` 取详情。

### 5. arXiv（预印本）

```
GET http://export.arxiv.org/api/query
  ?search_query=all:{关键词}
  &start=0
  &max_results=30
  &sortBy=relevance
```

### 6. Unpaywall（OA 全文链接，按 DOI 查）

```
GET https://api.unpaywall.org/v2/{DOI}?email={你的邮箱}
```

返回 `best_oa_location.url_for_pdf`（如有）。

## 三、SmartLib 开放平台（付费升级）

仅在用户提供 `SMARTLIB_API_KEY` 时启用。

> **可运行示例**：`scripts/smartlib_example.py`——纯标准库实现（Python ≥3.8，无需第三方包），含初始化配置、核心接口封装与最小可运行示例；未配置 `SMARTLIB_API_KEY` 时自动进入 dry-run，仅打印将发出的请求，便于先验证链路。

### API 端点

```
Base URL: $SMARTLIB_BASE（默认 https://openapi.vipslib.com/v1）
```

### 1. 获取 consume_token

```bash
POST /consume
Headers:
  Authorization: Bearer $SMARTLIB_API_KEY
  Content-Type: application/json
Body:
  {
    "api": "/search",   # 要调用的计费接口名
    "email": "user@example.com"  # 用户邮箱（必填）
  }
```

返回 `consume_token` 字符串（短时有效，单次计费接口调用对应一次 /consume）。

### 2. 文献检索

```bash
POST /search
Headers:
  Authorization: Bearer $SMARTLIB_API_KEY
  Content-Type: application/json
Body:
  {
    "consume_token": "...",
    "q": "电池热管理",
    "q_en": "battery thermal management",
    "lang": "zh",                # zh | en | both
    "type": ["journal", "patent", "conference", "thesis", "standard"],
    "year_from": 2015,
    "year_to": 2026,
    "limit": 30,
    "offset": 0,
    "sort": "relevance",          # relevance | date | citation
    "core_journal_first": true,   # 核心期刊优先
    "rerank": true                # 相关性重排
  }
```

### 3. 文献详情

```bash
POST /detail
Body: { "consume_token": "...", "id": "...", "id_type": "doi|pmid|internal" }
```

### 4. 全文下载

```bash
POST /download
Body: { "consume_token": "...", "id": "...", "format": "pdf" }
```

返回临时下载 URL（30 分钟有效）。

### 5. 配额查询

```bash
POST /quota
Body: { "email": "user@example.com" }
```

### 6. 引文追溯

```bash
POST /citations
Body: { "consume_token": "...", "id": "...", "direction": "both", "depth": 2 }
```

`direction`: `forward`（被引）/ `backward`（引用）/ `both`。

### 7. 智能关键词扩展

```bash
POST /expand
Body: { "consume_token": "...", "q": "电池热管理", "lang": "both" }
```

返回中英同义词 + 上位词 + 下位词 + 分类号建议。

## 四、同义词扩展模板

| 主题类型 | 扩展方法 |
|----------|----------|
| 技术 | 中英文术语 + 缩写 + 邻近技术词 + 应用领域词 |
| 医学 | MeSH 主题词 + 同义疾病名 + 药物通用名 + 病理生理词 |
| 商业/经济 | 行业 + 商业模式 + 监管词 + 区域词 |
| 法律 | 法条编号 + 法律术语 + 案例名 + 司法解释 |

例：电池热管理
```
zh: 电池热管理 | 电池冷却 | 电池加热 | 锂离子电池热失控 | 电池热扩散
en: battery thermal management | battery cooling | battery heating |
    Li-ion thermal runaway | BTMS | battery thermal propagation
class: H01M10/0525 (Li-ion), H01M10/613 (cooling), H01M10/625 (heating)
```

## 五、引用条目规范

中文期刊：
```
作者1, 作者2. 论文标题[J]. 期刊名, 年, 卷(期): 起页-止页. DOI.
```

英文期刊：
```
Author1, Author2. Paper title[J]. Journal Name, Year, Vol(Issue): Pages. DOI.
```

会议论文：
```
作者. 标题[C]//会议名. 地点, 年: 页码. DOI.
```

专利：
```
发明人. 专利名称[P]. 国别代码+公开号, 公开日.
```

学位论文：
```
作者. 题目[D]. 授予单位, 年.
```

## 六、报告输出最小必含项

1. 检索策略记录（检索式 / 数据库 / 命中数 / 时间）
2. 关键词扩展过程
3. Top 候选清单（≥10 条，按相关性+引用数排序）
4. 核心文献精读摘要（top 5-10）
5. 研究脉络（时间 / 主题 / 机构三维聚类）
6. 引文追溯（向前的引用 + 向后的被引）
7. 下载清单（已下载 PDF + 未下载获取建议）
8. 局限性声明

## 七、合规与安全

- **邮箱真实性**：禁止臆造邮箱。SmartLib 注册的邮箱将作为检索/下载的归属性标识。
- **付费墙**：免费库不能绕过任何付费墙；中文期刊全文需 SmartLib 付费。
- **结果可复现**：每次检索必须记录检索式、数据库、时间戳、命中数。
- **数据安全**：检索查询可能反映研究意图与商业方向，**禁止**向任何第三方反馈接口明文上报查询内容。
- **合理限流**：免费库有 QPS 限制（如 Semantic Scholar 100 req/5min），批量请求时使用串行 + 间隔。