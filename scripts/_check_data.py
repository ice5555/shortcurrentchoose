from pathlib import Path

import pandas as pd, numpy as np

RAW_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'raw'
files = ['预期波.xlsx','预期波2.xlsx','预期波2024.xlsx','预期波2025年1月到9月 (2).xlsx','2F_CAL_20260324 (1).xlsx']
all_dfs = []
for f in files:
    p = RAW_DATA_DIR / f
    if p.exists():
        df = pd.read_excel(p, sheet_name=0, header=0)
        df.columns = [c.lower().strip().replace(' ','_') for c in df.columns]
        rename_map = {'rms_i_avg_a':'rms_i_avg_1','rms_i_avg_b':'rms_i_avg_2','rms_i_avg_c':'rms_i_avg_3',
                      'avg_pf_a':'avg_pf_1','avg_pf_b':'avg_pf_2','avg_pf_c':'avg_pf_3',
                      'rms_phase_voltage_a':'rms_phase_voltage_1','rms_phase_voltage_b':'rms_phase_voltage_2','rms_phase_voltage_c':'rms_phase_voltage_3'}
        df = df.rename(columns=rename_map)
        df['source'] = f
        all_dfs.append(df)
combined = pd.concat(all_dfs, ignore_index=True)
n_dedup = combined.drop(columns=['source']).drop_duplicates().shape[0]
print(f'Total: {len(combined)}, Deduped: {n_dedup}')
has_result = combined['rms_i_avg_1'].notna()
print(f'Has results: {has_result.sum()}, No results: {(~has_result).sum()}')
print()
cols = ['rms_symmetrical_current','power_factor','rms_open_circuit_voltage','primary_tap','secondary_side_voltage','rms_i_avg_1','avg_pf_1','rms_phase_voltage_1']
print(combined[has_result][cols].describe().to_string())
print()
print('Sample reactor_before:')
for v in combined[has_result]['reactor_before'].head(10):
    print(f'  {v}')
print('Sample resistor_before:')
for v in combined[has_result]['resistor_before'].head(10):
    print(f'  {v}')
print('Sample reactor_after:')
for v in combined[has_result]['reactor_after'].head(10):
    print(f'  {v}')
print('Sample resistor_after:')
for v in combined[has_result]['resistor_after'].head(10):
    print(f'  {v}')
print()
print('loads_connection:')
print(combined[has_result]['loads_connection'].value_counts())
