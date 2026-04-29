# Notebooks

这个目录只放验证和探索用的 Jupyter Notebook。核心模型的维护源仍然是项目根目录的 `impedance_model.py`；`00_from_zero_business_physics_walkthrough.ipynb` 为了学习和会前预演，额外内嵌了一份核心算法源码。

- `00_from_zero_business_physics_walkthrough.ipynb`: 从 0 开始讲业务场景、物理模型、数据字段、K 开关、模型验证、推荐结果和业务会议问题；Notebook 内嵌核心算法源码，并包含一段可完整跑通的 pipeline 拆解，适合第一次熟悉项目和会前预演。
- `01_data_and_model_validation.ipynb`: 查看现有模型产物、验证汇总、误差分层和最差样本，并可从原始 Excel 重建一次 pipeline。
- `02_recommendation_sandbox.ipynb`: 手动输入目标电流、PF、电压，调用推荐引擎查看 Top-K 候选配置。

建议从项目根目录启动：

```bash
python -m pip install -r requirements.txt
python -m jupyter lab
```

如果只装了经典 Notebook，也可以运行：

```bash
python -m jupyter notebook
```
