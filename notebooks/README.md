# Notebooks

这个目录只放验证和探索用的 Jupyter Notebook。核心模型仍然维护在项目根目录的 `impedance_model.py`。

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
