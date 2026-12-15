#!/usr/bin/env python3
"""柑橘水肥试验数据校验、统计分析与可复现导出管线。"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import re
import shutil
import string
import sys
import tempfile
import unicodedata
import warnings
from collections import Counter
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

try:
    import scipy
    from scipy import stats as scipy_stats
    from scipy.stats import studentized_range
except ImportError as exc:
    raise SystemExit(
        "缺少 scipy。请先运行：python -m pip install -r requirements.txt"
    ) from exc

try:
    os.environ.setdefault(
        "MPLCONFIGDIR",
        str(Path(tempfile.gettempdir()) / "citrus-analysis-matplotlib"),
    )
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from matplotlib.ticker import MaxNLocator
except ImportError as exc:
    raise SystemExit(
        "缺少 matplotlib。请先运行：python -m pip install -r requirements.txt"
    ) from exc


SEED = 2026
NULL_TOKENS = {"", "na", "n/a", "nan", "null", "none", "missing", "-", "--", "—", "/"}

STRING_COLS = ["sample_id", "biological_replicate", "block", "treatment", "note"]
GRADIENT_COLS = ["water_level", "fertilizer_level"]
COUNT_COLS = ["cracked_fruit_count", "total_fruit_count"]

OUTCOME_ORDER = [
    "cracking_rate_pct",
    "peel_thickness_mm",
    "soluble_solids_brix",
    "peel_calcium_mg_g",
    "fruit_weight_g",
    "titratable_acidity_pct",
    "vitamin_c_mg_100g",
    "sugar_acid_ratio",
]

RESERVED_NON_METRICS = set(STRING_COLS + GRADIENT_COLS + COUNT_COLS)

METRIC_INFO: dict[str, dict[str, Any]] = {
    "cracking_rate_pct": {
        "zh": "裂果率 (%)",
        "en": "Fruit cracking rate (%)",
        "min": 0.0,
        "max": 100.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
    "peel_thickness_mm": {
        "zh": "果皮厚度 (mm)",
        "en": "Peel thickness (mm)",
        "min": 0.0,
        "max": 20.0,
        "min_inclusive": False,
        "max_inclusive": True,
    },
    "soluble_solids_brix": {
        "zh": "可溶性固形物 (°Brix)",
        "en": "Soluble solids (°Brix)",
        "min": 0.0,
        "max": 40.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
    "peel_calcium_mg_g": {
        "zh": "果皮钙含量 (mg/g)",
        "en": "Peel calcium (mg/g)",
        "min": 0.0,
        "max": 100.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
    "fruit_weight_g": {
        "zh": "果实单果重 (g)",
        "en": "Fruit weight (g)",
        "min": 0.0,
        "max": 5000.0,
        "min_inclusive": False,
        "max_inclusive": True,
    },
    "titratable_acidity_pct": {
        "zh": "可滴定酸 (%)",
        "en": "Titratable acidity (%)",
        "min": 0.0,
        "max": 30.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
    "vitamin_c_mg_100g": {
        "zh": "维生素 C (mg/100 g)",
        "en": "Vitamin C (mg/100 g)",
        "min": 0.0,
        "max": 1000.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
    "sugar_acid_ratio": {
        "zh": "固酸比/糖酸比",
        "en": "Sugar-to-acid ratio",
        "min": 0.0,
        "max": 200.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
    "water_level": {"zh": "水分梯度", "en": "Water level"},
    "fertilizer_level": {"zh": "肥料梯度", "en": "Fertilizer level"},
    "cracked_fruit_count": {
        "zh": "裂果数",
        "en": "Cracked fruit count",
        "min": 0.0,
        "max": 1_000_000.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
    "total_fruit_count": {
        "zh": "调查总果数",
        "en": "Total fruit count",
        "min": 1.0,
        "max": 1_000_000.0,
        "min_inclusive": True,
        "max_inclusive": True,
    },
}

ALIASES: dict[str, list[str]] = {
    "sample_id": ["sample_id", "sample", "sampleid", "id", "样本编号", "样本ID", "样品编号", "观测编号"],
    "biological_replicate": ["biological_replicate", "replicate", "rep", "biologicalreplicate", "tree_id", "植株编号", "重复", "重复编号", "生物学重复"],
    "block": ["block", "block_id", "区组", "小区", "小区编号"],
    "treatment": ["treatment", "treatment_id", "处理", "处理编号", "水肥处理", "水肥组合"],
    "water_level": ["water_level", "water", "w", "水分梯度", "水分水平", "灌溉水平", "灌水梯度"],
    "fertilizer_level": ["fertilizer_level", "fertilizer", "f", "肥料梯度", "施肥水平", "养分水平", "施肥梯度"],
    "cracking_rate_pct": ["cracking_rate_pct", "cracking_rate", "fruit_cracking_rate", "crack_rate", "裂果率", "裂果率(%)", "裂果率（%）", "裂果率_pct", "裂果百分率"],
    "cracked_fruit_count": ["cracked_fruit_count", "cracked_count", "cracked_fruits", "裂果数", "裂果果数", "裂果个数"],
    "total_fruit_count": ["total_fruit_count", "total_count", "fruit_count", "总果数", "调查总果数", "果实总数"],
    "peel_thickness_mm": ["peel_thickness_mm", "peel_thickness", "pericarp_thickness", "果皮厚度", "果皮厚度(mm)", "果皮厚度（mm）", "果皮厚"],
    "soluble_solids_brix": ["soluble_solids_brix", "soluble_solids", "soluble_solid", "tss", "brix", "可溶性固形物", "可溶性固形物(%)", "可溶性固形物（%）", "可溶性固形物(°Brix)", "可溶性固形物（°Brix）"],
    "peel_calcium_mg_g": ["peel_calcium_mg_g", "peel_calcium", "calcium", "ca", "果皮钙", "果皮钙含量", "果皮钙(mg/g)", "果皮钙（mg/g）", "果皮钙含量(mg/g)", "果皮钙含量（mg/g）"],
    "fruit_weight_g": ["fruit_weight_g", "fruit_weight", "single_fruit_weight", "单果重", "果实单果重", "单果重(g)", "果实单果重(g)"],
    "titratable_acidity_pct": ["titratable_acidity_pct", "titratable_acidity", "ta", "可滴定酸", "可滴定酸(%)", "可滴定酸（%）"],
    "vitamin_c_mg_100g": ["vitamin_c_mg_100g", "vitamin_c", "vc", "维生素C", "维生素c", "维生素C(mg/100g)", "维生素C（mg/100g）"],
    "sugar_acid_ratio": ["sugar_acid_ratio", "tss_ta_ratio", "solid_acid_ratio", "固酸比", "糖酸比", "固酸比/糖酸比"],
    "note": ["note", "notes", "comment", "remark", "备注", "说明"],
}

DEFAULT_STYLE: dict[str, Any] = {
    "alpha": 0.05,
    "dpi": 600,
    "formats": ["png", "svg", "pdf"],
    "language": "zh",
    "error_bar": "se",
    "outlier_threshold": 3.5,
    "remove_outliers": False,
    "regression_model": "auto",
    "fit_plot_degree": "auto",
    "primary_predictor": None,
    "treatment_order": [],
    "palette": [
        "#4477AA", "#EE6677", "#228833", "#CCBB44",
        "#66CCEE", "#AA3377", "#BBBBBB",
    ],
    "figure_titles": {
        "cracking_rate_bar": "不同水肥处理的裂果率比较",
        "correlation_heatmap": "裂果率与生理指标相关性",
        "regression_fit": "裂果率回归拟合",
        "observed_vs_predicted": "裂果率观测值与模型预测值",
    },
    "y_limits": None,
    "heatmap_cmap": "RdBu_r",
}


def normalize_name(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value)).strip().lower()
    return re.sub(r"[\s_\-—–()\[\]{}（）【】/%°·.,，、:：]+", "", text)


ALIAS_TO_CANON: dict[str, str] = {}
for canonical, aliases in ALIASES.items():
    for alias in [canonical, *aliases]:
        ALIAS_TO_CANON[normalize_name(alias)] = canonical


def clean_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = unicodedata.normalize("NFKC", str(value)).strip()
    return "" if text.lower() in NULL_TOKENS else text


def parse_number(value: Any) -> tuple[float, str]:
    if value is None:
        return math.nan, "missing"
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        number = float(value)
        return (number, "ok") if math.isfinite(number) else (math.nan, "invalid")

    text = unicodedata.normalize("NFKC", str(value)).strip().replace("\u3000", "")
    if text.lower() in NULL_TOKENS:
        return math.nan, "missing"
    if text.endswith("%"):
        text = text[:-1].strip()
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1].strip()
    if re.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?", text):
        text = text.replace(",", "")
    elif re.fullmatch(r"[+-]?\d+,\d+", text):
        text = text.replace(",", ".")
    else:
        text = text.replace(",", "")
    try:
        number = float(text)
    except ValueError:
        return math.nan, "invalid"
    return (number, "ok") if math.isfinite(number) else (math.nan, "invalid")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_raw_table(path: Path, sheet: str | int | None) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"输入文件不存在：{path}")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        last_error: Exception | None = None
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                frame = pd.read_csv(path, dtype=object, keep_default_na=False, encoding=encoding)
                break
            except UnicodeDecodeError as exc:
                last_error = exc
        else:
            raise ValueError(f"无法识别 CSV 编码：{last_error}")
    elif suffix in {".tsv", ".txt"}:
        frame = pd.read_csv(path, sep="\t", dtype=object, keep_default_na=False, encoding="utf-8-sig")
    elif suffix in {".xlsx", ".xlsm"}:
        frame = pd.read_excel(path, sheet_name=sheet if sheet is not None else 0, dtype=object)
    else:
        raise ValueError(f"不支持的数据格式：{suffix}；请使用 CSV、TSV 或 XLSX")

    frame = frame.dropna(how="all").reset_index(drop=True)
    if frame.empty:
        raise ValueError("输入文件没有有效数据行")
    frame.columns = [clean_text(c) for c in frame.columns]
    frame.insert(0, "__source_row__", np.arange(2, len(frame) + 2))
    return frame


def map_columns(
    raw: pd.DataFrame, mapping: dict[str, str] | None
) -> tuple[dict[str, str], dict[str, Any], list[str]]:
    notes: list[str] = []
    headers = [c for c in raw.columns if c != "__source_row__"]
    normalized_headers = {normalize_name(c): c for c in headers}
    column_map: dict[str, str] = {}

    explicit: dict[str, Any] = mapping or {}
    for canonical, source in explicit.items():
        canonical = clean_text(canonical)
        source = clean_text(source)
        if not canonical or not source:
            continue
        if source not in headers:
            notes.append(f"映射列未在输入表中找到：{canonical} ← {source}")
            continue
        if canonical in column_map and column_map[canonical] != source:
            notes.append(f"标准列 {canonical} 存在多个映射，保留首个：{column_map[canonical]}")
            continue
        column_map[canonical] = source

    for header in headers:
        auto = ALIAS_TO_CANON.get(normalize_name(header))
        if auto and auto not in column_map:
            column_map[auto] = header

    for canonical in STRING_COLS:
        if canonical in column_map:
            continue
        normalized = normalize_name(canonical)
        if normalized in normalized_headers:
            column_map[canonical] = normalized_headers[normalized]

    # 自定义映射列若不在字符串白名单中，则按数值指标处理。
    numeric_map = {k: v for k, v in column_map.items() if k not in STRING_COLS}
    return column_map, numeric_map, notes


def within_bounds(metric: str, value: float) -> bool:
    info = METRIC_INFO.get(metric)
    if not info or "min" not in info:
        return math.isfinite(value)
    low = float(info["min"])
    high = float(info["max"])
    lower_ok = value >= low if info.get("min_inclusive", True) else value > low
    upper_ok = value <= high if info.get("max_inclusive", True) else value < high
    return lower_ok and upper_ok


def is_physiology_metric(metric: str) -> bool:
    return metric not in RESERVED_NON_METRICS and metric != "cracking_rate_pct"


def metric_label(metric: str, language: str = "zh") -> str:
    info = METRIC_INFO.get(metric)
    if info:
        return str(info.get(language, info.get("zh", metric)))
    return metric.replace("_", " ")


def natural_sort_key(text: str) -> list[tuple[int, Any]]:
    parts = re.split(r"(\d+)", str(text))
    return [(0, int(p)) if p.isdigit() else (1, p.lower()) for p in parts if p]


def prepare_data(
    raw: pd.DataFrame,
    mapping: dict[str, str] | None,
    outlier_threshold: float,
    remove_outliers: bool,
) -> dict[str, Any]:
    source_rows = raw["__source_row__"].astype(int).tolist()
    column_map, numeric_map, mapping_notes = map_columns(raw, mapping)
    mapped = pd.DataFrame(index=raw.index)
    qc_issues: list[dict[str, Any]] = []

    for canonical in STRING_COLS:
        if canonical in column_map:
            mapped[canonical] = raw[column_map[canonical]].map(clean_text)
        else:
            mapped[canonical] = ""

    for metric, source_col in numeric_map.items():
        values: list[float] = []
        for idx, raw_value in raw[source_col].items():
            value, status = parse_number(raw_value)
            if status == "invalid":
                qc_issues.append({
                    "source_row": int(source_rows[idx]),
                    "column": metric,
                    "issue": "invalid_numeric",
                    "raw_value": clean_text(raw_value),
                    "detail": "无法解析为数值",
                })
                values.append(math.nan)
                continue
            if status == "missing":
                values.append(math.nan)
                continue
            if not within_bounds(metric, value):
                qc_issues.append({
                    "source_row": int(source_rows[idx]),
                    "column": metric,
                    "issue": "out_of_range",
                    "raw_value": clean_text(raw_value),
                    "detail": f"越界值 {value}",
                })
                values.append(math.nan)
                continue
            values.append(value)
        mapped[metric] = values

    if "cracking_rate_pct" not in mapped:
        mapped["cracking_rate_pct"] = np.nan

    if {"cracked_fruit_count", "total_fruit_count"}.issubset(mapped.columns):
        calculated = mapped["cracked_fruit_count"] / mapped["total_fruit_count"] * 100.0
        valid_counts = (
            mapped["cracked_fruit_count"].notna()
            & mapped["total_fruit_count"].notna()
            & (mapped["total_fruit_count"] > 0)
            & (mapped["cracked_fruit_count"] <= mapped["total_fruit_count"])
        )
        fill_mask = mapped["cracking_rate_pct"].isna() & valid_counts
        mapped.loc[fill_mask, "cracking_rate_pct"] = calculated[fill_mask]

    auto_id_counter = 1
    for idx in mapped.index:
        if not clean_text(mapped.at[idx, "sample_id"]):
            mapped.at[idx, "sample_id"] = f"AUTO_{auto_id_counter:05d}"
            auto_id_counter += 1
            qc_issues.append({
                "source_row": int(source_rows[idx]),
                "column": "sample_id",
                "issue": "missing_sample_id",
                "raw_value": "",
                "detail": "已自动补编号",
            })

    def compact_number(value: float) -> str:
        if not math.isfinite(value):
            return "NA"
        return str(int(value)) if value.is_integer() else f"{value:g}"

    treatment_values: list[str] = []
    for idx in mapped.index:
        treatment = clean_text(mapped.at[idx, "treatment"])
        if not treatment:
            water = mapped.at[idx, "water_level"] if "water_level" in mapped else math.nan
            fert = mapped.at[idx, "fertilizer_level"] if "fertilizer_level" in mapped else math.nan
            if pd.notna(water) or pd.notna(fert):
                treatment = f"W{compact_number(float(water))}_F{compact_number(float(fert))}"
            else:
                treatment = "UNGROUPED"
                qc_issues.append({
                    "source_row": int(source_rows[idx]),
                    "column": "treatment",
                    "issue": "missing_group",
                    "raw_value": "",
                    "detail": "缺少处理或水肥梯度",
                })
        treatment_values.append(treatment)
    mapped.insert(1, "treatment_resolved", treatment_values)

    metric_candidates = [
        c for c in numeric_map
        if c not in RESERVED_NON_METRICS
    ]
    ordered_metrics: list[str] = []
    for metric in OUTCOME_ORDER:
        if metric in metric_candidates and metric not in ordered_metrics:
            ordered_metrics.append(metric)
    for metric in sorted(metric_candidates, key=natural_sort_key):
        if metric not in ordered_metrics:
            ordered_metrics.append(metric)
    physiology_metrics = [m for m in ordered_metrics if is_physiology_metric(m)]

    compare_cols = [
        c for c in mapped.columns
        if c not in {"note", "treatment_resolved"}
    ]
    exact_duplicate = mapped.duplicated(subset=compare_cols, keep="first")

    conflict_mask = pd.Series(False, index=mapped.index)
    value_compare_cols = [c for c in compare_cols if c != "sample_id"]
    for _, group in mapped.loc[~exact_duplicate].groupby("sample_id", sort=False):
        if len(group) <= 1:
            continue
        has_conflict = False
        for col in value_compare_cols:
            if group[col].nunique(dropna=False) > 1:
                has_conflict = True
                break
        if has_conflict:
            conflict_mask.loc[group.index] = True

    exclusion_reasons: dict[Any, list[str]] = {idx: [] for idx in mapped.index}
    for idx in mapped.index:
        if exact_duplicate.loc[idx]:
            exclusion_reasons[idx].append("duplicate_exact")
        if conflict_mask.loc[idx]:
            exclusion_reasons[idx].append("duplicate_sample_id_conflict")
        if clean_text(mapped.at[idx, "treatment_resolved"]) == "UNGROUPED":
            exclusion_reasons[idx].append("missing_group")
        if not math.isfinite(float(mapped.at[idx, "cracking_rate_pct"])):
            exclusion_reasons[idx].append("invalid_or_missing_cracking_rate")
        phys_valid = False
        for metric in physiology_metrics:
            if metric in mapped and pd.notna(mapped.at[idx, metric]):
                phys_valid = True
                break
        if not phys_valid:
            exclusion_reasons[idx].append("no_valid_physiology_metric")

    initial_excluded = pd.Series(
        [bool(reasons) for reasons in exclusion_reasons.values()],
        index=mapped.index,
    )
    clean = mapped.loc[~initial_excluded].copy().reset_index(drop=True)
    clean_source_rows = [
        int(source_rows[idx]) for idx in mapped.index if not initial_excluded.loc[idx]
    ]
    clean.insert(0, "source_row", clean_source_rows)

    outlier_records: list[dict[str, Any]] = []
    outlier_row_flag = pd.Series(False, index=clean.index)
    for metric in ordered_metrics:
        if metric not in clean.columns:
            continue
        for treatment, group in clean.groupby("treatment_resolved", sort=False):
            values = pd.to_numeric(group[metric], errors="coerce")
            finite = values.dropna()
            if len(finite) < 4:
                for idx in group.index[values.notna()]:
                    outlier_records.append({
                        "sample_id": clean.at[idx, "sample_id"],
                        "treatment": treatment,
                        "metric": metric,
                        "value": float(values.at[idx]),
                        "group_n": int(len(finite)),
                        "median": float(finite.median()) if len(finite) else math.nan,
                        "mad": math.nan,
                        "modified_z": math.nan,
                        "rule": "insufficient_n",
                        "flagged": False,
                        "removed": False,
                    })
                continue
            median = float(finite.median())
            mad = float(np.median(np.abs(finite.to_numpy() - median)))
            q1 = float(finite.quantile(0.25))
            q3 = float(finite.quantile(0.75))
            iqr = q3 - q1
            for idx in group.index[values.notna()]:
                x = float(values.at[idx])
                modified_z = math.nan
                flagged = False
                rule = "mad_z"
                if mad > 1e-12:
                    modified_z = 0.6745 * abs(x - median) / mad
                    flagged = modified_z > outlier_threshold
                elif iqr > 1e-12:
                    rule = "iqr"
                    flagged = (x < q1 - 1.5 * iqr) or (x > q3 + 1.5 * iqr)
                else:
                    rule = "zero_dispersion"
                if flagged:
                    outlier_row_flag.loc[idx] = True
                outlier_records.append({
                    "sample_id": clean.at[idx, "sample_id"],
                    "treatment": treatment,
                    "metric": metric,
                    "value": x,
                    "group_n": int(len(finite)),
                    "median": median,
                    "mad": mad,
                    "modified_z": modified_z,
                    "rule": rule,
                    "flagged": flagged,
                    "removed": bool(flagged and remove_outliers),
                })

    final_exclusion_reasons = {
        idx: list(reasons) for idx, reasons in exclusion_reasons.items()
    }
    removed_outlier_indices: set[int] = set()
    if remove_outliers:
        for clean_idx in clean.index[outlier_row_flag]:
            source_row = clean.at[clean_idx, "source_row"]
            removed_outlier_indices.add(int(source_row))

    excluded_rows: list[dict[str, Any]] = []
    for idx in mapped.index:
        reasons = final_exclusion_reasons[idx]
        source_row = int(source_rows[idx])
        if remove_outliers and source_row in removed_outlier_indices:
            reasons = [*reasons, "outlier_removed"]
        if reasons:
            record = mapped.loc[idx].to_dict()
            record = {"source_row": source_row, **record}
            record.pop("__source_row__", None)
            record["exclusion_reason"] = ";".join(dict.fromkeys(reasons))
            excluded_rows.append(record)
    excluded_columns = ["source_row", *mapped.columns, "exclusion_reason"]
    excluded_df = (
        pd.DataFrame(excluded_rows)
        if excluded_rows
        else pd.DataFrame(columns=excluded_columns)
    )

    if remove_outliers:
        analysis_df = clean.loc[~outlier_row_flag].copy().reset_index(drop=True)
    else:
        analysis_df = clean.copy()

    missing_rows: list[dict[str, Any]] = []
    all_columns = [
        c for c in mapped.columns
        if c != "treatment_resolved"
    ]
    issue_counts = Counter((r["column"], r["issue"]) for r in qc_issues)
    for col in all_columns:
        raw_nonmissing = 0
        if col in column_map:
            raw_nonmissing = int((raw[column_map[col]].map(clean_text) != "").sum())
        mapped_nonmissing = int((mapped[col].map(clean_text) != "").sum())
        invalid_numeric = issue_counts.get((col, "invalid_numeric"), 0)
        out_of_range = issue_counts.get((col, "out_of_range"), 0)
        clean_valid = int(clean[col].notna().sum()) if pd.api.types.is_numeric_dtype(clean[col]) else int((clean[col].map(clean_text) != "").sum())
        analysis_valid = int(analysis_df[col].notna().sum()) if pd.api.types.is_numeric_dtype(analysis_df[col]) else int((analysis_df[col].map(clean_text) != "").sum())
        raw_missing = int(len(raw) - raw_nonmissing)
        missing_rows.append({
            "column": col,
            "label": metric_label(col),
            "raw_nonmissing": raw_nonmissing,
            "raw_missing": raw_missing,
            "invalid_numeric": invalid_numeric,
            "out_of_range": out_of_range,
            "missing_pct_raw": round(raw_missing / len(raw) * 100.0, 2) if len(raw) else math.nan,
            "valid_after_cleaning": clean_valid,
            "valid_in_analysis": analysis_valid,
        })

    reason_counts = Counter()
    if excluded_rows:
        for text in excluded_df["exclusion_reason"]:
            for reason in str(text).split(";"):
                if reason:
                    reason_counts[reason] += 1

    summary = {
        "total_rows": int(len(raw)),
        "rows_after_duplicate_and_invalid_cleaning": int(len(clean)),
        "rows_in_final_analysis": int(len(analysis_df)),
        "excluded_rows_total": int(len(excluded_df)),
        "outlier_flags_total": int(sum(1 for r in outlier_records if r["flagged"])),
        "outlier_rows_flagged": int(outlier_row_flag.sum()),
        "outlier_rows_removed": int(outlier_row_flag.sum()) if remove_outliers else 0,
        "exclusion_counts": dict(reason_counts),
        "analysis_metrics": ordered_metrics,
        "mapping_notes": mapping_notes,
    }

    return {
        "raw": raw,
        "mapped": mapped,
        "clean": clean,
        "analysis": analysis_df,
        "excluded": excluded_df,
        "qc_issues": pd.DataFrame(
            qc_issues,
            columns=["source_row", "column", "issue", "raw_value", "detail"],
        ),
        "missing": pd.DataFrame(missing_rows),
        "outliers": pd.DataFrame(outlier_records),
        "metrics": ordered_metrics,
        "physiology_metrics": physiology_metrics,
        "summary": summary,
        "column_map": column_map,
    }


def compute_treatment_order(
    analysis: pd.DataFrame, configured_order: list[str] | None
) -> list[str]:
    present = [str(x) for x in analysis["treatment_resolved"].dropna().unique()]
    ordered: list[str] = []
    if configured_order:
        for item in configured_order:
            text = clean_text(item)
            if text in present and text not in ordered:
                ordered.append(text)
    for item in sorted(present, key=natural_sort_key):
        if item not in ordered:
            ordered.append(item)
    return ordered


def descriptive_statistics(
    analysis: pd.DataFrame,
    treatments: list[str],
    metrics: list[str],
    alpha: float,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for metric in metrics:
        if metric not in analysis.columns:
            continue
        for treatment in treatments:
            values = pd.to_numeric(
                analysis.loc[analysis["treatment_resolved"] == treatment, metric],
                errors="coerce",
            ).dropna().to_numpy(dtype=float)
            n = int(len(values))
            if n == 0:
                continue
            mean = float(np.mean(values))
            sd = float(np.std(values, ddof=1)) if n >= 2 else math.nan
            se = sd / math.sqrt(n) if n >= 2 else math.nan
            if n >= 2 and math.isfinite(se):
                t_crit = float(scipy_stats.t.ppf(1.0 - alpha / 2.0, n - 1))
                ci_low = mean - t_crit * se
                ci_high = mean + t_crit * se
            else:
                ci_low = math.nan
                ci_high = math.nan
            cv_pct = abs(sd / mean) * 100.0 if n >= 2 and abs(mean) > 1e-15 else math.nan
            rows.append({
                "metric": metric,
                "metric_label": metric_label(metric),
                "treatment": treatment,
                "n": n,
                "mean": mean,
                "sd": sd,
                "se": se,
                "ci_low": ci_low,
                "ci_high": ci_high,
                "median": float(np.median(values)),
                "min": float(np.min(values)),
                "max": float(np.max(values)),
                "cv_pct": cv_pct,
            })
    return pd.DataFrame(rows)


def classical_one_way_anova(groups: list[np.ndarray]) -> dict[str, float]:
    k = len(groups)
    ns = np.array([len(g) for g in groups], dtype=float)
    n_total = float(np.sum(ns))
    means = np.array([float(np.mean(g)) for g in groups])
    grand = float(np.sum(ns * means) / n_total)
    ssb = float(np.sum(ns * (means - grand) ** 2))
    ssw = float(sum(np.sum((g - np.mean(g)) ** 2) for g in groups))
    df1 = float(k - 1)
    df2 = float(n_total - k)
    if df1 <= 0 or df2 <= 0:
        return {
            "f": math.nan,
            "df1": df1,
            "df2": df2,
            "p": math.nan,
            "eta_squared": math.nan,
            "omega_squared": math.nan,
            "mse": math.nan,
        }
    if ssw <= 1e-15:
        if ssb > 1e-15:
            return {
                "f": math.inf,
                "df1": df1,
                "df2": df2,
                "p": 0.0,
                "eta_squared": 1.0,
                "omega_squared": 1.0,
                "mse": 0.0,
            }
        return {
            "f": math.nan,
            "df1": df1,
            "df2": df2,
            "p": math.nan,
            "eta_squared": math.nan,
            "omega_squared": math.nan,
            "mse": 0.0,
        }
    msb = ssb / df1
    msw = ssw / df2
    f_value = msb / msw
    p_value = float(scipy_stats.f.sf(f_value, df1, df2))
    sst = ssb + ssw
    eta2 = ssb / sst if sst > 0 else math.nan
    omega2 = (ssb - df1 * msw) / (sst + msw) if (sst + msw) > 0 else math.nan
    return {
        "f": float(f_value),
        "df1": df1,
        "df2": df2,
        "p": p_value,
        "eta_squared": float(eta2),
        "omega_squared": float(omega2),
        "mse": float(msw),
    }


def welch_anova(groups: list[np.ndarray]) -> dict[str, float]:
    k = len(groups)
    ns = np.array([len(g) for g in groups], dtype=float)
    means = np.array([float(np.mean(g)) for g in groups])
    variances = np.array([
        float(np.var(g, ddof=1)) if len(g) >= 2 else math.nan
        for g in groups
    ])
    if (
        k < 2
        or np.any(ns < 2)
        or np.any(~np.isfinite(variances))
        or np.any(variances <= 1e-15)
    ):
        return {"f": math.nan, "df1": float(k - 1), "df2": math.nan, "p": math.nan}
    weights = ns / variances
    weight_sum = float(np.sum(weights))
    weighted_mean = float(np.sum(weights * means) / weight_sum)
    numerator = float(np.sum(weights * (means - weighted_mean) ** 2) / (k - 1))
    terms = np.sum(
        (1.0 - weights / weight_sum) ** 2 / (ns - 1.0)
    )
    denominator = 1.0 + (2.0 * (k - 2.0) / (k ** 2 - 1.0)) * float(terms)
    if denominator <= 0:
        return {"f": math.nan, "df1": float(k - 1), "df2": math.nan, "p": math.nan}
    f_value = numerator / denominator
    df2 = (k ** 2 - 1.0) / (3.0 * float(terms)) if terms > 0 else math.nan
    p_value = (
        float(scipy_stats.f.sf(f_value, k - 1.0, df2))
        if math.isfinite(df2) and df2 > 0
        else math.nan
    )
    return {
        "f": float(f_value),
        "df1": float(k - 1),
        "df2": float(df2),
        "p": p_value,
    }


def pairwise_tests(
    groups: dict[str, np.ndarray],
    equal_variance: bool,
    alpha: float,
    metric: str,
) -> pd.DataFrame:
    names = list(groups.keys())
    k = len(names)
    rows: list[dict[str, Any]] = []
    if k < 2:
        return pd.DataFrame()

    ns = {name: len(groups[name]) for name in names}
    means = {name: float(np.mean(groups[name])) for name in names}
    variances = {
        name: float(np.var(groups[name], ddof=1))
        for name in names
    }
    all_values = np.concatenate([groups[name] for name in names])
    grand = float(np.mean(all_values))
    ss_within = float(sum(
        np.sum((groups[name] - means[name]) ** 2) for name in names
    ))
    df_within = int(sum(ns[name] for name in names) - k)
    mse = ss_within / df_within if df_within > 0 else math.nan

    for i, j in combinations(range(k), 2):
        name1, name2 = names[i], names[j]
        diff = means[name1] - means[name2]
        s1, s2 = variances[name1], variances[name2]
        n1, n2 = ns[name1], ns[name2]
        if equal_variance:
            method = "Tukey HSD"
            if not math.isfinite(mse):
                se_diff = math.nan
                q_value = math.nan
                p_value = math.nan
                ci_low = ci_high = math.nan
                statistic = math.nan
            elif mse <= 1e-15:
                se_diff = 0.0
                if abs(diff) <= 1e-15:
                    q_value = 0.0
                    p_value = 1.0
                else:
                    q_value = math.inf
                    p_value = 0.0
                ci_low = ci_high = diff
                statistic = q_value
            else:
                se_diff = math.sqrt(mse * 0.5 * (1.0 / n1 + 1.0 / n2))
                q_value = abs(diff) / se_diff if se_diff > 0 else math.nan
                p_value = float(studentized_range.sf(q_value, k, df_within))
                q_crit = float(studentized_range.ppf(1.0 - alpha, k, df_within))
                half = q_crit * se_diff
                ci_low, ci_high = diff - half, diff + half
                statistic = q_value
        else:
            method = "Games-Howell"
            if s1 <= 0 and s2 <= 0:
                se_d = 0.0
                se_diff = 0.0
                q_value = 0.0 if abs(diff) <= 1e-15 else math.inf
                p_value = 1.0 if abs(diff) <= 1e-15 else 0.0
                ci_low = ci_high = diff
                statistic = q_value
            else:
                se_d = math.sqrt(s1 / n1 + s2 / n2)
                se_diff = se_d
                q_value = abs(diff) * math.sqrt(2.0) / se_d if se_d > 0 else math.nan
                term1 = (s1 / n1) ** 2 / (n1 - 1)
                term2 = (s2 / n2) ** 2 / (n2 - 1)
                df = ((s1 / n1 + s2 / n2) ** 2) / (term1 + term2) if (term1 + term2) > 0 else math.nan
                if math.isfinite(df) and df > 0:
                    p_value = float(studentized_range.sf(q_value, k, df))
                    q_crit = float(studentized_range.ppf(1.0 - alpha, k, df))
                    half = q_crit * se_d / math.sqrt(2.0)
                    ci_low, ci_high = diff - half, diff + half
                else:
                    p_value = ci_low = ci_high = math.nan
                statistic = q_value
        rows.append({
            "metric": metric,
            "metric_label": metric_label(metric),
            "group_1": name1,
            "group_2": name2,
            "n_1": n1,
            "n_2": n2,
            "mean_1": means[name1],
            "mean_2": means[name2],
            "mean_difference": diff,
            "standard_error": se_diff,
            "statistic": statistic,
            "p_value": p_value,
            "p_adj": p_value,
            "ci_low": ci_low,
            "ci_high": ci_high,
            "method": method,
            "significant": bool(math.isfinite(p_value) and p_value < alpha),
        })
    return pd.DataFrame(rows)


def compact_letter_display(
    group_means: dict[str, float],
    comparisons: pd.DataFrame,
    alpha: float,
) -> dict[str, str]:
    groups = sorted(group_means, key=natural_sort_key)
    if not groups:
        return {}
    if len(groups) == 1:
        return {groups[0]: "a"}

    rank = {
        group: idx
        for idx, group in enumerate(sorted(groups, key=lambda g: (-group_means[g], natural_sort_key(g))))
    }
    neighbors = {group: set() for group in groups}
    if comparisons.empty:
        for group1, group2 in combinations(groups, 2):
            neighbors[group1].add(group2)
            neighbors[group2].add(group1)
    else:
        for row in comparisons.itertuples(index=False):
            g1, g2 = str(row.group_1), str(row.group_2)
            if g1 not in neighbors or g2 not in neighbors:
                continue
            p_adj = float(row.p_adj)
            nonsignificant = (not math.isfinite(p_adj)) or p_adj >= alpha
            if nonsignificant:
                neighbors[g1].add(g2)
                neighbors[g2].add(g1)

    if len(groups) <= 14:
        cliques: list[frozenset[str]] = []

        def bron_kerbosch(r: set[str], p: set[str], x: set[str]) -> None:
            if not p and not x:
                if r:
                    cliques.append(frozenset(r))
                return
            pivot_candidates = p | x
            pivot = max(pivot_candidates, key=lambda v: len(p & neighbors[v])) if pivot_candidates else None
            candidates = set(p)
            if pivot is not None:
                candidates -= neighbors[pivot]
            for vertex in list(candidates):
                bron_kerbosch(
                    r | {vertex},
                    p & neighbors[vertex],
                    x & neighbors[vertex],
                )
                p.remove(vertex)
                x.add(vertex)

        bron_kerbosch(set(), set(groups), set())
        if not cliques:
            cliques = [frozenset([group]) for group in groups]
    else:
        cliques = []
        for group in sorted(groups, key=lambda g: rank[g]):
            attached = False
            for clique in cliques:
                if all(other in neighbors[group] for other in clique):
                    clique.add(group) if isinstance(clique, set) else None
                    attached = True
                    break
            if not attached:
                cliques.append({group})
        cliques = [frozenset(c) for c in cliques]

    def clique_sort_key(clique: frozenset[str]) -> tuple[Any, ...]:
        ordered = sorted(clique, key=lambda g: rank[g])
        return (rank[ordered[0]], -len(ordered), tuple(rank[g] for g in ordered))

    sorted_cliques = sorted(set(cliques), key=clique_sort_key)
    letters_by_group: dict[str, list[str]] = {group: [] for group in groups}
    for index, clique in enumerate(sorted_cliques):
        if index < len(string.ascii_lowercase):
            letter = string.ascii_lowercase[index]
        else:
            letter = f"a{index + 1}"
        for group in clique:
            letters_by_group[group].append(letter)
    return {group: "".join(letters_by_group[group]) for group in groups}


def run_anova_pipeline(
    analysis: pd.DataFrame,
    treatments: list[str],
    metrics: list[str],
    descriptive: pd.DataFrame,
    alpha: float,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    anova_rows: list[dict[str, Any]] = []
    comparison_frames: list[pd.DataFrame] = []
    letter_frames: list[pd.DataFrame] = []

    for metric in metrics:
        if metric not in analysis.columns:
            continue
        arrays: dict[str, np.ndarray] = {}
        shapiro_ps: list[float] = []
        for treatment in treatments:
            values = pd.to_numeric(
                analysis.loc[analysis["treatment_resolved"] == treatment, metric],
                errors="coerce",
            ).dropna().to_numpy(dtype=float)
            if len(values) >= 2:
                arrays[treatment] = values
            if 3 <= len(values) <= 5000 and np.std(values) > 0:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        shapiro_ps.append(float(scipy_stats.shapiro(values).pvalue))
                except Exception:
                    pass

        eligible_names = list(arrays.keys())
        n_total = int(sum(len(v) for v in arrays.values()))
        base_row: dict[str, Any] = {
            "metric": metric,
            "metric_label": metric_label(metric),
            "n_total": n_total,
            "groups_included": len(eligible_names),
            "group_sizes": json.dumps({k: int(len(v)) for k, v in arrays.items()}, ensure_ascii=False),
            "shapiro_min_p": min(shapiro_ps) if shapiro_ps else math.nan,
            "levene_statistic": math.nan,
            "levene_p": math.nan,
            "oneway_f": math.nan,
            "oneway_df1": math.nan,
            "oneway_df2": math.nan,
            "oneway_p": math.nan,
            "eta_squared": math.nan,
            "omega_squared": math.nan,
            "welch_f": math.nan,
            "welch_df1": math.nan,
            "welch_df2": math.nan,
            "welch_p": math.nan,
            "selected_method": "Descriptive only",
            "selected_f": math.nan,
            "selected_df1": math.nan,
            "selected_df2": math.nan,
            "selected_p": math.nan,
            "significant": False,
            "note": "",
        }
        if len(eligible_names) < 2:
            base_row["note"] = "有效处理组少于 2 个，未进行组间检验"
            anova_rows.append(base_row)
            sub = descriptive[descriptive["metric"] == metric]
            for row in sub.itertuples(index=False):
                letter_frames.append(pd.DataFrame([{
                    "metric": metric,
                    "metric_label": metric_label(metric),
                    "treatment": row.treatment,
                    "n": row.n,
                    "mean": row.mean,
                    "sd": row.sd,
                    "se": row.se,
                    "letter": "a",
                }]))
            continue

        arrays_list = [arrays[name] for name in eligible_names]
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", category=RuntimeWarning)
                levene_res = scipy_stats.levene(*arrays_list, center="median")
            levene_stat = float(levene_res.statistic)
            levene_p = float(levene_res.pvalue)
        except Exception:
            levene_stat = math.nan
            levene_p = math.nan

        classical = classical_one_way_anova(arrays_list)
        welch = welch_anova(arrays_list)
        use_welch = math.isfinite(levene_p) and levene_p < alpha and math.isfinite(welch["p"])
        selected = welch if use_welch else classical
        selected_method = "Welch ANOVA" if use_welch else "One-way ANOVA"
        note = ""
        if not math.isfinite(levene_p):
            note = "Levene 检验不可用，采用经典单因素 ANOVA"
        elif levene_p < alpha and not math.isfinite(welch["p"]):
            note = "方差不齐但 Welch ANOVA 不可用，采用经典单因素 ANOVA"

        base_row.update({
            "levene_statistic": levene_stat,
            "levene_p": levene_p,
            "oneway_f": classical["f"],
            "oneway_df1": classical["df1"],
            "oneway_df2": classical["df2"],
            "oneway_p": classical["p"],
            "eta_squared": classical["eta_squared"],
            "omega_squared": classical["omega_squared"],
            "welch_f": welch["f"],
            "welch_df1": welch["df1"],
            "welch_df2": welch["df2"],
            "welch_p": welch["p"],
            "selected_method": selected_method,
            "selected_f": selected["f"],
            "selected_df1": selected["df1"],
            "selected_df2": selected["df2"],
            "selected_p": selected["p"],
            "significant": bool(math.isfinite(selected["p"]) and selected["p"] < alpha),
            "note": note,
        })
        anova_rows.append(base_row)

        comparisons = pairwise_tests(arrays, not use_welch, alpha, metric)
        if not comparisons.empty:
            comparison_frames.append(comparisons)

        means = {name: float(np.mean(arrays[name])) for name in eligible_names}
        if base_row["significant"]:
            letters = compact_letter_display(means, comparisons, alpha)
        else:
            letters = {name: "a" for name in eligible_names}

        desc_sub = descriptive[descriptive["metric"] == metric].set_index("treatment")
        for treatment in treatments:
            if treatment not in desc_sub.index:
                continue
            row = desc_sub.loc[treatment]
            letter_frames.append(pd.DataFrame([{
                "metric": metric,
                "metric_label": metric_label(metric),
                "treatment": treatment,
                "n": int(row["n"]),
                "mean": float(row["mean"]),
                "sd": float(row["sd"]),
                "se": float(row["se"]),
                "letter": letters.get(treatment, ""),
            }]))

    anova_df = pd.DataFrame(anova_rows)
    comparisons_df = (
        pd.concat(comparison_frames, ignore_index=True)
        if comparison_frames
        else pd.DataFrame(columns=[
            "metric", "metric_label", "group_1", "group_2", "n_1", "n_2",
            "mean_1", "mean_2", "mean_difference", "standard_error",
            "statistic", "p_value", "p_adj", "ci_low", "ci_high",
            "method", "significant",
        ])
    )
    letters_df = (
        pd.concat(letter_frames, ignore_index=True)
        if letter_frames
        else pd.DataFrame(columns=[
            "metric", "metric_label", "treatment", "n", "mean", "sd", "se", "letter",
        ])
    )

    strongest = comparisons_df.loc[comparisons_df["significant"]].copy()
    strongest["abs_diff"] = strongest["mean_difference"].abs()
    strongest = strongest.sort_values(
        ["metric", "p_adj", "abs_diff"],
        ascending=[True, True, False],
    ) if not strongest.empty else strongest
    return anova_df, comparisons_df, letters_df, strongest


def p_stars(p_value: float) -> str:
    if not math.isfinite(p_value):
        return ""
    if p_value < 0.001:
        return "***"
    if p_value < 0.01:
        return "**"
    if p_value < 0.05:
        return "*"
    return ""


def bh_fdr(p_values: list[float]) -> list[float]:
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(
        [(p, i) for i, p in enumerate(p_values) if math.isfinite(p)],
        key=lambda x: x[0],
    )
    adjusted = [math.nan] * m
    if not indexed:
        return adjusted
    running = 1.0
    total = len(indexed)
    for rank_index in range(total - 1, -1, -1):
        p, original_index = indexed[rank_index]
        rank = rank_index + 1
        value = min(1.0, p * total / rank)
        running = min(running, value)
        adjusted[original_index] = running
    return adjusted


def correlation_analysis(
    analysis: pd.DataFrame,
    metrics: list[str],
) -> dict[str, pd.DataFrame]:
    n_metrics = len(metrics)
    r_matrix = pd.DataFrame(np.nan, index=metrics, columns=metrics, dtype=float)
    p_matrix = pd.DataFrame(np.nan, index=metrics, columns=metrics, dtype=float)
    rho_matrix = pd.DataFrame(np.nan, index=metrics, columns=metrics, dtype=float)
    rho_p_matrix = pd.DataFrame(np.nan, index=metrics, columns=metrics, dtype=float)

    for metric in metrics:
        if metric not in analysis.columns:
            continue
        valid_n = int(pd.to_numeric(analysis[metric], errors="coerce").notna().sum())
        if valid_n >= 2:
            r_matrix.at[metric, metric] = 1.0
            p_matrix.at[metric, metric] = 0.0
            rho_matrix.at[metric, metric] = 1.0
            rho_p_matrix.at[metric, metric] = 0.0

    records: list[dict[str, Any]] = []
    for metric_1, metric_2 in combinations(metrics, 2):
        if metric_1 not in analysis.columns or metric_2 not in analysis.columns:
            continue
        data = analysis[[metric_1, metric_2]].apply(pd.to_numeric, errors="coerce").dropna()
        n = int(len(data))
        pearson_r = pearson_p = spearman_rho = spearman_p = math.nan
        if n >= 3 and data[metric_1].nunique() > 1 and data[metric_2].nunique() > 1:
            pearson = scipy_stats.pearsonr(data[metric_1], data[metric_2])
            spearman = scipy_stats.spearmanr(data[metric_1], data[metric_2])
            pearson_r, pearson_p = float(pearson.statistic), float(pearson.pvalue)
            spearman_rho, spearman_p = float(spearman.statistic), float(spearman.pvalue)
        r_matrix.at[metric_1, metric_2] = r_matrix.at[metric_2, metric_1] = pearson_r
        p_matrix.at[metric_1, metric_2] = p_matrix.at[metric_2, metric_1] = pearson_p
        rho_matrix.at[metric_1, metric_2] = rho_matrix.at[metric_2, metric_1] = spearman_rho
        rho_p_matrix.at[metric_1, metric_2] = rho_p_matrix.at[metric_2, metric_1] = spearman_p
        records.append({
            "metric_1": metric_1,
            "label_1": metric_label(metric_1),
            "metric_2": metric_2,
            "label_2": metric_label(metric_2),
            "n": n,
            "pearson_r": pearson_r,
            "pearson_p": pearson_p,
            "spearman_rho": spearman_rho,
            "spearman_p": spearman_p,
            "p_fdr_bh": math.nan,
            "stars": p_stars(pearson_p),
        })
    long_df = pd.DataFrame(records)
    if not long_df.empty:
        long_df["p_fdr_bh"] = bh_fdr(long_df["pearson_p"].tolist())
    return {
        "long": long_df,
        "pearson_r": r_matrix,
        "pearson_p": p_matrix,
        "spearman_rho": rho_matrix,
        "spearman_p": rho_p_matrix,
    }


def build_design_terms(
    frame: pd.DataFrame,
    base_cols: list[str],
    include_quadratic: bool,
) -> pd.DataFrame:
    columns: dict[str, np.ndarray] = {}
    for base in base_cols:
        columns[base] = pd.to_numeric(frame[base], errors="coerce").to_numpy(dtype=float)
    if include_quadratic:
        for base in base_cols:
            columns[f"{base}^2"] = columns[base] ** 2
        for first, second in combinations(base_cols, 2):
            columns[f"{first}:{second}"] = columns[first] * columns[second]
    return pd.DataFrame(columns, index=frame.index)


def fit_ols_model(
    data: pd.DataFrame,
    target: str,
    base_cols: list[str],
    include_quadratic: bool,
    model_name: str,
    role: str,
) -> dict[str, Any] | None:
    needed = list(dict.fromkeys([target, *base_cols]))
    if any(col not in data.columns for col in needed):
        return None
    extra_cols = [c for c in ["sample_id", "treatment_resolved"] if c in data.columns]
    working = data[needed + extra_cols].copy()
    for col in needed:
        working[col] = pd.to_numeric(working[col], errors="coerce")
    working = working.dropna().reset_index(drop=True)
    n = len(working)
    if n < 4:
        return None

    y = working[target].to_numpy(dtype=float)
    term_frame = build_design_terms(working, base_cols, include_quadratic)
    nonconstant = [
        col for col in term_frame.columns
        if np.isfinite(term_frame[col]).all() and np.std(term_frame[col]) > 1e-12
    ]
    terms = nonconstant[:]
    dropped_terms = [c for c in term_frame.columns if c not in terms]
    term_frame = term_frame[nonconstant]

    while True:
        design = np.column_stack([np.ones(n), term_frame[terms].to_numpy(dtype=float)]) if terms else np.ones((n, 1))
        rank = int(np.linalg.matrix_rank(design))
        if rank == design.shape[1] and n > design.shape[1]:
            break
        if terms:
            dropped_terms.append(terms.pop())
            continue
        return None
    if not terms:
        return None

    design = np.column_stack([np.ones(n), term_frame[terms].to_numpy(dtype=float)])
    coefficients, _, _, _ = np.linalg.lstsq(design, y, rcond=None)
    fitted = design @ coefficients
    residuals = y - fitted
    rss = float(np.sum(residuals ** 2))
    tss = float(np.sum((y - np.mean(y)) ** 2))
    parameter_count = int(design.shape[1])
    dof = int(n - parameter_count)
    if dof <= 0:
        return None
    mse = rss / dof
    xtx_inv = np.linalg.pinv(design.T @ design)
    standard_errors = np.sqrt(np.maximum(np.diag(xtx_inv) * mse, 0.0))
    with np.errstate(divide="ignore", invalid="ignore"):
        t_values = coefficients / standard_errors
    t_crit = float(scipy_stats.t.ppf(0.975, dof))
    p_values = 2.0 * scipy_stats.t.sf(np.abs(t_values), dof)
    ci_low = coefficients - t_crit * standard_errors
    ci_high = coefficients + t_crit * standard_errors

    r2 = 1.0 - rss / tss if tss > 0 else math.nan
    adjusted_r2 = 1.0 - (1.0 - r2) * (n - 1) / dof if math.isfinite(r2) else math.nan
    rmse = math.sqrt(rss / n)
    if parameter_count > 1 and mse > 0:
        f_stat = ((tss - rss) / (parameter_count - 1)) / mse
        model_p = float(scipy_stats.f.sf(f_stat, parameter_count - 1, dof))
    else:
        f_stat = model_p = math.nan
    aic = n * math.log(max(rss / n, 1e-300)) + 2.0 * parameter_count
    aicc = (
        aic + 2.0 * parameter_count * (parameter_count + 1.0) / (n - parameter_count - 1.0)
        if n > parameter_count + 1
        else math.inf
    )
    intercept_term_names = ["Intercept", *terms]
    rhs = " + ".join(terms)
    formula = f"{target} ~ {rhs}" if rhs else target

    coefficient_rows = []
    for term, estimate, se, t_value, p_value, low, high in zip(
        intercept_term_names,
        coefficients,
        standard_errors,
        t_values,
        p_values,
        ci_low,
        ci_high,
    ):
        coefficient_rows.append({
            "model_name": model_name,
            "role": role,
            "formula": formula,
            "term": term,
            "estimate": float(estimate),
            "std_error": float(se),
            "t_value": float(t_value),
            "p_value": float(p_value),
            "ci_low": float(low),
            "ci_high": float(high),
        })

    return {
        "name": model_name,
        "role": role,
        "formula": formula,
        "target": target,
        "base_cols": base_cols[:],
        "include_quadratic": include_quadratic,
        "terms": terms,
        "dropped_terms": dropped_terms,
        "n": n,
        "parameter_count": parameter_count,
        "dof": dof,
        "r2": float(r2),
        "adjusted_r2": float(adjusted_r2),
        "rmse": float(rmse),
        "f_statistic": float(f_stat),
        "model_p": float(model_p),
        "aic": float(aic),
        "aicc": float(aicc),
        "coefficients": coefficient_rows,
        "working": working,
        "plot_data": working,
        "y": y,
        "fitted": fitted,
        "residuals": residuals,
        "design": design,
        "xtx_inv": xtx_inv,
        "mse": float(mse),
        "t_crit": t_crit,
        "beta": coefficients,
    }


def predict_model_ci(
    model: dict[str, Any],
    new_data: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    term_frame = build_design_terms(
        new_data,
        model["base_cols"],
        model["include_quadratic"],
    )
    design = np.column_stack([
        np.ones(len(new_data)),
        term_frame[model["terms"]].to_numpy(dtype=float),
    ])
    fitted = design @ model["beta"]
    leverage = np.sum((design @ model["xtx_inv"]) * design, axis=1)
    se_mean = np.sqrt(np.maximum(leverage * model["mse"], 0.0))
    margin = model["t_crit"] * se_mean
    return fitted, fitted - margin, fitted + margin


def regression_summary_row(model: dict[str, Any], status: str = "fitted") -> dict[str, Any]:
    return {
        "model_name": model["name"],
        "role": model["role"],
        "formula": model["formula"],
        "n": model["n"],
        "parameter_count": model["parameter_count"],
        "dof": model["dof"],
        "r2": model["r2"],
        "adjusted_r2": model["adjusted_r2"],
        "rmse": model["rmse"],
        "f_statistic": model["f_statistic"],
        "model_p": model["model_p"],
        "aic": model["aic"],
        "aicc": model["aicc"],
        "dropped_terms": ";".join(model["dropped_terms"]),
        "status": status,
    }


def run_regression_pipeline(
    analysis: pd.DataFrame,
    metrics: list[str],
    correlations: pd.DataFrame,
    style: dict[str, Any],
) -> dict[str, Any]:
    target = "cracking_rate_pct"
    notes: list[str] = []
    models: list[dict[str, Any]] = []
    primary: dict[str, Any] | None = None
    plot_model: dict[str, Any] | None = None
    plot_predictor: str | None = None

    gradient_cols = []
    for col in GRADIENT_COLS:
        if col in analysis.columns:
            numeric = pd.to_numeric(analysis[col], errors="coerce")
            if numeric.notna().sum() >= 4 and numeric.nunique() >= 2:
                gradient_cols.append(col)

    linear_model: dict[str, Any] | None = None
    quadratic_model: dict[str, Any] | None = None
    if gradient_cols:
        linear_model = fit_ols_model(
            analysis, target, gradient_cols, False,
            "gradient_linear", "candidate",
        )
        if linear_model:
            models.append(linear_model)
        max_n = int(analysis[[target, *gradient_cols]].apply(pd.to_numeric, errors="coerce").dropna().shape[0])
        quad_term_count = 1 + len(gradient_cols) + len(gradient_cols) + (1 if len(gradient_cols) == 2 else 0)
        if max_n >= quad_term_count + 3:
            quadratic_model = fit_ols_model(
                analysis, target, gradient_cols, True,
                "gradient_quadratic", "candidate",
            )
            if quadratic_model:
                models.append(quadratic_model)

        requested = style["regression_model"]
        if requested == "linear":
            primary = linear_model
        elif requested == "quadratic":
            primary = quadratic_model or linear_model
            if quadratic_model is None:
                notes.append("二次回归样本量不足或无法拟合，已回退线性模型")
        else:
            if linear_model and quadratic_model:
                improvement = linear_model["aicc"] - quadratic_model["aicc"]
                primary = quadratic_model if improvement > 2.0 else linear_model
            else:
                primary = linear_model or quadratic_model
    else:
        notes.append("未找到数值型水分/肥料梯度，跳过梯度主模型")

    if primary is None:
        best_simple: dict[str, Any] | None = None
        for predictor in [m for m in metrics if m != target]:
            candidate = fit_ols_model(
                analysis, target, [predictor], False,
                f"simple_linear_{predictor}", "candidate",
            )
            if candidate:
                models.append(candidate)
                if best_simple is None or candidate["aicc"] < best_simple["aicc"]:
                    best_simple = candidate
        if best_simple:
            primary = best_simple
            primary["role"] = "primary_fallback"
            notes.append(f"使用与裂果率单变量拟合最优的指标作为替代主模型：{best_simple['base_cols'][0]}")
    else:
        primary["role"] = "primary"

    if primary:
        for coefficient_row in primary["coefficients"]:
            coefficient_row["role"] = primary["role"]

    candidate_predictors: list[str] = []
    for col in [*GRADIENT_COLS, *[m for m in metrics if m != target]]:
        if col in analysis.columns and pd.to_numeric(analysis[col], errors="coerce").nunique() >= 2:
            if col not in candidate_predictors:
                candidate_predictors.append(col)

    requested_predictor = style.get("primary_predictor")
    if requested_predictor and requested_predictor in candidate_predictors:
        plot_predictor = requested_predictor
    elif "water_level" in candidate_predictors:
        plot_predictor = "water_level"
    elif "fertilizer_level" in candidate_predictors:
        plot_predictor = "fertilizer_level"
    elif not correlations.empty:
        target_corr = correlations[
            (correlations["metric_1"] == target) | (correlations["metric_2"] == target)
        ].copy()
        if not target_corr.empty:
            target_corr["abs_r"] = target_corr["pearson_r"].abs()
            target_corr = target_corr.sort_values("abs_r", ascending=False)
            for row in target_corr.itertuples(index=False):
                other = row.metric_2 if row.metric_1 == target else row.metric_1
                if other in candidate_predictors:
                    plot_predictor = other
                    break
    if plot_predictor is None and candidate_predictors:
        plot_predictor = candidate_predictors[0]

    if plot_predictor:
        plot_linear = fit_ols_model(
            analysis, target, [plot_predictor], False,
            "plot_simple_linear", "fit_plot",
        )
        plot_quadratic = fit_ols_model(
            analysis, target, [plot_predictor], True,
            "plot_simple_quadratic", "fit_plot",
        )
        if plot_linear:
            models.append(plot_linear)
        if plot_quadratic:
            models.append(plot_quadratic)
        degree = str(style["fit_plot_degree"])
        if degree == "1":
            plot_model = plot_linear
        elif degree == "2":
            plot_model = plot_quadratic or plot_linear
            if plot_quadratic is None:
                notes.append(f"{plot_predictor} 二次拟合不可用，图中改用线性拟合")
        else:
            if plot_linear and plot_quadratic and (plot_linear["aicc"] - plot_quadratic["aicc"] > 2.0):
                plot_model = plot_quadratic
            else:
                plot_model = plot_linear or plot_quadratic

    summary_rows = [regression_summary_row(model) for model in models]
    summary_df = pd.DataFrame(summary_rows)
    coefficient_rows: list[dict[str, Any]] = []
    for model in models:
        coefficient_rows.extend(model["coefficients"])
    coefficients_df = pd.DataFrame(coefficient_rows)

    prediction_df = pd.DataFrame()
    if primary:
        working = primary["working"]
        prediction_df = pd.DataFrame({
            "sample_id": working["sample_id"].astype(str) if "sample_id" in working.columns else np.arange(1, len(working) + 1),
            "treatment": working["treatment_resolved"].astype(str) if "treatment_resolved" in working.columns else "",
            "observed": primary["y"],
            "predicted": primary["fitted"],
            "residual": primary["residuals"],
        })

    return {
        "primary": primary,
        "plot_model": plot_model,
        "plot_predictor": plot_predictor,
        "models": models,
        "summary": summary_df,
        "coefficients": coefficients_df,
        "predictions": prediction_df,
        "notes": notes,
    }


def configure_matplotlib(style: dict[str, Any]) -> str | None:
    language = style.get("language", "zh")
    installed_names = {font.name for font in font_manager.fontManager.ttflist}
    font_warning: str | None = None
    if language == "zh":
        candidates = [
            "Microsoft YaHei",
            "SimHei",
            "Noto Sans CJK SC",
            "Source Han Sans SC",
            "WenQuanYi Micro Hei",
            "Arial Unicode MS",
            "DejaVu Sans",
        ]
        chosen = next((name for name in candidates if name in installed_names), "DejaVu Sans")
        if chosen == "DejaVu Sans":
            font_warning = "未找到中文字体，图中中文可能显示为方框；请安装 Microsoft YaHei 或 Noto Sans CJK SC。"
    else:
        candidates = ["Arial", "Liberation Sans", "DejaVu Sans"]
        chosen = next((name for name in candidates if name in installed_names), "DejaVu Sans")
        font_warning = None
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": [chosen, "DejaVu Sans"],
        "axes.unicode_minus": False,
        "svg.fonttype": "none",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titlesize": 13,
        "axes.labelsize": 11,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 8,
    })
    return font_warning


def save_figure(fig: plt.Figure, base_path: Path, formats: list[str], dpi: int) -> list[str]:
    created: list[str] = []
    for fmt in formats:
        path = base_path.with_suffix(f".{fmt}")
        kwargs: dict[str, Any] = {
            "bbox_inches": "tight",
            "facecolor": "white",
        }
        if fmt.lower() == "png":
            kwargs["dpi"] = dpi
        fig.savefig(path, **kwargs)
        created.append(str(path))
    plt.close(fig)
    return created


def format_p_value(p_value: float) -> str:
    if not math.isfinite(p_value):
        return "NA"
    if p_value < 0.001:
        return "<0.001"
    return f"{p_value:.4f}"


def plot_cracking_rate_bar(
    analysis: pd.DataFrame,
    letters_df: pd.DataFrame,
    treatments: list[str],
    style: dict[str, Any],
    figures_dir: Path,
) -> list[str]:
    metric = "cracking_rate_pct"
    sub = letters_df[letters_df["metric"] == metric].copy()
    if sub.empty:
        return []
    sub["order"] = sub["treatment"].map({name: idx for idx, name in enumerate(treatments)})
    sub = sub.sort_values("order")
    names = sub["treatment"].astype(str).tolist()
    means = sub["mean"].to_numpy(dtype=float)
    error_col = style.get("error_bar", "se")
    errors = sub[error_col].fillna(0.0).to_numpy(dtype=float) if error_col in sub else sub["se"].fillna(0.0).to_numpy(dtype=float)
    letters = sub["letter"].astype(str).tolist()

    palette = style.get("palette") or DEFAULT_STYLE["palette"]
    colors = [palette[i % len(palette)] for i in range(len(names))]
    fig_width = max(6.2, 1.7 * len(names) + 2.2)
    fig, ax = plt.subplots(figsize=(fig_width, 4.8))
    x_positions = np.arange(len(names), dtype=float)
    bars = ax.bar(
        x_positions,
        means,
        yerr=errors,
        width=0.62,
        color=colors,
        alpha=0.86,
        edgecolor="#25313C",
        linewidth=0.7,
        capsize=3.5,
        error_kw={"elinewidth": 1.0, "ecolor": "#25313C", "capthick": 1.0},
        zorder=2,
    )
    rng = np.random.default_rng(SEED)
    max_point = float(np.nanmax(means + errors)) if len(means) else 0.0
    for idx, treatment in enumerate(names):
        values = pd.to_numeric(
            analysis.loc[analysis["treatment_resolved"] == treatment, metric],
            errors="coerce",
        ).dropna().to_numpy(dtype=float)
        if len(values):
            jitter = rng.uniform(-0.13, 0.13, size=len(values))
            ax.scatter(
                np.full(len(values), x_positions[idx]) + jitter,
                values,
                s=24,
                color="#17212B",
                alpha=0.72,
                edgecolors="white",
                linewidths=0.4,
                zorder=3,
            )
            max_point = max(max_point, float(np.max(values)))

    y_limits = style.get("y_limits")
    if isinstance(y_limits, list) and len(y_limits) == 2 and all(isinstance(v, (int, float)) for v in y_limits):
        ax.set_ylim(float(y_limits[0]), float(y_limits[1]))
        y_low, y_high = float(y_limits[0]), float(y_limits[1])
    else:
        y_low = 0.0
        y_high = max(1.0, max_point * 1.23)
        ax.set_ylim(y_low, y_high)
    span = max(y_high - y_low, 1e-9)
    for idx, letter in enumerate(letters):
        if letter:
            top = means[idx] + (errors[idx] if math.isfinite(errors[idx]) else 0.0)
            ax.text(
                x_positions[idx],
                min(y_high - 0.01 * span, top + 0.035 * span),
                letter,
                ha="center",
                va="bottom",
                fontsize=11,
                fontweight="bold",
                color="#17212B",
            )
    ax.set_xticks(x_positions)
    ax.set_xticklabels(names, rotation=0 if len(names) <= 5 else 25, ha="center" if len(names) <= 5 else "right")
    ax.set_xlabel("水肥处理" if style.get("language") == "zh" else "Water-fertilizer treatment")
    ax.set_ylabel(metric_label(metric, style.get("language", "zh")))
    titles = style.get("figure_titles") or {}
    ax.set_title(titles.get("cracking_rate_bar", DEFAULT_STYLE["figure_titles"]["cracking_rate_bar"]), pad=12)
    ax.grid(axis="y", color="#DDE3E8", linewidth=0.7, alpha=0.8, zorder=0)
    ax.set_axisbelow(True)
    return save_figure(
        fig,
        figures_dir / "01_cracking_rate_bar",
        style["formats"],
        int(style["dpi"]),
    )


def plot_correlation_heatmap(
    correlation_result: dict[str, pd.DataFrame],
    style: dict[str, Any],
    figures_dir: Path,
) -> list[str]:
    matrix = correlation_result["pearson_r"].copy()
    p_matrix = correlation_result["pearson_p"].reindex(index=matrix.index, columns=matrix.columns)
    if matrix.empty or matrix.shape[0] < 2:
        return []
    language = style.get("language", "zh")
    labels = [metric_label(metric, language) for metric in matrix.index]
    n_metrics = len(labels)
    size = min(12.0, max(6.4, 0.95 * n_metrics + 2.4))
    fig, ax = plt.subplots(figsize=(size, max(5.2, 0.82 * size)))
    image = ax.imshow(
        matrix.to_numpy(dtype=float),
        cmap=style.get("heatmap_cmap", "RdBu_r"),
        vmin=-1.0,
        vmax=1.0,
        interpolation="nearest",
        aspect="equal",
    )
    ticks = np.arange(n_metrics)
    ax.set_xticks(ticks)
    ax.set_yticks(ticks)
    ax.set_xticklabels(labels, rotation=35, ha="right", rotation_mode="anchor")
    ax.set_yticklabels(labels)
    ax.spines[:].set_visible(False)
    if n_metrics > 1:
        for boundary in np.arange(-0.5, n_metrics, 1.0):
            ax.axhline(boundary, color="white", linewidth=0.6, alpha=0.8)
            ax.axvline(boundary, color="white", linewidth=0.6, alpha=0.8)
    for row_idx in range(n_metrics):
        for col_idx in range(n_metrics):
            value = float(matrix.iat[row_idx, col_idx])
            if not math.isfinite(value):
                text = "—"
                text_color = "#1F2933"
            else:
                if row_idx == col_idx:
                    stars = ""
                else:
                    stars = p_stars(float(p_matrix.iat[row_idx, col_idx]))
                text = f"{value:.2f}{stars}"
                text_color = "white" if abs(value) >= 0.58 else "#17212B"
            ax.text(
                col_idx,
                row_idx,
                text,
                ha="center",
                va="center",
                color=text_color,
                fontsize=8.5,
                fontweight="bold" if row_idx == col_idx else "normal",
            )
    colorbar = fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
    colorbar.set_label("Pearson r", rotation=90)
    colorbar.set_ticks([-1.0, -0.5, 0.0, 0.5, 1.0])
    titles = style.get("figure_titles") or {}
    ax.set_title(titles.get("correlation_heatmap", DEFAULT_STYLE["figure_titles"]["correlation_heatmap"]), pad=14)
    fig.text(
        0.5,
        0.015,
        "注：* P<0.05，** P<0.01，*** P<0.001（Pearson 双侧检验）" if language == "zh"
        else "Note: * P<0.05, ** P<0.01, *** P<0.001 (two-sided Pearson test)",
        ha="center",
        va="bottom",
        fontsize=8,
        color="#4A5560",
    )
    plt.tight_layout(rect=(0, 0.04, 1, 1))
    return save_figure(
        fig,
        figures_dir / "02_correlation_heatmap",
        style["formats"],
        int(style["dpi"]),
    )


def equation_text(model: dict[str, Any]) -> str:
    predictor = model["base_cols"][0] if model["base_cols"] else "x"
    pieces = []
    for row in model["coefficients"]:
        term = row["term"]
        coef = float(row["estimate"])
        if term == "Intercept":
            continue
        if term == predictor:
            variable = "x"
        elif term == f"{predictor}^2":
            variable = "x²"
        else:
            variable = term
        if not pieces:
            if coef < 0:
                pieces.append(f"− {abs(coef):.4g}{variable}")
            else:
                pieces.append(f"{coef:.4g}{variable}")
        else:
            sign = "+" if coef >= 0 else "−"
            pieces.append(f" {sign} {abs(coef):.4g}{variable}")
    intercept = next(
        (float(row["estimate"]) for row in model["coefficients"] if row["term"] == "Intercept"),
        0.0,
    )
    rhs = "".join(pieces) if pieces else "0"
    return f"y = {intercept:.4g}" + (f" {rhs}" if rhs else "")


def plot_regression_fit(
    regression_result: dict[str, Any],
    style: dict[str, Any],
    figures_dir: Path,
) -> list[str]:
    model = regression_result.get("plot_model")
    predictor = regression_result.get("plot_predictor")
    if not model or not predictor:
        return []
    data = model["plot_data"]
    x_values = pd.to_numeric(data[predictor], errors="coerce").to_numpy(dtype=float)
    y_values = model["y"]
    palette = style.get("palette") or DEFAULT_STYLE["palette"]
    treatments = (
        data["treatment_resolved"].astype(str).tolist()
        if "treatment_resolved" in data.columns
        else ["All"] * len(data)
    )
    ordered_treatments = list(dict.fromkeys(treatments))
    color_map = {name: palette[i % len(palette)] for i, name in enumerate(ordered_treatments)}
    plot_x_values = x_values.copy()
    x_span = float(np.nanmax(x_values) - np.nanmin(x_values)) if len(x_values) else 0.0
    if x_span > 0 and len(np.unique(x_values)) < len(x_values):
        jitter_rng = np.random.default_rng(SEED + 19)
        plot_x_values = x_values + jitter_rng.uniform(
            -0.015 * x_span,
            0.015 * x_span,
            size=len(x_values),
        )

    fig, ax = plt.subplots(figsize=(6.8, 5.1))
    for treatment in ordered_treatments:
        mask = np.array([t == treatment for t in treatments])
        ax.scatter(
            plot_x_values[mask],
            y_values[mask],
            s=40,
            color=color_map[treatment],
            alpha=0.82,
            edgecolors="white",
            linewidths=0.55,
            label=treatment,
            zorder=3,
        )
    grid = np.linspace(float(np.min(x_values)), float(np.max(x_values)), 220)
    grid_frame = pd.DataFrame({predictor: grid})
    fitted, ci_low, ci_high = predict_model_ci(model, grid_frame)
    ax.fill_between(grid, ci_low, ci_high, color="#52616B", alpha=0.16, linewidth=0, label="95% CI")
    ax.plot(grid, fitted, color="#17212B", linewidth=2.0, label="Fit", zorder=4)
    language = style.get("language", "zh")
    ax.set_xlabel(metric_label(predictor, language))
    ax.set_ylabel(metric_label("cracking_rate_pct", language))
    titles = style.get("figure_titles") or {}
    ax.set_title(titles.get("regression_fit", DEFAULT_STYLE["figure_titles"]["regression_fit"]), pad=12)
    annotation = "\n".join([
        equation_text(model),
        f"R² = {model['r2']:.3f}",
        f"P {format_p_value(model['model_p'])}" if model["model_p"] < 0.001 else f"P = {format_p_value(model['model_p'])}",
        f"n = {model['n']}",
    ])
    ax.text(
        0.025,
        0.97,
        annotation,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=9,
        bbox={"boxstyle": "round,pad=0.42", "facecolor": "white", "edgecolor": "#CBD5DC", "alpha": 0.9},
    )
    ax.grid(color="#E2E8ED", linewidth=0.7, alpha=0.8)
    if 1 < len(ordered_treatments) <= 12:
        ax.legend(frameon=False, ncol=2, loc="best")
    return save_figure(
        fig,
        figures_dir / "03_cracking_rate_regression_fit",
        style["formats"],
        int(style["dpi"]),
    )


def plot_observed_vs_predicted(
    regression_result: dict[str, Any],
    style: dict[str, Any],
    figures_dir: Path,
) -> list[str]:
    model = regression_result.get("primary")
    predictions = regression_result.get("predictions")
    if not model or predictions is None or predictions.empty:
        return []
    observed = predictions["observed"].to_numpy(dtype=float)
    predicted = predictions["predicted"].to_numpy(dtype=float)
    treatments = predictions["treatment"].astype(str).tolist() if "treatment" in predictions.columns else ["All"] * len(predictions)
    ordered_treatments = list(dict.fromkeys(treatments))
    palette = style.get("palette") or DEFAULT_STYLE["palette"]
    color_map = {name: palette[i % len(palette)] for i, name in enumerate(ordered_treatments)}
    fig, ax = plt.subplots(figsize=(5.6, 5.2))
    for treatment in ordered_treatments:
        mask = np.array([t == treatment for t in treatments])
        ax.scatter(
            predicted[mask],
            observed[mask],
            s=40,
            color=color_map[treatment],
            alpha=0.82,
            edgecolors="white",
            linewidths=0.55,
            label=treatment,
            zorder=3,
        )
    all_values = np.concatenate([observed, predicted])
    low = float(np.nanmin(all_values))
    high = float(np.nanmax(all_values))
    margin = max((high - low) * 0.08, 0.5)
    low -= margin
    high += margin
    ax.plot([low, high], [low, high], linestyle="--", color="#52616B", linewidth=1.3, label="1:1")
    ax.set_xlim(low, high)
    ax.set_ylim(low, high)
    language = style.get("language", "zh")
    ax.set_xlabel("预测裂果率 (%)" if language == "zh" else "Predicted cracking rate (%)")
    ax.set_ylabel("观测裂果率 (%)" if language == "zh" else "Observed cracking rate (%)")
    titles = style.get("figure_titles") or {}
    ax.set_title(titles.get("observed_vs_predicted", DEFAULT_STYLE["figure_titles"]["observed_vs_predicted"]), pad=12)
    annotation = "\n".join([
        model["formula"],
        f"R² = {model['r2']:.3f}",
        f"调整 R² = {model['adjusted_r2']:.3f}" if language == "zh" else f"Adj. R² = {model['adjusted_r2']:.3f}",
        f"RMSE = {model['rmse']:.3f}",
        f"n = {model['n']}",
    ])
    ax.text(
        0.025,
        0.97,
        annotation,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=8.5,
        bbox={"boxstyle": "round,pad=0.42", "facecolor": "white", "edgecolor": "#CBD5DC", "alpha": 0.9},
    )
    ax.grid(color="#E2E8ED", linewidth=0.7, alpha=0.8)
    if 1 < len(ordered_treatments) <= 12:
        ax.legend(frameon=False, ncol=2, loc="lower right")
    return save_figure(
        fig,
        figures_dir / "04_cracking_rate_observed_vs_predicted",
        style["formats"],
        int(style["dpi"]),
    )


def write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8-sig")


def write_json(payload: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def md_escape(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    header_line = "| " + " | ".join(md_escape(h) for h in headers) + " |"
    separator = "| " + " | ".join("---" for _ in headers) + " |"
    lines = [header_line, separator]
    for row in rows:
        lines.append("| " + " | ".join(md_escape(v) for v in row) + " |")
    return "\n".join(lines)


def write_reproducible_bundle(
    output_dir: Path,
    input_path: Path,
    style: dict[str, Any],
    mapping: dict[str, str] | None,
    sheet: str | int | None,
) -> Path:
    code_dir = output_dir / "reproducible_code"
    if code_dir.exists():
        shutil.rmtree(code_dir)
    code_dir.mkdir(parents=True)

    script_destination = code_dir / "analyze_trial.py"
    shutil.copy2(Path(__file__).resolve(), script_destination)
    requirements_source = Path(__file__).resolve().parents[1] / "requirements.txt"
    if requirements_source.exists():
        shutil.copy2(requirements_source, code_dir / "requirements.txt")

    raw_copy = code_dir / f"input_raw{input_path.suffix.lower()}"
    shutil.copy2(input_path, raw_copy)
    write_json(style, code_dir / "effective_style_config.json")
    if mapping:
        write_json(mapping, code_dir / "effective_mapping.json")

    command_parts = [
        "python",
        "analyze_trial.py",
        "--input",
        f'"{raw_copy.name}"',
        "--output-dir",
        '"../reproduced_output"',
        "--style-config",
        '"effective_style_config.json"',
    ]
    if mapping:
        command_parts.extend(["--mapping", '"effective_mapping.json"'])
    if sheet is not None:
        command_parts.extend(["--sheet", f'"{sheet}"'])
    command = " ".join(command_parts)

    powershell = "\n".join([
        "$ErrorActionPreference = 'Stop'",
        "Set-Location -LiteralPath $PSScriptRoot",
        "python -m pip install -r requirements.txt",
        command,
        "",
    ])
    shell = "\n".join([
        "#!/usr/bin/env sh",
        "set -eu",
        'cd "$(dirname "$0")"',
        "python -m pip install -r requirements.txt",
        command,
        "",
    ])
    (code_dir / "run_reproduction.ps1").write_text(powershell, encoding="utf-8-sig")
    (code_dir / "run_reproduction.sh").write_text(shell, encoding="utf-8")
    (code_dir / "reproduce_command.txt").write_text(command + "\n", encoding="utf-8")
    return code_dir


def build_report(context: dict[str, Any]) -> str:
    prepared = context["prepared"]
    summary = prepared["summary"]
    anova = context["anova"]
    comparisons = context["comparisons"]
    correlations = context["correlation"]["long"]
    regression = context["regression"]
    style = context["style"]
    output_dir = context["output_dir"]
    font_warning = context.get("font_warning")

    lines: list[str] = [
        "# 柑橘水肥试验数据分析报告",
        "",
        f"- 生成时间（UTC）：{context['created_at_utc']}",
        f"- 输入文件：{context['input_path'].name}",
        f"- 输入 SHA-256：{context['input_sha256']}",
        f"- 结果目录：{output_dir}",
        "",
        "## 1. 数据校验",
        "",
        f"- 原始记录数：{summary['total_rows']}",
        f"- 通过重复与无效记录清理后的记录数：{summary['rows_after_duplicate_and_invalid_cleaning']}",
        f"- 最终分析记录数：{summary['rows_in_final_analysis']}",
        f"- 共排除记录数：{summary['excluded_rows_total']}",
        f"- 标记异常观测值：{summary['outlier_flags_total']} 个（涉及 {summary['outlier_rows_flagged']} 行）",
        f"- 因 --remove-outliers 删除的异常行：{summary['outlier_rows_removed']}",
        "",
    ]
    if summary["exclusion_counts"]:
        rows = [[key, value] for key, value in sorted(summary["exclusion_counts"].items())]
        lines.extend([
            md_table(["排除原因", "涉及行数"], rows),
            "",
            "所有被排除的原始行均保存在 excluded_rows.csv，逐单元格问题保存在 tables/qc_issues.csv。",
            "",
        ])
    else:
        lines.extend(["未发现需要整行排除的重复或无效记录。", ""])
    if summary.get("mapping_notes"):
        lines.append("列映射提示：")
        for note in summary["mapping_notes"]:
            lines.append(f"- {note}")
        lines.append("")

    missing = prepared["missing"]
    numeric_missing = missing[
        (missing["raw_missing"] > 0)
        | (missing["invalid_numeric"] > 0)
        | (missing["out_of_range"] > 0)
    ]
    if not numeric_missing.empty:
        rows = [
            [
                row.column,
                row.raw_missing,
                row.invalid_numeric,
                row.out_of_range,
                row.valid_in_analysis,
            ]
            for row in numeric_missing.itertuples(index=False)
        ]
        lines.extend([
            "存在缺失或无效值的列：",
            "",
            md_table(["列", "原始缺失", "非数值", "越界", "最终有效值"], rows),
            "",
        ])

    lines.extend([
        "## 2. 分组描述统计与方差分析",
        "",
        f"显著性水平 alpha = {style['alpha']}。每项指标先做 Shapiro-Wilk 与 Levene 诊断；方差齐时采用单因素 ANOVA + Tukey HSD，方差不齐时采用 Welch ANOVA + Games-Howell。",
        "",
    ])
    if not anova.empty:
        rows = []
        for row in anova.itertuples(index=False):
            rows.append([
                row.metric_label,
                row.groups_included,
                row.n_total,
                row.selected_method,
                "NA" if not math.isfinite(float(row.selected_f)) else f"{row.selected_f:.4f}",
                format_p_value(float(row.selected_p)),
                "是" if row.significant else "否",
            ])
        lines.extend([
            md_table(["指标", "组数", "n", "方法", "F", "P", "显著"], rows),
            "",
        ])
    significant_pairs = comparisons[comparisons["significant"]].copy() if not comparisons.empty else pd.DataFrame()
    if not significant_pairs.empty:
        significant_pairs["abs_diff"] = significant_pairs["mean_difference"].abs()
        significant_pairs = significant_pairs.sort_values(["p_adj", "abs_diff"], ascending=[True, False]).head(20)
        rows = []
        for row in significant_pairs.itertuples(index=False):
            rows.append([
                row.metric_label,
                f"{row.group_1} vs {row.group_2}",
                f"{row.mean_difference:.4g}",
                format_p_value(float(row.p_adj)),
                row.method,
            ])
        lines.extend([
            "显著多重比较（按校正 P 排序，最多列出前 20 对；完整结果见 tables/multiple_comparisons.csv）：",
            "",
            md_table(["指标", "比较", "均值差", "校正 P", "方法"], rows),
            "",
        ])
    else:
        lines.extend(["多重比较未发现校正 P < alpha 的处理对。", ""])

    lines.extend([
        "## 3. 相关性分析",
        "",
        "热力图使用 Pearson r；同时导出 Spearman rho 与 BH-FDR 校正 P。",
        "",
    ])
    if not correlations.empty:
        corr_sorted = correlations.copy()
        corr_sorted["abs_r"] = corr_sorted["pearson_r"].abs()
        corr_sorted = corr_sorted.sort_values("abs_r", ascending=False).head(10)
        rows = []
        for row in corr_sorted.itertuples(index=False):
            rows.append([
                row.label_1,
                row.label_2,
                row.n,
                "NA" if not math.isfinite(float(row.pearson_r)) else f"{row.pearson_r:.4f}",
                format_p_value(float(row.pearson_p)),
                "NA" if not math.isfinite(float(row.spearman_rho)) else f"{row.spearman_rho:.4f}",
            ])
        lines.extend([
            md_table(["指标 1", "指标 2", "n", "Pearson r", "P", "Spearman rho"], rows),
            "",
        ])
    else:
        lines.extend(["有效指标不足 2 个，未计算相关性。", ""])

    lines.extend([
        "## 4. 裂果率回归",
        "",
    ])
    primary = regression.get("primary")
    if primary:
        lines.extend([
            f"- 主模型：{primary['formula']}",
            f"- 样本量：{primary['n']}",
            f"- R² = {primary['r2']:.4f}；调整 R² = {primary['adjusted_r2']:.4f}",
            f"- RMSE = {primary['rmse']:.4f}；整体 P {format_p_value(primary['model_p'])}",
            f"- AICc = {primary['aicc']:.4f}",
            "",
        ])
        rows = []
        for row in primary["coefficients"]:
            rows.append([
                row["term"],
                f"{row['estimate']:.5g}",
                f"{row['std_error']:.5g}",
                format_p_value(float(row["p_value"])),
            ])
        lines.extend([
            md_table(["项", "估计值", "标准误", "P"], rows),
            "",
        ])
    else:
        lines.extend(["模型样本量不足或缺少可用预测变量，未拟合裂果率回归模型。", ""])
    if regression.get("notes"):
        for note in regression["notes"]:
            lines.append(f"- 提示：{note}")
        lines.append("")

    lines.extend([
        "## 5. 输出文件",
        "",
        "- tables/descriptive_statistics.csv：描述统计",
        "- tables/anova_results.csv：ANOVA 与假设诊断",
        "- tables/multiple_comparisons.csv：成对多重比较",
        "- tables/significance_letters.csv：紧凑显著性字母",
        "- tables/correlation_long.csv 及矩阵 CSV：相关性与 P/FDR",
        "- tables/regression_summary.csv、tables/regression_coefficients.csv、tables/regression_predictions.csv：回归结果",
        "- figures/01_cracking_rate_bar.*：裂果率柱状图",
        "- figures/02_correlation_heatmap.*：相关性热力图",
        "- figures/03_cracking_rate_regression_fit.*：回归拟合图",
        "- figures/04_cracking_rate_observed_vs_predicted.*：观测值—预测值图",
        "- reproducible_code/：脚本、依赖、输入快照、有效配置与复现命令",
        "",
        "## 6. 解释边界",
        "",
        "- 异常值默认只标记、不删除；只有当运行参数明确启用 --remove-outliers 时才会从分析中排除。",
        "- 相关性与回归结果描述统计关联，不能仅凭本报告作因果推断。",
        "- 如果样本量小、重复不足或模型拟合不稳定，应结合试验设计复核并补充独立重复。",
        "",
    ])
    if font_warning:
        lines.extend(["## 7. 字体警告", "", f"- {font_warning}", ""])
    return "\n".join(lines)


def write_manifest(
    output_dir: Path,
    input_path: Path,
    input_sha256: str,
    style: dict[str, Any],
    summary: dict[str, Any],
    warnings_list: list[str],
) -> Path:
    files = []
    manifest_path = output_dir / "reproducibility_manifest.json"
    for path in sorted(output_dir.rglob("*")):
        if not path.is_file() or path.resolve() == manifest_path.resolve():
            continue
        files.append({
            "path": path.relative_to(output_dir).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        })
    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "input": {
            "file_name": input_path.name,
            "sha256": input_sha256,
        },
        "software": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "matplotlib": matplotlib.__version__,
        },
        "effective_style": style,
        "seed": SEED,
        "dataset_summary": summary,
        "warnings": warnings_list,
        "files": files,
    }
    write_json(manifest, manifest_path)
    return manifest_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="柑橘水肥试验数据校验、统计分析与高清绘图",
    )
    parser.add_argument("--input", required=True, help="原始 CSV/TSV/XLSX 文件")
    parser.add_argument("--output-dir", required=True, help="结果输出目录")
    parser.add_argument("--mapping", help="列名映射 JSON")
    parser.add_argument("--style-config", help="绘图与统计参数 JSON")
    parser.add_argument("--sheet", help="Excel 工作表名称或索引")
    parser.add_argument("--alpha", type=float, default=None)
    parser.add_argument("--dpi", type=int, default=None)
    parser.add_argument("--formats", default=None, help="逗号分隔：png,svg,pdf")
    parser.add_argument("--language", choices=["zh", "en"], default=None)
    parser.add_argument("--error-bar", choices=["se", "sd"], default=None)
    parser.add_argument("--outlier-threshold", type=float, default=None)
    outlier_group = parser.add_mutually_exclusive_group()
    outlier_group.add_argument("--remove-outliers", dest="remove_outliers", action="store_true")
    outlier_group.add_argument("--keep-outliers", dest="remove_outliers", action="store_false")
    parser.set_defaults(remove_outliers=None)
    parser.add_argument("--regression-model", choices=["auto", "linear", "quadratic"], default=None)
    parser.add_argument("--fit-plot-degree", choices=["auto", "1", "2"], default=None)
    parser.add_argument("--primary-predictor", default=None)
    return parser.parse_args(argv)


def merge_style(args: argparse.Namespace) -> dict[str, Any]:
    style = json.loads(json.dumps(DEFAULT_STYLE, ensure_ascii=False))
    if args.style_config:
        config_path = Path(args.style_config)
        if not config_path.exists():
            raise FileNotFoundError(f"样式配置不存在：{config_path}")
        loaded = json.loads(config_path.read_text(encoding="utf-8-sig"))
        if not isinstance(loaded, dict):
            raise ValueError("样式配置必须是 JSON 对象")
        for key, value in loaded.items():
            if key == "figure_titles" and isinstance(value, dict):
                style[key].update(value)
            else:
                style[key] = value

    overrides = {
        "alpha": args.alpha,
        "dpi": args.dpi,
        "language": args.language,
        "error_bar": args.error_bar,
        "outlier_threshold": args.outlier_threshold,
        "remove_outliers": args.remove_outliers,
        "regression_model": args.regression_model,
        "fit_plot_degree": args.fit_plot_degree,
        "primary_predictor": args.primary_predictor,
    }
    for key, value in overrides.items():
        if value is not None:
            style[key] = value
    if args.formats:
        style["formats"] = [item.strip().lower() for item in args.formats.split(",") if item.strip()]

    style["alpha"] = float(style["alpha"])
    style["dpi"] = int(style["dpi"])
    style["outlier_threshold"] = float(style["outlier_threshold"])
    style["formats"] = [str(f).lower() for f in style["formats"]]
    style["fit_plot_degree"] = str(style["fit_plot_degree"])
    if not (0.0 < style["alpha"] < 1.0):
        raise ValueError("alpha 必须在 0 和 1 之间")
    if style["dpi"] < 72:
        raise ValueError("dpi 不能小于 72")
    if not style["formats"] or any(fmt not in {"png", "svg", "pdf"} for fmt in style["formats"]):
        raise ValueError("formats 仅支持 png、svg、pdf")
    if style["error_bar"] not in {"se", "sd"}:
        raise ValueError("error_bar 必须是 se 或 sd")
    if style["outlier_threshold"] <= 0:
        raise ValueError("outlier_threshold 必须大于 0")
    if style["language"] not in {"zh", "en"}:
        raise ValueError("language 必须是 zh 或 en")
    if style["regression_model"] not in {"auto", "linear", "quadratic"}:
        raise ValueError("regression_model 无效")
    if style["fit_plot_degree"] not in {"auto", "1", "2"}:
        raise ValueError("fit_plot_degree 无效")
    if not isinstance(style.get("palette"), list) or not style["palette"]:
        style["palette"] = DEFAULT_STYLE["palette"][:]
    if not isinstance(style.get("treatment_order", []), list):
        raise ValueError("treatment_order 必须是数组")
    y_limits = style.get("y_limits")
    if y_limits is not None:
        if (
            not isinstance(y_limits, list)
            or len(y_limits) != 2
            or not all(isinstance(v, (int, float)) for v in y_limits)
            or float(y_limits[0]) >= float(y_limits[1])
        ):
            raise ValueError("y_limits 必须为 [下限, 上限] 且下限小于上限")
    return style


def parse_sheet_argument(sheet: str | None) -> str | int | None:
    if sheet is None:
        return None
    if re.fullmatch(r"\d+", sheet.strip()):
        return int(sheet.strip())
    return sheet


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    style = merge_style(args)
    input_path = Path(args.input).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = output_dir / "tables"
    figures_dir = output_dir / "figures"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    mapping: dict[str, str] | None = None
    if args.mapping:
        mapping_path = Path(args.mapping)
        if not mapping_path.exists():
            raise FileNotFoundError(f"映射文件不存在：{mapping_path}")
        loaded_mapping = json.loads(mapping_path.read_text(encoding="utf-8-sig"))
        if not isinstance(loaded_mapping, dict):
            raise ValueError("映射文件必须是 JSON 对象")
        mapping = {str(k): str(v) for k, v in loaded_mapping.items()}

    sheet = parse_sheet_argument(args.sheet)
    raw = read_raw_table(input_path, sheet)
    input_sha256 = sha256_file(input_path)
    prepared = prepare_data(
        raw,
        mapping=mapping,
        outlier_threshold=style["outlier_threshold"],
        remove_outliers=bool(style["remove_outliers"]),
    )
    if prepared["analysis"].empty:
        raise ValueError(
            "清理后没有可用于分析的数据。请检查 cracking_rate_pct、处理/梯度列及生理指标；"
            f"当前排除统计：{prepared['summary']['exclusion_counts']}"
        )

    treatments = compute_treatment_order(
        prepared["analysis"],
        style.get("treatment_order"),
    )
    descriptive = descriptive_statistics(
        prepared["analysis"],
        treatments,
        prepared["metrics"],
        style["alpha"],
    )
    anova, comparisons, letters, strongest = run_anova_pipeline(
        prepared["analysis"],
        treatments,
        prepared["metrics"],
        descriptive,
        style["alpha"],
    )
    correlation = correlation_analysis(prepared["analysis"], prepared["metrics"])
    regression = run_regression_pipeline(
        prepared["analysis"],
        prepared["metrics"],
        correlation["long"],
        style,
    )

    font_warning = configure_matplotlib(style)
    warning_messages: list[str] = []
    if font_warning:
        warning_messages.append(font_warning)
    warning_messages.extend(regression.get("notes", []))

    prepared["clean"].to_csv(output_dir / "clean_data.csv", index=False, encoding="utf-8-sig")
    prepared["analysis"].to_csv(output_dir / "analysis_data.csv", index=False, encoding="utf-8-sig")
    prepared["excluded"].to_csv(output_dir / "excluded_rows.csv", index=False, encoding="utf-8-sig")
    write_json(prepared["summary"], output_dir / "data_quality_summary.json")

    write_csv(prepared["missing"], tables_dir / "missing_values.csv")
    write_csv(prepared["qc_issues"], tables_dir / "qc_issues.csv")
    write_csv(prepared["outliers"], tables_dir / "outlier_flags.csv")
    write_csv(descriptive, tables_dir / "descriptive_statistics.csv")
    write_csv(anova, tables_dir / "anova_results.csv")
    write_csv(comparisons, tables_dir / "multiple_comparisons.csv")
    write_csv(letters, tables_dir / "significance_letters.csv")
    write_csv(strongest, tables_dir / "significant_pairwise_comparisons.csv")
    write_csv(correlation["long"], tables_dir / "correlation_long.csv")

    for key, filename in [
        ("pearson_r", "correlation_pearson_r.csv"),
        ("pearson_p", "correlation_pearson_p.csv"),
        ("spearman_rho", "correlation_spearman_rho.csv"),
        ("spearman_p", "correlation_spearman_p.csv"),
    ]:
        matrix = correlation[key].copy()
        matrix.index.name = "metric"
        write_csv(matrix.reset_index(), tables_dir / filename)

    write_csv(regression["summary"], tables_dir / "regression_summary.csv")
    write_csv(regression["coefficients"], tables_dir / "regression_coefficients.csv")
    write_csv(regression["predictions"], tables_dir / "regression_predictions.csv")

    figure_paths: list[str] = []
    figure_paths.extend(plot_cracking_rate_bar(
        prepared["analysis"], letters, treatments, style, figures_dir,
    ))
    figure_paths.extend(plot_correlation_heatmap(correlation, style, figures_dir))
    figure_paths.extend(plot_regression_fit(regression, style, figures_dir))
    figure_paths.extend(plot_observed_vs_predicted(regression, style, figures_dir))

    code_dir = write_reproducible_bundle(
        output_dir,
        input_path,
        style,
        mapping,
        sheet,
    )

    created_at_utc = datetime.now(timezone.utc).isoformat()
    context = {
        "prepared": prepared,
        "descriptive": descriptive,
        "anova": anova,
        "comparisons": comparisons,
        "correlation": correlation,
        "regression": regression,
        "style": style,
        "output_dir": output_dir,
        "font_warning": font_warning,
        "created_at_utc": created_at_utc,
        "input_path": input_path,
        "input_sha256": input_sha256,
    }
    report_text = build_report(context)
    report_path = output_dir / "analysis_report.md"
    report_path.write_text(report_text, encoding="utf-8")

    manifest_path = write_manifest(
        output_dir,
        input_path,
        input_sha256,
        style,
        prepared["summary"],
        warning_messages,
    )
    result = {
        "output_dir": str(output_dir),
        "report_path": str(report_path),
        "manifest_path": str(manifest_path),
        "reproducible_code_dir": str(code_dir),
        "rows_total": prepared["summary"]["total_rows"],
        "rows_in_final_analysis": prepared["summary"]["rows_in_final_analysis"],
        "excluded_rows": prepared["summary"]["excluded_rows_total"],
        "figures_created": len(figure_paths),
        "warnings": warning_messages,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
