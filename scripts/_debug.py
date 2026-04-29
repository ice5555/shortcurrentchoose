from pathlib import Path

import pandas as pd

PROCESSED_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'processed'
df = pd.read_csv(PROCESSED_DATA_DIR / '_model_data.csv')
for i in [100,101,102,103,104,105]:
    r = df.iloc[i]
    print(f'Row {i}: reactor_before="{r["reactor_before"]}"')
    print(f'  resistor_before="{r["resistor_before"]}"')
    print(f'  reactor_before_Z_A={r.get("reactor_before_Z_A","?")} B={r.get("reactor_before_Z_B","?")} C={r.get("reactor_before_Z_C","?")} avg={r.get("reactor_before_Z_avg","?")}')
    print(f'  X_before={r.get("X_before_avg","?")} X_after={r.get("X_after_avg","?")} X_ext={r.get("X_ext_avg","?")}')
    print()
