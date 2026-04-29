import pandas as pd
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

RAW_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'raw'
files = {
    '预期波.xlsx':               '预期波.xlsx',
    '预期波2.xlsx':              '预期波2.xlsx',
    '预期波2024.xlsx':           '预期波2024.xlsx',
    '预期波2025年1月到9月 (2).xlsx': '预期波2025年1月到9月 (2).xlsx',
}
targets = ['reactor_before', 'resistor_before', 'reactor_after', 'resistor_after']
NONE = '--'

all_dfs = []
for label, fname in files.items():
    path = RAW_DATA_DIR / fname
    df = pd.read_excel(path, sheet_name='Sheet1', header=0)
    df.columns = [c.lower().strip().replace(' ', '_') for c in df.columns]
    df['source'] = label
    all_dfs.append(df)

combined = pd.concat(all_dfs, ignore_index=True)
print(f'Total records across all files: {len(combined)}')
print()

# ── Per-column summary ──────────────────────────────────────────────────────
for col in targets:
    s = combined[col].astype(str).str.strip()
    total = len(s)
    none_count = (s == NONE).sum()
    has_val = total - none_count
    top10 = s[s != NONE].value_counts().head(10)
    print('=' * 60)
    print(f'Column: {col}')
    print(f'  Total records      : {total}')
    print(f'  Filled (有值)      : {has_val}  ({100 * has_val / total:.1f}%)')
    print(f'  Empty / "--"       : {none_count}  ({100 * none_count / total:.1f}%)')
    print(f'  Unique values (excl --): {s[s != NONE].nunique()}')
    print(f'  Top 10 values:')
    for v, cnt in top10.items():
        pct = 100 * cnt / has_val if has_val else 0
        print(f'    {str(v):<35} count={cnt:>4}  ({pct:.1f}%)')
    print()

# ── Per-file breakdown ───────────────────────────────────────────────────────
print('=' * 60)
print('Per-file breakdown (filled vs "--" for each column):')
print('=' * 60)
for col in targets:
    print(f'\n  {col}:')
    for label in files:
        sub = combined[combined['source'] == label][col].astype(str).str.strip()
        n = len(sub)
        filled = (sub != NONE).sum()
        pct = 100 * filled / n if n else 0
        print(f'    {label:<44} filled={filled:>3}/{n}  ({pct:.0f}%)')

# ── Switching pattern analysis ───────────────────────────────────────────────
print()
print('=' * 60)
print('Switching pattern: reactor_before vs reactor_after')
rb = combined['reactor_before'].astype(str).str.strip()
ra = combined['reactor_after'].astype(str).str.strip()
cases = {
    'both have reactors':    ((rb != NONE) & (ra != NONE)).sum(),
    'only before (removed)': ((rb != NONE) & (ra == NONE)).sum(),
    'only after  (added)':   ((rb == NONE) & (ra != NONE)).sum(),
    'neither (no reactor)':  ((rb == NONE) & (ra == NONE)).sum(),
}
for k, v in cases.items():
    print(f'  {k:<30}: {v:>4}  ({100 * v / len(combined):.1f}%)')

print()
print('Switching pattern: resistor_before vs resistor_after')
rsb = combined['resistor_before'].astype(str).str.strip()
rsa = combined['resistor_after'].astype(str).str.strip()
cases2 = {
    'both have resistors':   ((rsb != NONE) & (rsa != NONE)).sum(),
    'only before (removed)': ((rsb != NONE) & (rsa == NONE)).sum(),
    'only after  (added)':   ((rsb == NONE) & (rsa != NONE)).sum(),
    'neither (no resistor)': ((rsb == NONE) & (rsa == NONE)).sum(),
}
for k, v in cases2.items():
    print(f'  {k:<30}: {v:>4}  ({100 * v / len(combined):.1f}%)')

# ── Value change analysis (both non-empty) ───────────────────────────────────
print()
print('=' * 60)
print('Value change analysis (when both before & after are filled):')
for b_col, a_col in [('reactor_before', 'reactor_after'),
                     ('resistor_before', 'resistor_after')]:
    sub = combined.copy()
    sub[b_col] = sub[b_col].astype(str).str.strip()
    sub[a_col] = sub[a_col].astype(str).str.strip()
    both = sub[(sub[b_col] != NONE) & (sub[a_col] != NONE)]
    changed = (both[b_col] != both[a_col]).sum()
    same = (both[b_col] == both[a_col]).sum()
    print(f'  {b_col} -> {a_col}:')
    print(f'    both filled={len(both)},  same={same},  changed={changed}')
    if changed > 0:
        chg = both[both[b_col] != both[a_col]][[b_col, a_col]].value_counts().head(10)
        print(f'    Top changes:')
        for (bv, av), cnt in chg.items():
            print(f'      {str(bv):<30} -> {str(av):<30}  x{cnt}')
    print()

# ── Combined component configuration counts ─────────────────────────────────
print('=' * 60)
print('Top 15 combined configurations (reactor_before | resistor_before | reactor_after | resistor_after):')
cfg = (combined['reactor_before'].astype(str).str.strip() + ' | '
     + combined['resistor_before'].astype(str).str.strip() + ' | '
     + combined['reactor_after'].astype(str).str.strip() + ' | '
     + combined['resistor_after'].astype(str).str.strip())
for v, cnt in cfg.value_counts().head(15).items():
    print(f'  {str(v):<80}  x{cnt}')
