# DEV_LOG.md

短路平台阻抗投切推荐系统的根开发日志。

有意义的实现工作、建模决策、验证结果和剩余风险都记录在这里。条目要简洁，但要能让工程师复现当时的判断。

## 2026-04-29 - 仓库整理与基线提交

### 目标

清理根目录中的临时/重复内容，并把当前项目状态提交为第一份可回退的 git 版本。

### 改动

- 删除根目录旧版临时分析脚本：
  - `_analyze_sys.py`
  - `_check_data.py`
  - `_check_data2.py`
  - `_debug.py`
  - `_debug2.py`
  - `_demo_inverse.py`
- 保留 `scripts/` 下同名脚本，因为这些版本已经使用项目相对路径，更适合继续作为探索/调试脚本留档。
- 删除 Python 缓存目录 `__pycache__/`。
- 更新 `PLAN.md`，记录本次整理范围。

### 决策

- 不删除 `data/raw/`、`data/processed/`、`docs/`、`assets/` 或 `notebooks/`，这些仍属于项目可复现、审计和说明材料。
- 不修改模型、CLI、Notebook、数据文件或依赖。

### 验证

- 复查根目录文件列表，确认旧临时脚本已移除。
- 复查缓存目录，未发现 `__pycache__`、`.ipynb_checkpoints`、`.pytest_cache` 或 `.mypy_cache`。
- 复查 `_*.py` 文件，仅剩 `scripts/` 下的保留版本。

### 剩余风险

- `scripts/` 下的探索脚本尚未逐个整理命名和验收；后续如需要正式化，应单独规划。
- 本次没有运行主 pipeline，因为没有改模型、数据处理逻辑或推荐逻辑。

## 2026-04-29 - 项目治理文档本地化

### 目标

把从其他项目复制来的 Standard Agent / QA workbench 文档，替换为匹配本项目的阻抗投切数据处理、物理建模、验证和推荐文档。

### 改动

- 重写 `AGENTS.md`，明确本仓库的项目使命、边界、数据/模型安全规则和验证要求。
- 重写 `CHECKLIST.md`，加入原始数据、K 开关解析、拓扑分类、模型验证和推荐输出相关检查项。
- 重写 `PLAN.md`，整理当前状态、文档本地化任务和后续路线图。

### 决策

- `data/raw/` 下的 Excel 作为源输入，不作为脚本生成物处理。
- `data/processed/` 和 `docs/` 下的 CSV/报告作为可重新生成的模型产物处理。
- `two_pole` 记录在业务/工程规则确认前继续保持 `pending_review`。
- 本次文档内容以当前 `readme.md`、数据审计报告、离线验证报告、Notebook README、CLI 形态和主模型结构为依据。

### 验证

- 本次为纯文档改动，未改代码、数据和模型输出。
- 已阅读或抽查：
  - `readme.md`
  - `docs/_data_audit_report.md`
  - `docs/_offline_validation_report.md`
  - `notebooks/README.md`
  - `recommend_cli.py`
  - `impedance_model.py` 的关键结构

### 剩余风险

- 项目目前还缺少针对解析器、拓扑分类、电压换算、拟合和推荐行为的正式自动化测试。
- 现有指标来自当前生成报告；修改模型或数据逻辑后应重新运行 pipeline。
- “三次内收敛”属于后续闭环推荐和现场试运行目标，目前还不能由历史数据直接证明。

## 日志模板

```markdown
## YYYY-MM-DD - 任务名称

### 目标

### 改动

### 决策

### 验证

### 剩余风险
```
