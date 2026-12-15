# 输出目录与可复现契约

## 标准输出结构

```text
<output_dir>/
  analysis_report.md
  data_quality_summary.json
  clean_data.csv
  analysis_data.csv
  excluded_rows.csv
  tables/
    missing_values.csv
    qc_issues.csv
    outlier_flags.csv
    descriptive_statistics.csv
    anova_results.csv
    multiple_comparisons.csv
    significance_letters.csv
    significant_pairwise_comparisons.csv
    correlation_long.csv
    correlation_pearson_r.csv
    correlation_pearson_p.csv
    correlation_spearman_rho.csv
    correlation_spearman_p.csv
    regression_summary.csv
    regression_coefficients.csv
    regression_predictions.csv
  figures/
    01_cracking_rate_bar.{png,svg,pdf}
    02_correlation_heatmap.{png,svg,pdf}
    03_cracking_rate_regression_fit.{png,svg,pdf}
    04_cracking_rate_observed_vs_predicted.{png,svg,pdf}
  reproducible_code/
    analyze_trial.py
    requirements.txt
    input_raw.*
    effective_style_config.json
    effective_mapping.json
    run_reproduction.ps1
    run_reproduction.sh
    reproduce_command.txt
  reproducibility_manifest.json
```

## 命名与内容要求

- `clean_data.csv`：通过重复和整行有效性检查后的数据。
- `analysis_data.csv`：最终用于统计的表格；仅在启用 `--remove-outliers` 时与 `clean_data.csv` 不同。
- `excluded_rows.csv`：必须包含 `exclusion_reason`，原因可多值分号分隔。
- `tables/qc_issues.csv`：保留 `source_row`、`column`、`issue`、`raw_value`、`detail`。
- `tables/outlier_flags.csv`：每组每指标的阈值证据、`flagged` 与 `removed` 状态。
- 统计表保留实际列名，不覆盖；报告引用时必须与 CSV 列名一致。
- 图同时输出 PNG（默认 600 dpi）、SVG 和 PDF；文献复现通过 `style-config` 修改样式，不修改统计数据。
- `reproducibility_manifest.json` 记录输入 SHA-256、输出文件 SHA-256、参数、随机种子和软件版本。

## 报告契约

`final_report.html` 或用户指定格式报告至少包含：

1. 标题、作者、技能版本、运行环境、日期
2. 摘要
3. 数据来源/模拟性质声明
4. 任务定义与输入输出
5. 五阶段流程与六条硬规则
6. 数据校验统计
7. 分组差异、多重比较、相关性和回归结果
8. 高清图及图注
9. 证据约束结论
10. 限制与可复现信息

报告中的每个数值必须能追溯到 `tables/` 或 `analysis_report.md`。若某一步失败或样本量不足，必须写明，不能用模糊措辞替代。
