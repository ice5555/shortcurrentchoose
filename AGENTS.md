# AGENTS.md

## 项目使命

把短路平台阻抗投切实验推荐系统建设成一个可复现、可审查的工程工具。项目把历史 Excel 记录、阻抗柜铭牌/K 开关表、交流回路物理模型、离线验证报告、Notebook 和 CLI 推荐入口组合起来，用于辅助实验工程师选择阻抗投切配置。

系统重点回答四类问题：

- 历史上相近规格通常用了哪些阻抗配置？
- 给定一组前级/后级 K 开关配置，模型预测电流和功率因数是多少？
- 给定目标电流、目标 PF、开路电压，哪些 K 开关组合适合作为起始配置？
- 后续如果要做闭环修正，现场过程数据应该怎样记录、验证和回放？

## 项目边界

- 核心模型：`impedance_model.py`。
- 命令行入口：`recommend_cli.py`。
- 原始数据：`data/raw/`。这些 Excel 是输入记录，不是生成物。
- 生成产物：`data/processed/`。
- 审计、验证和阶段文档：`docs/`。
- 交互式验证：`notebooks/`。
- 早期分析和调试脚本：`scripts/` 以及根目录 `_*.py` 文件。除非明确整理和提升，否则不要把它们当成稳定生产接口。

## 通用规则

- 非平凡任务在编辑代码、数据处理逻辑、模型逻辑或项目文件前，先写或更新 `PLAN.md`。
- 保持改动小而可审查，不重构无关文件。
- 除非已经明确计划，不改变公开函数签名、CLI 参数、原始工作簿结构假设、输出 CSV schema、报告文件名或依赖。
- 遇到原始文件缺失、不支持的拓扑、非法 K 开关字符串、无法解析的 `pdf_name`、不可能的目标值时，优先显式失败，不做静默兜底。
- 保持单位明确。当前模型主要使用 A、V、PF、mΩ。
- 新增或修改启发式规则时，记录到 `DEV_LOG.md`；如果影响用户理解，也更新 `readme.md` 或生成报告。

## 数据和模型安全规则

- 不得编造阻抗值、K 开关映射、block 规则、源工作簿统计、验证指标、目标电流、PF、电压或推荐配置。
- 阻抗查找表必须能追溯到阻抗柜铭牌图片、已确认资料或明确批准的工程来源。
- 数据转换时保留可追溯字段：`source`、`pdf_name`、`topology`、`topology_raw`、`data_usage`、`result_source`、`loads_connection`、实测电流/PF/电压字段、原始 K 开关字符串和派生 R/X 列。
- 明确区分实测结果、从 `pdf_name` 解析出的目标规格、模型预测、历史使用次数和工程推断。
- `two_pole` 记录保持为 `pending_review`，除非已经加入并验证了业务认可的电压/拓扑规则。
- 不静默丢弃异常数据。异常应通过 `data_issues`、审计报告、验证报告或显式错误暴露。
- 修改拓扑分类、电压换算、训练/验证/测试划分、拟合分组、拟合目标、推荐评分或历史加权逻辑时，必须给出验证记录和指标对比。
- `data/raw/` 下的原始 Excel 不应被脚本覆盖。生成的 CSV 和报告放在 `data/processed/` 与 `docs/`。

## 验证要求

- 修改解析、数据分类、阻抗计算、正向模型拟合、验证指标或推荐排序时，需要配套测试、eval case、Notebook 检查或手工验证记录。
- 影响主 pipeline 的改动，应重新生成并检查：
  - `data/processed/_processed_data.csv`
  - `data/processed/_model_data.csv`
  - `data/processed/_validation_summary.csv`
  - `data/processed/_validation_worst_cases.csv`
  - `docs/_data_audit_report.md`
  - `docs/_offline_validation_report.md`
- 修改推荐逻辑时，至少检查一个直接目标输入和一个 `pdf_name` 输入，可通过 `recommend_cli.py` 或 Notebook 完成。
- 如果不能运行自动测试，在 `DEV_LOG.md` 中记录原因和手工验证步骤。
- 合并、交接、发布模型或报告前，使用 `CHECKLIST.md`。
