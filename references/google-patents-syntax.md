# Google Patents 高级检索语法与著录数据规范

本文件为 `linkfox-wb-google-tools` 技能提供检索式构造、著录字段解析、同族专利归并等参考。

## 一、Google Patents 高级检索操作符

| 字段 | 操作符 | 示例 | 说明 |
|------|--------|------|------|
| 任意文本 | （裸关键词） | `battery thermal` | 全字段搜索 |
| 短语精确 | `"..."` | `"solid-state battery"` | 完整短语匹配 |
| 标题 | `TI=` | `TI:=lithium battery` | 限定标题字段 |
| 摘要 | `AB=` | `AB:=thermal runaway` | 限定摘要字段 |
| 权利要求 | `CL=` | `CL:=lithium metal` | 限定权利要求字段 |
| 受让人 | `ASSIGNEE=` | `ASSIGNEE:=Samsung` | 当前受让人 |
| 原受让人 | `ORIGINAL-ASSIGNEE=` | 同上 | 申请时受让人 |
| 发明人 | `INVENTOR=` | `INVENTOR:=Goodenough` | 发明人姓名 |
| 国家 | `COUNTRY=` | `COUNTRY:=US` | US/CN/EP/JP/KR/DE/... |
| 申请日期 | `BEFORE=` / `AFTER=` | `AFTER:=20230101` | YYYYMMDD 格式 |
| 公开日期 | `BEFORE-PUBLICATION=` / `AFTER-PUBLICATION=` | 同上 | 公开公告日 |
| 授权日期 | `BEFORE-GRANT=` / `AFTER-GRANT=` | 同上 | 授权日 |
| 专利类型 | `TYPE=` | `TYPE:=PATENT` | PATENT / DESIGN / ... |
| 法律状态 | `STATUS=` | `STATUS:=GRANT` | GRANT（授权）/ PENDING（申请中）/ EXPIRED / WITHDRAWN |
| CPC 分类 | `CPC=` | `CPC:=H01M10/0525` | CPC 分类号 |
| IPC 分类 | `IPC=` | `IPC:=H01M` | IPC 分类号 |
| 文献类型 | `DID=` | `DID:=patent/CN123456789A` | 已知公开号时反查 |

## 二、URL 构造

基础 URL：
```
https://patents.google.com/?q={检索式（URL 编码）}&oq={同}&page={0-based}&sort={new|old|relevance}
```

例（搜 Samsung 关于电池热管理的美国授权专利，按新到旧）：

```
https://patents.google.com/?q=battery+thermal+management+ASSIGNEE%3A%3DSamsung+COUNTRY%3A%3DUS+STATUS%3A%3DGRANT&oq=battery+thermal+management+ASSIGNEE%3A%3DSamsung+COUNTRY%3A%3DUS+STATUS%3A%3DGRANT&sort=new
```

## 三、单篇详情 URL

```
https://patents.google.com/patent/{公开号}/{语言代码}
```

例：
- 美国：`https://patents.google.com/patent/US11234567B2/en`
- 中国：`https://patents.google.com/patent/CN123456789A/zh`
- 欧洲：`https://patents.google.com/patent/EP1234567A1/en`

公开号格式规范：
- 包含国家代码（2 字母）
- + 数字（6-13 位）
- + 字母种类代码：A1（申请公开）/ B（授权）/ A2（再公开）/ B2（再授权）/ U（实用新型）/ S（外观设计）/ 等

正则校验：
```
^[A-Z]{2}\d{6,13}[A-Z][0-9]?$
```

## 四、著录字段

Google Patents 单篇页面通常包含：

| 字段 | HTML 选择器特征 | 数据用途 |
|------|------------------|----------|
| 标题 | `h1#title` | 必录 |
| 公开号 | `dd[data-proto="OPEN_PATENT_ID"]` 附近 | 必录，著录主键 |
| 申请号 | `dd[itemprop="applicationNumber"]` | 必录 |
| 申请日 | `time[itemprop="filingDate"]` | 必录 |
| 公开日 | `time[itemprop="publicationDate"]` | 必录 |
| 授权日 | `time[itemprop="grantDate"]` | 授权专利录 |
| 发明人 | `dd[itemprop="inventor"]` | 必录 |
| 受让人（当前） | `dd[itemprop="assigneeCurrent"]` | 必录 |
| 受让人（原申请） | `dd[itemprop="assigneeOriginal"]` | 推荐 |
| 优先权日 | `time[itemprop="priorityDate"]` | 涉及优先权时录 |
| IPC 分类 | `a[itemprop="Code"]` | 必录 |
| CPC 分类 | `a[itemprop="cpc"]` | 必录 |
| 法律状态 | 状态栏（Granted/Pending/...） | 必录 |
| 同族专利 | 页面右侧"Also published as"区 | 必录 |
| 引用专利 | "Cited by" 列表 | 必录 |
| 引用文献 | "Non-patent citations" 列表 | 可选 |
| 摘要 | `[itemprop="abstract"]` | 必录 |
| 权利要求 | "Claims" tab | FTO/分析时必录 |
| PDF 链接 | "Download PDF" 按钮 | 必录 |
| 全文机器翻译 | 顶部"Translate"按钮 | 中外文互译 |

## 五、同族专利归并

**专利族**（Patent Family）：同一发明在多个国家/地区申请形成的关联集合。

**简单同族**（Simple Family）：共享同一优先权。
**扩展同族**（Extended / INPADOC Family）：通过优先权链直接或间接关联。

**Google Patents 提供的同族**：
- 页面右侧 "Also published as" 区列出该公开号的其他语种/地区公开号
- 通过对比各同族的优先权日，识别基础申请

**归并方法**：
1. 以任一公开号检索
2. 收集所有 "Also published as" 同族
3. 对每个同族查其优先权日；最早优先权为基础申请
4. 同族按国家/状态分类（授权/申请中/撤回）

**FTO/侵权分析**：
- 侵权判断时必须看**同族**而非单篇；同一发明的不同国家同族都需评估
- 失效专利不构成侵权风险；需查各国年费缴纳状态（Google Patents 不提供准确失效日期，需查官方注册簿）

## 六、检索式构造场景模板

### 1. FTO 排查（产品上市前）

```sql
(产品核心功能关键词 OR "产品技术别名") 
  AND STATUS:=GRANT
  AND (COUNTRY:=US OR COUNTRY:=CN OR COUNTRY:=EP)
  AND AFTER:=20200101
```

### 2. 先检索（研发前）

```sql
AB:=(核心技术问题) OR TI:=(核心技术词 OR 同义词)
sort:relevance
```

### 3. 专利地形分析

```sql
TI:=(技术领域) OR AB:=(技术领域)
  AND AFTER:=20200101
sort:relevance, limit 100
```

### 4. 竞品监控

```sql
ASSIGNEE:="Competitor Name"
sort:new
```

### 5. 失效专利排查（用于自由使用）

```sql
(关键词) AND STATUS:=EXPIRED AND BEFORE-GRANT:=20000101
```

### 6. 发明人作品集

```sql
INVENTOR:="John Smith" sort:new
```

### 7. 单一公司技术焦点（用于收购/投资分析）

```sql
ASSIGNEE:="Target Company" AND CPC:="H01M"
```

### 8. 标准化专利（必要专利 / SEP）

```sql
(关键词) AND TYPE:=PATENT AND STATUS:=GRANT AND (受让人含标准制定组织)
```

## 七、结果排序选项

| 参数 | 效果 |
|------|------|
| `sort=new` | 公开日期最新优先 |
| `sort=old` | 公开日期最旧优先 |
| `sort=relevance` | 相关性优先（默认） |
| `num=10/30/50/100` | 单页返回数量（默认 10） |

## 八、合规与限制

- **仅访问公开页面**：本技能**不**调用任何登录接口、API key、付费接口、支付渠道、反馈接口、用户行为上报接口。
- **不可绕墙**：不绕过 Google Patents 自身的 robots/限流策略；批量分页时合理节奏。
- **FTO 局限性**：本技能仅为初步排查，不构成正式法律意见；最终 FTO 由专利代理人完成。
- **数据准确性**：以 Google Patents 页面为准；法律状态最终以官方注册簿为准。
- **同族归并**：侵权分析时按专利族判断；不可仅看一篇公开号。