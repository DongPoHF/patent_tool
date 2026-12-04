# 专利查新 · Patent Novelty Search

> 专利与学术情报检索分析一体化技能。从一段技术方案（或一个研究主题）出发，检索全球专利与学术文献，完成新颖性 / 创造性评述与可专利性判断，并输出一份专业的 Word 分析报告。

[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

---

## 目录

- [简介](#简介)
- [功能特性](#功能特性)
- [能力架构](#能力架构)
- [目录结构](#目录结构)
- [安装](#安装)
- [使用方法](#使用方法)
- [第三方专利平台接入](#第三方专利平台接入)
- [输出报告](#输出报告)
- [示例](#示例)
- [Agensi 免费版](#agensi-免费版)
- [边界与免责声明](#边界与免责声明)
- [License](#license)

---

## 简介

本技能由 5 个既有技能蒸馏整合而成，形成「检索 → 查新 → 法律评述 → 综合评分 → 报告」的端到端闭环：

| 原技能 | 角色 |
|--------|------|
| `patent-novelty-search` / `chaxin_skill` | 主干流程、报告模板、法律标准 |
| `patent-novelty-check` | 美国 §102/§103 法律细节、权利要求草案 |
| `patentability-assessment` | USPTO 四维评分与申请建议 |
| `linkfox-wb-google-tools` | Google Patents 检索引擎 |
| `global-biblio-base-yan` | 学术文献检索引擎 |

**核心定位**：从技术方案出发 → 检索全球专利与学术文献 → 新颖性/创造性评述 → 可专利性判断 → 输出专业 Word 报告。

---

## 功能特性

### 覆盖任务（Scope · In）

| 能力层 | 覆盖任务 |
|--------|----------|
| **A 情报检索层** | ① 全球专利检索（Google Patents，关键词 + 发明人 + 受让人 + 国家 + 日期 + 法律状态 + CPC/IPC 多维筛选）；② 学术文献检索（论文/期刊/会议/学位论文/标准/专利元数据，中英双语）；③ **第三方专利平台检索**（佰腾开放 API、黑马 HimmPat 等，统一入口） |
| **B 查新主干层** | 技术方案三要素结构化、技术特征拆解、对比文件检索、相似度排序（领域/问题/效果三维度）、逐特征对比表 |
| **C 法律评述层** | 新颖性（单独对比原则）、创造性（中国三步法 / 美国 §103 Graham 因素）、X/Y/A 对比文件标记、权利要求草案、Anticipation 表、Obviousness 组合矩阵 |
| **D 综合评估层** | USPTO 四维评分（§102 新颖性 / §103 非显而易见性 / §101 实用性 / §101 适格性）、加权综合分、PROCEED/REFINE/REEVALUATE/RECONSIDER 申请建议、风险评级 |
| **E 报告输出层** | Markdown 报告 → `.docx`（宋体正文 / 黑体标题 / 带边框表格 / 封面页） |

### 不做什么（Scope · Out · 诚实边界）

- **不撰写专利申请文件**（说明书全文、正式权利要求书）。
- **不代写审查意见答复**（Office Action Response）。
- **不绕过付费墙、不做账号登录/支付/API 二次上报**。
- **输出不等同于法律意见**：结论以官方注册簿（USPTO/CNIPA/EPO）与专利局最终审查为准。
- **不虚构对比文件内容**：所有结论必须锚定检索到的真实文献与具体段落号。

---

## 能力架构

一条主流水线 + 三条可插拔引擎 + 一个共享输出底座：

```
                         ┌──────────────────────────────────────────┐
  用户输入（技术方案/主题） │            B 查新主干（骨架）              │
        │                │  结构化 → 特征提取 → 排序 → 逐特征对比     │
        ▼                └──────────────────────────────────────────┘
┌───────────────────────┐                    ▲              ▲
│  A 情报检索层（三引擎） │────────────────────┘              │
│  A1 专利引擎           │  ← 原 linkfox-wb-google-tools    │
│  A2 学术引擎           │  ← 原 global-biblio-base-yan     │
│  A3 第三方平台引擎      │  ← 新增：佰腾/黑马 HimmPat 等    │
│     （统一接入层）      │     scripts/patent_platform_adapter.py │
└───────────────────────┘                                  │
                                                           │
                        ┌──────────────────────────────────┴───────┐
                        │  C 法律评述层  ← 原 patent-novelty-check   │
                        │  §102 Anticipation / §103 Obviousness     │
                        │  CN 三步法 / 权利要求草案 / 风险评级        │
                        └──────────────────────────────────────────┘
                                        │
                        ┌───────────────┴──────────────────────────┐
                        │  D 综合评估层  ← 原 patentability-assessment │
                        │  四维评分 + 加权综合 + 申请建议             │
                        └──────────────────────────────────────────┘
                                        │
                        ┌───────────────┴──────────────────────────┐
                        │  E 报告输出层（共享底座）                   │
                        │  scripts/build_docx.py → .docx            │
                        └──────────────────────────────────────────┘
```

**四条路线（按用户目标选择）**：

- **标准查新线**：A1 → B → C（轻评述）→ E ⇒ 输出查新检索报告
- **学术综述线**：A2 → 文献排序/引文追溯 → E ⇒ 输出文献检索报告
- **深度决策线**：A1 → B → C（完整 §102/§103）→ D → E ⇒ 输出可专利性评估报告
- **第三方平台线**：A3（佰腾/黑马等）→ 归一化 `PatentDoc` → 并入 B 层做特征对比 ⇒ 当 Google Patents 覆盖不足或用户指定商业库时启用

---

## 目录结构

```
patent_tool/
├── SKILL.md                                  # 技能主文件（触发词 + 完整工作流）
├── README.md                                 # 本文件
├── LICENSE                                   # MIT 许可
├── requirements.txt                          # 可选 Python 依赖（仅生成 .docx 需要）
├── LISTING.md                                # Agensi.io 免费上架文案
├── examples/                                 # 输入 / 输出示例
│   ├── sample-input.md
│   └── sample-output.md
├── references/                               # 参考文档
│   ├── legal-standards.md                    # 新颖性/创造性评述标准（CN 三步法 + US §102/§103）
│   ├── report-template.md                    # Word 报告的 Markdown 章节模板
│   ├── google-patents-syntax.md              # Google Patents 操作符与检索式构造
│   ├── academic-retrieval-guide.md           # 学术库 API 速查（Semantic Scholar/Crossref/PubMed/arXiv/...）
│   └── third-party-patent-apis.md            # 第三方专利平台接入参考（佰腾/黑马）
└── scripts/                                  # 可执行脚本
    ├── build_docx.py                         # Markdown → .docx 转换器
    ├── patent_platform_adapter.py            # 第三方专利平台统一接入层（A3）
    └── smartlib_example.py                   # SmartLib 开放平台调用示例
```

---

## 安装

### 作为 WorkBuddy 技能安装

1. 将本仓库克隆到用户级 skills 目录：

   ```bash
   git clone https://github.com/DongPoHF/patent_tool.git \
     ~/.workbuddy/skills/patent-novelty-search
   ```

   > 目录名需与 `SKILL.md` 中 `name` 字段一致（`patent-novelty-search`）。

2. 重载 WorkBuddy 或新开会话，技能生效。

### 环境依赖

| 依赖 | 用途 | 是否必需 |
|------|------|----------|
| `python-docx` | 生成 Word 报告（`.docx`） | 生成报告时需要 |
| `SmartLib API Key`（环境变量） | 中文期刊全文下载 | 可选 |
| 佰腾开放平台 `app_key` + `app_secret` | 第三方专利平台检索 | 可选 |
| 黑马 HimmPat 账号 / 企业 API | 黑马专利检索 | 可选 |

安装 `python-docx`：

```bash
python -m pip install -r requirements.txt
```

---

## 使用方法

### 触发方式

- **关键词自动触发**：专利查新、查新检索、新颖性（检索）、创造性、现有技术、对比文件、可专利性评估、专利性分析、prior art search、FTO、自由实施（分析）、专利检索、侵权排查、查论文、找文献、文献综述、查 SCI/EI、第三方专利平台接入（佰腾、黑马 HimmPat）。
- **手动调用**：`/patent-novelty-search` 或 `@skill:patent-novelty-search`。

### 输入形式

| 输入 | 形式 | 必需 | 说明 |
|------|------|------|------|
| 技术方案描述 | 文本（问题 / 手段 / 效果，或一段交底书） | ✅ | 缺失要素可基于手段合理推断，但必须标注「（推断）」 |
| 检索目标类型 | 枚举 | 推荐 | 查新 / FTO 排查 / 专利地形 / 竞品监控 / 学术综述 |
| 对比文件清单 | 文件 / 列表 | 可选 | 若已有 prior-art 清单可直接进入 C/D 层 |
| 法域 | CN / US / EPO | 可选 | 未指明时按技术方案语言与目标市场推断 |
| 时间范围 / 语种 / 文献类型 | 参数 | 可选 | 默认中英双语、近 10 年、全类型 |

### 工作流程

1. **需求判定与分流**：判断「标准查新 / 学术综述 / 深度决策 / 纯 FTO 排查」路线，确定法域与检索策略。
2. **输入结构化（三要素）**：整理为【技术问题】【技术手段】【技术效果】。
3. **技术特征提取**：拆解【技术手段】为可逐条对比的特征列表。
4. **情报检索（三引擎并联）**：Google Patents 优先 + 学术库 + 第三方平台，记录检索式/数据库/命中数/时间戳。
5. **相似度排序**：领域/问题/效果三维各 1/3 打分，选出 D1/D2/D3。
6. **逐特征对比表**：每格标注已公开 / 公知常识 / 未公开 + 证据位置。
7. **新颖性与创造性评述**：单独对比原则（新颖性）+ 结合启示（创造性），给出 X/Y/A 标记与风险评级。
8. **（进阶）四维评分**：`score = 0.35·Novelty + 0.35·Non_obviousness + 0.15·Utility + 0.15·Eligibility`。
9. **生成报告**：按模板写 Markdown → 转 Word。

---

## 第三方专利平台接入

通过统一入口 `scripts/patent_platform_adapter.py` 接入商业专利平台，归一化为统一数据模型，无缝并入查新主干。详见 [`references/third-party-patent-apis.md`](references/third-party-patent-apis.md)。

### 统一入口

```python
from patent_platform_adapter import get_adapter, search_all

# 单平台检索
adapter = get_adapter("baiten", app_key="...", app_secret="...")
result = adapter.search(UnifiedPatentQuery(query="关键词"))

# 多平台并联（单平台失败不中断其余平台）
results = search_all(query, [
    {"name": "baiten", "app_key": "...", "app_secret": "..."},
    {"name": "himmpat", "api_base": "...", "token": "..."},
])
```

### 支持平台

| 平台 | 接入方式 | 说明 |
|------|----------|------|
| **佰腾**（open.baiten.cn） | 开放 REST API（APP_KEY + APP_SECRET 签名鉴权） | 真实 HTTP 直连检索 |
| **黑马 HimmPat**（himmpat.com） | 检索式映射 + 浏览器自动化入口 | 无公开 REST API，兼容国知局审查员指令检索 |

### 归一化模型

- `UnifiedPatentQuery`：统一查询参数
- `PatentDoc`：统一专利文献结构（标题/摘要/申请人/发明人/公开号/申请日/公开日/IPC/法律状态）
- `UnifiedPatentResult`：统一返回结构（`total` + `documents`）

### 异常处理

内置异常体系：`ConfigError`（配置缺失）/ `AuthError`（鉴权失败）/ `RateLimitError`（限流）/ `NetworkError`（网络）/ `ParseError`（解析失败）/ `AdapterNotConfigured`（未配置），支持指数退避重试。

---

## 输出报告

**主产物**：`<技术方案名称>_专利查新检索报告.docx`

报告必备章节：

1. 封面（方案名称、委托信息、检索日期、检索人、报告编号）
2. 技术方案（三要素 + 技术特征列表）
3. 检索策略（检索式、数据库、命中数量记录、时间戳）
4. 对比文件清单（公开号、标题、申请人、IPC 分类、相似度评分、X/Y/A 标记）
5. 特征对比表（逐特征 × D1/D2/D3 + 证据位置 + 标注）
6. 新颖性与创造性评述
7. （可选）四维专利性评分与申请建议
8. 结论与建议（风险评级高/中/低 + 权利要求布局建议）
9. 检索声明与局限性说明

生成 Word：

```bash
python scripts/build_docx.py 报告.md 输出报告.docx
```

---

## 示例

- [`examples/sample-input.md`](examples/sample-input.md)：可直接复制的用户输入（查新 + FTO + Word 报告）。
- [`examples/sample-output.md`](examples/sample-output.md)：期望的报告章节、表格字段与特征对比表示例。

---

## Agensi 免费版

本技能已在 Agensi.io **免费上架**，方便专利从业者在不使用 GitHub 的情况下发现与使用：

- Agensi 页面：上架后填入（GitHub 版本始终免费，两者内容一致）。
- 上架文案与触发词见 [`LISTING.md`](LISTING.md)。
- 如需商业专利库适配、定制报告模板等增量能力，请单独说明；不要在本仓库放置任何密钥或付费墙内容。

---

## 边界与免责声明

1. **检索覆盖有限**：免费库不能保证全文下载，中文期刊全文仅 SmartLib 付费路径可下。
2. **法律状态以官方注册簿为准**：Google Patents 不提供准确失效日期，侵权/FTO 判断须查各国官方登记。
3. **单篇 vs 同族**：同一发明常有多国同族，做侵权/许可分析时须按专利族判断。
4. **法域口径不可混用**：CN 三步法与 US §102/§103 评价体系不同，报告必须显式标注所用标准。
5. **结论非法律意见**：重大申请 / 侵权决策须咨询专利代理师。
6. **禁止臆造**：不得编造邮箱、不得凭空推断对比文件公开内容、不得虚构未检索到的文献。

> ⚠️ 本工具输出仅供研究与初步评估参考，不构成法律意见。正式申请与侵权决策请咨询持证专利代理师，并以各国官方专利局（USPTO / CNIPA / EPO）的最终审查结果为准。

---

## License

[MIT](LICENSE)
