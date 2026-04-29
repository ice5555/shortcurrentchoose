from pathlib import Path

import pandas as pd

PROCESSED_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'processed'
df = pd.read_csv(PROCESSED_DATA_DIR / '_model_data.csv')
for i in [100,101,102,103,104,105]:
    r = df.iloc[i]
    print(f'Row {i}: loads_connection="{r["loads_connection"]}"')
    print(f'  reactor_after="{r["reactor_after"]}"')
    print(f'  resistor_after="{r["resistor_after"]}"')
    print(f'  reactor_after_Z_A={r.get("reactor_after_Z_A","?")} B={r.get("reactor_after_Z_B","?")} C={r.get("reactor_after_Z_C","?")} avg={r.get("reactor_after_Z_avg","?")}')
    print(f'  resistor_after_Z_avg={r.get("resistor_after_Z_avg","?")}')
    print()
