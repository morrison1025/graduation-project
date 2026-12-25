# 线下高一数学数据表层 v0.1

## 1. 当前做到哪一步

本阶段只做**数据表**：把获得授权后的线下原始记录整理为统一的7张实体表，并生成空的录入模板、确定性合成演示数据和SQLite数据库。特征面板、归一化/编码、序列样本、模型训练尚未开始。

> **合成数据警告**：`data_tables/demo/` 中全部记录由固定随机种子 `20261225` 的算法生成，是虚拟学生数据，只用于验证数据流程与后续开发模型。它们不是任何真实学校、教师或学生的数据，任何指标、权重和结论均不得写入论文或答辩作为研究发现。

真实数据尚未取得授权与伦理确认，`data_tables/templates/` 只提供表头，不含真实记录。

## 2. 七张规范表

| 表（CSV） | 粒度 | 合成演示行数 | 主键 | 核心字段 |
|---|---|---:|---|---|
| `students.csv` | 一名学生一行 | 360 | `study_id` | 假名ID、年级、脱敏班级编码、学期、在籍状态 |
| `stage_assessments.csv` | 一名学生一次阶段测验一行 | 2,880 | `record_id` | 日期、教学周、测验类型、数学知识模块、满分、实得分、缺考标志与原因 |
| `homework_records.csv` | 一名学生一次作业一行 | 6,480 | `record_id` | 布置日、截止日、提交日、提交状态、得分/等级、订正状态 |
| `attendance_records.csv` | 一名学生一节/一日数学课一行 | 20,880 | `record_id` | 日期、节次、出勤/迟到/请假/旷课、是否准假、原因类别 |
| `classroom_observations.csv` | 一名学生一次课堂观察一行 | 6,226 | `record_id` | 观察日期、观察者角色、参与度、专注度、课堂练习完成、求助频率 |
| `support_records.csv` | 一次教师支持或沟通记录一行 | 158 | `record_id` | 日期、支持类型、关注领域、时长、是否回访、编码结果 |
| `exam_scores.csv` | 一名学生一次期中/期末一行 | 720 | (`study_id`,`exam_type`) | 考试日期、满分、得分、学校及格线、缺考信息、是否低于合格线 |

SQLite同结构数据库：`data_tables/offline_learning_demo.sqlite3`，含上述7表、`task_windows`（2条）和`dataset_meta`。已设置主键、`study_id`外键、`CHECK`值域约束与常用查询索引。

## 3. 关键字段口径

### 3.1 阶段测验 `stage_assessments`

- `record_id`：表内唯一记录号，不等同学生身份。
- `test_date`：格式 `YYYY-MM-DD`。
- `school_week`：教学周1–20。
- `test_type`：入学测/周测/单元测验/月考/课堂小测/其他。
- `knowledge_module`：本次测验主要覆盖的数学知识模块（如函数、三角函数、平面向量）。
- `full_score`：原始满分；`score`：实得分，不把缺考记0分。
- `absent_flag`：1表示缺考/请假/缓考等没有有效成绩；此时`score`留空，`absent_reason`记录原因。

### 3.2 作业与订正 `homework_records`

- `status`：按时提交/迟交/缺交/免交/其他。
- 按时提交与迟交必须有`submitted_date`、`score`、`grade_level`；迟交的提交日晚于`due_date`。
- 缺交的`submitted_date`、`score`、`grade_level`、`correction_status`留空，**不能以0分代替**；后续特征工程可将缺交次数单独编码。
- `grade_level`：优秀/良好/合格/待改进；`correction_status`：已完成/部分完成/未完成/未要求。

### 3.3 出勤 `attendance_records`

- `attendance_status`：出勤/迟到/请假/旷课/其他。
- `excused_flag=1`表示经批准的请假；`reason_category`为无/病假/事假/公假/其他。
- 合成演示按每周3节数学课记录；真实数据可按学校实际值日/按节粒度导入，但同一学校需统一。

### 3.4 课堂观察 `classroom_observations`

- `observer_role`：数学教师/班主任/其他教师。
- `participation_level`、`focus_level`：低/中/高（有序）。
- `classwork_completion`：完成/部分完成/未完成/缺记录。
- `asking_help_level`：从不/偶尔/经常。
- 缺少某次观察不生成记录；建模阶段需根据日期对齐并保留“无观察”的掩码。

### 3.5 教师观察与支持 `support_records`

- `record_type`：作业面批/课后辅导/课堂谈心/家校沟通/其他。
- `focus_area`、`brief_code`为**编码后的短标签**，不写可识别学生或家庭的自由文本；真实敏感叙事另行脱敏受控管理。
- `duration_minutes`为正整数，`follow_up_flag`为0/1。

### 3.6 期中/期末成绩 `exam_scores`

- `exam_type`：期中/期末；每名学生每类考试至多一条。
- `score`：实际得分；`official_pass_line`：学校正式合格线，演示值60分仅用于合成数据。
- `absent_flag=1`时`score`与`pass_label`必须为空；**缺考/缓考不是低分标签**。
- `pass_label`：仅当有效成绩时，`score < official_pass_line`记1，否则0。

## 4. 两个任务的时间口径（合成演示配置）

| 任务 | 期中低分风险 | 期末低分风险 |
|---|---|---|
| 目标考试 | 2026-11-13 期中 | 2027-01-22 期末 |
| 预测截止日 | 2026-10-30 | 2027-01-08 |
| 提前量 | 14天 | 14天 |
| 允许信息 | 学期开始至期中预测截止日已发生记录；不能用期中及之后 | 学期开始至期末预测截止日已发生记录；可用期中成绩及期中后变化 |
| 禁止信息 | 期中/期末结果及考后行为 | 期末结果及考后行为 |

两者日期为用于生成演示表的临时配置；真实校历、考试日期、预测时点与正式及格线必须由学校/导师确认后填写。

说明：期末任务的预测截止日（2027-01-08）晚于期中考试（2026-11-13），所以期中成绩在期末任务中是**事前可用的先验特征**；但在期中任务中，期中成绩只是标签，不能进入特征。

## 5. 数据质量规则与自动化验证

`offline_ew.validation.validate_dataset()` 对CSV重新读取后的内容执行：

- 7表存在、列顺序/列名严格一致、表非空；
- 主键唯一，所有子表的`study_id`能在学生主表找到；
- 必填字段非空，分类值属于受控词表，日期为合法 `YYYY-MM-DD`；
- 阶段测验：`absent_flag`与`score`是否缺失一致，成绩在0–满分内，缺考原因受控；
- 作业：按时≤截止日、迟交>截止日、缺交无成绩；分值与日期顺序合法；
- 出勤：准假标志与请假类型合法；课堂/支持字段与时长/布尔标志合法；
- 考试成绩：非缺考必须有成绩且0–满分；缺考无成绩/无`pass_label`；`pass_label`必须与`score < official_pass_line`一致；
- 任务时点满足期中截止<期中<期末截止<期末；
- SQLite各表行数与CSV一致、`PRAGMA foreign_key_check`为空。

当前结果：`validation_ok=True`，0错误/0警告；详见 `data_tables/validation_report.json`。

## 6. 合成演示数据概况（不是研究发现）

- 360名虚拟高一学生，6个脱敏班级，2026秋季学期，20教学周。
- 阶段测验：8次（周测/单元测验/月考，覆盖8个数学知识模块）。
- 作业：18次，含提交/迟交/缺交/成绩/等级/订正状态。
- 出勤：20,880条节次记录；课堂观察：6,226条；教师支持：158条。
- 期中：有效357人、缺考3人、低于演示线67人（18.77%）。
- 期末：有效356人、缺考4人、低于演示线75人（21.07%）。

合成生成器构造了 latent ability/work ethic/engagement等隐藏变量，仅是为了让表之间具有合理相关性、便于后续代码测试；这些latent变量**不导出**，也不代表真实教育测量模型。

## 7. 文件位置与复现

```text
graduation_project/
├─ src/offline_ew/
│  ├─ schema.py        # 7表字段、受控词表、主键、任务窗口
│  ├─ synthetic.py     # 确定性合成生成器（仅演示）
│  ├─ validation.py    # 表结构/值域/一致性/标签校验
│  └─ build_tables.py  # 导出CSV、空模板、数据卡、校验报告、SQLite
├─ data_tables/
│  ├─ demo/*.csv       # 合成演示数据
│  ├─ templates/*.csv  # 只有表头的真实数据录入模板
│  ├─ offline_learning_demo.sqlite3
│  ├─ dataset_card.json
│  ├─ validation_report.json
│  └─ README.md
└─ tests/test_offline_tables.py
```

复现命令（项目根目录 `graduation_project`）：

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m offline_ew.build_tables --project-root .
python -m unittest discover -s tests -p "test_offline_tables.py" -v
```

## 8. 下一步（尚未完成）

1. 按学校授权后的脱敏数据替换 `templates/`、冻结真实考试日期/及格线与任务窗口。
2. 从7表构建统一周度时序面板：只保留每个任务截点前记录，生成缺失掩码、有序编码、趋势/近期变化、知识模块掌握度、作业完成率/订正率、出勤率、课堂观察聚合等。
3. 生成期中/期末两套样本索引及训练/验证/测试划分；再做统计基线、可解释加权评分卡、树模型和时序注意力对照模型。

