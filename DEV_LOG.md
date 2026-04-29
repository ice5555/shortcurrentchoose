# DEV_LOG.md

短路平台阻抗投切推荐系统的根开发日志。

有意义的实现工作、建模决策、验证结果和剩余风险都记录在这里。条目要简洁，但要能让工程师复现当时的判断。

## 2026-04-29 - 从 0 开始的业务/物理讲解 Notebook

### 目标

为不熟悉代码、业务和物理场景的读者新增一个可会前预演的入门 Notebook，帮助解释短路平台阻抗投切推荐系统的业务定位、物理模型、数据口径、当前能力和待确认问题。

### 改动

- 新增 `notebooks/00_from_zero_business_physics_walkthrough.ipynb`。
- 将 `impedance_model.py` 的核心算法源码按章节嵌入该 Notebook，去掉脚本末尾主程序块，保留函数、类、查找表和推荐引擎。
- 在该 Notebook 中补充完整 pipeline 拆解章节，可从原始 Excel 跑到模型验证、Notebook 输出目录和推荐结果。
- 扩展 `1.1 内嵌核心算法源码：导入、阻抗查找表`，补充面向业务沟通的解释、会议话术、四个阻抗柜汇总表和 block 互斥规则示例。
- 更新 `notebooks/README.md`，加入新 Notebook 的用途说明。
- 更新 `.gitignore`，忽略 Notebook 练习输出目录 `notebooks/_outputs/`。
- 更新 `PLAN.md`，记录本次文档/Notebook 任务范围。

### 决策

- 入门 Notebook 内嵌核心算法，便于学习和会前预演；长期维护源仍以 `impedance_model.py` 为准。
- 内嵌源码去掉 `if __name__ == '__main__'` 主程序块，避免运行 Notebook 时自动写正式产物。
- 内嵌源码将 `PROJECT_ROOT` 改为 Notebook 友好的路径逻辑，其余核心函数、类和查找表保持与当前 `impedance_model.py` 一致。
- Notebook 练习产物写到 `notebooks/_outputs/00_from_zero/`，避免覆盖正式 `data/processed/` 和 `docs/` 产物。
- 讲解中明确区分当前可做的起始推荐、离线验证结果，以及尚不能承诺的现场三次内收敛。
- 将业务会议问题清单放进 Notebook，方便会前直接使用。

### 验证

- 已验证 Notebook JSON 格式可解析。
- 已运行关键导入、数据加载、解析和推荐代码片段：
  - 原始数据加载：983 条记录。
  - 模型数据准备：957 条可建模记录。
  - `CAL-6kA-3P(400V).pdf` 可解析为 6000A、3P、400V、`three_phase`。
  - 直接目标示例可生成 Top-K 推荐。
- 已验证 Notebook 内嵌算法路径不依赖外部 `import impedance_model as im`：
  - 内嵌算法暴露 63 个名称到 Notebook 内部 `im` 命名空间。
  - 原始数据加载：983 条记录。
  - 模型数据准备：957 条可建模记录。
  - 离线验证整体电流 MAPE：3.002%。
  - 直接目标示例可生成推荐结果。
- 已验证 `1.1` 新增示例代码：
  - 四个设备均可从 `DEVICE_MAP` 汇总展示。
  - `reactor_before` 的 block 示例可正常展开。

### 剩余风险

- Notebook 用于讲解和预演，不替代正式模型验收。
- 开会前仍需要根据业务同事关注点补充具体案例或截图。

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
