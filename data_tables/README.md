# 线下高一数学数据表层｜演示输出

> **重要：本目录 CSV 全部为确定性算法生成的虚拟演示数据，不是真实学生，也不代表任何研究发现。**

- 生成种子：`20261225`；学生数：360；学期：2026秋季学期（合成）。
- 校验结果：`validation_ok=True`，错误/SQLite行数见 `validation_report.json`、`dataset_card.json`。
- `demo/`：可直接用于开发后续特征面板/模型的合成CSV表。
- `templates/`：只有表头的空CSV，供获得授权后的真实数据按同结构填写。
- `offline_learning_demo.sqlite3`：已设置主键、外键、检查约束与索引的演示数据库。

| 表 | 合成演示行数 | SQLite行数 |
|---|---:|---:|
| `students` | 360 | 360 |
| `stage_assessments` | 2880 | 2880 |
| `homework_records` | 6480 | 6480 |
| `attendance_records` | 20880 | 20880 |
| `classroom_observations` | 6226 | 6226 |
| `support_records` | 158 | 158 |
| `exam_scores` | 720 | 720 |
| `task_windows` | — | 2 |

复现：`python -m offline_ew.build_tables --project-root <graduation_project>`（设置 `PYTHONPATH=src`）。真实研究前须替换为经学校授权、伦理审批、监护人/学生同意并脱敏的真实数据；合成数据不能用于论文结果。
