---
name: citrus-crack-literature-review
description: Build an evidence-traced, bilingual literature review workspace for citrus fruit cracking under precision water and fertilizer regulation. Use for 甘平、阳光1号橘柚、柑橘裂果、水肥一体化、果皮生理、盆栽试验、Box-Behnken 响应面、开题报告、学位论文绪论、论文引言或讨论及 GB/T 7714 题录整理。
metadata:
  domain: "citrus-agronomy"
  output-language: "zh-CN"
---

# 柑橘裂果精准水肥文献调研

把文献检索转化为可核验、可比较、可写作的研究证据。默认服务课题：

> 基于水肥精准调控降低甘平和阳光1号橘柚裂果率研究

## 适用边界

适用于柑橘裂果机理、水分管理、矿质营养与水肥一体化、果皮结构和生理、盆栽试验、Box-Behnken 响应面优化、开题报告、学位论文绪论、小论文引言/讨论、参考文献规范化。

不用于只做“关键词搜索并罗列标题”。若用户仅要求查文献，也应至少记录检索式、来源、筛选标准、证据强度和原文定位。

## 任务总入口

本 skill 的所有任务都从这里进入；用户无需分别查找模板或规范。

| 用户任务或产物 | 包内执行入口 |
|---|---|
| 中英文检索式、数据库检索与检索日志 | [检索规范](references/search_and_screening.md) → `assets/search_log.csv` |
| 文献库分类、主库与去重 | [库结构规范](references/library_schema.md) → `assets/literature_library.csv` |
| 筛选、泛读、精读与标准化阅读笔记 | [证据加工规范](references/evidence_and_gaps.md) → `assets/reading_records.csv`、`assets/notes/reading_note_template.md` |
| 横向对比与 Research-Gap 成文 | [证据加工规范](references/evidence_and_gaps.md) → `assets/research_gap_matrix.csv`、`assets/research_gap_report.md` |
| 盆栽水肥、果皮生理和 Box-Behnken 方案校验 | [方法学校验规范](references/methods_validation.md) → `assets/method_evidence.csv`、`assets/method_validation_notes.md` |
| 已发表文献水肥参数对比表 | [方法学校验规范](references/methods_validation.md) → `assets/water_fertilizer_parameters.csv` |
| 学位论文绪论、开题和小论文引言/讨论素材 | [写作规范](references/writing_and_citations.md) → `assets/introduction_materials.md`、`assets/discussion_bank.md` |
| 全周期文献追踪 | [检索与追踪规范](references/search_and_screening.md) → `assets/literature_tracking_plan.md` |
| GB/T 7714 题录库、核验与导出 | [写作与题录规范](references/writing_and_citations.md) → `assets/reference_library.csv`、`scripts/audit_review_workspace.py`、`scripts/render_references.py` |

可视化任务入口见 [assets/skill-workbench.html](assets/skill-workbench.html)。

第一轮已执行成果（2026-12-14）见 [assets/rounds/2026-12-14/search_round.md](assets/rounds/2026-12-14/search_round.md)，其中包含中英文检索式、实际命中与去重、筛选结果和下一轮引文追踪任务；脱机结构化底账同目录保存。

## 证据底线

1. 不生成不存在的作者、题名、期刊、年份、DOI、页码或试验数据。只有元数据记录、尚未读全文的文献不得进入结果论证。
2. 区分三类陈述：原文直接结果、作者解释、本次综合推断。推断必须写明“本研究综合认为”或“可能”。
3. 所有数值保留原单位、统计量、样本量或重复数和原文表/图/页定位。需要换算时另列推导值，不能覆盖原值。
4. 文献“未报告”就写“未报告”。不得为完成水肥参数表而反向计算、猜测或补造缺失参数。
5. 品种结论必须检查品种、砧木、树龄、产区、设施/露地及试验尺度。甘平、阳光1号橘柚与其他柑橘品种之间的外推必须标明不确定性。
6. 不把盆栽结果直接等同于田间结论。至少检查根域限制、环境缓冲、排水/淋洗、负载量和管理差异。
7. “首次”“尚无研究”“研究空白”只能写成本次检索范围内的证据受限表述，并列出已查数据库、检索日期和反向/引文追踪结果。
8. 题录默认遵循现行 GB/T 7714-2025；若学校或期刊明确要求 GB/T 7714-2015，则保留双版本字段并按其模板导出。无法核验的题录标记 `pending`，不得作为最终引文。

## 首次执行

先检查工作区内的研究方案、试验设计、数据字典、已有文献库和学校格式要求。能从文件确认的内容直接使用；只有会实质改变研究问题或交付物的信息缺失时才提问。

新建课题工作区：

```text
python <skill-dir>/scripts/init_review_workspace.py "<目标目录>"
```

脚本会创建分类目录和标准 CSV/Markdown 模板。不得再次初始化已有目录；确需补模板时先核对现有文件，逐项补充，禁止覆盖用户记录。

随后依次读取并按需执行：

| 当前任务 | 必须读取 |
|---|---|
| 设计检索式、建库、筛选、全周期追踪 | [references/search_and_screening.md](references/search_and_screening.md) |
| 泛读/精读、证据分级、缺口推导 | [references/evidence_and_gaps.md](references/evidence_and_gaps.md) |
| 盆栽水肥、果皮生理、Box-Behnken 校验 | [references/methods_validation.md](references/methods_validation.md) |
| 绪论、引言、讨论、GB/T 7714 题录 | [references/writing_and_citations.md](references/writing_and_citations.md) |
| 文献库字段、分类和文件结构 | [references/library_schema.md](references/library_schema.md) |

## 标准工作流

### 1. 界定综述问题

把课题拆成至少四个可回答问题：

- 柑橘裂果的发生类型、时期、品种差异和关键果皮表型是什么？
- 水分状态、灌溉制度和水肥供应如何影响裂果及果皮生理？
- 氮、钾、钙、硼及其平衡在何种剂量、时期和水分条件下产生作用？
- 哪些盆栽/设施试验设计和响应面方法足以支持变量筛选与后续田间验证？

在 `00_admin/project_brief.md` 中写明对象、干预、对照、结局、时间窗、研究类型和排除边界。

### 2. 检索并留痕

分别执行核心交叉检索、机理检索、方法检索和品种/灰色文献检索。记录数据库、完整检索式、字段、限定条件、日期、命中数和导出文件名。

优先覆盖中文数据库、国际农业/园艺数据库、引文数据库和学位论文库；再用种子文献做前向/后向引文追踪。数据库清单、可直接改写的中英文检索式和追踪方案见检索规范。

### 3. 去重与筛选

按 DOI、题名+年份、作者+题名去重。先题名/摘要筛选，再全文核验。每条排除记录写明原因码；关键争议文献、目标品种文献和方法学文献不得仅凭摘要纳入精读。

维护 `02_screening/screening_log.csv`，并最终形成可复核的 PRISMA 计数，而不是只交一个文献列表。

### 4. 分类与深加工

按 `T1-T8` 专题聚类，同时在记录中保存交叉标签。采用“元数据—摘要筛选—全文泛读—关键章节精读—方法学评价”的分级阅读，不把所有文献都按同一深度处理。

精读后必须产出：

- 标准化单篇阅读笔记；
- 可筛选的结构化记录；
- 结果/方法/适用边界三段式摘要；
- 与研究问题对应的证据标签和可信度。

### 5. 横向比较并推导缺口

先做证据矩阵，再做缺口判断：比较不同水分阈值、肥料剂量与配比、品种、试验尺度、测量时点和统计模型。寻找矛盾、边界缺口、机制链断点、尺度缺口和方法缺口。

缺口陈述必须包含“已知—冲突/不足—边界—后果—可检验问题—假设—新颖性—验证路径”。禁止用“某主题文献很少”代替缺口论证。

### 6. 校验现有试验方案

把用户方案与已发表方法逐项对照，直接输出“保留、修改、补充验证、不可判断”四类结论。重点核查：

- 盆栽水肥一体化系统的水量平衡、施肥均匀性、根域限制和监测频率；
- 果皮力学、结构、水分、细胞壁、矿质元素等指标是否与裂果机制假设对应；
- 生物重复与技术重复的界定，破坏性取样和混样是否正确；
- Box-Behnken 因素能否独立调节、水平是否有依据、中心点/随机化/区组/模型诊断/验证试验是否完整；
- 两个品种应如何区组或分别建模，是否存在把品种误当连续因素的错误。

没有原始方案参数时给出条件化检查表，不能虚构“当前方案合理”的结论。

### 7. 提取水肥参数

从原文表格、图、正文和方法中提取水、氮、磷、钾、钙、镁、硼、施用方式、时期、持续时间、重复数和结局。保留原单位；标准化值放入单独字段并附推导说明。

比较表同时记录裂果定义、测定时期、果皮指标、产量品质和效应方向。不得只截取支持预设结论的数值。

### 8. 转化为可写作材料

按“段落任务—主张—证据—反证—限定条件—待验证点”组织开题和绪论素材。所有句子使用可追踪的 `{{REF:记录ID}}` 标记，直到导出前再替换为顺序编号。

绪论半成品不等于拼接摘要。每一段必须服务于一个论证动作：背景、机制、调控证据、矛盾、方法依据、缺口或研究目标。

### 9. 题录与质量审计

在 `08_references/reference_library.csv` 保留原始元数据和两种 GB/T 7714 版本字段。最终引用前核验 DOI、题名、作者、卷期页和文献类型。

运行：

```text
python <skill-dir>/scripts/audit_review_workspace.py "<课题工作区>" --write-report
```

审计必须检查重复记录、悬空阅读记录、未核验关键题录、缺失原文定位的水肥参数、未支撑的最终缺口和失效的 `{{REF:...}}` 标记。

最终题录从已核验记录导出：

```text
python <skill-dir>/scripts/render_references.py "<课题工作区>/08_references/reference_library.csv" --style 2025
```

### 10. 持续追踪

按“选题—方案定稿—试验执行—数据分析—论文写作—投稿/答辩”阶段设置频率、检索主题、引文提醒和变更日志。任何改变研究假设或方案的新证据都要写入决策日志。

## 推荐产物

完整工作区至少包括：

| 产物 | 默认位置 |
|---|---|
| 中英文检索式与检索日志 | `01_search/search_log.csv` |
| 分类方案与文献主库 | `03_library/literature_library.csv` |
| 筛选记录 | `02_screening/screening_log.csv` |
| 泛读/精读记录 | `04_reading/reading_records.csv` |
| 单篇标准阅读笔记 | `04_reading/notes/` |
| Research-Gap 矩阵与成文 | `05_synthesis/` |
| 方法学证据与验证笔记 | `06_methods/` |
| 水肥参数对比表 | `06_methods/water_fertilizer_parameters.csv` |
| 绪论初稿素材与讨论素材库 | `07_writing/` |
| GB/T 7714 题录库 | `08_references/reference_library.csv` |
| 全周期追踪计划 | `09_tracking/literature_tracking_plan.md` |

## 交付前质量门

- 所有最终论断能落到具体文献和原文定位；
- 核心文献完成全文精读，证据分级和方法质量已记录；
- 至少包含支持证据、相反/不一致证据和目标品种证据；
- 研究缺口经过跨栏目比较和二次检索，而非题名缺失推断；
- 水肥表保留原值、标准值和推导说明；
- 试验方案校验能指出具体风险与补救措施；
- GB/T 7714 题录核验完成，正文引注与题录一一对应；
- 明确剩余不确定性和下一轮检索任务。
