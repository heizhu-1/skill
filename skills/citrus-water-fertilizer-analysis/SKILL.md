---
name: citrus-water-fertilizer-analysis
description: 标准化校验、统计分析并可视化限根栽培柑橘水肥梯度试验数据。适用于裂果率、果皮厚度、可溶性固形物、果皮钙含量等指标的缺失/重复/异常值检查、分组 ANOVA、多重比较、相关性热力图、裂果率回归拟合、高清论文图复现和可复现导出，包括阳光1号橘柚水肥精准调控试验。
---

# 柑橘水肥试验标准化复现与统计可视化

本 Skill 把限根栽培柑橘水肥试验的原始数据整理、质量检查、统计推断、论文级绘图和结果导出固化为一条五阶段可复用流程。用户只需上传符合模板的 CSV/TSV/XLSX 数据，即可完成从原始观测到结论证据表的完整分析。

## 开始前读取

1. `references/input_format.md`：标准列名、单位、别名与映射格式。
2. `references/statistical_methods.md`：清洗、ANOVA、多重比较、相关性与回归规则。
3. `references/hard_rules.md`：六条不可违反的分析与结论规则。
4. `references/conclusions_evidence_map.md`：结果字段 → 结论句式与证据强度。
5. `references/output_contract.md`：输出目录、可审计文件与复现契约。
6. `references/pipeline_api_map.md`：已实现函数、参数和输出表映射。

不得猜测指标单位或伪造不存在的统计方法；文献复现只能调整图样式，不能把文献数值写入脚本。

## 五阶段流程

| 阶段 | 目标 | 核心处理 | 主要输出 |
|---|---|---|---|
| 1 输入与规则校验 | 识别样本、处理、水肥梯度与指标 | 读取 CSV/TSV/XLSX、自动别名、映射 JSON、数值/边界解析 | 原始审计、QC 记录 |
| 2 数据清洗 | 剔除无效重复并标记异常 | 缺失统计、完全重复、sample_id 冲突、MAD/IQR 异常值 | clean_data、excluded_rows、outlier_flags |
| 3 统计分析 | 判断处理效应与指标关系 | 描述统计、Shapiro/Levene、ANOVA/Welch、Tukey/Games-Howell、Pearson/Spearman、BH-FDR、线性/二次回归 | 全部统计表 |
| 4 图表输出 | 生成论文式可视化 | 裂果率柱状图、相关热力图、回归拟合图、观测—预测图、显著性标记 | 600 dpi PNG、SVG、PDF |
| 5 导出与结论 | 生成报告与可复现代码 | 自动报告、证据约束、输入/输出 SHA-256、复现脚本与配置 | analysis_report.md、manifest、reproducible_code |

## 六条硬规则

1. **独立观测**：每一行对应一个可追溯的生物学重复/独立观测；不得制造伪重复。
2. **清洗留痕**：缺失不插值；完全重复保留首条；同 ID 冲突整组排除；非数值/越界全记录。
3. **异常值默认保留**：按“处理 × 指标”标记 MAD 稳健 Z 或 IQR 异常；只有 `--remove-outliers` 才删除。
4. **单位不猜测**：裂果率固定为 0–100%；不自动把 0–1 全部乘 100；未知列通过 `mapping.json` 映射。
5. **统计匹配设计**：先 Levene；方差齐用经典 ANOVA + Tukey，不齐用 Welch + Games-Howell；相关同时给出 FDR。
6. **结论不越界**：每条结论必须绑定结果表、方法、效应量和校正 P；相关/回归不能自动写成因果。

## 一键运行

安装依赖：

```bash
python -m pip install -r requirements.txt
```

运行：

```bash
python scripts/analyze_trial.py \
  --input <原始数据.csv/xlsx> \
  --output-dir <结果目录>
```

使用示例数据和样式配置完整测试：

```bash
python scripts/analyze_trial.py \
  --input assets/sample_raw_trial.csv \
  --output-dir outputs/example_run \
  --style-config assets/example_plot_config.json
```

标准输入最少包含：`sample_id`、`treatment`（或 `water_level` + `fertilizer_level`）、`cracking_rate_pct`，以及至少一个生理指标。常用列名见 `references/input_format.md`；无法自动匹配时使用：

```bash
python scripts/analyze_trial.py --input raw.xlsx --mapping mapping.json --output-dir result
```

映射 JSON 示例：

```json
{
  "sample_id": "原表样本编号列",
  "treatment": "原表处理列",
  "cracking_rate_pct": "原表裂果率列"
}
```

常用参数：

- `--sheet 数据`：Excel 工作表名称或索引。
- `--style-config plot_config.json`：文献图样式、配色、处理顺序、标题、误差线和输出格式。
- `--remove-outliers`：明确从分析中剔除已标记异常值；默认只标记。
- `--error-bar se|sd`：柱状图误差线，默认 `se`。
- `--regression-model auto|linear|quadratic`：裂果率回归模型选择。
- `--fit-plot-degree auto|1|2`：回归拟合图的单变量曲线阶数。
- `--alpha 0.05`、`--dpi 600`、`--formats png,svg,pdf`。

## 结果核对与报告生成

运行后必须阅读：

- `data_quality_summary.json`
- `analysis_report.md`
- `tables/anova_results.csv`、`tables/multiple_comparisons.csv`
- `tables/correlation_long.csv`
- `tables/regression_summary.csv`、`regression_coefficients.csv`
- `reproducibility_manifest.json`

使用 `assets/report_template.html` 组织论文式报告，按 `references/conclusions_evidence_map.md` 生成结论。报告中每个数值必须能链接回结果表；不得把示例/模拟数据描述成用户真实田间试验。

## 主要输出

```text
<output_dir>/
  analysis_report.md
  data_quality_summary.json
  clean_data.csv
  analysis_data.csv
  excluded_rows.csv
  tables/
  figures/
  reproducible_code/
  reproducibility_manifest.json
```

完整字段和文件说明见 `references/output_contract.md`。

## 验收清单

- 输入样本数、排除行数、最终分析数完全对得上。
- 每个异常值都有组内 median/MAD 或 IQR 证据。
- ANOVA 表报告 Levene P、所选方法和原始 P；多重比较报告校正 P/CI。
- 回归表报告 n、参数数、R²、调整 R²、RMSE、整体 P 和系数 CI。
- 图的显著性字母与多重比较表一致；相关热图星号与相关系数表一致。
- `reproducible_code/` 包含原始输入快照、脚本、依赖和有效配置。
- `reproducibility_manifest.json` 中的输入/输出 SHA-256 完整。

## 常见坑

- 不要把同一处理内的测量误差当生物学重复。
- 不要把裂果率和果皮钙等相对/组成指标的相关性直接写成调控因果。
- 不要在未声明的情况下删除异常值或改换 `alpha`。
- 不要把未提供数值编码的水肥标签强行回归。
- 不要在没有独立重复验证时给出精确农艺推荐。
