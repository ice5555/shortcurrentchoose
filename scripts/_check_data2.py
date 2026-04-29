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
has_result = combined['rms_i_avg_1'].notna()
sub = combined[has_result]

# Check dtypes of all columns
print('=== Column dtypes ===')
for c in combined.columns:
    print(f'  {c:35s} dtype={combined[c].dtype}, non-null={combined[c].notna().sum()}, in_result={sub[c].notna().sum()}')

# Check numeric ranges for result rows
print('\n=== Numeric columns in result rows ===')
num_cols = ['rms_symmetrical_current','power_factor','rms_open_circuit_voltage',
            'primary_tap','secondary_side_voltage',
            'rms_i_avg_1','rms_i_avg_2','rms_i_avg_3',
            'avg_pf_1','avg_pf_2','avg_pf_3',
            'rms_phase_voltage_1','rms_phase_voltage_2','rms_phase_voltage_3']
for c in num_cols:
    if c in sub.columns:
        s = pd.to_numeric(sub[c], errors='coerce')
        valid = s.notna().sum()
        if valid > 0:
            print(f'  {c:30s} valid={valid:>4} min={s.min():>10.3f} max={s.max():>10.3f} mean={s.mean():>10.3f}')
        else:
            print(f'  {c:30s} no valid numeric values, sample: {sub[c].head(3).tolist()}')

# Check for non-standard K-switch format
print('\n=== K-switch format anomalies ===')
import re
for col in ['reactor_before','resistor_before','reactor_after','resistor_after']:
    s = sub[col].astype(str).str.strip()
    filled = s[(s != '--') & (s != 'nan')]
    # Check for entries without proper K prefix
    anomalies = []
    for idx, v in filled.items():
        # Look for patterns like C:3/5 instead of C:K3/5
        if re.search(r'[A-C]:\d', v):
            anomalies.append(v)
    if anomalies:
        print(f'  {col}: {len(anomalies)} anomalies (missing K prefix)')
        for a in anomalies[:5]:
            print(f'    {a}')
    else:
        print(f'  {col}: no anomalies')
