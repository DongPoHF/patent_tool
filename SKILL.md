---
name: patent-novelty-search
display_name: 专利查新
description: "Use when the user asks for patent novelty search, prior art search, patentability assessment, FTO freedom-to-operate checks, patent claim charts, or a formal patent search report in Word/.docx. 中文触发：专利查新、现有技术检索、新颖性/创造性评述、可专利性评估、FTO 排查、对比文件、文献综述。整合 Google Patents 与 Semantic Scholar/Crossref/PubMed/arXiv/CNKI 双引擎检索，中国三步法与美国 35 U.S.C. §102/§103 法律评述，USPTO 四维评分，并输出 .docx 报告。不做专利申请撰写、权利要求代写或审查意见答复。"
agent_created: true
version: 1.1.0
---

# 专利查新（Patent Novelty Search · 专利与学术情报检索分析）

> **账号与凭据声明（Accounts & access）**：本技能的**核心流程完全不需要任何账号、订阅或 API Key**。
> 全球专利检索走 Google Patents / Espacenet / USPTO / CNIPA / WIPO 等**公开数据库**，学术检索走
> Semantic Scholar / Crossref / PubMed / arXiv 等**公开接口**。
> 文中出现的 `佰腾 / Baiten`、`黑马 / HimmPat`、`Vipslib`、`SmartLib` 均为**可选（optional）商业库适配器**，
> 仅作为参考示例代码随包提供，供**已有自有授权凭据**的用户按需启用；缺少它们不影响查新、评述、评分与
> Word 报告输出，也**不会要求用户登录任何账号**。唯一的运行依赖是生成 `.docx` 时需要的 `python-docx`。

> 本技能由 5 个既有技能（`patent-novelty-search` / `patent-novelty-check` / `patentability-assessment` /
> `linkfox-wb-google-tools` / `global-biblio-base-yan`）蒸馏整合而成，形成「检索 → 查新 → 法律评述 → 综合评分 → 报告」的
> 端到端闭环。原技能能力不再各自为政，而是作为**四个能力层**被统一调度。

---

## 一、核心定位与功能范围

**一句话定位**：从一段技术方案（或一个研究主题）出发，检索全球专利与学术文献，完成新颖性 / 创造性评述与可专利性判断，并输出一份专业的 Word 分析报告。

### 1.1 做什么（Scope · In）

| 能力层 | 覆盖任务 |
|--------|----------|
| **A 情报检索层** | ①全球专利检索（Google Patents，支持关键词 + 发明人 + 受让人 + 国家 + 日期 + 法律状态 + CPC/IPC 多维筛选）；②学术文献检索（论文/期刊/会议/学位论文/标准/专利元数据，中英双语）；③**第三方专利平台检索**（佰腾开放 API、黑马 HimmPat 等，统一入口 `scripts/patent_platform_adapter.py`，详见 `references/third-party-patent-apis.md`） |
| **B 查新主干层** | 技术方案三要素结构化、技术特征拆解、对比文件检索、相似度排序（领域/问题/效果三维度）、逐特征对比表 |
| **C 法律评述层** | 新颖性（单独对比原则）、创造性（中国三步法 / 美国 §103 Graham 因素）、X/Y/A 对比文件标记、权利要求草案、Anticipation 表、Obviousness 组合矩阵 |
| **D 综合评估层** | USPTO 四维评分（§102 新颖性 / §103 非显而易见性 / §101 实用性 / §101 适格性）、加权综合分、PROCEED/REFINE/REEVALUATE/RECONSIDER 申请建议、风险评级 |
| **E 报告输出层** | Markdown 报告 → `.docx`（宋体正文 / 黑体标题 / 带边框表格 / 封面页） |

### 1.2 不做什么（Scope · Out · 诚实边界）

- **不撰写专利申请文件**（说明书全文、正式权利要求书）→ 转 `patent-writer-101` 等撰写类技能。
- **不代写审查意见答复**（Office Action Response）→ 转 `patent-oa` 类技能。
- **不绕过付费墙、不做账号登录/支付/API 二次上报**：专利检索仅走 Google Patents 公开页面；学术全文仅在用户提供合法 API Key（如 SmartLib）时下载。
- **输出不等同于法律意见**：结论以官方注册簿（USPTO/CNIPA/EPO）与专利局最终审查为准。
- **不虚构对比文件内容**：所有「已公开/未公开」结论必须锚定检索到的真实文献与具体段落号。

---

### 1.3 触发方式

- **关键词自动触发**：专利查新、查新检索、新颖性（检索）、创造性、现有技术、对比文件、可专利性评估、专利性分析、prior art search、FTO、自由实施（分析）、专利检索、侵权排查、查论文、找文献、文献综述、查 SCI/EI；**第三方专利平台接入（佰腾、黑马 HimmPat、patent platform API、对接专利接口、商业专利库检索）**。
- **意图触发**：用户要求输出「专利检索分析报告 / 特征对比表 / 检索策略记录 / 可专利性评分 / 申请建议」。
- **手动调用**：`/patent-novelty-search` 或 `@skill:patent-novelty-search`。
- **不触发（转其他技能）**：专利申请撰写与权利要求代写 → `patent-writer-101` / `patent-101`；审查意见答复 → `patent-oa`；纯主题知识问答 → 直接回答；引文真伪核查 → 引用核查工具。

> **外部技能说明**：上面提到的 `patent-writer-101` / `patent-101` / `patent-oa` / `agent-browser` 仅为可选的手工衔接建议，**不是本技能的运行时依赖**。缺少它们不影响查新检索、评述、评分与 Word 报告输出。

### 1.4 快速开始（Quick start）

**环境要求**

| 项 | 要求 |
|---|---|
| Agent | 任意支持 `SKILL.md` 的 agent（Claude Code、Cursor、Copilot、WorkBuddy 等） |
| 账号 / API Key | **不需要**。核心流程只用公开数据源，零登录、零密钥 |
| Python | 3.9+（仅生成 `.docx` 时需要） |
| 可选依赖 | `python-docx`（`python -m pip install -r requirements.txt`） |
| 网络 | 公开专利/学术库需联网；可选商业库适配器（Baiten/HimmPat/Vipslib）仅当用户主动要求且自备授权凭据时启用，**非必需** |

**最小示例**

输入（可直接复制）：

```
对「一种基于注意力机制的多模态医学图像分割方法」做查新检索，
法域 CN + US，输出含特征对比表和可专利性评分的 Word 报告。
```

预期产出：`基于注意力机制的多模态医学图像分割方法_专利查新检索报告.docx`，章节结构与 `references/report-template.md` 一致。完整示例见 `examples/sample-input.md` 与 `examples/sample-output.md`。

## 二、输入形式（Inputs）

| 输入 | 形式 | 必需 | 说明 |
|------|------|------|------|
| 技术方案描述 | 文本（问题 / 手段 / 效果，或一段交底书） | ✅ | 缺失要素可基于手段合理推断，但必须标注「（推断）」 |
| 检索目标类型 | 枚举 | 推荐 | 查新 / FTO 排查 / 专利地形 / 竞品监控 / 学术综述 |
| 对比文件清单 | 文件 / 列表 | 可选 | 若已有 prior-art 清单可直接进入 C/D 层 |
| 法域 | CN / US / EPO | 可选 | 未指明时按技术方案语言与目标市场推断 |
| 时间范围 / 语种 / 文献类型 | 参数 | 可选 | 默认中英双语、近 10 年、全类型 |
| 邮箱 | 文本 | 学术检索时 | 仅 SmartLib 付费路径需要；**禁止臆造邮箱** |
| SmartLib API Key | 环境变量 | 可选 | 提供时启用中文期刊全文下载 |

---

## 三、输出形式（Outputs）

**主产物**：`<技术方案名称>_专利查新检索报告.docx`（由 `scripts/build_docx.py` 从 Markdown 转换）。

**报告必备章节**（缺一不可，模板见 `references/report-template.md`）：

1. 封面（方案名称、委托信息、检索日期、检索人、报告编号）
2. 技术方案（三要素 + 技术特征列表）
3. 检索策略（检索式、数据库、命中数量记录、时间戳）
4. 对比文件清单（公开号、标题、申请人、IPC 分类、相似度评分、X/Y/A 标记）
5. 特征对比表（逐特征 × D1/D2/D3 + 证据位置 + 标注）
6. 新颖性与创造性评述
7. **（可选）** 四维专利性评分与申请建议（采用 USPTO 框架时输出）
8. 结论与建议（风险评级高/中/低 + 权利要求布局建议）
9. 检索声明与局限性说明

**辅助产物**：检索过程记录（检索式 / 命中数 / 数据库 / 时间戳）、关键词扩展过程、结构化的权利要求要素清单。

---

## 四、能力架构：整合后各原有能力的组织关系

**一条主流水线 + 两条可插拔引擎 + 一个共享输出底座**：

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
                        │  references/report-template.md            │
                        │  references/legal-standards.md            │
                        │  scripts/build_docx.py → .docx            │
                        └──────────────────────────────────────────┘
```



**四条路线（按用户目标选择）**：

- **标准查新线**：A1 → B → C（轻评述）→ E  ⇒ 输出查新检索报告
- **学术综述线**：A2 → 文献排序/引文追溯 → E  ⇒ 输出文献检索报告
- **深度决策线**：A1 → B → C（完整 §102/§103）→ D → E  ⇒ 输出可专利性评估报告
- **第三方平台线**：A3（佰腾/黑马等）→ 归一化 `PatentDoc` → 并入 B 层做特征对比 ⇒ 当 Google Patents 覆盖不足或用户指定商业库时启用

---

## 五、工作流程（Agentic Protocol）

**核心原则：不凭感觉下结论。所有「已公开 / 未公开 / 公知常识」判断必须以检索到的真实文献及其具体段落为证据。**

### Step 0 · 需求判定与分流
判断属于「标准查新 / 学术综述 / 深度决策 / 纯 FTO 排查」哪一条路线，确定法域与检索策略（宽 / 窄 / 平衡，默认平衡）。

### Step 1 · 输入结构化（三要素）
把技术方案整理为【技术问题】【技术手段】【技术效果】三段完整文字，信息不全者基于手段合理推断并标注「（推断）」。

### Step 2 · 技术特征提取
将【技术手段】拆为特征列表：第 1 条为技术主题；粒度适中；每条独立可对比；按出现顺序排列。特征必须完全来源于技术手段，不得引入原文没有的内容。

### Step 3 · 情报检索（三引擎并联，见 A 层）
- **A1 专利引擎**：优先 Google Patents（`https://patents.google.com/?q=…`），检索式构造见 `references/google-patents-syntax.md`；不可达时依次回退 Espacenet / USPTO / CNIPA / WIPO Patentscope。目标：收集 ≥30-50 条相关记录。
- **A2 学术引擎**：Semantic Scholar / Crossref / PubMed / arXiv / CNKI（SmartLib API Key 存在时升级），数据源与 API 见 `references/academic-retrieval-guide.md`；SmartLib 的完整可运行调用示例见 `scripts/smartlib_example.py`（无 Key 时自动 dry-run，可先验证链路）。
- **A3 第三方专利平台引擎（可选 / optional，核心流程不依赖）**：仅当用户明确要求接入佰腾 / 黑马 HimmPat 等商业专利库，且**用户自行提供已授权凭据**时才启用。默认查新流程**完全跳过本引擎**，只用 A1/A2 公开数据源即可完成检索。统一入口见 `scripts/patent_platform_adapter.py`，请求方式/参数映射/返回解析/异常处理细节见 `references/third-party-patent-apis.md`：
  - 佰腾（open.baiten.cn）：开放 REST API，提供 `app_key`+`app_secret` 后 `BaitenAdapter.search()` 直连检索。
  - 黑马 HimmPat（himmpat.com）：无公开 REST API；`HimmPatAdapter.search()` 先翻译指令检索式，未配置企业 API 时返回 `BrowserPlan`，交由 `agent-browser` 在已登录会话中执行（粘贴检索式 → 翻页采集）。
  - 多平台并联：`search_all(query, [{"name":"baiten",...}, {"name":"himmpat"}])`，单平台失败不中断其余平台。
- 记录每次检索的**检索式、数据库、命中数量、时间戳**。

### Step 4 · 相似度排序
按【领域相似度 / 问题相似度 / 效果相似度】三维各占 1/3 打分（0-100），综合排序，选出最接近的 **D1 / D2 / D3**。

### Step 5 · 逐特征对比表
将特征列表与 D1/D2/D3 逐一比对，每格标注 **已公开 / 公知常识 / 未公开**，已公开与公知常识须给出证据位置（段落号 / 附图标记 / 标准或教科书依据）。

### Step 6 · 新颖性与创造性评述（C 层）
- **新颖性**：单独对比原则——某篇对比文件单独公开全部特征 → 不具新颖性（X 类）。
- **创造性**：两篇及以上结合可覆盖全部特征且存在结合启示 → 不具创造性（Y 类）；结合启示的典型情形与辅助判断因素见 `references/legal-standards.md`。
- 给出 D1/D2/D3 的 X/Y/A 标记与理由、高/中/低风险评级。

### Step 7 · （进阶）法律细节与四维评分（C+ / D 层）
- 需要权利要求草案 / Anticipation 表 / Obviousness 组合矩阵时，执行 C 层的完整法律分析（含多文件组合结合测试）。
- 需要「是否值得申请」的整体判断时，执行 D 层四维评分：
  `score = 0.35·Novelty + 0.35·Non_obviousness + 0.15·Utility + 0.15·Eligibility`
  → PROCEED / REFINE / REEVALUATE / RECONSIDER。

### Step 8 · 生成结构化报告（E 层）
1. 按 `references/report-template.md` 撰写完整 Markdown 报告（含全部表格）。
2. 转为 Word：

```bash
# 在本技能根目录执行（SKILL.md 所在目录）
python -m pip install python-docx        # 或：python -m pip install -r requirements.txt
python scripts/build_docx.py 报告.md 输出报告.docx
```

若当前工作目录不是技能根目录，把 `scripts/build_docx.py` 换成实际路径即可。脚本只读写命令行给出的两个文件，不修改系统配置、不安装依赖、不发起网络请求。转换失败时回退为按 `references/report-template.md` 的章节逐段手写 `.docx`。

---

## 六、跨技能衔接

- **上游**：用户给出技术方案或研究主题即可启动；若已有对比文件清单，可跳过 A1/B 直接进入 C/D。
- **下游**：
  - 需要撰写专利文本 → 转 `patent-writer-101` / `patent-101`。
  - 需要答复审查意见 → 转 `patent-oa` 类技能。
  - 需要引文核查 → 转引用核查工具。
- **互补**：本技能负责「检索 + 查新 + 评述 + 评估」，撰写与代理类工作由撰写类技能承担。

---

## 七、诚实边界与局限

1. **检索覆盖有限**：免费库不能保证全文下载，中文期刊全文仅 SmartLib 付费路径可下；检索范围受策略、数据库覆盖与语言限制。
2. **法律状态以官方注册簿为准**：Google Patents 不提供准确失效日期，侵权/FTO 判断须查各国官方登记。
3. **单篇 vs 同族**：同一发明常有多国同族，做侵权/许可分析时须按专利族判断，不能只看一篇公开号。
4. **法域口径不可混用**：CN 三步法与 US §102/§103 的评价体系不同，报告必须显式标注所用标准。
5. **结论非法律意见**：重大申请 / 侵权决策须咨询专利代理师；跨模型复审出现分歧时须人工介入，不可自动采纳单一模型。
6. **禁止臆造**：不得编造邮箱、不得凭空推断对比文件公开内容、不得虚构未检索到的文献。

---

## 八、参考文件索引

| 文件 | 用途 |
|------|------|
| `references/legal-standards.md` | 新颖性/创造性评述标准：中国《专利法》三步法 + 美国 §102/§103 + 四维要件 + X/Y/A 标记 + 免责声明模板 |
| `references/report-template.md` | Word 报告的 Markdown 章节模板（含可选四维评分节） |
| `references/google-patents-syntax.md` | Google Patents 操作符、URL 构造、著录字段、同族归并、场景检索模板 |
| `references/academic-retrieval-guide.md` | 学术库 API 速查（Semantic Scholar/Crossref/PubMed/arXiv/Unpaywall/SmartLib）+ 同义词扩展 + 引用规范 |
| `scripts/build_docx.py` | 唯一的 Markdown → .docx 转换器（合并自原 5 份重复脚本） |
| `scripts/smartlib_example.py` | SmartLib 开放平台调用示例：初始化配置 + 核心接口（consume/search/detail/download/quota/citations/expand）+ 最小可运行示例；无 Key 时自动 dry-run |
| `scripts/patent_platform_adapter.py` | **第三方专利平台统一接入层（A3）**：`UnifiedPatentQuery`/`PatentDoc`/`UnifiedPatentResult` 归一化模型 + `BaitenAdapter`(佰腾开放API) / `HimmPatAdapter`(黑马指令检索式+浏览器计划) + 异常体系 + `search_all` 多平台并联 |
| `references/third-party-patent-apis.md` | 第三方专利平台接入参考：平台形态概览、统一入口架构、佰腾(请求方式/签名/参数映射/返回解析/异常)、黑马(访问方式/检索式映射/返回解析/异常)、通用异常分类与重试策略 |
| `examples/sample-input.md` | 最小可复现的用户输入示例（查新 + FTO + Word 报告） |
| `examples/sample-output.md` | 对应的期望报告结构与表格字段示例 |
| `requirements.txt` | 可选 Python 依赖清单（仅生成 `.docx` 需要） |
| `LISTING.md` | Agensi.io 免费上架文案与触发词（供上架时复制） |

---

## 九、整合来源

- `patent-novelty-search` / `chaxin_skill`（主干流程、报告模板、法律标准）
- `patent-novelty-check`（美国 §102/§103 法律细节、权利要求草案、Anticipation/Obviousness 框架）
- `patentability-assessment`（USPTO 四维评分与申请建议）
- `linkfox-wb-google-tools`（Google Patents 检索引擎）
- `global-biblio-base-yan`（学术文献检索引擎）

