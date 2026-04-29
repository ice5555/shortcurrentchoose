import pandas as pd
from pathlib import Path

RAW_DATA_DIR = Path(__file__).resolve().parents[1] / 'data' / 'raw'
files = [
    "2F_CAL_20260324 (1).xlsx",
    "预期波.xlsx",
    "预期波2.xlsx",
    "预期波2024.xlsx",
    "预期波2025年1月到9月 (2).xlsx",
]

for fname in files:
    path = RAW_DATA_DIR / fname
    print("=" * 80)
    print(f"FILE: {fname}")
    print("=" * 80)
    
    xls = pd.ExcelFile(path)
    for sheet in xls.sheet_names:
        df = pd.read_excel(xls, sheet_name=sheet)
        print(f"\n--- Sheet: '{sheet}' ---")
        print(f"Shape: {df.shape[0]} rows x {df.shape[1]} columns")
        print(f"\nColumns:\n  {list(df.columns)}")
        print(f"\nDtypes:\n{df.dtypes.to_string()}")
        print(f"\nMissing (top 15):\n{df.isnull().sum().sort_values(ascending=False).head(15).to_string()}")
        
        # Numeric summary
        num_cols = df.select_dtypes(include='number').columns
        if len(num_cols) > 0:
            print(f"\nNumeric summary (first 10 numeric cols):\n{df[num_cols[:10]].describe().to_string()}")
        
        # Categorical columns & unique values
        cat_cols = df.select_dtypes(include=['object', 'category']).columns
        for c in cat_cols[:10]:
            uvals = df[c].dropna().unique()
            print(f"\nUnique in '{c}' ({len(uvals)}): {uvals[:15]}")
        
        # Check for first 5 rows
        print(f"\nFirst 3 rows:\n{df.head(3).to_string()}")
        print(f"\nDuplicate rows: {df.duplicated().sum()}")
    print("\n")
