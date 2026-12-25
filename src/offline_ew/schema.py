"""Canonical offline data-table schema for Grade 10 mathematics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TableSpec:
    name: str
    columns: tuple[str, ...]
    primary_key: str
    required_non_null: tuple[str, ...]
    allowed: dict[str, tuple[str, ...]] | None = None


TABLES: dict[str, TableSpec] = {
    "students": TableSpec(
        name="students",
        columns=("study_id", "grade", "class_code", "school_term", "enrollment_status", "notes_code"),
        primary_key="study_id",
        required_non_null=("study_id", "grade", "class_code", "school_term", "enrollment_status"),
        allowed={
            "grade": ("高一",),
            "enrollment_status": ("在读", "转出", "休学", "其他"),
        },
    ),
    "stage_assessments": TableSpec(
        name="stage_assessments",
        columns=(
            "record_id", "study_id", "test_date", "school_week", "test_type",
            "knowledge_module", "full_score", "score", "absent_flag", "absent_reason",
        ),
        primary_key="record_id",
        required_non_null=(
            "record_id", "study_id", "test_date", "school_week", "test_type",
            "knowledge_module", "full_score", "absent_flag",
        ),
        allowed={
            "test_type": ("入学测", "周测", "单元测验", "月考", "课堂小测", "其他"),
            "absent_reason": ("", "缺考", "请假", "缓考", "未记录"),
        },
    ),
    "homework_records": TableSpec(
        name="homework_records",
        columns=(
            "record_id", "study_id", "assign_date", "due_date", "submitted_date",
            "status", "score", "grade_level", "correction_status",
        ),
        primary_key="record_id",
        required_non_null=("record_id", "study_id", "assign_date", "due_date", "status"),
        allowed={
            "status": ("按时提交", "迟交", "缺交", "免交", "其他"),
            "grade_level": ("", "优秀", "良好", "合格", "待改进"),
            "correction_status": ("", "已完成", "部分完成", "未完成", "未要求"),
        },
    ),
    "attendance_records": TableSpec(
        name="attendance_records",
        columns=(
            "record_id", "study_id", "att_date", "period", "attendance_status",
            "excused_flag", "reason_category",
        ),
        primary_key="record_id",
        required_non_null=("record_id", "study_id", "att_date", "period", "attendance_status", "excused_flag"),
        allowed={
            "period": ("第1节", "第2节", "第3节", "第4节", "第5节", "第6节", "第7节", "第8节", "日汇总"),
            "attendance_status": ("出勤", "迟到", "请假", "旷课", "其他"),
            "reason_category": ("无", "病假", "事假", "公假", "其他"),
        },
    ),
    "classroom_observations": TableSpec(
        name="classroom_observations",
        columns=(
            "record_id", "study_id", "observe_date", "observer_role", "participation_level",
            "focus_level", "classwork_completion", "asking_help_level",
        ),
        primary_key="record_id",
        required_non_null=(
            "record_id", "study_id", "observe_date", "observer_role", "participation_level",
            "focus_level", "classwork_completion", "asking_help_level",
        ),
        allowed={
            "observer_role": ("数学教师", "班主任", "其他教师"),
            "participation_level": ("低", "中", "高"),
            "focus_level": ("低", "中", "高"),
            "classwork_completion": ("完成", "部分完成", "未完成", "缺记录"),
            "asking_help_level": ("从不", "偶尔", "经常"),
        },
    ),
    "support_records": TableSpec(
        name="support_records",
        columns=(
            "record_id", "study_id", "record_date", "record_type", "focus_area",
            "duration_minutes", "follow_up_flag", "brief_code",
        ),
        primary_key="record_id",
        required_non_null=(
            "record_id", "study_id", "record_date", "record_type", "focus_area",
            "duration_minutes", "follow_up_flag", "brief_code",
        ),
        allowed={
            "record_type": ("作业面批", "课后辅导", "课堂谈心", "家校沟通", "其他"),
        },
    ),
    "exam_scores": TableSpec(
        name="exam_scores",
        columns=(
            "study_id", "academic_year", "school_term", "exam_type", "exam_date",
            "full_score", "score", "official_pass_line", "absent_flag",
            "absent_reason", "pass_label",
        ),
        primary_key="__composite_study_exam__",
        required_non_null=(
            "study_id", "academic_year", "school_term", "exam_type", "exam_date",
            "full_score", "official_pass_line", "absent_flag",
        ),
        allowed={
            "exam_type": ("期中", "期末"),
            "absent_flag": ("0", "1"),
            "absent_reason": ("", "缺考", "请假", "缓考", "未记录"),
            "pass_label": ("", "0", "1"),
        },
    ),
}


PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    "students": ("study_id",),
    "stage_assessments": ("record_id",),
    "homework_records": ("record_id",),
    "attendance_records": ("record_id",),
    "classroom_observations": ("record_id",),
    "support_records": ("record_id",),
    "exam_scores": ("study_id", "exam_type"),
}


DATE_COLUMNS: dict[str, tuple[str, ...]] = {
    "students": (),
    "stage_assessments": ("test_date",),
    "homework_records": ("assign_date", "due_date", "submitted_date"),
    "attendance_records": ("att_date",),
    "classroom_observations": ("observe_date",),
    "support_records": ("record_date",),
    "exam_scores": ("exam_date",),
}


NUMERIC_COLUMNS: dict[str, tuple[str, ...]] = {
    "students": (),
    "stage_assessments": ("school_week", "full_score", "score", "absent_flag"),
    "homework_records": ("score",),
    "attendance_records": ("excused_flag",),
    "classroom_observations": (),
    "support_records": ("duration_minutes", "follow_up_flag"),
    "exam_scores": ("full_score", "score", "official_pass_line", "absent_flag", "pass_label"),
}


STUDENT_CHILD_TABLES = (
    "stage_assessments",
    "homework_records",
    "attendance_records",
    "classroom_observations",
    "support_records",
    "exam_scores",
)


@dataclass(frozen=True)
class TaskWindow:
    task_id: str
    task_name: str
    target_exam: str
    prediction_cutoff_date: str
    target_exam_date: str
    lead_days: int
    label_definition: str
    input_window: str
    status: str


# Demo configuration only. Actual dates/pass line must be confirmed by the school.
DEMO_TASKS: tuple[TaskWindow, ...] = (
    TaskWindow(
        task_id="midterm",
        task_name="期中低分风险",
        target_exam="期中",
        prediction_cutoff_date="2026-10-30",
        target_exam_date="2026-11-13",
        lead_days=14,
        label_definition="期中数学成绩低于学校正式合格线",
        input_window="学期开始至2026-10-30（含当日）已记录的线下学习数据；不得使用期中及之后记录",
        status="合成演示配置；真实时点待学校校历与导师确认",
    ),
    TaskWindow(
        task_id="final",
        task_name="期末低分风险",
        target_exam="期末",
        prediction_cutoff_date="2027-01-08",
        target_exam_date="2027-01-22",
        lead_days=14,
        label_definition="期末数学成绩低于学校正式合格线",
        input_window="学期开始至2027-01-08（含当日）已记录的线下学习数据；可用期中成绩及期中后、截止日前记录",
        status="合成演示配置；真实时点待学校校历与导师确认",
    ),
)
