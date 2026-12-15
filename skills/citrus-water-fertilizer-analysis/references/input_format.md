# 原始数据格式

推荐每个生物学重复或独立观测占一行，使用长表结构。支持 `.csv`、`.tsv`、`.xlsx`；CSV 自动尝试 UTF-8-SIG、UTF-8 和 GB18030。

## 标准字段

| 标准列名 | 是否必需 | 含义 | 单位/取值 |
|---|---:|---|---|
| `sample_id` | 是 | 唯一样本或观测编号 | 如 `S001` |
| `biological_replicate` | 建议 | 生物学重复或植株编号 | 如 `R1` |
| `block` | 可选 | 区组/小区 | 如 `B1` |
| `treatment` | 二选一 | 水肥处理名称 | 如 `W60F60` |
| `water_level` | 二选一 | 数值型水分梯度 | 数值编码，如 `60, 80, 100` |
| `fertilizer_level` | 二选一 | 数值型肥料梯度 | 数值编码，如 `60, 80, 100` |
| `cracking_rate_pct` | 是 | 裂果率 | `%`，0–100 |
| `cracked_fruit_count` | 可选 | 裂果数 | 非负整数 |
| `total_fruit_count` | 可选 | 调查总果数 | 正整数 |
| `peel_thickness_mm` | 生理指标至少一项 | 果皮厚度 | mm |
| `soluble_solids_brix` | 生理指标至少一项 | 可溶性固形物 | °Brix |
| `peel_calcium_mg_g` | 生理指标至少一项 | 果皮钙含量 | mg/g |
| `fruit_weight_g` | 可选 | 单果重 | g |
| `titratable_acidity_pct` | 可选 | 可滴定酸 | % |
| `vitamin_c_mg_100g` | 可选 | 维生素 C | mg/100 g |
| `sugar_acid_ratio` | 可选 | 固酸比/糖酸比 | 无量纲 |
| `note` | 可选 | 备注 | 不参与统计 |

若 `treatment` 不存在，脚本会用 `water_level`、`fertilizer_level` 自动组合处理名。

## 裂果率

- 已提供 `cracking_rate_pct` 时直接使用。
- 缺失但存在 `cracked_fruit_count` 与 `total_fruit_count` 时，按 `100 × 裂果数 / 总果数` 自动计算。
- 脚本不会擅自把 `0–1` 的比例统一乘以 100，避免将 `0.5%` 误改为 `50%`。

## 自动识别的常见中文列名

- 样本编号：`样本编号`、`样本ID`、`样品编号`、`sample_id`
- 重复：`重复`、`生物学重复`、`重复编号`、`biological_replicate`、`replicate`
- 处理：`处理`、`水肥处理`、`处理编号`、`treatment`
- 梯度：`水分梯度`、`灌溉水平`、`w`；`肥料梯度`、`施肥水平`、`f`
- 裂果率：`裂果率`、`裂果率(%)`、`裂果率（%）`、`裂果率_pct`、`cracking_rate_pct`
- 果皮厚度：`果皮厚度`、`果皮厚度(mm)`、`果皮厚度（mm）`、`peel_thickness_mm`
- 可溶性固形物：`可溶性固形物`、`可溶性固形物(%)`、`可溶性固形物(°Brix)`、`tss`、`brix`
- 果皮钙：`果皮钙`、`果皮钙含量`、`果皮钙(mg/g)`、`peel_calcium_mg_g`

## 自定义映射

映射 JSON 的键为标准列名，值为原始列名：

```json
{
  "sample_id": "编号A",
  "treatment": "水肥组合",
  "cracking_rate_pct": "裂果百分率",
  "peel_thickness_mm": "果皮厚"
}
```

也可映射自定义生理指标，例如：

```json
{
  "peel_firmness_n": "果皮硬度(N)"
}
```

`assets/sample_raw_trial.csv` 是仅用于功能验证的模拟数据，不代表真实试验结论。
