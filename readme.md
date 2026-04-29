# 短路平台 / 阻抗投切实验智能配置推荐系统

## 0. 当前数据口径修正

当前实现已从“三相明细记录模型”调整为“统一实验记录模型”：

- `pdf_name` 中的规格信息作为预期值来源，例如目标电流、拓扑类型和额定电压。
- `rms_symmetrical_current` 和 `power_factor` 按实测结果处理。
- `rms_i_avg_1/2/3`、`avg_pf_1/2/3` 作为 3P/4P 记录的明细结果；存在时优先使用三相平均，缺失时回退到总结果字段。
- `3P/4P` 归入 `three_phase`，模型电压使用 `rms_open_circuit_voltage / sqrt(3)`。
- `P/P+N/N/1P` 归入 `single_path`；230V/240V 规格直接使用 `rms_open_circuit_voltage`，400V/415V IT 等线电压规格使用 `rms_open_circuit_voltage / sqrt(3)`。
- `2P/unknown` 第一版标记为 `pending_review`，暂不进入主模型拟合。

这意味着可用于模型拟合/验证的数据不再局限于有三相明细的 376 条，而是接近全量历史记录；实际数量以 `docs/_data_audit_report.md` 为准。

## 1. 项目背景

本项目面向短路平台阻抗投切实验，目标是把历史实验记录、阻抗装置铭牌信息和交流电路物理模型结合起来，构建一套可落地的智能配置推荐系统。

系统希望回答 4 类问题：

1. **历史推荐**：历史上做过类似规格时，通常用了哪些配置？
2. **正向预测**：给定一组前级/后级阻抗开关配置，预测电流和功率因数会是多少？
3. **逆向推荐**：给定目标电流、目标 PF、开路电压，应该推荐什么 K 开关组合？
4. **闭环修正**：当模型与实测存在系统误差时，如何进一步补偿？

目前代码已经完成：

- Step 1：4 个阻抗装置查找表
- Step 2：历史 K 开关字符串解析为等效阻抗
- Step 3：正向物理模型
- Step 4：系统固有阻抗 `R_sys / X_sys` 拟合
- Step 5：模型精度验证
- Level 3：逆向推荐引擎原型

---

## 2. 工作目录结构

当前目录已整理为以下结构：

- [impedance_model.py](impedance_model.py)：主模型文件，包含 Step 1~5 与逆向推荐引擎
- [recommend_cli.py](recommend_cli.py)：命令行推荐入口
- `data/raw/`：历史实验原始 Excel
- `data/processed/`：模型运行后生成的 CSV 中间产物与验证结果
- `docs/`：数据审计、离线验证报告和阶段笔记
- `assets/`：阻抗柜铭牌与电路图图片
- `scripts/`：早期分析、检查和调试脚本
- `notebooks/`：交互式验证和推荐参数试验

```text
.
├── impedance_model.py
├── recommend_cli.py
├── data/
│   ├── raw/
│   └── processed/
├── docs/
├── assets/
├── notebooks/
└── scripts/
```

模型运行后还会生成：

- `data/processed/_processed_data.csv`：阻抗解析后的完整中间数据
- `data/processed/_model_data.csv`：仅保留有实验结果的建模数据
- `data/processed/_validation_summary.csv`：Step 5 分层验证汇总
- `data/processed/_validation_worst_cases.csv`：误差最大的样本清单
- `docs/_data_audit_report.md`：数据口径与可用性审计
- `docs/_offline_validation_report.md`：离线验证报告

---

## 3. 数据文件说明

### 3.1 原始数据文件

历史数据来自以下 Excel：

- `data/raw/预期波.xlsx`
- `data/raw/预期波2.xlsx`（2025,10-2025.12）
- `data/raw/预期波2024.xlsx`
- `data/raw/预期波2025年1月到9月 (2).xlsx`
- `data/raw/2F_CAL_20260324 (1).xlsx`

### 3.2 数据规模

- 原始总记录数：983
- 去重后记录数：929
- 统一后字段数：20
- 旧版仅使用有 3P/4P 三相明细的记录：376
- 当前统一实验记录模型可用于主模型的记录：957
- 暂不进入主模型、等待业务确认的 `2P` 记录：22

### 3.3 统一 Schema

每条记录主要包含以下字段：

- `pdf_name`：目标规格名，例如 `CAL-6kA-3P(400V)`
- `rms_symmetrical_current`：实测短路电流
- `power_factor`：实测功率因数
- `rms_open_circuit_voltage`：实测开路电压
- `reactor_before`
- `resistor_before`
- `reactor_after`
- `resistor_after`
- `primary_tap`
- `secondary_side_voltage`
- `loads_connection`
- `rms_i_avg_1/2/3`
- `avg_pf_1/2/3`
- `rms_phase_voltage_1/2/3`

### 3.4 数据特点

在建模过程中，已经确认以下事实：

1. `rms_symmetrical_current` 与三相平均电流本质上表示同一量。
2. 真正目标值不应直接取实测值，而应从 `pdf_name` 中解析额定规格。
3. `loads_connection = Primary` 时，后级阻抗一般为 `--`。
4. 同一个 `pdf_name` 可能对应多种不同开关组合。
5. 数据中存在少量格式异常：
	- 缺少 `K` 前缀，例如 `C:3/5/9/13`
	- 字段值串列污染，例如 `reactor_after = "Resistor after: --"`

代码中已对上述异常做了兼容处理。

---

## 4. 4 个阻抗装置的数字化建模

本项目将 4 个阻抗装置的铭牌信息转成 Python 查找表。

### 4.1 前级电抗器 `reactor_before`

- 型号：`WB3.500.208.1`
- 4 段串联，段内互斥
- 总范围：`0 ~ 47.66 mΩ`

### 4.2 前级电阻器 `resistor_before`

- 型号：`WB3.500.208.2`
- 4 段串联，段内互斥
- 总范围：`0 ~ 51.0 mΩ`

### 4.3 后级电抗器 `reactor_after`

- 型号：`AT3.500.207.1`
- 5 段串联，段内互斥
- 总范围：`0 ~ 273.0 mΩ`

### 4.4 后级电阻器 `resistor_after`

- 型号：`AT3.500.207.2`
- 5 段串联，段内互斥
- 总范围：`0 ~ 527.785 mΩ`

### 4.5 建模原则

每个 block 满足：

- 同一 block 内只允许选一个 K
- 也允许旁路（等效 0）
- 各 block 串联，因此总阻抗为各段之和

这就是 Step 1 的基础。

---

## 5. K 开关字符串的编码规则

历史数据中的开关配置示例：

`A:K5/9 B:K2/5/8 C:K2/3/6/8`

含义：

- A 相接入 `K5`、`K9`
- B 相接入 `K2`、`K5`、`K8`
- C 相接入 `K2`、`K3`、`K6`、`K8`

特殊值：

- `--`：表示该装置无开关接入，等效阻抗为 0

当前解析器支持：

- 标准格式：`A:K1/4/5`
- 异常格式：`A:1/4/5`

---

## 6. 电路物理模型

### 6.1 电路拓扑

电路结构如下：

电源 → 变压器(T12, tap 可调) → 前级阻抗 → 合闸开关 → 被试设备 → 后级阻抗 → 回路

也就是说：

- 前级阻抗与后级阻抗串联
- 系统本身还存在固有电阻与电抗

### 6.2 正向模型

定义：

- `R_ext = R_before + R_after`
- `X_ext = X_before + X_after`
- `R_sys, X_sys`：系统固有阻抗

则总阻抗：

$$
Z = (R_{ext}+R_{sys}) + j(X_{ext}+X_{sys})
$$

阻抗模值：

$$
|Z| = \sqrt{(R_{ext}+R_{sys})^2 + (X_{ext}+X_{sys})^2}
$$

电流：

$$
I = \frac{V_{phase}}{|Z|}
$$

功率因数：

$$
PF = \frac{R_{ext}+R_{sys}}{|Z|}
$$

代码中使用的电压为开路相电压：

$$
V_{phase} = \frac{V_{oc,line}}{\sqrt{3}}
$$

由于阻抗单位采用 `mΩ`，所以实现中会做 `mΩ -> Ω` 的单位换算。

---

## 7. Step 1 ~ Step 5 的实现逻辑

### Step 1：建立阻抗查找表

作用：

- 将铭牌信息数字化
- 建立 `K编号 -> 阻抗值` 映射
- 作为后续全部计算的底层基础

### Step 2：将历史开关配置解析为等效阻抗

作用：

- 把字符串配置转成各相阻抗
- 再转成三相平均阻抗
- 最终得到：
  - `R_before_avg`
  - `X_before_avg`
  - `R_after_avg`
  - `X_after_avg`
  - `R_ext_avg`
  - `X_ext_avg`

### Step 3：建立正向物理模型

作用：

- 给定阻抗配置，预测电流与 PF
- 同时从有结果数据中反算单条记录的 `R_sys_est / X_sys_est`

### Step 4：拟合系统固有阻抗

作用：

- 用统一实验记录模型筛出的 957 条 `model_usable` 数据拟合 `R_sys / X_sys`
- 当前采用粗到细网格搜索
- 比较两种策略：
  1. 全局一组系统阻抗
  2. 按 `loads_connection` 分组拟合

当前结论：

- 分组拟合优于全局拟合

当前按 `topology + loads_connection` 分组拟合，主要参数为：

- `single_path|Primary`: `R_sys = 4.645 mΩ`, `X_sys = 11.299 mΩ`
- `single_path|Primary+After`: `R_sys = 7.817 mΩ`, `X_sys = 15.365 mΩ`
- `three_phase|Primary`: `R_sys = 3.494 mΩ`, `X_sys = 8.624 mΩ`
- `three_phase|Primary+After`: `R_sys = 9.500 mΩ`, `X_sys = 12.339 mΩ`

### Step 5：验证模型精度

作用：

- 对拟合后的模型做总体与分层验证
- 查看误差是否满足目标
- 输出误差最大的样本用于排查

当前统一模型验证结果：

- 总体电流 `MAPE = 3.00%`
- `<3%` 命中率 `70.2%`
- `<5%` 命中率 `85.2%`
- `<10%` 命中率 `95.6%`
- `PF_MAE = 0.0193`

旧版三相明细子集仍可单独查看：`three_phase` 子集 `MAPE = 2.78%`，`<5%` 命中率 `86.4%`。

结论：

- 模型已经具备工程可用性
- 但尚未达到 `>90%` 记录电流误差 `<5%` 的目标

---

## 8. 当前系统能力判断

| 层级 | 当前判断 | 说明 |
|---|---|---|
| Level 1 历史推荐 | ✅ 可行 | 可直接从历史数据检索相似配置 |
| Level 2 正向预测 | ✅ 可行 | 已完成物理模型与参数拟合 |
| Level 3 逆向推荐 | ✅ 可行 | 已完成可运行原型 |
| Level 4 闭环修正 | ⚠️ 部分可行 | 可做误差补偿，但目前还未加入补偿模型 |

---

## 9. Level 3：逆向推荐引擎原理

### 9.1 输入

逆向推荐需要的目标输入：

- 目标电流 `target_current_a`
- 目标功率因数 `target_pf`
- 开路线电压 `open_circuit_line_voltage_v`
- 连接模式 `loads_connection`

也可以直接给：

- `pdf_name`

由系统自动从 `pdf_name` 中解析目标电流与规格信息。

### 9.2 核心思路

先由目标电流反推目标总阻抗：

$$
|Z_{target}| = \frac{V_{phase}}{I_{target}}
$$

再由目标 PF 分解成：

$$
R_{target} = |Z_{target}| \cdot PF
$$

$$
X_{target} = |Z_{target}| \cdot \sqrt{1-PF^2}
$$

然后减去系统阻抗：

$$
R_{ext,target} = R_{target} - R_{sys}
$$

$$
X_{ext,target} = X_{target} - X_{sys}
$$

最后在全部合法组合中搜索最接近的外部电阻与电抗组合，并用正向模型复算，选出 Top-K。

### 9.3 当前实现特点

当前逆向推荐引擎是第一版工程原型，特点如下：

1. `three_phase` 默认采用三相平衡推荐；`single_path` 输出 A 相单路径推荐
2. 支持 `Primary` 与 `Primary+After` 两种模式
3. 支持历史配置优先排序
4. 支持从 `pdf_name` 自动解析目标电流

---

## 10. 推荐接口说明

### 10.1 Python 接口

核心对象：`RecommendationEngine`

主要接口：

- `RecommendationEngine.build()`
- `engine.recommend()`
- `engine.recommend_by_pdf_name()`

#### 示例 1：直接按目标值推荐

```python
import impedance_model as im

engine = im.RecommendationEngine.build(verbose=True)
rec = engine.recommend(
	 target_current_a=7500,
	 target_pf=0.48,
	 open_circuit_line_voltage_v=425.0,
	 loads_connection='auto',
	 top_k=5,
)

print(rec)
```

#### 示例 2：按 `pdf_name` 推荐

```python
import impedance_model as im

engine = im.RecommendationEngine.build(verbose=True)
rec = engine.recommend_by_pdf_name(
	 pdf_name='CAL-6kA-3P(400V).pdf',
	 target_pf=0.677,
	 open_circuit_line_voltage_v=426.25,
	 loads_connection='auto',
	 top_k=5,
)

print(rec)
```

### 10.2 命令行接口

文件： [recommend_cli.py](recommend_cli.py)

#### 用 `pdf_name` 推荐

```bash
python recommend_cli.py --pdf-name "CAL-6kA-3P(400V).pdf" --target-pf 0.677 --voltage 426.25 --top-k 5
```

#### 用直接目标值推荐

```bash
python recommend_cli.py --target-current 7500 --target-pf 0.48 --voltage 425 --top-k 5
```

#### 可选参数

- `--loads-connection auto|Primary|Primary+After`
- `--output result.csv`

### 10.3 Jupyter Notebook

适合做交互式验证和案例复盘：

- [notebooks/01_data_and_model_validation.ipynb](notebooks/01_data_and_model_validation.ipynb)：读取现有模型产物、查看验证汇总、误差分层和最差样本，也可以从原始 Excel 重建一次 pipeline。
- [notebooks/02_recommendation_sandbox.ipynb](notebooks/02_recommendation_sandbox.ipynb)：手动输入目标电流、PF、电压，调用推荐引擎查看 Top-K 候选配置。

建议从项目根目录启动：

```bash
python -m pip install -r requirements.txt
python -m jupyter lab
```

---

## 11. 输出字段说明

推荐结果中常见字段包括：

- `loads_connection`
- `I_pred`
- `PF_pred`
- `I_err_pct`
- `PF_err`
- `reactor_before`
- `resistor_before`
- `reactor_after`
- `resistor_after`
- `R_ext_rec`
- `X_ext_rec`
- `R_sys_used`
- `X_sys_used`
- `score`
- `final_score`

历史优先特征包括：

- `history_same_pdf_count`
- `history_impedance_count`
- `history_config_count`

其中：

- `score`：纯物理误差评分
- `final_score`：物理误差 + 历史偏好加权后的最终排序分数

---

## 12. 主要输出文件说明

### `data/processed/_processed_data.csv`

包含：

- 所有原始记录
- 4 个装置的阻抗解析结果
- 外部总阻抗结果

### `data/processed/_model_data.csv`

包含：

- 有实验结果的记录
- 拟合后的系统参数
- 预测值与误差列

### `data/processed/_validation_summary.csv`

包含 Step 5 的分层验证结果：

- overall
- 按 `loads_connection`
- 按电流区间
- 按 PF 区间
- 按 `primary_tap`

### `data/processed/_validation_worst_cases.csv`

包含误差最大的样本，便于分析模型薄弱点。

---

## 13. 当前已发现的误差来源

虽然当前模型已经可用，但误差仍主要集中在以下场景：

1. 某些 `primary_tap` 区间
2. 某些 PF 区间，特别是 `0.5 ~ 0.7`
3. `5000A ~ 8000A` 区间
4. 个别数据录入异常
5. 三相不完全平衡，但当前推荐引擎采用平衡三相近似

因此当前模型更适合：

- 作为推荐初值生成器
- 作为实验前配置缩小范围工具
- 作为历史配置的物理评分器

而不是直接替代实验人员最终判断。

---

## 14. 当前实现的局限性

1. **系统阻抗只按 `loads_connection` 分组**，尚未引入 `tap`、电压等更细分条件。
2. **逆向推荐目前采用平衡三相假设**，还未做三相独立优化。
3. **未加入误差补偿模型**，因此 Step 5 还未完全达到目标精度。
4. **历史优先排序是第一版启发式加权**，后续可进一步优化。

---

## 15. 下一步建议

建议后续按以下顺序推进：

### 15.1 短期优化

1. 按 `primary_tap` 或电流区间细分 `R_sys / X_sys`
2. 对误差最大的样本增加数据清洗规则
3. 加入经验补偿项（残差模型）

### 15.2 推荐系统增强

1. 支持三相非平衡推荐
2. 支持历史同规格优先
3. 支持输出推荐理由与候选对比

### 15.3 验证与验收

1. 做留一法离线验证
2. 统计 Top-K 推荐命中率
3. 用实际新增实验数据验证泛化能力

---

## 16. 代码入口建议

如果要继续开发，建议从以下位置开始阅读：

1. [impedance_model.py](impedance_model.py)
	- Step 1~5 主逻辑
	- 推荐引擎主逻辑
2. [recommend_cli.py](recommend_cli.py)
	- 命令行调用方式

建议阅读顺序：

1. `DEVICE_MAP` 与 4 个查找表
2. `parse_k_switch_string()`
3. `add_impedance_columns()`
4. `forward_model()`
5. `fit_system_impedance_models()`
6. `validate_forward_model_accuracy()`
7. `RecommendationEngine`

---

## 17. 一句话总结

这个项目的核心思想是：

> 先把 K 开关配置翻译成等效阻抗，再用交流电路物理模型把阻抗翻译成电流与 PF，最后基于拟合后的系统参数，反向搜索最接近目标的阻抗开关组合。

---

## 18. 面向业务同事的通俗说明

如果不看代码、不看公式，这个系统可以简单理解成：

### 18.1 这个系统到底在做什么？

实验人员平时会遇到一个典型问题：

> 我现在要做一个 `6kA / 3P / 400V` 或者 `1500A / 4P / 400V` 的实验，
> 那么前级和后级的电抗器、电阻器到底应该怎么投切？

以前通常依赖：

- 老师傅经验
- 翻历史记录
- 多次试错

这个系统的目标就是把这个过程标准化：

1. **先读懂历史实验数据**
2. **再读懂阻抗柜铭牌**
3. **然后用电路公式算出每种配置大概会打出什么电流/PF**
4. **最后从大量可行组合里选出最接近目标的几套推荐方案**

所以从业务视角看，它就是一个：

> **“输入目标规格，输出推荐阻抗开关配置”的决策辅助工具。**

### 18.2 它不是在替代实验，而是在减少试错

这个系统的定位不是“完全取代实验人员”，而是：

- 帮助快速缩小搜索范围
- 给出更合理的起始配置
- 减少反复试投、反复改 K 开关的次数
- 提高经验沉淀效率

也就是说，它更像：

- 一个**实验前预估器**
- 一个**历史知识库检索器**
- 一个**阻抗配置求解器**

而不是一个“100% 无误的自动控制器”。

### 18.3 为什么这个系统以前难做，现在能做？

以前难点主要有两个：

1. **历史数据里存的是 K 开关字符串，不是直接阻抗值**
	- 例如 `A:K5/9 B:K2/5/8 C:K2/3/6/8`
	- 这对人来说能看懂，对机器来说不能直接计算

2. **系统本身有固有阻抗，但没有明确写出来**
	- 变压器、电缆、母排、连接件都会影响结果
	- 如果不知道它们，就不能准确预测电流

现在之所以可做，是因为本项目已经把这两件事补齐了：

- 把 K 开关转换成了真实阻抗
- 把系统固有阻抗从历史数据里拟合出来了

所以现在系统不只是“查历史”，而是真正具备了“会算”的能力。

### 18.4 对业务最直接的价值是什么？

#### 价值 1：减少试验前人工查表时间

以前：

- 看图纸
- 看铭牌
- 翻 Excel
- 找历史相似案例
- 手工估算

现在：

- 直接输入目标规格 / 电流 / PF / 电压
- 系统输出 Top-K 推荐组合

#### 价值 2：把“经验”变成可复用规则

老工程师知道哪些组合常用，但这种经验不容易稳定传承。

现在系统可以把：

- 历史高频配置
- 相似规格配置
- 物理上更接近目标的配置

统一合并到一个评分里。

#### 价值 3：帮助新规格快速找到起始点

对于历史没完全做过的规格，也可以通过物理模型先给出一个合理初值，而不是从零试起。

#### 价值 4：积累长期可优化的数据资产

随着后续实验数据继续积累：

- 拟合参数会更稳定
- 推荐排序会更可靠
- 误差补偿也可以持续增强

### 18.5 业务上应该怎样理解当前模型精度？

目前 Step 5 统一模型验证结果是：

- 总体 `MAPE = 3.00%`
- `85.2%` 的样本，预测电流误差在 `5%` 以内
- `95.6%` 的样本，误差在 `10%` 以内

从工程角度，这意味着：

- 它已经足够做**实验前推荐和预估**
- 但还不适合宣称为“绝对精确”
- 它是一个很好的**起始配置生成器**

更直接地说：

> 它已经能帮你把“第一枪”打得更准，
> 但还不保证每次都一步到位。

### 18.6 业务人员最该记住的结论

如果你不是开发人员，只要记住下面这几句话就够了：

1. 这个系统已经能根据目标规格推荐阻抗配置。
2. 它不是只会查历史，而是会结合物理模型计算。
3. 现在它适合做“推荐起点”和“辅助决策”。
4. 如果后续再增加补偿模型和更多数据，精度还能继续提升。

---

## 19. 典型案例演示：从输入目标到输出推荐

这一节用一个完整案例，说明系统是怎样一步一步得到推荐结果的。

### 19.1 案例目标

假设现在要做如下目标：

- `pdf_name = CAL-6kA-3P(400V).pdf`
- 目标电流：约 `6000 A`
- 目标 PF：约 `0.677`
- 开路线电压：`426.25 V`

我们希望系统告诉我们：

> 前级电抗器怎么投？
> 前级电阻器怎么投？
> 后级电抗器怎么投？
> 后级电阻器怎么投？

### 19.2 第一步：从 `pdf_name` 读出目标规格

系统首先解析：

- `6kA` → 目标电流 `6000 A`
- `3P` → 三相
- `400V` → 额定电压 `400 V`

注意：

- 这里的 `400V` 是规格电压，不一定等于这次实验实测开路电压
- 真正计算时优先使用本次实验条件下的开路线电压，例如 `426.25V`

### 19.3 第二步：把目标电流转换成目标总阻抗

先算相电压：

$$
V_{phase} = \frac{426.25}{\sqrt{3}} \approx 246.10V
$$

再算目标总阻抗模值：

$$
|Z_{target}| = \frac{246.10}{6000} \Omega \approx 0.04102\Omega = 41.02m\Omega
$$

这表示：

> 如果系统总阻抗大约是 `41.02mΩ`，那么在这个开路电压下，电流大约会是 `6000A`。

### 19.4 第三步：把目标总阻抗拆成电阻和电抗

目标 PF 为 `0.677`，所以：

$$
R_{target} = |Z_{target}| \cdot PF \approx 41.02 \times 0.677 \approx 27.77m\Omega
$$

$$
X_{target} = |Z_{target}| \cdot \sqrt{1 - PF^2} \approx 30.18m\Omega
$$

这表示系统希望达到的总阻抗大致是：

$$
Z_{target} \approx 27.77 + j30.18 \; (m\Omega)
$$

### 19.5 第四步：减去系统固有阻抗

如果选用 `Primary+After` 模式，当前模型拟合得到：

- `R_sys ≈ 9.50mΩ`
- `X_sys ≈ 12.34mΩ`

那么真正需要阻抗柜提供的是：

$$
R_{ext,target} = 27.77 - 9.50 \approx 18.27m\Omega
$$

$$
X_{ext,target} = 30.18 - 12.34 \approx 17.84m\Omega
$$

这一步非常关键，因为它把“目标总阻抗”变成了“阻抗柜要承担的目标阻抗”。

### 19.6 第五步：在全部合法组合里搜索最接近的组合

系统会分别做两件事：

1. 在所有合法电阻组合中，找最接近 `18.27mΩ` 的 `R` 组合
2. 在所有合法电抗组合中，找最接近 `17.84mΩ` 的 `X` 组合

这里的“合法”是指：

- 每个 block 只允许选一个 K 或旁路
- 前级和后级是否参与，由 `loads_connection` 决定

然后把候选电阻组合和候选电抗组合交叉配对，形成大量完整候选配置。

### 19.7 第六步：对每个候选配置做正向复算

每个候选组合都不是直接拿来用，而是再用正向物理模型计算一次：

- 预测电流 `I_pred`
- 预测 PF `PF_pred`

然后计算误差：

- 电流相对目标差多少
- PF 相对目标差多少

再合成一个评分 `score`。

### 19.8 第七步：叠加历史经验排序

如果某些组合：

- 历史上出现过很多次
- 同一 `pdf_name` 下曾经用过
- 相同阻抗级别历史上很常见

那么系统会给它额外加分，形成 `final_score`。

所以最终排序不是“纯物理最优”，而是：

> **物理上接近目标 + 历史上更可信**

### 19.9 第八步：输出 Top-K 推荐结果

例如系统会输出 Top-5：

- 推荐 1：某组前级电抗 + 前级电阻 + 后级电抗 + 后级电阻
- 推荐 2：另一组非常接近的替代方案
- 推荐 3：再一组备用方案

每一条推荐都带有：

- `I_pred`
- `PF_pred`
- `I_err_pct`
- `PF_err`
- `history_*` 统计
- `final_score`

实验人员可以直接用：

- 第 1 名做首选
- 第 2、3 名做备选

### 19.10 这个案例说明了什么？

这个案例本质上说明：

1. 系统不是“拍脑袋推荐”
2. 它先做物理反推，再做组合搜索，再做历史加权
3. 所以推荐结果既有物理依据，也有历史经验支撑

### 19.11 用一句话概括这个案例流程

这个案例的完整逻辑就是：

> **输入目标规格 → 反算目标阻抗 → 减去系统固有阻抗 → 搜索最接近的合法 K 组合 → 用物理模型复算 → 输出 Top-K 推荐。**

---

## 20. 面向不同角色的使用建议

### 20.1 对实验工程师

建议把它当作：

- 起始配置推荐器
- 历史经验检索器
- 备选方案生成器

### 20.2 对工艺/技术负责人

建议把它当作：

- 经验固化工具
- 试验标准化工具
- 数据资产沉淀工具

### 20.3 对开发/数据人员

建议重点继续优化：

- 更细的系统阻抗分层
- 残差补偿模型
- 三相不平衡推荐
- Top-K 离线命中率验证
