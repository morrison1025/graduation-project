"""Build synthetic demo CSV tables, empty intake templates, validation report and SQLite database."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import SYNTHETIC_SEED, __version__
from .schema import DEMO_TASKS, TABLES
from .synthetic import generate_demo_tables
from .validation import read_csv_dataset, validate_dataset


SQL_COLUMNS: dict[str, str] = {
    "students": """
        study_id TEXT PRIMARY KEY,
        grade TEXT NOT NULL,
        class_code TEXT NOT NULL,
        school_term TEXT NOT NULL,
        enrollment_status TEXT NOT NULL,
        notes_code TEXT
    """,
    "stage_assessments": """
        record_id TEXT PRIMARY KEY,
        study_id TEXT NOT NULL REFERENCES students(study_id),
        test_date TEXT NOT NULL,
        school_week INTEGER NOT NULL,
        test_type TEXT NOT NULL,
        knowledge_module TEXT NOT NULL,
        full_score REAL NOT NULL CHECK(full_score > 0),
        score REAL CHECK(score IS NULL OR (score >= 0 AND score <= full_score)),
        absent_flag INTEGER NOT NULL CHECK(absent_flag IN (0,1)),
        absent_reason TEXT
    """,
    "homework_records": """
        record_id TEXT PRIMARY KEY,
        study_id TEXT NOT NULL REFERENCES students(study_id),
        assign_date TEXT NOT NULL,
        due_date TEXT NOT NULL,
        submitted_date TEXT,
        status TEXT NOT NULL,
        score REAL CHECK(score IS NULL OR (score >= 0 AND score <= 100)),
        grade_level TEXT,
        correction_status TEXT
    """,
    "attendance_records": """
        record_id TEXT PRIMARY KEY,
        study_id TEXT NOT NULL REFERENCES students(study_id),
        att_date TEXT NOT NULL,
        period TEXT NOT NULL,
        attendance_status TEXT NOT NULL,
        excused_flag INTEGER NOT NULL CHECK(excused_flag IN (0,1)),
        reason_category TEXT
    """,
    "classroom_observations": """
        record_id TEXT PRIMARY KEY,
        study_id TEXT NOT NULL REFERENCES students(study_id),
        observe_date TEXT NOT NULL,
        observer_role TEXT NOT NULL,
        participation_level TEXT NOT NULL,
        focus_level TEXT NOT NULL,
        classwork_completion TEXT NOT NULL,
        asking_help_level TEXT NOT NULL
    """,
    "support_records": """
        record_id TEXT PRIMARY KEY,
        study_id TEXT NOT NULL REFERENCES students(study_id),
        record_date TEXT NOT NULL,
        record_type TEXT NOT NULL,
        focus_area TEXT NOT NULL,
        duration_minutes INTEGER NOT NULL CHECK(duration_minutes > 0),
        follow_up_flag INTEGER NOT NULL CHECK(follow_up_flag IN (0,1)),
        brief_code TEXT NOT NULL
    """,
    "exam_scores": """
        study_id TEXT NOT NULL REFERENCES students(study_id),
        academic_year TEXT NOT NULL,
        school_term TEXT NOT NULL,
        exam_type TEXT NOT NULL CHECK(exam_type IN ('期中','期末')),
        exam_date TEXT NOT NULL,
        full_score REAL NOT NULL CHECK(full_score > 0),
        score REAL CHECK(score IS NULL OR (score >= 0 AND score <= full_score)),
        official_pass_line REAL NOT NULL CHECK(official_pass_line >= 0 AND official_pass_line <= full_score),
        absent_flag INTEGER NOT NULL CHECK(absent_flag IN (0,1)),
        absent_reason TEXT,
        pass_label INTEGER CHECK(pass_label IS NULL OR pass_label IN (0,1)),
        PRIMARY KEY(study_id, exam_type)
    """,
}


INDEXES = [
    "CREATE INDEX idx_assess_student_date ON stage_assessments(study_id, test_date)",
    "CREATE INDEX idx_homework_student_due ON homework_records(study_id, due_date)",
    "CREATE INDEX idx_attendance_student_date ON attendance_records(study_id, att_date)",
    "CREATE INDEX idx_classroom_student_date ON classroom_observations(study_id, observe_date)",
    "CREATE INDEX idx_support_student_date ON support_records(study_id, record_date)",
    "CREATE INDEX idx_exam_type_date ON exam_scores(exam_type, exam_date)",
]


def _plain(v):
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    return v


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_empty_templates(templates_dir: Path) -> None:
    templates_dir.mkdir(parents=True, exist_ok=True)
    for name, spec in TABLES.items():
        pd.DataFrame(columns=spec.columns).to_csv(templates_dir / f"{name}_template.csv", index=False, encoding="utf-8-sig")


def build_sqlite(database_path: Path, tables: dict[str, pd.DataFrame], metadata: dict[str, Any]) -> dict[str, int]:
    if database_path.exists():
        database_path.unlink()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(database_path)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        for name, spec in TABLES.items():
            con.execute(f"CREATE TABLE {name} ({SQL_COLUMNS[name]})")
            placeholders = ",".join("?" for _ in spec.columns)
            cols = ",".join(spec.columns)
            rows = [tuple(_plain(v) for v in row) for row in tables[name].itertuples(index=False, name=None)]
            con.executemany(f"INSERT INTO {name} ({cols}) VALUES ({placeholders})", rows)
        con.execute(
            "CREATE TABLE task_windows (task_id TEXT PRIMARY KEY, task_name TEXT NOT NULL, target_exam TEXT NOT NULL, prediction_cutoff_date TEXT NOT NULL, target_exam_date TEXT NOT NULL, lead_days INTEGER NOT NULL, label_definition TEXT NOT NULL, input_window TEXT NOT NULL, status TEXT NOT NULL)"
        )
        for t in DEMO_TASKS:
            con.execute(
                "INSERT INTO task_windows(task_id,task_name,target_exam,prediction_cutoff_date,target_exam_date,lead_days,label_definition,input_window,status) VALUES(?,?,?,?,?,?,?,?,?)",
                (t.task_id, t.task_name, t.target_exam, t.prediction_cutoff_date, t.target_exam_date, t.lead_days, t.label_definition, t.input_window, t.status),
            )
        con.execute("CREATE TABLE dataset_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        con.executemany(
            "INSERT INTO dataset_meta(key,value) VALUES(?,?)",
            [("schema_version", metadata["schema_version"]), ("is_synthetic", "true"), ("seed", str(metadata["seed"])), ("warning", metadata["warning"]), ("package_version", __version__)],
        )
        for stmt in INDEXES:
            con.execute(stmt)
        con.commit()
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise RuntimeError(f"SQLite foreign key violations: {fk[:5]}")
        counts = {}
        for name in TABLES:
            counts[name] = int(con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
            expected = int(len(tables[name]))
            if counts[name] != expected:
                raise RuntimeError(f"SQLite row count mismatch {name}: {counts[name]} != {expected}")
        counts["task_windows"] = int(con.execute("SELECT COUNT(*) FROM task_windows").fetchone()[0])
        return counts
    finally:
        con.close()


def build_all(project_root: Path, n_students: int = 360, seed: int = SYNTHETIC_SEED) -> dict[str, Any]:
    root = Path(project_root).resolve()
    out = root / "data_tables"
    demo_dir = out / "demo"
    template_dir = out / "templates"
    demo_dir.mkdir(parents=True, exist_ok=True)
    demo = generate_demo_tables(seed=seed, n_students=n_students)
    tables = demo.tables
    for name, df in tables.items():
        df.to_csv(demo_dir / f"{name}.csv", index=False, encoding="utf-8-sig", lineterminator="\n")
    _write_empty_templates(template_dir)
    # Validate the serialized CSV files, not only in-memory frames.
    loaded = read_csv_dataset(demo_dir)
    report = validate_dataset(loaded)
    hashes = {f"{name}.csv": _sha256(demo_dir / f"{name}.csv") for name in TABLES}
    meta = dict(demo.metadata)
    meta["generated_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta["package_version"] = __version__
    meta["csv_sha256"] = hashes
    meta["validation_ok"] = report.ok
    meta["sqlite_file"] = "offline_learning_demo.sqlite3"
    if not report.ok:
        (out / "validation_report.json").write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        raise ValueError("Synthetic demo tables failed validation: " + "; ".join(report.errors[:5]))
    db_counts = build_sqlite(out / "offline_learning_demo.sqlite3", tables, meta)
    meta["sqlite_row_counts"] = db_counts
    (out / "dataset_card.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "validation_report.json").write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    readme = [
        "# 线下高一数学数据表层｜演示输出",
        "",
        "> **重要：本目录 CSV 全部为确定性算法生成的虚拟演示数据，不是真实学生，也不代表任何研究发现。**",
        "",
        f"- 生成种子：`{seed}`；学生数：{n_students}；学期：2026秋季学期（合成）。",
        f"- 校验结果：`validation_ok={report.ok}`，错误/SQLite行数见 `validation_report.json`、`dataset_card.json`。",
        "- `demo/`：可直接用于开发后续特征面板/模型的合成CSV表。",
        "- `templates/`：只有表头的空CSV，供获得授权后的真实数据按同结构填写。",
        "- `offline_learning_demo.sqlite3`：已设置主键、外键、检查约束与索引的演示数据库。",
        "",
        "| 表 | 合成演示行数 | SQLite行数 |",
        "|---|---:|---:|",
    ]
    for name in TABLES:
        readme.append(f"| `{name}` | {len(tables[name])} | {db_counts[name]} |")
    readme += [
        "| `task_windows` | — | 2 |",
        "",
        "复现：`python -m offline_ew.build_tables --project-root <graduation_project>`（设置 `PYTHONPATH=src`）。真实研究前须替换为经学校授权、伦理审批、监护人/学生同意并脱敏的真实数据；合成数据不能用于论文结果。",
    ]
    (out / "README.md").write_text("\n".join(readme) + "\n", encoding="utf-8")
    return {"dataset_card": meta, "validation": report.to_dict(), "db_counts": db_counts}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic offline high-school mathematics data tables for development.")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--students", type=int, default=360)
    parser.add_argument("--seed", type=int, default=SYNTHETIC_SEED)
    args = parser.parse_args()
    result = build_all(args.project_root, n_students=args.students, seed=args.seed)
    print(json.dumps({"validation_ok": result["validation"]["ok"], "rows": result["db_counts"], "labels": result["dataset_card"]["label_summary"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

