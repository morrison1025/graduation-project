from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from offline_ew.schema import DATE_COLUMNS, DEMO_TASKS, PRIMARY_KEYS, STUDENT_CHILD_TABLES, TABLES  # noqa: E402
from offline_ew.synthetic import generate_demo_tables  # noqa: E402
from offline_ew.validation import read_csv_dataset, validate_dataset  # noqa: E402


class OfflineDataTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo_dir = ROOT / "data_tables" / "demo"
        cls.db = ROOT / "data_tables" / "offline_learning_demo.sqlite3"
        cls.generated = generate_demo_tables()
        cls.tables = cls.generated.tables
        cls.loaded = read_csv_dataset(cls.demo_dir)

    def test_in_memory_and_serialized_data_pass_validation(self):
        r1 = validate_dataset(self.tables)
        r2 = validate_dataset(self.loaded)
        self.assertTrue(r1.ok, r1.errors[:5])
        self.assertTrue(r2.ok, r2.errors[:5])
        self.assertEqual(r2.warnings, [])
        self.assertEqual(r2.stats["label_summary"]["midterm_low"], 67)
        self.assertEqual(r2.stats["label_summary"]["final_low"], 75)

    def test_expected_row_counts_and_schema(self):
        expected = {
            "students": 360,
            "stage_assessments": 2880,
            "homework_records": 6480,
            "attendance_records": 20880,
            "classroom_observations": 6226,
            "support_records": 158,
            "exam_scores": 720,
        }
        for name, n in expected.items():
            self.assertEqual(len(self.loaded[name]), n, name)
            self.assertEqual(list(self.loaded[name].columns), list(TABLES[name].columns), name)

    def test_primary_keys_unique_and_foreign_keys_valid(self):
        for name in TABLES:
            df = self.tables[name]
            keys = list(PRIMARY_KEYS[name])
            self.assertFalse(df.duplicated(keys).any(), name)
        valid_ids = set(self.tables["students"]["study_id"])
        for name in STUDENT_CHILD_TABLES:
            self.assertTrue(set(self.tables[name]["study_id"]).issubset(valid_ids), name)
        self.assertEqual(len(valid_ids), 360)

    def test_domains_ranges_and_missing_semantics(self):
        stage = self.tables["stage_assessments"]
        self.assertTrue(set(stage["absent_flag"]).issubset({0, 1}))
        self.assertTrue(stage.loc[stage.absent_flag == 1, "score"].isna().all())
        self.assertTrue(stage.loc[stage.absent_flag == 0, "score"].notna().all())
        self.assertTrue(((stage.score.dropna() >= 0) & (stage.score.dropna() <= 100)).all())
        hw = self.tables["homework_records"]
        self.assertTrue(hw.loc[hw.status == "缺交", "score"].isna().all())
        self.assertTrue(hw.loc[hw.status.isin(["按时提交", "迟交"]), "score"].notna().all())
        self.assertFalse(hw.record_id.duplicated().any())
        at = self.tables["attendance_records"]
        self.assertTrue(set(at.attendance_status).issubset({"出勤", "迟到", "请假", "旷课", "其他"}))
        self.assertTrue((at.loc[at.attendance_status == "请假", "excused_flag"] == 1).all())
        obs = self.tables["classroom_observations"]
        self.assertTrue(set(obs.participation_level).issubset({"低", "中", "高"}))
        self.assertTrue(set(obs.focus_level).issubset({"低", "中", "高"}))
        self.assertTrue(set(obs.asking_help_level).issubset({"从不", "偶尔", "经常"}))
        self.assertTrue(set(obs.classwork_completion).issubset({"完成", "部分完成", "未完成", "缺记录"}))
        self.assertTrue((self.tables["support_records"].duration_minutes > 0).all())

    def test_exam_labels_match_threshold_and_absence_is_not_failure(self):
        ex = self.tables["exam_scores"]
        self.assertEqual(len(ex), 720)
        self.assertTrue((ex.groupby("study_id").size() == 2).all())
        observed = ex[ex.absent_flag == 0].copy()
        expected = (observed["score"] < observed["official_pass_line"]).astype(int)
        self.assertTrue((observed["pass_label"].astype(int) == expected).all())
        absent = ex[ex.absent_flag == 1]
        self.assertEqual(len(absent), 7)
        self.assertTrue(absent["score"].isna().all())
        self.assertTrue(absent["pass_label"].isna().all())
        self.assertEqual(int(observed.loc[observed.exam_type == "期中", "pass_label"].sum()), 67)
        self.assertEqual(int(observed.loc[observed.exam_type == "期末", "pass_label"].sum()), 75)

    def test_dates_follow_term_and_no_direct_identifiers(self):
        for name, cols in DATE_COLUMNS.items():
            for col in cols:
                s = self.tables[name][col].dropna()
                if len(s):
                    parsed = pd.to_datetime(s, format="%Y-%m-%d")
                    self.assertGreaterEqual(parsed.min().date().isoformat(), "2026-09-07")
                    self.assertLessEqual(parsed.max().date().isoformat(), "2027-01-24")
        forbidden = {"name", "student_name", "real_name", "id_number", "phone", "parent_phone", "address", "id_card"}
        for name in TABLES:
            self.assertTrue(forbidden.isdisjoint(set(self.tables[name].columns)), name)
        self.assertTrue(set(self.tables["students"]["notes_code"]) == {"合成演示数据_非真实学生"})

    def test_task_windows_are_chronologically_sound(self):
        tasks = {t.task_id: t for t in DEMO_TASKS}
        self.assertEqual(tasks["midterm"].prediction_cutoff_date, "2026-10-30")
        self.assertEqual(tasks["final"].prediction_cutoff_date, "2027-01-08")
        self.assertEqual(tasks["midterm"].lead_days, 14)
        self.assertEqual(tasks["final"].lead_days, 14)
        self.assertLess(tasks["midterm"].prediction_cutoff_date, tasks["midterm"].target_exam_date)
        self.assertLess(tasks["midterm"].target_exam_date, tasks["final"].prediction_cutoff_date)
        self.assertLess(tasks["final"].prediction_cutoff_date, tasks["final"].target_exam_date)

    def test_deterministic_regeneration(self):
        again = generate_demo_tables(seed=20261225, n_students=60)
        again2 = generate_demo_tables(seed=20261225, n_students=60)
        for name in TABLES:
            pd.testing.assert_frame_equal(again.tables[name], again2.tables[name], check_dtype=False)
        self.assertTrue(again.metadata["is_synthetic"])
        self.assertTrue(again.metadata["synthetic_only"])

    def test_empty_templates_have_only_headers(self):
        for name, spec in TABLES.items():
            p = ROOT / "data_tables" / "templates" / f"{name}_template.csv"
            self.assertTrue(p.exists(), name)
            df = pd.read_csv(p, encoding="utf-8-sig", dtype=str)
            self.assertEqual(list(df.columns), list(spec.columns), name)
            self.assertEqual(len(df), 0, name)

    def test_sqlite_counts_integrity_and_task_table(self):
        con = sqlite3.connect(self.db)
        try:
            self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone()[0], 0)  # per-connection default; builder enabled it separately
            con.execute("PRAGMA foreign_keys = ON")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
            for name in TABLES:
                self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0], len(self.loaded[name]), name)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM task_windows").fetchone()[0], 2)
            meta = dict(con.execute("SELECT key,value FROM dataset_meta").fetchall())
            self.assertEqual(meta["is_synthetic"], "true")
            self.assertEqual(meta["seed"], "20261225")
            row = con.execute("SELECT COUNT(*) FROM exam_scores WHERE absent_flag=1 AND score IS NOT NULL").fetchone()[0]
            self.assertEqual(row, 0)
        finally:
            con.close()

    def test_validation_catches_injected_faults(self):
        bad = {k: v.copy(deep=True) for k, v in self.tables.items()}
        bad["exam_scores"].loc[0, "pass_label"] = 1 - int(bad["exam_scores"].loc[0, "pass_label"])
        self.assertFalse(validate_dataset(bad).ok)
        bad2 = {k: v.copy(deep=True) for k, v in self.tables.items()}
        bad2["support_records"].loc[0, "study_id"] = "NOT_A_STUDENT"
        self.assertFalse(validate_dataset(bad2).ok)
        bad3 = {k: v.copy(deep=True) for k, v in self.tables.items()}
        bad3["exam_scores"].loc[0, "absent_flag"] = 1
        bad3["exam_scores"].loc[0, "score"] = 88.0
        bad3["exam_scores"].loc[0, "pass_label"] = pd.NA
        self.assertFalse(validate_dataset(bad3).ok)
        bad4 = {k: v.copy(deep=True) for k, v in self.tables.items()}
        bad4["students"].loc[0, "grade"] = "高二"
        self.assertFalse(validate_dataset(bad4).ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)

