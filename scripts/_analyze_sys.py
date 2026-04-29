"""Quick analysis: how does R_sys_est / X_sys_est vary with primary_tap?"""
from pathlib import Path

import pandas as pd, numpy as np

PROCESSED_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'processed'
df = pd.read_csv(PROCESSED_DATA_DIR / '_model_data.csv')

print('=== R_sys_est, X_sys_est by primary_tap ===')
print(f'{"tap":>4} {"n":>4} {"R_sys_mean":>10} {"R_sys_med":>10} {"R_sys_std":>10} {"X_sys_mean":>10} {"X_sys_med":>10} {"X_sys_std":>10}')
for tap, g in df.groupby('primary_tap'):
    r = g['R_sys_est'].dropna()
    x = g['X_sys_est'].dropna()
    if len(r) >= 2:
        print(f'{tap:>4.0f} {len(r):>4} {r.mean():>10.2f} {r.median():>10.2f} {r.std():>10.2f} {x.mean():>10.2f} {x.median():>10.2f} {x.std():>10.2f}')

print('\n=== Correlation of R_sys_est/X_sys_est with tap ===')
valid = df[['primary_tap','R_sys_est','X_sys_est']].dropna()
print(f'  corr(tap, R_sys_est) = {valid["primary_tap"].corr(valid["R_sys_est"]):.3f}')
print(f'  corr(tap, X_sys_est) = {valid["primary_tap"].corr(valid["X_sys_est"]):.3f}')

print('\n=== R_sys_est, X_sys_est by loads_connection ===')
for lc, g in df.groupby('loads_connection'):
    r = g['R_sys_est'].dropna()
    x = g['X_sys_est'].dropna()
    print(f'  {lc:20s} n={len(r):>3} R_sys: mean={r.mean():.2f} med={r.median():.2f} std={r.std():.2f}  X_sys: mean={x.mean():.2f} med={x.median():.2f} std={x.std():.2f}')

# Check distribution of I errors at median sys impedance
print('\n=== Error distribution by current range (initial median) ===')
R0, X0 = df['R_sys_est'].median(), df['X_sys_est'].median()
R_tot = df['R_ext_avg'] + R0
X_tot = df['X_ext_avg'] + X0
Z_tot = np.sqrt(R_tot**2 + X_tot**2)
I_pred = df['V_oc_phase'] * 1000 / Z_tot
err_pct = 100 * (I_pred - df['I_measured_avg']) / df['I_measured_avg']
df['_err'] = err_pct.abs()
for lo, hi in [(0,2000),(2000,5000),(5000,8000),(8000,16000)]:
    sub = df[(df['I_measured_avg']>=lo) & (df['I_measured_avg']<hi)]
    if len(sub) > 0:
        print(f'  {lo:>5}-{hi:>5}A: n={len(sub):>3} MAPE={sub["_err"].mean():.2f}% within5%={100*(sub["_err"]<5).mean():.1f}% max={sub["_err"].max():.1f}%')
