import pandas as pd
import re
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
NONE = '--'

all_dfs = []
for label, fname in files.items():
    path = RAW_DATA_DIR / fname
    df = pd.read_excel(path, sheet_name='Sheet1', header=0)
    df.columns = [c.lower().strip().replace(' ', '_') for c in df.columns]
    df['source'] = label
    all_dfs.append(df)

combined = pd.concat(all_dfs, ignore_index=True)
print(f'合计记录数: {len(combined)}\n')

groups = {
    '前极 (before)': ['reactor_before', 'resistor_before'],
    '后级 (after)':  ['reactor_after',  'resistor_after'],
}

for group_name, cols in groups.items():
    print('=' * 70)
    print(f'【{group_name}】')
    print('=' * 70)
    for col in cols:
        s = combined[col].astype(str).str.strip()
        total = len(s)
        filled = s[s != NONE]
        empty_cnt = (s == NONE).sum()

        print(f'\n  ── {col} ──')
        print(f'  有值条数 : {len(filled)} / {total}  ({100*len(filled)/total:.1f}%)')
        print(f'  无值("--"): {empty_cnt}  ({100*empty_cnt/total:.1f}%)')
        print(f'  唯一值数 : {filled.nunique()}')

        # Extract all individual K numbers from values like "A:K1/4/5/8"
        all_knums = []
        for v in filled:
            nums = re.findall(r'K(\d+)', v)
            all_knums.extend([int(n) for n in nums])

        if all_knums:
            knums_series = pd.Series(all_knums)
            print(f'\n  K编号范围 (所有相中提取的 K 序号):')
            print(f'    最小值 : K{knums_series.min()}')
            print(f'    最大值 : K{knums_series.max()}')
            print(f'    均值   : K{knums_series.mean():.1f}')
            print(f'    中位数 : K{knums_series.median():.1f}')
            counts = knums_series.value_counts().sort_index()
            print(f'    各K编号出现频次 (top 20):')
            for k, cnt in counts.sort_values(ascending=False).head(20).items():
                bar = '█' * (cnt // 3 + 1)
                print(f'      K{k:>3}: {cnt:>4}次  {bar}')

        # Phase analysis: how many phases (A only, A+B+C, etc.)
        phase_counts = filled.apply(lambda v: len(re.findall(r'[A-C]:', v))).value_counts().sort_index()
        print(f'\n  涉及相数分布:')
        phase_labels = {0: '无相标记', 1: '单相(A)', 2: '两相', 3: '三相(A/B/C)'}
        for ph, cnt in phase_counts.items():
            print(f'    {phase_labels.get(ph, str(ph)+"相"):<12}: {cnt:>4}条  ({100*cnt/len(filled):.1f}%)')

        print(f'\n  Top 15 高频值:')
        for v, cnt in filled.value_counts().head(15).items():
            print(f'    {str(v):<50} x{cnt}')

# ── 前极 vs 后级 涉及的K编号对比 ────────────────────────────────────────────
print()
print('=' * 70)
print('前极 vs 后级 K编号范围汇总对比')
print('=' * 70)
summary = {}
for col in ['reactor_before', 'resistor_before', 'reactor_after', 'resistor_after']:
    s = combined[col].astype(str).str.strip()
    filled = s[s != NONE]
    knums = [int(n) for v in filled for n in re.findall(r'K(\d+)', v)]
    if knums:
        ks = pd.Series(knums)
        summary[col] = (ks.min(), ks.max(), round(ks.mean(), 1), int(ks.median()))

print(f'  {"列":<25} {"K最小":>6} {"K最大":>6} {"K均值":>7} {"K中位":>7}')
print(f'  {"-"*25} {"-"*6} {"-"*6} {"-"*7} {"-"*7}')
for col, (mn, mx, avg, med) in summary.items():
    print(f'  {col:<25} {mn:>6} {mx:>6} {avg:>7} {med:>7}')
