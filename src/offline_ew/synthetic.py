"""Deterministic synthetic demonstration tables.

All student records produced here are simulated. They are only for building,
testing and demonstrating the data/model pipeline while authorised real data
are unavailable. NEVER report them as research findings.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from . import SYNTHETIC_SEED
from .schema import DEMO_TASKS


TERM_START = date(2026, 9, 7)
TERM_END = date(2027, 1, 24)
MIDTERM_DATE = date(2026, 11, 13)
FINAL_DATE = date(2027, 1, 22)
PASS_LINE = 60.0
FULL_SCORE = 100.0


def sigmoid(x):
    x = np.asarray(x, dtype=float)
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


def zscore(x):
    x = np.asarray(x, dtype=float)
    return (x - x.mean()) / x.std(ddof=0)


def iso(d: date) -> str:
    return d.isoformat()


def week_monday(week: int) -> date:
    return TERM_START + timedelta(days=(week - 1) * 7)


def _grade_level(score: float) -> str:
    if score >= 90:
        return "优秀"
    if score >= 80:
        return "良好"
    if score >= 60:
        return "合格"
    return "待改进"


@dataclass
class DemoDataset:
    tables: dict[str, pd.DataFrame]
    latents: dict[str, np.ndarray]
    metadata: dict[str, Any]


def generate_demo_tables(seed: int = SYNTHETIC_SEED, n_students: int = 360) -> DemoDataset:
    if n_students <= 0 or n_students % 6 != 0:
        raise ValueError("n_students must be positive and divisible by 6 for balanced demo classes")
    rng = np.random.default_rng(seed)
    n = n_students
    n_classes = 6
    ids = np.array([f"HM2026S{i:03d}" for i in range(1, n + 1)])
    classes = np.array([f"C{i // (n // n_classes) + 1:02d}" for i in range(n)])

    # ---------------- latent learning traits (never exported) ----------------
    ability = zscore(rng.normal(0, 1, n))
    work_ethic = zscore(0.42 * ability + np.sqrt(1 - 0.42**2) * rng.normal(0, 1, n))
    engagement = zscore(0.38 * work_ethic + np.sqrt(1 - 0.38**2) * rng.normal(0, 1, n))
    classroom_trait = zscore(
        0.50 * engagement + 0.24 * work_ethic + 0.12 * ability + 0.82 * rng.normal(0, 1, n)
    )
    trajectory = zscore(0.28 * engagement + 0.15 * work_ethic + 0.94 * rng.normal(0, 1, n))

    mid_noise = rng.normal(0, 1, n)
    mid_perf = zscore(0.72 * ability + 0.23 * work_ethic + 0.12 * engagement + 0.55 * mid_noise)
    final_noise = rng.normal(0, 1, n)
    final_perf = zscore(
        0.50 * mid_perf
        + 0.22 * ability
        + 0.10 * work_ethic
        + 0.12 * engagement
        + 0.10 * trajectory
        + 0.58 * final_noise
    )
    midterm_raw = np.clip(np.rint(71.5 + 13.2 * mid_perf), 8, 100).astype(int)
    final_raw = np.clip(np.rint(70.8 + 13.8 * final_perf), 8, 100).astype(int)

    students = pd.DataFrame(
        {
            "study_id": ids,
            "grade": "高一",
            "class_code": classes,
            "school_term": "2026秋季学期",
            "enrollment_status": "在读",
            "notes_code": "合成演示数据_非真实学生",
        }
    )

    # ---------------- stage assessments ----------------
    modules = [
        "集合与常用逻辑用语",
        "一元二次函数、方程和不等式",
        "函数的概念与性质",
        "指数函数与对数函数",
        "三角函数",
        "平面向量及其应用",
        "复数",
        "立体几何初步",
    ]
    assessment_meta = [
        (2, "周测", modules[0], 0.25),
        (4, "单元测验", modules[1], 0.10),
        (6, "周测", modules[2], 0.30),
        (8, "月考", "集合、不等式与函数", -0.10),
        (12, "周测", modules[3], 0.05),
        (14, "单元测验", modules[4], 0.15),
        (16, "周测", "平面向量与复数", 0.05),
        (18, "月考", "函数、三角与向量综合", -0.05),
    ]
    stage_rows: list[dict[str, Any]] = []
    rec_no = 0
    for week, test_type, module, difficulty in assessment_meta:
        test_date = week_monday(week) + timedelta(days=3)  # Thursday, before Friday cutoff
        progress = (week - 10) / 10.0
        performance = (
            0.69 * ability
            + 0.21 * work_ethic
            + 0.12 * engagement
            + 0.18 * trajectory * progress
            + rng.normal(0, 0.72, n)
        )
        score = np.clip(np.rint(74.0 + 12.2 * zscore(performance) + difficulty * 4.0), 5, 100).astype(int)
        absent_p = sigmoid(-4.25 - 0.35 * work_ethic - 0.20 * engagement)
        absent = rng.random(n) < absent_p
        reasons = rng.choice(["缺考", "请假", "缓考"], size=n, p=[0.55, 0.35, 0.10])
        for i in range(n):
            rec_no += 1
            is_absent = bool(absent[i])
            stage_rows.append(
                {
                    "record_id": f"TA{rec_no:06d}",
                    "study_id": ids[i],
                    "test_date": iso(test_date),
                    "school_week": week,
                    "test_type": test_type,
                    "knowledge_module": module,
                    "full_score": 100.0,
                    "score": np.nan if is_absent else float(score[i]),
                    "absent_flag": 1 if is_absent else 0,
                    "absent_reason": str(reasons[i]) if is_absent else "",
                }
            )
    stage_assessments = pd.DataFrame(stage_rows)

    # ---------------- homework and corrections ----------------
    homework_weeks = [w for w in range(1, 20) if w not in {10, 20}]
    hw_rows: list[dict[str, Any]] = []
    hw_no = 0
    for week in homework_weeks:
        assign_day = week_monday(week)
        due_day = assign_day + timedelta(days=2)
        progress = (week - 10) / 10.0
        engagement_w = engagement + 0.12 * trajectory * progress
        p_missing = sigmoid(-2.65 - 0.55 * work_ethic - 0.38 * engagement_w)
        p_late = sigmoid(-1.80 - 0.38 * work_ethic - 0.16 * engagement_w)
        u_miss = rng.random(n)
        u_late = rng.random(n)
        noise = rng.normal(0, 5.0, n)
        quality = np.clip(np.rint(79.0 + 9.5 * (0.56 * ability + 0.34 * work_ethic + 0.10 * engagement) + noise), 20, 100).astype(int)
        completion_p = sigmoid(0.85 + 0.85 * work_ethic + 0.28 * engagement_w)
        u_corr = rng.random(n)
        for i in range(n):
            hw_no += 1
            if u_miss[i] < p_missing[i]:
                status = "缺交"
                submitted = ""
                score_out: Any = np.nan
                grade = ""
                correction = ""
            else:
                if u_late[i] < p_late[i]:
                    status = "迟交"
                    submitted_day = due_day + timedelta(days=int(rng.integers(1, 5)))
                    penalty = 2
                else:
                    status = "按时提交"
                    submitted_day = due_day - timedelta(days=int(rng.integers(0, 2)))
                    penalty = 0
                submitted = iso(submitted_day)
                adjusted = float(np.clip(quality[i] - penalty, 0, 100))
                score_out = float(np.rint(adjusted))
                grade = _grade_level(score_out)
                if u_corr[i] < completion_p[i]:
                    correction = "已完成"
                elif u_corr[i] < min(0.985, completion_p[i] + 0.12):
                    correction = "部分完成"
                else:
                    correction = "未完成"
            hw_rows.append(
                {
                    "record_id": f"HW{hw_no:06d}",
                    "study_id": ids[i],
                    "assign_date": iso(assign_day),
                    "due_date": iso(due_day),
                    "submitted_date": submitted,
                    "status": status,
                    "score": score_out,
                    "grade_level": grade,
                    "correction_status": correction,
                }
            )
    homework_records = pd.DataFrame(hw_rows)

    # ---------------- attendance: three mathematics lessons per week ----------------
    att_rows: list[dict[str, Any]] = []
    att_no = 0
    lesson_plan = [(0, "第1节"), (2, "第3节"), (4, "第5节")]
    for week in range(1, 21):
        monday = week_monday(week)
        progress = (week - 10) / 20.0
        for offset, period in lesson_plan:
            if week in {10, 20} and offset == 4:  # exam Friday, no regular maths lesson
                continue
            p_leave = sigmoid(-2.95 - 0.35 * engagement + 0.12 * np.abs(trajectory))
            p_skip = sigmoid(-4.20 - 0.45 * engagement - 0.20 * work_ethic + 0.10 * trajectory * progress)
            p_late = sigmoid(-2.05 - 0.33 * work_ethic - 0.16 * engagement + 0.10 * trajectory * progress)
            u = rng.random(n)
            att_date = monday + timedelta(days=offset)
            for i in range(n):
                att_no += 1
                if u[i] < p_leave[i]:
                    status = "请假"
                    excused = 1
                    reason = str(rng.choice(["病假", "事假", "公假"], p=[0.58, 0.33, 0.09]))
                elif u[i] < p_leave[i] + p_skip[i]:
                    status = "旷课"
                    excused = 0
                    reason = "无"
                elif u[i] < p_leave[i] + p_skip[i] + p_late[i]:
                    status = "迟到"
                    excused = 0
                    reason = "无"
                else:
                    status = "出勤"
                    excused = 0
                    reason = "无"
                att_rows.append(
                    {
                        "record_id": f"AT{att_no:07d}",
                        "study_id": ids[i],
                        "att_date": iso(att_date),
                        "period": period,
                        "attendance_status": status,
                        "excused_flag": excused,
                        "reason_category": reason,
                    }
                )
    attendance_records = pd.DataFrame(att_rows)

    # ---------------- classroom observations ----------------
    obs_times: list[tuple[int, float]] = []
    for week in range(1, 20):
        if week == 10:
            continue
        obs_times.append((week, week_monday(week) + timedelta(days=4)))
    obs_count = len(obs_times)
    m = n * obs_count
    obs_student = np.tile(np.arange(n), obs_count)
    obs_week = np.repeat(np.array([w for w, _ in obs_times]), n)
    progress = (obs_week - 10) / 10.0
    a = ability[obs_student]
    w = work_ethic[obs_student]
    e = engagement[obs_student]
    c = classroom_trait[obs_student]
    tr = trajectory[obs_student]
    part_latent = 0.52 * c + 0.24 * e + 0.12 * a + 0.14 * tr * progress + rng.normal(0, 0.62, m)
    focus_latent = 0.48 * w + 0.25 * a + 0.16 * e + 0.13 * tr * progress + rng.normal(0, 0.66, m)
    help_latent = 0.38 * c + 0.24 * e + 0.10 * a + rng.normal(0, 0.82, m)
    work_latent = 0.45 * w + 0.22 * a + 0.15 * e + rng.normal(0, 0.72, m)
    part_cut = np.quantile(part_latent, [1 / 3, 2 / 3])
    focus_cut = np.quantile(focus_latent, [1 / 3, 2 / 3])
    help_cut = np.quantile(help_latent, [1 / 3, 2 / 3])
    comp_cut = np.quantile(work_latent, [0.09, 0.31])
    part_arr = np.where(part_latent < part_cut[0], "低", np.where(part_latent < part_cut[1], "中", "高"))
    focus_arr = np.where(focus_latent < focus_cut[0], "低", np.where(focus_latent < focus_cut[1], "中", "高"))
    help_arr = np.where(help_latent < help_cut[0], "从不", np.where(help_latent < help_cut[1], "偶尔", "经常"))
    comp_arr = np.where(work_latent < comp_cut[0], "未完成", np.where(work_latent < comp_cut[1], "部分完成", "完成"))
    keep = rng.random(m) > 0.04  # ~4% missing observation slots
    obs_rows: list[dict[str, Any]] = []
    obs_no = 0
    for k in range(m):
        if not keep[k]:
            continue
        obs_no += 1
        week = int(obs_week[k])
        obs_date = week_monday(week) + timedelta(days=4)
        obs_rows.append(
            {
                "record_id": f"CO{obs_no:06d}",
                "study_id": ids[int(obs_student[k])],
                "observe_date": iso(obs_date),
                "observer_role": "数学教师",
                "participation_level": str(part_arr[k]),
                "focus_level": str(focus_arr[k]),
                "classwork_completion": str(comp_arr[k]),
                "asking_help_level": str(help_arr[k]),
            }
        )
    classroom_observations = pd.DataFrame(obs_rows)

    # ---------------- teacher support records ----------------
    support_rows: list[dict[str, Any]] = []
    sup_no = 0
    record_types = np.array(["作业面批", "课后辅导", "课堂谈心", "家校沟通", "其他"])
    support_focus = np.array(["数学基础与概念理解", "函数与代数运算", "作业订正习惯", "课堂参与与专注", "学习计划与阶段复盘"])
    brief_codes = np.array(["梳理错题", "面批订正", "制定小步计划", "课堂提醒", "阶段复盘", "沟通学习安排"])
    dur_values = [10, 15, 20, 30, 45]
    for week in range(1, 19):
        event_date = week_monday(week) + timedelta(days=4)
        p_support = sigmoid(-3.95 - 0.42 * ability - 0.30 * engagement - 0.18 * work_ethic)
        draw = rng.random(n)
        for i in range(n):
            if draw[i] < p_support[i]:
                sup_no += 1
                support_rows.append(
                    {
                        "record_id": f"TS{sup_no:06d}",
                        "study_id": ids[i],
                        "record_date": iso(event_date),
                        "record_type": str(rng.choice(record_types, p=[0.31, 0.30, 0.17, 0.17, 0.05])),
                        "focus_area": str(rng.choice(support_focus)),
                        "duration_minutes": int(rng.choice(dur_values, p=[0.16, 0.24, 0.26, 0.23, 0.11])),
                        "follow_up_flag": int(rng.random() < 0.46),
                        "brief_code": str(rng.choice(brief_codes)),
                    }
                )
    support_records = pd.DataFrame(support_rows)

    # ---------------- midterm / final outcomes (labels) ----------------
    exam_rows: list[dict[str, Any]] = []
    for exam_type, exam_date, raw_scores in [("期中", MIDTERM_DATE, midterm_raw), ("期末", FINAL_DATE, final_raw)]:
        p_abs = sigmoid(-4.35 - 0.25 * engagement - 0.12 * work_ethic)
        absent = rng.random(n) < p_abs
        reasons = rng.choice(["缺考", "请假", "缓考"], size=n, p=[0.58, 0.30, 0.12])
        for i in range(n):
            is_absent = bool(absent[i])
            score = np.nan if is_absent else float(raw_scores[i])
            label: Any = pd.NA if is_absent else (1 if score < PASS_LINE else 0)
            exam_rows.append(
                {
                    "study_id": ids[i],
                    "academic_year": "2026-2027",
                    "school_term": "2026秋季学期",
                    "exam_type": exam_type,
                    "exam_date": iso(exam_date),
                    "full_score": FULL_SCORE,
                    "score": score,
                    "official_pass_line": PASS_LINE,
                    "absent_flag": 1 if is_absent else 0,
                    "absent_reason": str(reasons[i]) if is_absent else "",
                    "pass_label": label,
                }
            )
    exam_scores = pd.DataFrame(exam_rows)
    # Nullable integer, so CSV is ""/0/1 rather than 0.0/1.0
    exam_scores["pass_label"] = pd.array(exam_scores["pass_label"], dtype="Int64")
    exam_scores["absent_flag"] = exam_scores["absent_flag"].astype("int64")

    tables = {
        "students": students,
        "stage_assessments": stage_assessments,
        "homework_records": homework_records,
        "attendance_records": attendance_records,
        "classroom_observations": classroom_observations,
        "support_records": support_records,
        "exam_scores": exam_scores,
    }

    obs_mid = exam_scores[(exam_scores.exam_type == "期中") & (exam_scores.absent_flag == 0)]
    obs_fin = exam_scores[(exam_scores.exam_type == "期末") & (exam_scores.absent_flag == 0)]
    metadata = {
        "schema_version": "offline-ew-data-v0.1",
        "is_synthetic": True,
        "synthetic_only": True,
        "warning": "全部为确定性算法生成的虚拟学生数据，仅用于开发/测试数据与模型流程；不得作为真实研究发现或真实学生信息。",
        "seed": int(seed),
        "student_count": int(n),
        "class_count": int(n_classes),
        "term_start": iso(TERM_START),
        "term_end": iso(TERM_END),
        "midterm_date": iso(MIDTERM_DATE),
        "final_date": iso(FINAL_DATE),
        "official_pass_line_demo": PASS_LINE,
        "tasks": [t.__dict__ for t in DEMO_TASKS],
        "table_rows": {name: int(len(df)) for name, df in tables.items()},
        "label_summary": {
            "midterm_observed": int(len(obs_mid)),
            "midterm_absent": int(((exam_scores.exam_type == "期中") & (exam_scores.absent_flag == 1)).sum()),
            "midterm_low_score": int((obs_mid.pass_label == 1).sum()),
            "midterm_prevalence": float((obs_mid.pass_label == 1).mean()),
            "final_observed": int(len(obs_fin)),
            "final_absent": int(((exam_scores.exam_type == "期末") & (exam_scores.absent_flag == 1)).sum()),
            "final_low_score": int((obs_fin.pass_label == 1).sum()),
            "final_prevalence": float((obs_fin.pass_label == 1).mean()),
        },
    }
    latents = {
        "ability": ability,
        "work_ethic": work_ethic,
        "engagement": engagement,
        "classroom_trait": classroom_trait,
        "trajectory": trajectory,
        "midterm_performance": mid_perf,
        "final_performance": final_perf,
    }
    return DemoDataset(tables=tables, latents=latents, metadata=metadata)

