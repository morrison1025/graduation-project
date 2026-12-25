"""Structural and semantic validation for the offline Grade 10 data tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .schema import (
    DATE_COLUMNS,
    DEMO_TASKS,
    NUMERIC_COLUMNS,
    PRIMARY_KEYS,
    STUDENT_CHILD_TABLES,
    TABLES,
)


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "error_count": len(self.errors), "warning_count": len(self.warnings), "errors": self.errors, "warnings": self.warnings, "stats": self.stats}


def _err(report: ValidationReport, msg: str) -> None:
    report.errors.append(msg)


def _norm_text(s: pd.Series) -> pd.Series:
    # Works for object strings, float NaN and pandas nullable integer dtypes.
    def convert(x):
        if _is_blank(x):
            return ""
        if isinstance(x, (int, float, np.integer, np.floating)):
            f = float(x)
            return str(int(f)) if f.is_integer() else str(f)
        return str(x).strip()

    return s.astype(object).map(convert)


def _is_blank(x: Any) -> bool:
    if x is None:
        return True
    try:
        if pd.isna(x):
            return True
    except (TypeError, ValueError):
        pass
    return str(x).strip() == ""


def validate_dataset(tables: dict[str, pd.DataFrame]) -> ValidationReport:
    rep = ValidationReport()
    # 1. Presence / columns / nullability / keys / domains / numeric / dates.
    for name, spec in TABLES.items():
        if name not in tables:
            _err(rep, f"缺少数据表：{name}")
            continue
        df = tables[name]
        if list(df.columns) != list(spec.columns):
            _err(rep, f"{name} 列不一致：expected={list(spec.columns)}, actual={list(df.columns)}")
            continue
        rep.stats[name] = {"rows": int(len(df)), "columns": list(df.columns)}
        if df.empty:
            _err(rep, f"{name} 不应为空表")
        for col in spec.required_non_null:
            if col not in df.columns:
                continue
            blank = df[col].isna() | (df[col].astype(str).str.strip() == "")
            n_bad = int(blank.sum())
            if n_bad:
                _err(rep, f"{name}.{col} 有 {n_bad} 个必填值为空")
        # primary key uniqueness
        keys = list(PRIMARY_KEYS[name])
        dup = int(df.duplicated(subset=keys).sum())
        if dup:
            _err(rep, f"{name} 主键 {keys} 有 {dup} 条重复")
        # categorical domains
        if spec.allowed:
            for col, allowed in spec.allowed.items():
                if col not in df.columns:
                    continue
                vals = _norm_text(df[col])
                bad = sorted(set(vals) - set(allowed))
                if bad:
                    _err(rep, f"{name}.{col} 出现未允许取值：{bad}")
        # numeric columns
        for col in NUMERIC_COLUMNS[name]:
            coerced = pd.to_numeric(df[col], errors="coerce")
            invalid = df[col].notna() & (df[col].astype(str).str.strip() != "") & coerced.isna()
            if invalid.any():
                _err(rep, f"{name}.{col} 有 {int(invalid.sum())} 个非数值")
        # dates
        for col in DATE_COLUMNS[name]:
            parsed = pd.to_datetime(df[col], errors="coerce", format="%Y-%m-%d")
            invalid = df[col].notna() & (df[col].astype(str).str.strip() != "") & parsed.isna()
            if invalid.any():
                _err(rep, f"{name}.{col} 有 {int(invalid.sum())} 个非 YYYY-MM-DD 日期")
    if rep.errors and any(n not in tables for n in TABLES):
        return rep

    students = tables["students"]
    valid_ids = set(students.study_id.astype(str))
    if len(valid_ids) != len(students):
        _err(rep, "students.study_id 不唯一")
    if (students.grade.astype(str) != "高一").any():
        _err(rep, "students.grade 应全部为高一")
    # referential integrity
    for name in STUDENT_CHILD_TABLES:
        df = tables[name]
        bad = set(df.study_id.astype(str)) - valid_ids
        if bad:
            _err(rep, f"{name}.study_id 有未登记学生：{sorted(bad)[:5]}")
    # stage assessments
    a = tables["stage_assessments"].copy()
    a["absent_flag"] = pd.to_numeric(a["absent_flag"], errors="coerce")
    a["score_n"] = pd.to_numeric(a["score"], errors="coerce")
    a["full_n"] = pd.to_numeric(a["full_score"], errors="coerce")
    if not a["absent_flag"].isin([0, 1]).all():
        _err(rep, "stage_assessments.absent_flag 只能为0/1")
    bad = a[(a.absent_flag == 0) & (a.score_n.isna())]
    if len(bad):
        _err(rep, f"stage_assessments 有 {len(bad)} 条缺席标记0但成绩为空")
    bad = a[(a.absent_flag == 1) & (a.score_n.notna())]
    if len(bad):
        _err(rep, f"stage_assessments 有 {len(bad)} 条缺席标记1却填了成绩")
    bad = a[a.score_n.notna() & ((a.score_n < 0) | (a.score_n > a.full_n))]
    if len(bad):
        _err(rep, f"stage_assessments 有 {len(bad)} 条成绩越界")
    a["week_n"] = pd.to_numeric(a["school_week"], errors="coerce")
    if a["week_n"].isna().any() or not a["week_n"].between(1, 20).all():
        _err(rep, "stage_assessments.school_week 应位于1–20")
    # homework
    hw = tables["homework_records"].copy()
    hw_status = hw.status.astype(str)
    hw["_submitted_dt"] = pd.to_datetime(hw["submitted_date"], errors="coerce", format="%Y-%m-%d")
    hw["_due_dt"] = pd.to_datetime(hw["due_date"], errors="coerce", format="%Y-%m-%d")
    hw["_assign_dt"] = pd.to_datetime(hw["assign_date"], errors="coerce", format="%Y-%m-%d")
    for idx, row in hw.iterrows():
        st = row.status
        if st in ("按时提交", "迟交"):
            if _is_blank(row.submitted_date) or _is_blank(row.score):
                _err(rep, f"homework {row.record_id}: {st} 应有提交日期和成绩")
                continue
            sub = row["_submitted_dt"]
            due = row["_due_dt"]
            assign = row["_assign_dt"]
            if sub < assign:
                _err(rep, f"homework {row.record_id}: 提交日早于布置日")
            if st == "按时提交" and sub > due:
                _err(rep, f"homework {row.record_id}: 按时提交却晚于截止日")
            if st == "迟交" and sub <= due:
                _err(rep, f"homework {row.record_id}: 迟交却未晚于截止日")
        elif st == "缺交":
            if not _is_blank(row.submitted_date) or not _is_blank(row.score):
                _err(rep, f"homework {row.record_id}: 缺交不应填提交日期/成绩")
    hw_score = pd.to_numeric(hw.score, errors="coerce")
    if (hw_score.notna() & ((hw_score < 0) | (hw_score > 100))).any():
        _err(rep, "homework_records.score 越界")
    if (pd.to_datetime(hw.due_date) < pd.to_datetime(hw.assign_date)).any():
        _err(rep, "homework_records: due_date 早于 assign_date")
    # attendance
    at = tables["attendance_records"]
    if not _norm_text(at.excused_flag).isin(["0", "1"]).all():
        _err(rep, "attendance_records.excused_flag 只能为0/1")
    is_leave = at.attendance_status.astype(str) == "请假"
    if not _norm_text(at.loc[is_leave, "excused_flag"]).eq("1").all():
        _err(rep, "attendance_records: 请假记录的 excused_flag 应为1")
    # classroom allowed already checked; ensure all nonblank
    # support
    sup = tables["support_records"]
    dur = pd.to_numeric(sup.duration_minutes, errors="coerce")
    if (dur <= 0).any():
        _err(rep, "support_records.duration_minutes 应大于0")
    if not _norm_text(sup.follow_up_flag).isin(["0", "1"]).all():
        _err(rep, "support_records.follow_up_flag 只能为0/1")
    # exams / labels
    ex = tables["exam_scores"].copy()
    ex["absent_n"] = pd.to_numeric(ex.absent_flag, errors="coerce")
    ex["score_n"] = pd.to_numeric(ex.score, errors="coerce")
    ex["full_n"] = pd.to_numeric(ex.full_score, errors="coerce")
    ex["line_n"] = pd.to_numeric(ex.official_pass_line, errors="coerce")
    if not ex["absent_n"].isin([0, 1]).all():
        _err(rep, "exam_scores.absent_flag 只能为0/1")
    bad = ex[(ex.absent_n == 0) & (ex.score_n.isna())]
    if len(bad):
        _err(rep, f"exam_scores 有 {len(bad)} 条 non-absent 记录缺成绩")
    bad = ex[(ex.absent_n == 1) & (ex.score_n.notna())]
    if len(bad):
        _err(rep, f"exam_scores 有 {len(bad)} 条缺席记录却填成绩")
    valid_score = ex[ex.score_n.notna()]
    bad = valid_score[(valid_score.score_n < 0) | (valid_score.score_n > valid_score.full_n)]
    if len(bad):
        _err(rep, f"exam_scores 有 {len(bad)} 条成绩越界")
    expected = (valid_score.score_n < valid_score.line_n).astype(int)
    actual = pd.to_numeric(valid_score.pass_label, errors="coerce")
    if actual.isna().any() or not np.array_equal(actual.astype(int).to_numpy(), expected.to_numpy()):
        _err(rep, "exam_scores.pass_label 与 score<official_pass_line 不一致")
    if ex.loc[ex.absent_n == 1, "pass_label"].notna().any():
        _err(rep, "exam_scores 缺席记录 pass_label 应为空，不擅自记低分")
    if set(ex.exam_type.astype(str)) - {"期中", "期末"}:
        _err(rep, "exam_scores.exam_type 只能为期中/期末")
    for st in ["期中", "期末"]:
        cnt = ex[ex.exam_type == st].groupby("study_id").size()
        if len(cnt) and not (cnt == 1).all():
            _err(rep, f"exam_scores: 每名学生{st}应恰有一条记录")
    # task windows sanity
    for t in DEMO_TASKS:
        c = date.fromisoformat(t.prediction_cutoff_date)
        e = date.fromisoformat(t.target_exam_date)
        if not c < e:
            _err(rep, f"{t.task_id}: cutoff 必须早于 target exam")
        if (e - c).days != t.lead_days:
            _err(rep, f"{t.task_id}: lead_days 与日期差不一致")
    windows = {t.task_id: t for t in DEMO_TASKS}
    if not date.fromisoformat(windows["midterm"].target_exam_date) < date.fromisoformat(windows["final"].target_exam_date):
        _err(rep, "期中日期应早于期末日期")
    if not date.fromisoformat(windows["midterm"].prediction_cutoff_date) < date.fromisoformat(windows["midterm"].target_exam_date):
        _err(rep, "期中预测截止应早于期中")
    if not date.fromisoformat(windows["final"].prediction_cutoff_date) > date.fromisoformat(windows["midterm"].target_exam_date):
        _err(rep, "期末预测截止应晚于期中成绩公布日，才可将期中作为先验输入")
    rep.stats["label_summary"] = {
        "midterm_observed": int(((ex.exam_type == "期中") & (ex.absent_n == 0)).sum()),
        "midterm_absent": int(((ex.exam_type == "期中") & (ex.absent_n == 1)).sum()),
        "midterm_low": int(((ex.exam_type == "期中") & (ex.absent_n == 0) & (ex.pass_label.astype("Float64") == 1)).sum()),
        "final_observed": int(((ex.exam_type == "期末") & (ex.absent_n == 0)).sum()),
        "final_absent": int(((ex.exam_type == "期末") & (ex.absent_n == 1)).sum()),
        "final_low": int(((ex.exam_type == "期末") & (ex.absent_n == 0) & (ex.pass_label.astype("Float64") == 1)).sum()),
    }
    return rep


def read_csv_dataset(directory: Path) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    missing = []
    for name in TABLES:
        p = Path(directory) / f"{name}.csv"
        if not p.exists():
            missing.append(p.name)
        else:
            out[name] = pd.read_csv(p, encoding="utf-8-sig", dtype=str, keep_default_na=True)
    if missing:
        raise FileNotFoundError(f"Missing CSV tables in {directory}: {missing}")
    return out
