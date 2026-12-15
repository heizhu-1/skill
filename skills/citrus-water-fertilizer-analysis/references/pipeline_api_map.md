# 已验证的分析管线 API 地图

脚本：`scripts/analyze_trial.py`。所有公开参数与输出由脚本自身实现，不依赖外部包装器。

## 输入与配置

| 项目 | 函数/参数 | 说明 |
|---|---|---|
| 文件读取 | `read_raw_table()`；`--input`、`--sheet` | 支持 CSV、TSV、XLSX；CSV 自动尝试 UTF-8-SIG/UTF-8/GB18030 |
| 列名识别 | `map_columns()`；`--mapping` | 中英文别名；映射 JSON 可扩展自定义生理指标 |
| 数值清洗 | `parse_number()` | 兼容百分号、千分位、括号负数和全角字符 |
| 硬边界 | `within_bounds()`、`METRIC_INFO` | 裂果率、果皮厚度、°Brix、钙等范围 |
| 配置 | `merge_style()`；`--style-config` | alpha、DPI、格式、误差线、异常阈值、回归模型、配色、标题、处理顺序 |

## 数据校验 API

| 函数 | 输出 | 证据 |
|---|---|---|
| `prepare_data()` | `clean_data.csv`、`analysis_data.csv`、`excluded_rows.csv`、`data_quality_summary.json` | exact duplicate、sample_id conflict、missing、invalid numeric、out-of-range、MAD/IQR outlier |
| `outlier_flags` | `tables/outlier_flags.csv` | 处理 × 指标组内 median/MAD 或 IQR 规则 |
| `missing_rows` | `tables/missing_values.csv` | 原始缺失、非数值、越界、清洗后/分析时有效数 |

## 统计 API

| 函数/算法 | 输出 | 方法 |
|---|---|---|
| `descriptive_statistics()` | `tables/descriptive_statistics.csv` | n、均值、SD、SE、95% CI、中位数、范围、CV |
| `classical_one_way_anova()` | `tables/anova_results.csv` | 单因素 ANOVA、eta²、omega² |
| `welch_anova()` | `tables/anova_results.csv` | 方差不齐时 Welch ANOVA |
| `pairwise_tests()` | `tables/multiple_comparisons.csv` | Tukey HSD / Games-Howell，95% CI |
| `compact_letter_display()` | `tables/significance_letters.csv` | 紧凑字母显著性标记 |
| `correlation_analysis()` | `tables/correlation_long.csv` 及矩阵 CSV | Pearson、Spearman、BH-FDR |
| `fit_ols_model()` | `tables/regression_summary.csv`、`regression_coefficients.csv` | OLS、R²、调整 R²、RMSE、AIC/AICc、系数/CI |
| `run_regression_pipeline()` | `regression_predictions.csv` | 梯度线性/二次模型与单变量拟合图 |

## 绘图 API

| 函数 | 输出 | 自动标记 |
|---|---|---|
| `plot_cracking_rate_bar()` | `01_cracking_rate_bar.*` | 均值柱、SE/SD、散点、紧凑字母 |
| `plot_correlation_heatmap()` | `02_correlation_heatmap.*` | Pearson r、`*`/`**`/`***` |
| `plot_regression_fit()` | `03_cracking_rate_regression_fit.*` | 方程、R²、P、n、95% CI |
| `plot_observed_vs_predicted()` | `04_cracking_rate_observed_vs_predicted.*` | 1:1 线与模型统计量 |

## 复现 API

| 函数 | 输出 | 作用 |
|---|---|---|
| `sha256_file()` | `reproducibility_manifest.json` | 输入/输出校验 |
| `write_reproducible_bundle()` | `reproducible_code/` | 复制脚本、依赖、输入快照、有效配置和复现命令 |
| `build_report()` | `analysis_report.md` | 由实际表格生成统计报告 |
