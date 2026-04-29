"""
短路平台阻抗投切 — 智能配置推荐系统
Step 1: 阻抗查找表 (Impedance Lookup Tables)
Step 2: K开关字符串解析 → 等效阻抗计算

铭牌数据来源:
  前级电抗器  WB3.500.208.1   (reactor_before)
  前级电阻器  WB3.500.208.2   (resistor_before)
  后级电抗器  AT3.500.207.1   (reactor_after)
  后级电阻器  AT3.500.207.2   (resistor_after)

电路拓扑:
  电源 → 变压器(T12, tap可调) → 前级阻抗 → 合闸开关 → 被试设备
  → 后级阻抗 → 回路。前级和后级串联。
"""

import argparse
import contextlib
import io
import json
import re
import sys
import warnings
import numpy as np
import pandas as pd
from pathlib import Path

warnings.filterwarnings('ignore')
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

# ============================================================================
# Step 1: 四个阻抗装置的查找表
# ============================================================================
# 数据结构: {K编号(int): 阻抗值(mΩ)} 以及 blocks 结构用于合法性校验和枚举
# 每个 block 串联，block 内互斥（只选一个K或旁路bypass=0）

# ---------- 前级电抗器 reactor_before (WB3.500.208.1) ----------
# 4段串联, K1-K10
REACTOR_BEFORE_TABLE = {
    1: 0.33, 2: 0.66,                # Block1 (K01=bypass)
    3: 1.0,  4: 2.0,                 # Block2 (K02=bypass)
    5: 3.0,  6: 6.0,  7: 9.0,        # Block3 (K03=bypass)
    8: 12.0, 9: 24.0, 10: 36.0,      # Block4 (K04=bypass)
}
REACTOR_BEFORE_BLOCKS = [
    [1, 2],        # Block1
    [3, 4],        # Block2
    [5, 6, 7],     # Block3
    [8, 9, 10],    # Block4
]

# ---------- 前级电阻器 resistor_before (WB3.500.208.2) ----------
# 4段串联, K11-K22
RESISTOR_BEFORE_TABLE = {
    11: 0.2,  12: 0.4,  13: 0.6,     # Block1 (K05=bypass)
    14: 0.8,  15: 1.6,  16: 2.4,     # Block2 (K06=bypass)
    17: 3.2,  18: 6.4,  19: 9.6,     # Block3 (K07=bypass)
    20: 12.8, 21: 25.6, 22: 38.4,    # Block4 (K08=bypass)
}
RESISTOR_BEFORE_BLOCKS = [
    [11, 12, 13],   # Block1
    [14, 15, 16],   # Block2
    [17, 18, 19],   # Block3
    [20, 21, 22],   # Block4
]

# ---------- 后级电抗器 reactor_after (AT3.500.207.1) ----------
# 5段串联, K1-K13
REACTOR_AFTER_TABLE = {
    1: 0.6,   2: 1.2,   3: 1.8,      # Block1 (K01=bypass)
    4: 2.4,   5: 4.8,   6: 7.2,      # Block2 (K02=bypass)
    7: 9.6,   8: 19.2,  9: 28.8,     # Block3 (K03=bypass)
    10: 38.4, 11: 76.8, 12: 115.2,   # Block4 (K04=bypass)
    13: 120.0,                         # Block5 (K05=bypass)
}
REACTOR_AFTER_BLOCKS = [
    [1, 2, 3],       # Block1
    [4, 5, 6],       # Block2
    [7, 8, 9],       # Block3
    [10, 11, 12],    # Block4
    [13],            # Block5
]

# ---------- 后级电阻器 resistor_after (AT3.500.207.2) ----------
# 5段串联, K1-K16
RESISTOR_AFTER_TABLE = {
    1: 0.415,  2: 0.83,   3: 1.245,     # Block1 (K01=bypass)
    4: 1.66,   5: 3.32,   6: 4.98,      # Block2 (K02=bypass)
    7: 6.64,   8: 13.28,  9: 19.92,     # Block3 (K03=bypass)
    10: 25.56, 11: 51.12, 12: 76.68,    # Block4 (K04=bypass)
    13: 106.24, 14: 212.48, 15: 318.72, 16: 424.96,  # Block5 (K05=bypass)
}
RESISTOR_AFTER_BLOCKS = [
    [1, 2, 3],          # Block1
    [4, 5, 6],          # Block2
    [7, 8, 9],          # Block3
    [10, 11, 12],       # Block4
    [13, 14, 15, 16],   # Block5
]

# 统一映射: 列名 → (查找表, blocks)
DEVICE_MAP = {
    'reactor_before':  (REACTOR_BEFORE_TABLE,  REACTOR_BEFORE_BLOCKS),
    'resistor_before': (RESISTOR_BEFORE_TABLE, RESISTOR_BEFORE_BLOCKS),
    'reactor_after':   (REACTOR_AFTER_TABLE,   REACTOR_AFTER_BLOCKS),
    'resistor_after':  (RESISTOR_AFTER_TABLE,  RESISTOR_AFTER_BLOCKS),
}


# ============================================================================
# Step 2: K开关字符串解析 & 等效阻抗计算
# ============================================================================

def parse_k_switch_string(value: str) -> dict:
    """
    解析K开关字符串，返回 {相标记: [K编号列表]}.

    格式示例:
      "A:K5/9 B:K2/5/8 C:K2/3/6/8"  → {'A': [5,9], 'B': [2,5,8], 'C': [2,3,6,8]}
      "A:K2/3/6/8"                    → {'A': [2,3,6,8]}
      "--"                            → {}  (无开关接入)

    兼容异常格式 (缺少K前缀): "C:3/5/9/13" → {'C': [3,5,9,13]}
    """
    if not isinstance(value, str):
        return {}
    value = value.strip()
    if value in ('--', '', 'nan', 'None'):
        return {}

    result = {}
    # 匹配标准格式 "A:K1/2/3" 和异常格式 "A:1/2/3" (缺少K)
    # 模式: 相标记(A-C):可选K + 数字/数字/...
    pattern = r'([A-C]):K?([\d/]+)'
    matches = re.findall(pattern, value)
    for phase, nums_str in matches:
        k_nums = [int(n) for n in nums_str.split('/') if n.strip()]
        result[phase] = k_nums
    return result


def compute_impedance_from_k_nums(k_nums: list, lookup_table: dict) -> float:
    """
    根据K编号列表和查找表，计算该相的等效阻抗值(mΩ).
    所有K开关对应的阻抗值求和（因为blocks串联）。

    Parameters:
        k_nums: 该相选中的K编号列表, e.g. [2, 3, 6, 8]
        lookup_table: K编号→阻抗值字典

    Returns:
        总阻抗 (mΩ)
    """
    total = 0.0
    for k in k_nums:
        if k in lookup_table:
            total += lookup_table[k]
        else:
            # K编号不在查找表中 — 可能是旁路开关(K01-K08)，阻抗=0
            pass
    return total


def compute_phase_impedances(switch_str: str, device_name: str) -> dict:
    """
    从K开关字符串计算各相阻抗值。

    Parameters:
        switch_str: 原始K开关字符串, e.g. "A:K5/9 B:K2/5/8 C:K2/3/6/8"
        device_name: 'reactor_before' | 'resistor_before' | 'reactor_after' | 'resistor_after'

    Returns:
        {'A': 阻抗mΩ, 'B': 阻抗mΩ, 'C': 阻抗mΩ} 或子集
    """
    lookup_table, _ = DEVICE_MAP[device_name]
    phases = parse_k_switch_string(switch_str)
    return {ph: compute_impedance_from_k_nums(nums, lookup_table) for ph, nums in phases.items()}


def compute_avg_impedance(switch_str: str, device_name: str) -> float:
    """
    计算三相平均阻抗值。若无开关接入返回0。

    三相平衡假设: 如果只有1相数据，取该相值作为代表。
    如果有多相，取平均值。
    """
    phase_z = compute_phase_impedances(switch_str, device_name)
    if not phase_z:
        return 0.0
    return np.mean(list(phase_z.values()))


# ============================================================================
# 数据加载工具
# ============================================================================

PROJECT_ROOT = Path(__file__).resolve().parent
RAW_DATA_DIR = PROJECT_ROOT / 'data' / 'raw'
PROCESSED_DATA_DIR = PROJECT_ROOT / 'data' / 'processed'
DOCS_DIR = PROJECT_ROOT / 'docs'
FOLDER = str(PROJECT_ROOT)
DATA_FILES = [
    '预期波.xlsx', '预期波2.xlsx', '预期波2024.xlsx',
    '预期波2025年1月到9月 (2).xlsx', '2F_CAL_20260324 (1).xlsx',
]
COL_RENAME = {
    'rms_i_avg_a': 'rms_i_avg_1', 'rms_i_avg_b': 'rms_i_avg_2', 'rms_i_avg_c': 'rms_i_avg_3',
    'avg_pf_a': 'avg_pf_1', 'avg_pf_b': 'avg_pf_2', 'avg_pf_c': 'avg_pf_3',
    'rms_phase_voltage_a': 'rms_phase_voltage_1', 'rms_phase_voltage_b': 'rms_phase_voltage_2',
    'rms_phase_voltage_c': 'rms_phase_voltage_3',
}


def parse_unit_value(val) -> float:
    """
    解析带单位的数值字符串.
    '6.138kA' → 6138.0,  '428.4Volts' → 428.4,  '245V' → 245.0
    纯数字直接返回。
    """
    if pd.isna(val):
        return np.nan
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    # 匹配数值部分和单位
    m = re.match(r'^([\d.]+)\s*(kA|A|Volts?|V|mΩ|Ω)?$', s, re.IGNORECASE)
    if m:
        num = float(m.group(1))
        unit = (m.group(2) or '').lower()
        if unit == 'ka':
            return num * 1000  # kA → A
        return num
    # 尝试直接转换
    try:
        return float(s)
    except ValueError:
        return np.nan


def load_all_data() -> pd.DataFrame:
    """加载全部5个Excel文件，统一schema，返回合并DataFrame."""
    all_dfs = []
    for fname in DATA_FILES:
        path = RAW_DATA_DIR / fname
        if not path.exists():
            print(f'[WARN] 文件不存在: {path}')
            continue
        df = pd.read_excel(path, sheet_name=0, header=0)
        df.columns = [c.lower().strip().replace(' ', '_') for c in df.columns]
        df = df.rename(columns=COL_RENAME)
        df['source'] = fname
        all_dfs.append(df)

    combined = pd.concat(all_dfs, ignore_index=True)

    # 解析带单位的数值列
    unit_cols = [
        'rms_symmetrical_current', 'rms_open_circuit_voltage',
        'rms_i_avg_1', 'rms_i_avg_2', 'rms_i_avg_3',
        'rms_phase_voltage_1', 'rms_phase_voltage_2', 'rms_phase_voltage_3',
    ]
    for col in unit_cols:
        if col in combined.columns:
            combined[col + '_raw'] = combined[col]              # 保留原始值
            combined[col] = combined[col].apply(parse_unit_value)

    # secondary_side_voltage 可能带V后缀
    if 'secondary_side_voltage' in combined.columns:
        combined['secondary_side_voltage'] = combined['secondary_side_voltage'].apply(
            lambda x: parse_unit_value(x) if isinstance(x, str) and not str(x).replace('.','').isdigit() else (float(x) if pd.notna(x) else np.nan)
        )

    # primary_tap 转数值
    if 'primary_tap' in combined.columns:
        combined['primary_tap'] = pd.to_numeric(combined['primary_tap'], errors='coerce')

    return combined


def normalize_pdf_text(pdf_name) -> str:
    """Normalize pdf_name text for lightweight parsing."""
    if not isinstance(pdf_name, str):
        return ''
    return (
        pdf_name.upper()
        .replace('（', '(')
        .replace('）', ')')
        .replace(' ', '')
    )


def classify_topology(pdf_name) -> tuple:
    """
    Classify a record into the model topology groups used by the first version.

    Returns:
        (topology, topology_raw)
        topology is one of: three_phase, single_path, two_pole, unknown.
    """
    text = normalize_pdf_text(pdf_name)
    if '4P' in text:
        return 'three_phase', '4P'
    if '3P' in text:
        return 'three_phase', '3P'
    if '2P' in text:
        return 'two_pole', '2P'
    if '1P' in text:
        return 'single_path', '1P'
    if 'P+N' in text:
        return 'single_path', 'P+N'
    if re.search(r'(^|[-_])P(\(|\+|[-_.]|$)', text):
        return 'single_path', 'P'
    if re.search(r'(^|[-_])N(\(|\+|[-_.]|$)', text):
        return 'single_path', 'N'
    return 'unknown', 'unknown'


def model_voltage_from_topology(open_circuit_voltage, topology, rated_voltage_v=np.nan):
    """
    Convert the recorded open-circuit voltage into the voltage used by the
    single-equivalent-circuit model.
    """
    if pd.isna(open_circuit_voltage):
        return np.nan
    if topology == 'three_phase':
        return float(open_circuit_voltage) / np.sqrt(3)
    if topology == 'single_path':
        # P/P+N 230V/240V records are already single-path voltages.
        # P/P+N 400V/415V IT records are line-voltage specs and behave like
        # phase-voltage tests, so use the phase equivalent.
        if pd.notna(rated_voltage_v) and float(rated_voltage_v) >= 360:
            return float(open_circuit_voltage) / np.sqrt(3)
        if float(open_circuit_voltage) >= 360:
            return float(open_circuit_voltage) / np.sqrt(3)
        return float(open_circuit_voltage)
    return np.nan


def split_from_source(source) -> str:
    """Deterministic first-pass split based on the source workbook."""
    text = str(source)
    if '2025年1月到9月' in text:
        return 'validation'
    if text == '预期波2.xlsx' or '2F_CAL' in text:
        return 'test'
    return 'train'


def _row_data_issues(row) -> str:
    issues = []
    if pd.isna(row.get('target_current_a')):
        issues.append('missing_target_current_from_pdf')
    if pd.isna(row.get('I_measured')):
        issues.append('missing_measured_current')
    if pd.isna(row.get('PF_measured')):
        issues.append('missing_measured_pf')
    if pd.isna(row.get('rms_open_circuit_voltage')):
        issues.append('missing_open_circuit_voltage')
    if pd.isna(row.get('loads_connection')):
        issues.append('missing_loads_connection')
    if row.get('topology') in ('two_pole', 'unknown'):
        issues.append(f'pending_{row.get("topology")}_voltage_rule')
    for col in ['R_ext_avg', 'X_ext_avg']:
        if pd.isna(row.get(col)):
            issues.append(f'missing_{col}')
    return ';'.join(issues)


def add_data_classification(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add the unified business/model fields:
    - topology/data_usage/result_source/split
    - target_current_a parsed from pdf_name
    - I_measured/PF_measured using phase detail first, headline fields second
    - V_model using topology-specific voltage handling
    """
    out = df.copy()

    topology_pairs = out['pdf_name'].apply(classify_topology)
    out['topology'] = topology_pairs.apply(lambda x: x[0])
    out['topology_raw'] = topology_pairs.apply(lambda x: x[1])

    parsed = out['pdf_name'].apply(parse_pdf_target).apply(pd.Series)
    for col in parsed.columns:
        out[col] = parsed[col]

    i_cols = ['rms_i_avg_1', 'rms_i_avg_2', 'rms_i_avg_3']
    pf_cols = ['avg_pf_1', 'avg_pf_2', 'avg_pf_3']
    v_cols = ['rms_phase_voltage_1', 'rms_phase_voltage_2', 'rms_phase_voltage_3']

    out['I_phase_avg'] = out[i_cols].mean(axis=1)
    out['PF_phase_avg'] = out[pf_cols].mean(axis=1)
    out['V_phase_avg'] = out[v_cols].mean(axis=1)

    out['I_measured'] = out['I_phase_avg'].fillna(out['rms_symmetrical_current'])
    out['PF_measured'] = out['PF_phase_avg'].fillna(out['power_factor'])
    out['result_source'] = np.where(out['I_phase_avg'].notna(), 'phase_detail', 'headline')
    out.loc[out['I_measured'].isna(), 'result_source'] = 'missing'

    out['V_model'] = [
        model_voltage_from_topology(v, t, rv)
        for v, t, rv in zip(
            out['rms_open_circuit_voltage'],
            out['topology'],
            out['rated_voltage_v'],
        )
    ]
    # Compatibility aliases used by the existing model code.
    out['V_oc_phase'] = out['V_model']
    out['I_measured_avg'] = out['I_measured']
    out['PF_measured_avg'] = out['PF_measured']

    out['split'] = out['source'].apply(split_from_source)
    out['data_issues'] = out.apply(_row_data_issues, axis=1)

    has_config = out[
        ['reactor_before', 'resistor_before', 'reactor_after', 'resistor_after']
    ].notna().all(axis=1)
    required_for_model = (
        out['I_measured'].notna()
        & out['PF_measured'].notna()
        & out['V_model'].notna()
        & out['loads_connection'].notna()
        & out['R_ext_avg'].notna()
        & out['X_ext_avg'].notna()
        & has_config
        & out['topology'].isin(['three_phase', 'single_path'])
    )
    pending = (
        has_config
        & out['I_measured'].notna()
        & out['PF_measured'].notna()
        & out['loads_connection'].notna()
        & out['topology'].isin(['two_pole', 'unknown'])
    )
    history_only = (
        has_config
        & out['pdf_name'].notna()
        & out['target_current_a'].notna()
        & ~required_for_model
        & ~pending
    )

    out['data_usage'] = 'invalid'
    out.loc[history_only, 'data_usage'] = 'history_only'
    out.loc[pending, 'data_usage'] = 'pending_review'
    out.loc[required_for_model, 'data_usage'] = 'model_usable'

    return out


def assign_system_fit_groups(df_model: pd.DataFrame, min_group_n=20) -> pd.DataFrame:
    """
    Assign the system-impedance fit group. Prefer topology+connection groups,
    then fallback to connection-level groups when a specific group is sparse.
    """
    out = df_model.copy()
    specific = out['topology'].astype(str) + '|' + out['loads_connection'].astype(str)
    conn_group = 'all|' + out['loads_connection'].astype(str)
    specific_counts = specific.map(specific.value_counts())
    conn_counts = conn_group.map(conn_group.value_counts())
    out['specific_system_fit_group'] = specific
    out['connection_system_fit_group'] = conn_group
    out['system_fit_group'] = np.where(
        specific_counts >= min_group_n,
        specific,
        np.where(conn_counts >= min_group_n, conn_group, 'global')
    )
    return out


def add_impedance_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    为DataFrame添加阻抗计算列 (Step 2核心).

    对每条记录的4个K开关列，计算:
    - {device}_Z_A/B/C: 各相阻抗 (mΩ)
    - {device}_Z_avg:   三相平均阻抗 (mΩ)
    - X_before_avg, R_before_avg, X_after_avg, R_after_avg: 汇总
    - R_total_avg, X_total_avg, Z_total_avg: 总阻抗(不含系统阻抗)
    """
    devices = ['reactor_before', 'resistor_before', 'reactor_after', 'resistor_after']

    for dev in devices:
        # 计算各相阻抗
        for phase in ['A', 'B', 'C']:
            col_name = f'{dev}_Z_{phase}'
            df[col_name] = df[dev].apply(
                lambda s, d=dev, p=phase: compute_phase_impedances(str(s), d).get(p, np.nan)
            )
        # 三相平均
        phase_cols = [f'{dev}_Z_{p}' for p in ['A', 'B', 'C']]
        df[f'{dev}_Z_avg'] = df[phase_cols].mean(axis=1, skipna=True)
        # 无开关或不可解析 → 0 (不是NaN)
        # 检测: 原始值为"--"等标记, 或解析不出任何相数据(三相全NaN)
        no_switch = df[dev].astype(str).str.strip().isin(['--', '', 'nan', 'None'])
        all_phase_nan = df[phase_cols].isna().all(axis=1)
        should_zero = no_switch | all_phase_nan
        df.loc[should_zero, f'{dev}_Z_avg'] = 0.0
        for p in ['A', 'B', 'C']:
            df.loc[should_zero, f'{dev}_Z_{p}'] = 0.0

    # 汇总: 电抗(X)来自reactor, 电阻(R)来自resistor
    df['X_before_avg'] = df['reactor_before_Z_avg']   # mΩ
    df['R_before_avg'] = df['resistor_before_Z_avg']   # mΩ
    df['X_after_avg']  = df['reactor_after_Z_avg']     # mΩ
    df['R_after_avg']  = df['resistor_after_Z_avg']    # mΩ

    # 总外部阻抗 (不含R_sys, X_sys)
    df['R_ext_avg'] = df['R_before_avg'] + df['R_after_avg']  # mΩ
    df['X_ext_avg'] = df['X_before_avg'] + df['X_after_avg']  # mΩ
    df['Z_ext_avg'] = np.sqrt(df['R_ext_avg']**2 + df['X_ext_avg']**2)  # mΩ

    return df


# ============================================================================
# Step 3: 正向物理模型 (Forward Physical Model)
# ============================================================================
#
# 电路物理:
#   EMF(开路相电压) = rms_open_circuit_voltage / √3   (V)
#   Z_total = (R_sys + R_ext) + j(X_sys + X_ext)       (mΩ)
#   I = EMF * 1000 / |Z_total|                          (A)
#   PF = R_total / |Z_total|                            (无量纲)
#
# 其中:
#   R_ext = R_before + R_after  (来自K开关配置, Step 2已算)
#   X_ext = X_before + X_after  (来自K开关配置, Step 2已算)
#   R_sys, X_sys = 系统固有阻抗 (变压器+电缆+连接, 待Step 4拟合)
#

def forward_model(R_ext, X_ext, V_phase, R_sys, X_sys):
    """
    正向物理模型: 给定阻抗配置和电压, 预测电流和功率因数.

    Parameters:
        R_ext:   外部总电阻 (mΩ), = R_before + R_after
        X_ext:   外部总电抗 (mΩ), = X_before + X_after
        V_phase: 开路相电压 (V), = V_oc_line / √3
        R_sys:   系统固有电阻 (mΩ)
        X_sys:   系统固有电抗 (mΩ)

    Returns:
        I_pred:  预测电流 (A)
        PF_pred: 预测功率因数 (0~1)
        Z_total: 总阻抗模值 (mΩ)

    支持标量和numpy数组输入.
    """
    R_total = R_ext + R_sys   # mΩ
    X_total = X_ext + X_sys   # mΩ
    Z_total = np.sqrt(R_total**2 + X_total**2)  # mΩ

    # I = V / Z, 单位转换: V(Volts) / Z(mΩ→Ω) = V * 1000 / Z_mΩ
    I_pred = V_phase * 1000.0 / Z_total  # A
    PF_pred = R_total / Z_total           # 无量纲

    return I_pred, PF_pred, Z_total


def forward_model_batch(df, R_sys, X_sys, v_col='V_model'):
    """
    批量正向预测: 为DataFrame中每条记录计算预测电流和PF.

    Parameters:
        df:         DataFrame, 需包含 R_ext_avg, X_ext_avg, 和电压列
        R_sys, X_sys: 系统阻抗参数 (mΩ)
        v_col:      电压列名 (默认 'V_model')

    Returns:
        I_pred, PF_pred, Z_total: numpy arrays
    """
    R_ext = df['R_ext_avg'].values   # mΩ
    X_ext = df['X_ext_avg'].values   # mΩ
    if v_col not in df.columns and v_col == 'V_model':
        v_col = 'V_oc_phase'
    V = df[v_col].values             # V

    return forward_model(R_ext, X_ext, V, R_sys, X_sys)


def prepare_model_data(df):
    """
    为正向模型准备数据: 筛选 model_usable 记录, 计算衍生列.

    添加列:
        - topology/data_usage/result_source/split
        - V_model/V_oc_phase: 模型使用电压
        - I_measured/I_measured_avg: 实测电流
        - PF_measured/PF_measured_avg: 实测PF
        - Z_measured:       实测总阻抗模值 (mΩ), = V_model * 1000 / I
        - R_measured, X_measured: 实测总阻抗分量 (mΩ)
        - R_sys_est, X_sys_est:  单条记录估计的系统阻抗 (mΩ)

    Returns:
        df_model: 仅含 model_usable 记录 (副本)
    """
    if 'data_usage' not in df.columns:
        df = add_data_classification(df)

    df_model = df[df['data_usage'] == 'model_usable'].copy()
    df_model = assign_system_fit_groups(df_model)

    # ── 从实测值反算总阻抗 (用V_oc_phase作为EMF) ──
    df_model['Z_measured'] = df_model['V_model'] * 1000 / df_model['I_measured_avg']  # mΩ
    df_model['R_measured'] = df_model['Z_measured'] * df_model['PF_measured_avg']         # mΩ
    df_model['X_measured'] = df_model['Z_measured'] * np.sqrt(
        np.clip(1 - df_model['PF_measured_avg']**2, 0, 1)
    )  # mΩ

    # ── 单条记录估计系统阻抗 (用于分析) ──
    df_model['R_sys_est'] = df_model['R_measured'] - df_model['R_ext_avg']
    df_model['X_sys_est'] = df_model['X_measured'] - df_model['X_ext_avg']

    # ── 汇总统计 ──
    n_total = len(df_model)
    n_pf = df_model['PF_measured_avg'].notna().sum()
    print(f'Step 3: 模型数据准备完成')
    print(f'  model_usable记录:   {n_total}')
    print(f'  V_model 范围:       {df_model["V_model"].min():.1f} ~ {df_model["V_model"].max():.1f} V')
    print(f'  I_measured 范围:    {df_model["I_measured_avg"].min():.0f} ~ {df_model["I_measured_avg"].max():.0f} A')
    print(f'  有PF记录:           {n_pf}/{n_total}')
    print(f'  Z_measured 范围:    {df_model["Z_measured"].min():.2f} ~ {df_model["Z_measured"].max():.2f} mΩ')
    print('  topology 分布:')
    print(df_model['topology'].value_counts().to_string())
    print('  result_source 分布:')
    print(df_model['result_source'].value_counts().to_string())
    print('  system_fit_group 分布:')
    print(df_model['system_fit_group'].value_counts().to_string())

    # 系统阻抗估计分布 (有PF的记录)
    has_pf = df_model['PF_measured_avg'].notna()
    if has_pf.any():
        sub = df_model[has_pf]
        print(f'\n  === 单条记录反算 R_sys, X_sys 分布 (n={has_pf.sum()}) ===')
        for col in ['R_sys_est', 'X_sys_est']:
            v = sub[col].dropna()
            q1, med, q3 = v.quantile([0.25, 0.5, 0.75])
            print(f'    {col}: mean={v.mean():.2f}, std={v.std():.2f}, '
                  f'median={med:.2f}, IQR=[{q1:.2f}, {q3:.2f}] mΩ')

    return df_model


def evaluate_forward_model(df_model, R_sys, X_sys, label='', v_col='V_model'):
    """
    评估正向模型精度: 计算预测误差统计.

    Parameters:
        df_model: prepare_model_data 的输出 DataFrame
        R_sys, X_sys: 系统阻抗参数 (mΩ)
        label: 打印标签
        v_col: 电压列名

    Returns:
        dict: 误差统计 {metric: value}
    """
    I_pred, PF_pred, Z_pred = forward_model_batch(df_model, R_sys, X_sys, v_col)
    I_meas = df_model['I_measured_avg'].values
    PF_meas = df_model['PF_measured_avg'].values

    # ── 电流误差 ──
    I_err = I_pred - I_meas                                # 绝对误差 (A)
    I_err_pct = 100 * (I_pred - I_meas) / I_meas           # 百分比误差 (%)
    I_abs_err_pct = np.abs(I_err_pct)                       # 绝对百分比误差

    # ── PF误差 (仅有PF的记录) ──
    pf_valid = np.isfinite(PF_meas)
    PF_err = np.full_like(PF_pred, np.nan)
    PF_abs_err = np.full_like(PF_pred, np.nan)
    if pf_valid.any():
        PF_err[pf_valid] = PF_pred[pf_valid] - PF_meas[pf_valid]
        PF_abs_err[pf_valid] = np.abs(PF_err[pf_valid])

    # ── 统计 ──
    stats = {
        'N': len(I_meas),
        'I_MAE_A': np.mean(np.abs(I_err)),
        'I_MAPE_%': np.mean(I_abs_err_pct),
        'I_MedAPE_%': np.median(I_abs_err_pct),
        'I_MaxAPE_%': np.max(I_abs_err_pct),
        'I_within_1%': 100 * np.mean(I_abs_err_pct < 1),
        'I_within_3%': 100 * np.mean(I_abs_err_pct < 3),
        'I_within_5%': 100 * np.mean(I_abs_err_pct < 5),
        'I_within_10%': 100 * np.mean(I_abs_err_pct < 10),
        'I_bias_%': np.mean(I_err_pct),
        'PF_MAE': np.nanmean(PF_abs_err) if pf_valid.any() else np.nan,
        'PF_bias': np.nanmean(PF_err) if pf_valid.any() else np.nan,
    }

    # ── 打印 ──
    tag = f' [{label}]' if label else ''
    print(f'\n  === 正向模型评估{tag} (R_sys={R_sys:.3f}, X_sys={X_sys:.3f} mΩ) ===')
    print(f'    记录数:          {stats["N"]}')
    print(f'    电流 MAE:        {stats["I_MAE_A"]:.1f} A')
    print(f'    电流 MAPE:       {stats["I_MAPE_%"]:.2f}%')
    print(f'    电流 MedAPE:     {stats["I_MedAPE_%"]:.2f}%')
    print(f'    电流 MaxAPE:     {stats["I_MaxAPE_%"]:.2f}%')
    print(f'    误差<1%:         {stats["I_within_1%"]:.1f}% 记录')
    print(f'    误差<3%:         {stats["I_within_3%"]:.1f}% 记录')
    print(f'    误差<5%:         {stats["I_within_5%"]:.1f}% 记录  ← 目标>90%')
    print(f'    误差<10%:        {stats["I_within_10%"]:.1f}% 记录')
    print(f'    电流偏置:        {stats["I_bias_%"]:+.2f}%')
    if pf_valid.any():
        print(f'    PF MAE:          {stats["PF_MAE"]:.4f}')
        print(f'    PF 偏置:         {stats["PF_bias"]:+.4f}')

    return stats


# ============================================================================
# Step 4: 拟合系统固有阻抗 R_sys, X_sys
# ============================================================================

def _fit_objective(df_fit, R_sys, X_sys, pf_weight=100.0):
    """
    Step 4拟合目标函数。

    目标 = 电流MAPE(%) + pf_weight * PF_MAE
    其中 PF_MAE 通常量级约0.01~0.05, 乘以100后与百分比误差处于相近量纲。
    """
    I_pred, PF_pred, _ = forward_model_batch(df_fit, R_sys, X_sys)
    I_meas = df_fit['I_measured_avg'].values
    I_abs_err_pct = np.abs(100.0 * (I_pred - I_meas) / I_meas)

    pf_valid = np.isfinite(df_fit['PF_measured_avg'].values)
    pf_mae = 0.0
    if pf_valid.any():
        pf_meas = df_fit.loc[pf_valid, 'PF_measured_avg'].values
        pf_mae = np.mean(np.abs(PF_pred[pf_valid] - pf_meas))

    return np.mean(I_abs_err_pct) + pf_weight * pf_mae


def fit_system_impedance(
    df_fit,
    label='',
    r_init=None,
    x_init=None,
    pf_weight=100.0,
    n_rounds=4,
):
    """
    用粗到细网格搜索拟合系统固有阻抗。

    Parameters:
        df_fit:    用于拟合的数据子集
        label:     打印标签
        r_init:    R_sys初值 (mΩ), 默认用R_sys_est中位数
        x_init:    X_sys初值 (mΩ), 默认用X_sys_est中位数
        pf_weight: PF误差权重
        n_rounds:  搜索轮数, 每轮缩小窗口

    Returns:
        dict: {
            'label', 'R_sys', 'X_sys', 'objective', 'stats', 'n'
        }
    """
    df_fit = df_fit.copy()
    if r_init is None:
        r_init = float(df_fit['R_sys_est'].median())
    if x_init is None:
        x_init = float(df_fit['X_sys_est'].median())

    # 初始搜索窗口
    r_center = max(r_init, 0.1)
    x_center = max(x_init, 0.1)
    r_half = max(8.0, abs(r_center) * 1.5)
    x_half = max(8.0, abs(x_center) * 1.0)

    best_r = r_center
    best_x = x_center
    best_obj = np.inf

    tag = f' [{label}]' if label else ''
    print(f'\n  Step 4 拟合{tag}: n={len(df_fit)}')
    print(f'    初值: R_sys={r_init:.3f} mΩ, X_sys={x_init:.3f} mΩ')

    for round_idx in range(n_rounds):
        r_vals = np.linspace(max(0.01, r_center - r_half), r_center + r_half, 31)
        x_vals = np.linspace(max(0.01, x_center - x_half), x_center + x_half, 31)

        round_best = None
        round_obj = np.inf
        for r in r_vals:
            for x in x_vals:
                obj = _fit_objective(df_fit, r, x, pf_weight=pf_weight)
                if obj < round_obj:
                    round_obj = obj
                    round_best = (float(r), float(x))

        best_r, best_x = round_best
        best_obj = round_obj
        print(
            f'    round {round_idx + 1}: '
            f'R_sys={best_r:.3f}, X_sys={best_x:.3f}, obj={best_obj:.4f}, '
            f'window=±{r_half:.3f}/±{x_half:.3f}'
        )

        r_center, x_center = best_r, best_x
        r_half /= 3.0
        x_half /= 3.0

    stats = evaluate_forward_model(df_fit, best_r, best_x, label=label or '拟合结果')
    return {
        'label': label,
        'R_sys': best_r,
        'X_sys': best_x,
        'objective': best_obj,
        'stats': stats,
        'n': len(df_fit),
    }


def fit_system_impedance_models(df_model):
    """
    Step 4总控：
    1. 拟合单一全局 R_sys/X_sys
    2. 拟合按 `system_fit_group` 分组的 R_sys/X_sys
    3. 比较两种方案，返回更优方案

    Returns:
        dict: {
            'mode': 'global' | 'by_system_fit_group',
            'global_fit': ...,
            'group_fits': ...,
            'selected': ...,
        }
    """
    print('\n\n' + '=' * 70)
    print('Step 4: 拟合系统固有阻抗 R_sys, X_sys')
    print('=' * 70)

    # 4.1 全局拟合
    global_fit = fit_system_impedance(df_model, label='全局')

    if 'system_fit_group' not in df_model.columns:
        df_model = assign_system_fit_groups(df_model)

    # 4.2 按系统拟合组分组拟合
    group_fits = {}
    for group_key, sub in df_model.groupby('system_fit_group'):
        if group_key == 'global':
            continue
        group_fits[group_key] = fit_system_impedance(sub, label=f'system_fit_group={group_key}')

    # Always fit connection-level fallbacks for recommendation-time sparse groups.
    for conn_value, sub in df_model.groupby('loads_connection'):
        group_key = f'all|{conn_value}'
        if group_key not in group_fits:
            group_fits[group_key] = fit_system_impedance(sub, label=f'system_fit_group={group_key}')

    # 4.3 用整体数据比较两种模式
    # 模式A: 单一全局参数
    global_stats = global_fit['stats']

    # 模式B: 分组参数
    pred_frames = []
    for group_key, sub in df_model.groupby('system_fit_group'):
        fit = group_fits.get(group_key, global_fit)
        tmp = sub.copy()
        I_pred, PF_pred, Z_pred = forward_model_batch(tmp, fit['R_sys'], fit['X_sys'])
        tmp['I_pred'] = I_pred
        tmp['PF_pred'] = PF_pred
        tmp['Z_pred'] = Z_pred
        tmp['R_sys_fit'] = fit['R_sys']
        tmp['X_sys_fit'] = fit['X_sys']
        tmp['system_fit_group_used'] = group_key if group_key in group_fits else 'global'
        pred_frames.append(tmp)

    df_group_pred = pd.concat(pred_frames, axis=0).sort_index()
    I_meas = df_group_pred['I_measured_avg'].values
    I_abs_err_pct = np.abs(100.0 * (df_group_pred['I_pred'].values - I_meas) / I_meas)
    pf_valid = np.isfinite(df_group_pred['PF_measured_avg'].values)
    pf_mae = np.nan
    if pf_valid.any():
        pf_mae = np.mean(np.abs(
            df_group_pred.loc[pf_valid, 'PF_pred'].values -
            df_group_pred.loc[pf_valid, 'PF_measured_avg'].values
        ))

    group_stats = {
        'N': len(df_group_pred),
        'I_MAE_A': np.mean(np.abs(df_group_pred['I_pred'].values - I_meas)),
        'I_MAPE_%': np.mean(I_abs_err_pct),
        'I_MedAPE_%': np.median(I_abs_err_pct),
        'I_MaxAPE_%': np.max(I_abs_err_pct),
        'I_within_1%': 100 * np.mean(I_abs_err_pct < 1),
        'I_within_3%': 100 * np.mean(I_abs_err_pct < 3),
        'I_within_5%': 100 * np.mean(I_abs_err_pct < 5),
        'I_within_10%': 100 * np.mean(I_abs_err_pct < 10),
        'I_bias_%': np.mean(100.0 * (df_group_pred['I_pred'].values - I_meas) / I_meas),
        'PF_MAE': pf_mae,
        'PF_bias': np.mean(
            df_group_pred.loc[pf_valid, 'PF_pred'].values -
            df_group_pred.loc[pf_valid, 'PF_measured_avg'].values
        ) if pf_valid.any() else np.nan,
    }

    print('\n  === Step 4 方案对比 ===')
    print(
        f'    全局拟合:      MAPE={global_stats["I_MAPE_%"]:.2f}%, '
        f'<5%={global_stats["I_within_5%"]:.1f}%, PF_MAE={global_stats["PF_MAE"]:.4f}'
    )
    print(
        f'    分组拟合:      MAPE={group_stats["I_MAPE_%"]:.2f}%, '
        f'<5%={group_stats["I_within_5%"]:.1f}%, PF_MAE={group_stats["PF_MAE"]:.4f}'
    )

    selected_mode = 'by_system_fit_group'
    selected_stats = group_stats
    if global_stats['I_MAPE_%'] <= group_stats['I_MAPE_%']:
        selected_mode = 'global'
        selected_stats = global_stats

    print(f'\n  选用方案: {selected_mode}')

    return {
        'mode': selected_mode,
        'global_fit': global_fit,
        'group_fits': group_fits,
        'group_stats': group_stats,
        'selected_stats': selected_stats,
        'df_group_pred': df_group_pred,
    }


def apply_fitted_system_impedance(df_model, fit_result):
    """
    将Step 4拟合结果应用到数据，生成最终预测列。
    """
    if fit_result['mode'] == 'global':
        r = fit_result['global_fit']['R_sys']
        x = fit_result['global_fit']['X_sys']
        I_pred, PF_pred, Z_pred = forward_model_batch(df_model, r, x)
        out = df_model.copy()
        out['R_sys_fit'] = r
        out['X_sys_fit'] = x
        out['system_fit_group_used'] = 'global'
        out['I_pred_fit'] = I_pred
        out['PF_pred_fit'] = PF_pred
        out['Z_pred_fit'] = Z_pred
    else:
        out_frames = []
        for group_key, sub in df_model.groupby('system_fit_group'):
            fit = fit_result['group_fits'].get(group_key, fit_result['global_fit'])
            I_pred, PF_pred, Z_pred = forward_model_batch(sub, fit['R_sys'], fit['X_sys'])
            tmp = sub.copy()
            tmp['R_sys_fit'] = fit['R_sys']
            tmp['X_sys_fit'] = fit['X_sys']
            tmp['system_fit_group_used'] = group_key if group_key in fit_result['group_fits'] else 'global'
            tmp['I_pred_fit'] = I_pred
            tmp['PF_pred_fit'] = PF_pred
            tmp['Z_pred_fit'] = Z_pred
            out_frames.append(tmp)
        out = pd.concat(out_frames, axis=0).sort_index()

    out['I_err_fit_%'] = 100.0 * (out['I_pred_fit'] - out['I_measured_avg']) / out['I_measured_avg']
    out['PF_err_fit'] = out['PF_pred_fit'] - out['PF_measured_avg']
    return out


# ============================================================================
# Step 5: 正向模型精度验证
# ============================================================================

def _summarize_validation_slice(df_slice, label):
    """汇总某个切片下的模型误差统计。"""
    if len(df_slice) == 0:
        return None

    i_err_col = 'I_err_fit_%' if 'I_err_fit_%' in df_slice.columns else 'I_err_%'
    pf_err_col = 'PF_err_fit' if 'PF_err_fit' in df_slice.columns else None

    i_abs = np.abs(df_slice[i_err_col].values)
    if pf_err_col is not None:
        pf_abs = np.abs(df_slice[pf_err_col].values)
    elif 'PF_pred_fit' in df_slice.columns and 'PF_measured_avg' in df_slice.columns:
        pf_abs = np.abs(df_slice['PF_pred_fit'].values - df_slice['PF_measured_avg'].values)
    elif 'PF_pred' in df_slice.columns and 'PF_measured_avg' in df_slice.columns:
        pf_abs = np.abs(df_slice['PF_pred'].values - df_slice['PF_measured_avg'].values)
    else:
        pf_abs = np.array([])

    return {
        'segment': label,
        'n': len(df_slice),
        'I_MAPE_%': float(np.mean(i_abs)),
        'I_MedAPE_%': float(np.median(i_abs)),
        'I_MaxAPE_%': float(np.max(i_abs)),
        'I_within_1%': float(100 * np.mean(i_abs < 1)),
        'I_within_3%': float(100 * np.mean(i_abs < 3)),
        'I_within_5%': float(100 * np.mean(i_abs < 5)),
        'I_within_10%': float(100 * np.mean(i_abs < 10)),
        'PF_MAE': float(np.nanmean(pf_abs)) if len(pf_abs) else np.nan,
    }


def validate_forward_model_accuracy(df_model_fit, fit_result):
    """
    Step 5: 对Step 4拟合后的正向模型做系统化验证。

    验证内容:
    1. 总体误差统计
    2. 按 `loads_connection` 分层
    3. 按电流区间 / PF区间 / tap 分层
    4. 输出最差样本用于后续排查
    """
    print('\n\n' + '=' * 70)
    print('Step 5: 正向模型精度验证')
    print('=' * 70)

    overall = _summarize_validation_slice(df_model_fit, 'overall')
    print('  === 总体验证 ===')
    print(f'    样本数:         {overall["n"]}')
    print(f'    电流 MAPE:      {overall["I_MAPE_%"]:.2f}%')
    print(f'    电流 MedAPE:    {overall["I_MedAPE_%"]:.2f}%')
    print(f'    电流 MaxAPE:    {overall["I_MaxAPE_%"]:.2f}%')
    print(f'    误差<1%:        {overall["I_within_1%"]:.1f}%')
    print(f'    误差<3%:        {overall["I_within_3%"]:.1f}%')
    print(f'    误差<5%:        {overall["I_within_5%"]:.1f}%  ← 目标>90%')
    print(f'    误差<10%:       {overall["I_within_10%"]:.1f}%')
    print(f'    PF MAE:         {overall["PF_MAE"]:.4f}')

    meets_target = overall['I_within_5%'] >= 90.0
    print(f'    目标判定:       {"PASS" if meets_target else "NOT PASS"}')

    summaries = [overall]

    print('\n  === 按 loads_connection 分层 ===')
    for conn_value, sub in df_model_fit.groupby('loads_connection'):
        stat = _summarize_validation_slice(sub, f'loads_connection={conn_value}')
        summaries.append(stat)
        print(
            f'    {conn_value:16s} n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <5%={stat["I_within_5%"]:.1f}% '
            f'PF_MAE={stat["PF_MAE"]:.4f}'
        )

    print('\n  === 按 topology 分层 ===')
    for topology, sub in df_model_fit.groupby('topology'):
        stat = _summarize_validation_slice(sub, f'topology={topology}')
        summaries.append(stat)
        print(
            f'    {topology:16s} n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <3%={stat["I_within_3%"]:.1f}% '
            f'PF_MAE={stat["PF_MAE"]:.4f}'
        )

    print('\n  === 按 system_fit_group 分层 ===')
    for group_key, sub in df_model_fit.groupby('system_fit_group_used'):
        stat = _summarize_validation_slice(sub, f'system_fit_group={group_key}')
        summaries.append(stat)
        print(
            f'    {group_key:28s} n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <3%={stat["I_within_3%"]:.1f}% '
            f'PF_MAE={stat["PF_MAE"]:.4f}'
        )

    print('\n  === 按 split 分层 ===')
    for split, sub in df_model_fit.groupby('split'):
        stat = _summarize_validation_slice(sub, f'split={split}')
        summaries.append(stat)
        print(
            f'    {split:12s} n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <3%={stat["I_within_3%"]:.1f}% '
            f'PF_MAE={stat["PF_MAE"]:.4f}'
        )

    print('\n  === 按 result_source 分层 ===')
    for result_source, sub in df_model_fit.groupby('result_source'):
        stat = _summarize_validation_slice(sub, f'result_source={result_source}')
        summaries.append(stat)
        print(
            f'    {result_source:12s} n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <3%={stat["I_within_3%"]:.1f}% '
            f'PF_MAE={stat["PF_MAE"]:.4f}'
        )

    current_bins = [0, 2000, 5000, 8000, 16000]
    print('\n  === 按电流区间分层 ===')
    for lo, hi in zip(current_bins[:-1], current_bins[1:]):
        sub = df_model_fit[(df_model_fit['I_measured_avg'] >= lo) & (df_model_fit['I_measured_avg'] < hi)]
        stat = _summarize_validation_slice(sub, f'I in [{lo},{hi})')
        if stat is None:
            continue
        summaries.append(stat)
        print(
            f'    {lo:>5}-{hi:<5} A  n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <5%={stat["I_within_5%"]:.1f}% max={stat["I_MaxAPE_%"]:.1f}%'
        )

    pf_bins = [0.0, 0.3, 0.5, 0.7, 1.01]
    print('\n  === 按 PF 区间分层 ===')
    for lo, hi in zip(pf_bins[:-1], pf_bins[1:]):
        sub = df_model_fit[(df_model_fit['PF_measured_avg'] >= lo) & (df_model_fit['PF_measured_avg'] < hi)]
        stat = _summarize_validation_slice(sub, f'PF in [{lo},{hi})')
        if stat is None:
            continue
        summaries.append(stat)
        print(
            f'    {lo:>4.1f}-{hi:<4.1f}     n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <5%={stat["I_within_5%"]:.1f}%'
        )

    print('\n  === 按 primary_tap 分层 (样本数>=5) ===')
    tap_stats = []
    for tap, sub in df_model_fit.groupby('primary_tap'):
        if len(sub) < 5:
            continue
        stat = _summarize_validation_slice(sub, f'tap={int(tap)}')
        stat['primary_tap'] = int(tap)
        summaries.append(stat)
        tap_stats.append(stat)
    tap_stats = sorted(tap_stats, key=lambda x: x['I_MAPE_%'], reverse=True)
    for stat in tap_stats[:10]:
        print(
            f'    tap={stat["primary_tap"]:>2} n={stat["n"]:>3} '
            f'MAPE={stat["I_MAPE_%"]:.2f}% <5%={stat["I_within_5%"]:.1f}%'
        )

    i_err_col = 'I_err_fit_%' if 'I_err_fit_%' in df_model_fit.columns else 'I_err_%'
    i_pred_col = 'I_pred_fit' if 'I_pred_fit' in df_model_fit.columns else 'I_pred'
    pf_pred_col = 'PF_pred_fit' if 'PF_pred_fit' in df_model_fit.columns else 'PF_pred'

    worst_cases = df_model_fit.copy()
    worst_cases['I_abs_err_fit_%'] = np.abs(worst_cases[i_err_col])
    worst_cases = worst_cases.sort_values('I_abs_err_fit_%', ascending=False)
    print('\n  === 最差样本 Top 15 ===')
    worst_cols = [
        'pdf_name', 'topology', 'result_source', 'loads_connection', 'primary_tap', 'I_measured_avg',
        i_pred_col, i_err_col, 'PF_measured_avg', pf_pred_col,
        'R_ext_avg', 'X_ext_avg', 'R_sys_fit', 'X_sys_fit', 'system_fit_group_used',
    ]
    print(worst_cases[worst_cols].head(15).to_string(index=False, float_format='%.2f'))

    summary_df = pd.DataFrame(summaries)
    return {
        'overall': overall,
        'summary_df': summary_df,
        'worst_cases_df': worst_cases,
        'meets_target': meets_target,
        'selected_mode': fit_result['mode'],
    }


def _markdown_table(df):
    """Render a small DataFrame as markdown without requiring tabulate."""
    if len(df) == 0:
        return ''
    data = df.copy()
    data.columns = [str(c) for c in data.columns]
    def clean(value):
        return str(value).replace('|', '\\|')
    rows = [[clean(x) for x in data.columns]]
    for _, row in data.iterrows():
        rows.append([clean(x) for x in row.tolist()])
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    def fmt(row):
        return '| ' + ' | '.join(cell.ljust(widths[i]) for i, cell in enumerate(row)) + ' |'
    sep = '| ' + ' | '.join('-' * widths[i] for i in range(len(widths))) + ' |'
    return '\n'.join([fmt(rows[0]), sep] + [fmt(row) for row in rows[1:]])


def generate_data_audit_report(df, df_model, path):
    """Write a compact business-facing data audit report."""
    lines = []
    lines.append('# Data Audit Report')
    lines.append('')
    lines.append('## Summary')
    lines.append('')
    lines.append(f'- Total processed records: {len(df)}')
    lines.append(f'- Model usable records: {len(df_model)}')
    lines.append(f'- Pending review records: {int((df["data_usage"] == "pending_review").sum())}')
    lines.append(f'- History-only records: {int((df["data_usage"] == "history_only").sum())}')
    lines.append(f'- Invalid records: {int((df["data_usage"] == "invalid").sum())}')
    lines.append('')
    lines.append('## Data Usage')
    lines.append('')
    lines.append(_markdown_table(df['data_usage'].value_counts(dropna=False).rename_axis('data_usage').reset_index(name='count')))
    lines.append('')
    lines.append('## Topology')
    lines.append('')
    lines.append(_markdown_table(pd.crosstab(df['topology'], df['data_usage'], dropna=False).reset_index()))
    lines.append('')
    lines.append('## Result Source')
    lines.append('')
    lines.append(_markdown_table(pd.crosstab(df['result_source'], df['data_usage'], dropna=False).reset_index()))
    lines.append('')
    lines.append('## Split')
    lines.append('')
    lines.append(_markdown_table(pd.crosstab(df['split'], df['data_usage'], dropna=False).reset_index()))
    lines.append('')
    lines.append('## Source Workbook')
    lines.append('')
    lines.append(_markdown_table(pd.crosstab(df['source'], df['data_usage'], dropna=False).reset_index()))
    lines.append('')

    pending_cols = [
        'pdf_name', 'topology', 'topology_raw', 'rms_symmetrical_current',
        'power_factor', 'rms_open_circuit_voltage', 'loads_connection',
        'data_issues', 'source',
    ]
    pending = df[df['data_usage'] == 'pending_review'][pending_cols].head(30)
    lines.append('## Pending Review Samples')
    lines.append('')
    lines.append(_markdown_table(pending) if len(pending) else 'No pending review samples.')
    lines.append('')

    invalid_cols = ['pdf_name', 'data_issues', 'source']
    invalid = df[df['data_usage'] == 'invalid'][invalid_cols].head(30)
    lines.append('## Invalid Samples')
    lines.append('')
    lines.append(_markdown_table(invalid) if len(invalid) else 'No invalid samples.')
    lines.append('')

    Path(path).write_text('\n'.join(lines), encoding='utf-8')


def generate_offline_validation_report(df_model_fit, validation_result, fit_result, path):
    """Write a compact model validation report."""
    summary_df = validation_result['summary_df'].copy()
    key_cols = ['segment', 'n', 'I_MAPE_%', 'I_within_3%', 'I_within_5%', 'PF_MAE']
    existing = [c for c in key_cols if c in summary_df.columns]

    phase_detail = df_model_fit[df_model_fit['result_source'] == 'phase_detail']
    headline = df_model_fit[df_model_fit['result_source'] == 'headline']
    extra_rows = []
    for label, sub in [('legacy_phase_detail_subset', phase_detail), ('headline_subset', headline)]:
        stat = _summarize_validation_slice(sub, label)
        if stat:
            extra_rows.append(stat)

    lines = []
    lines.append('# Offline Validation Report')
    lines.append('')
    lines.append('## Summary')
    lines.append('')
    overall = validation_result['overall']
    lines.append(f'- Selected fit mode: {fit_result["mode"]}')
    lines.append(f'- Model usable records: {overall["n"]}')
    lines.append(f'- Current MAPE: {overall["I_MAPE_%"]:.3f}%')
    lines.append(f'- Current within +/-3%: {overall["I_within_3%"]:.1f}%')
    lines.append(f'- Current within +/-5%: {overall["I_within_5%"]:.1f}%')
    lines.append(f'- PF MAE: {overall["PF_MAE"]:.4f}')
    lines.append('')
    lines.append('## Main Segments')
    lines.append('')
    lines.append(_markdown_table(summary_df[existing]))
    lines.append('')
    if extra_rows:
        lines.append('## Result Source Comparison')
        lines.append('')
        lines.append(_markdown_table(pd.DataFrame(extra_rows)[existing]))
        lines.append('')
    lines.append('## Notes')
    lines.append('')
    lines.append('- `phase_detail` rows correspond to the old 3P/4P-style data path.')
    lines.append('- `headline` rows use `rms_symmetrical_current` and `power_factor` as measured results.')
    lines.append('- `two_pole` and `unknown` records are excluded from the first-version main model.')
    lines.append('')

    Path(path).write_text('\n'.join(lines), encoding='utf-8')


# ============================================================================
# Level 3: 逆向推荐引擎
# ============================================================================

_DEVICE_OPTION_CACHE = {}
_PATH_OPTION_CACHE = {}


def _format_phase_switch(k_nums):
    if not k_nums:
        return '--'
    return 'K' + '/'.join(str(k) for k in k_nums)


def _format_balanced_switch_string(k_nums):
    phase_str = _format_phase_switch(k_nums)
    if phase_str == '--':
        return '--'
    return f'A:{phase_str} B:{phase_str} C:{phase_str}'


def _format_switch_for_topology(switch_string, topology):
    """Render single-path recommendations as A-only switches."""
    if topology != 'single_path':
        return switch_string
    if switch_string == '--':
        return '--'
    phases = parse_k_switch_string(str(switch_string))
    if not phases:
        return '--'
    k_nums = phases.get('A') or next(iter(phases.values()))
    return f'A:{_format_phase_switch(k_nums)}'


def enumerate_device_options(device_name):
    """
    枚举单个阻抗装置的所有合法组合。

    当前逆向引擎采用“三相平衡推荐”版本：
    A/B/C 三相使用相同的 K 组合，因此基于单相枚举即可。
    """
    if device_name in _DEVICE_OPTION_CACHE:
        return _DEVICE_OPTION_CACHE[device_name]

    table, blocks = DEVICE_MAP[device_name]
    options = []

    def dfs(block_idx, current_k):
        if block_idx == len(blocks):
            z = sum(table[k] for k in current_k) if current_k else 0.0
            options.append({
                'device_name': device_name,
                'k_nums': tuple(current_k),
                'z_mohm': float(z),
                'switch_string': _format_balanced_switch_string(current_k),
            })
            return

        block = blocks[block_idx]
        # bypass
        dfs(block_idx + 1, current_k)
        # choose exactly one K in this block
        for k in block:
            dfs(block_idx + 1, current_k + [k])

    dfs(0, [])
    options = sorted(options, key=lambda x: (x['z_mohm'], len(x['k_nums']), x['k_nums']))
    _DEVICE_OPTION_CACHE[device_name] = options
    return options


def enumerate_path_options(kind, loads_connection):
    """
    枚举 R 路径或 X 路径的总阻抗组合。

    kind:
        'reactor'  -> X 路径
        'resistor' -> R 路径
    loads_connection:
        'Primary' / 'Primary+After'
    """
    cache_key = (kind, loads_connection)
    if cache_key in _PATH_OPTION_CACHE:
        return _PATH_OPTION_CACHE[cache_key]

    if kind == 'reactor':
        before_device = 'reactor_before'
        after_device = 'reactor_after'
        total_col = 'X_ext_target'
    else:
        before_device = 'resistor_before'
        after_device = 'resistor_after'
        total_col = 'R_ext_target'

    before_options = enumerate_device_options(before_device)
    if loads_connection == 'Primary+After':
        after_options = enumerate_device_options(after_device)
    else:
        after_options = [{
            'device_name': after_device,
            'k_nums': tuple(),
            'z_mohm': 0.0,
            'switch_string': '--',
        }]

    combos = []
    for b in before_options:
        for a in after_options:
            combos.append({
                'kind': kind,
                'loads_connection': loads_connection,
                before_device: b['switch_string'],
                after_device: a['switch_string'],
                'before_z_mohm': b['z_mohm'],
                'after_z_mohm': a['z_mohm'],
                'total_z_mohm': b['z_mohm'] + a['z_mohm'],
                total_col: b['z_mohm'] + a['z_mohm'],
            })

    combos = pd.DataFrame(combos)
    _PATH_OPTION_CACHE[cache_key] = combos
    return combos


def parse_pdf_target(pdf_name):
    """从 `pdf_name` 解析目标电流/拓扑/电压/PF。"""
    if not isinstance(pdf_name, str):
        return {
            'target_current_a': np.nan,
            'phases': np.nan,
            'rated_voltage_v': np.nan,
            'target_pf_from_pdf': np.nan,
            'topology': 'unknown',
            'topology_raw': 'unknown',
        }

    text = pdf_name.strip()
    current_a = np.nan
    phases = np.nan
    rated_voltage_v = np.nan
    target_pf = np.nan

    m_current = re.search(r'CAL-[^0-9]*([0-9.]+)\s*([kK]?A)', text, re.IGNORECASE)
    if m_current:
        current_val = float(m_current.group(1))
        unit = m_current.group(2).lower()
        current_a = current_val * 1000 if unit == 'ka' else current_val

    m_phase = re.search(r'-(\d)P', text, re.IGNORECASE)
    if m_phase:
        phases = int(m_phase.group(1))

    m_voltage = re.search(r'\((\d+(?:\.\d+)?)(?:V)?', text, re.IGNORECASE)
    if m_voltage:
        rated_voltage_v = float(m_voltage.group(1))

    m_pf = re.search(r'PF\s*([0-9.]+)', text, re.IGNORECASE)
    if m_pf:
        target_pf = float(m_pf.group(1))

    topology, topology_raw = classify_topology(pdf_name)

    return {
        'target_current_a': current_a,
        'phases': phases,
        'rated_voltage_v': rated_voltage_v,
        'target_pf_from_pdf': target_pf,
        'topology': topology,
        'topology_raw': topology_raw,
    }


def _choose_system_fit_group(fit_result, loads_connection, topology='three_phase'):
    if fit_result['mode'] == 'global':
        return 'global'
    candidates = [
        f'{topology}|{loads_connection}',
        f'all|{loads_connection}',
        'global',
    ]
    for key in candidates:
        if key == 'global' or key in fit_result['group_fits']:
            return key
    return 'global'


def _get_system_params(fit_result, loads_connection, topology='three_phase'):
    group_key = _choose_system_fit_group(fit_result, loads_connection, topology)
    if group_key == 'global':
        fit = fit_result['global_fit']
    else:
        fit = fit_result['group_fits'][group_key]
    return fit['R_sys'], fit['X_sys'], group_key


def _get_system_params_for_connection(fit_result, loads_connection):
    R_sys, X_sys, _ = _get_system_params(fit_result, loads_connection, topology='three_phase')
    return R_sys, X_sys


def build_history_library(df_model_fit):
    """
    建立历史配置知识库，用于对逆向搜索结果做历史优先排序。
    """
    config_cols = [
        'loads_connection', 'reactor_before', 'resistor_before',
        'reactor_after', 'resistor_after'
    ]

    hist = df_model_fit.copy()
    hist['R_ext_round'] = hist['R_ext_avg'].round(3)
    hist['X_ext_round'] = hist['X_ext_avg'].round(3)

    config_counts = (
        hist.groupby(config_cols, dropna=False)
        .agg(
            history_config_count=('pdf_name', 'size'),
            history_pdf_nunique=('pdf_name', 'nunique'),
        )
        .reset_index()
    )

    impedance_counts = (
        hist.groupby(['loads_connection', 'R_ext_round', 'X_ext_round'], dropna=False)
        .agg(history_impedance_count=('pdf_name', 'size'))
        .reset_index()
    )

    pdf_config_counts = (
        hist.groupby(['pdf_name'] + config_cols, dropna=False)
        .agg(history_same_pdf_count=('pdf_name', 'size'))
        .reset_index()
    )

    return {
        'config_counts': config_counts,
        'impedance_counts': impedance_counts,
        'pdf_config_counts': pdf_config_counts,
    }


def enrich_recommendations_with_history(result_df, history_library=None, reference_pdf_name=None):
    """
    为推荐结果叠加历史频次特征，并生成 `final_score`。
    """
    if history_library is None or len(result_df) == 0:
        out = result_df.copy()
        out['history_config_count'] = 0
        out['history_pdf_nunique'] = 0
        out['history_impedance_count'] = 0
        out['history_same_pdf_count'] = 0
        out['final_score'] = out['score']
        return out

    out = result_df.copy()
    out['R_ext_round'] = out['R_ext_rec'].round(3)
    out['X_ext_round'] = out['X_ext_rec'].round(3)

    config_cols = [
        'loads_connection', 'reactor_before', 'resistor_before',
        'reactor_after', 'resistor_after'
    ]
    out = out.merge(history_library['config_counts'], on=config_cols, how='left')
    out = out.merge(
        history_library['impedance_counts'],
        on=['loads_connection', 'R_ext_round', 'X_ext_round'],
        how='left',
    )

    if reference_pdf_name is not None:
        pdf_hist = history_library['pdf_config_counts']
        pdf_hist = pdf_hist[pdf_hist['pdf_name'] == reference_pdf_name].drop(columns=['pdf_name'])
        out = out.merge(pdf_hist, on=config_cols, how='left')
    else:
        out['history_same_pdf_count'] = 0

    for col in [
        'history_config_count', 'history_pdf_nunique',
        'history_impedance_count', 'history_same_pdf_count'
    ]:
        if col not in out.columns:
            out[col] = 0
        out[col] = out[col].fillna(0).astype(int)

    # 历史优先加分：
    # - 同pdf历史配置优先级最高
    # - 同阻抗级次之
    # - 全局历史配置频次再次之
    out['history_bonus'] = (
        0.60 * np.minimum(out['history_same_pdf_count'], 10)
        + 0.12 * np.minimum(out['history_impedance_count'], 20)
        + 0.05 * np.minimum(out['history_config_count'], 20)
    )
    out['final_score'] = out['score'] - out['history_bonus']
    out = out.drop(columns=['R_ext_round', 'X_ext_round'])
    return out


def build_recommendation_engine(verbose=True):
    """
    构建推荐引擎所需的全部工件。
    """
    output_context = contextlib.nullcontext() if verbose else contextlib.redirect_stdout(io.StringIO())
    with output_context:
        if verbose:
            print('Building recommendation engine...')
        df = load_all_data()
        df = add_impedance_columns(df)
        df = add_data_classification(df)
        df_model = prepare_model_data(df)
        fit_result = fit_system_impedance_models(df_model)
        df_model_fit = apply_fitted_system_impedance(df_model, fit_result)
        history_library = build_history_library(df_model_fit)
    return {
        'df': df,
        'df_model': df_model,
        'df_model_fit': df_model_fit,
        'fit_result': fit_result,
        'history_library': history_library,
    }


class RecommendationEngine:
    """面向调用方的推荐引擎接口。"""

    def __init__(self, artifacts):
        self.df = artifacts['df']
        self.df_model = artifacts['df_model']
        self.df_model_fit = artifacts['df_model_fit']
        self.fit_result = artifacts['fit_result']
        self.history_library = artifacts['history_library']

    @classmethod
    def build(cls, verbose=True):
        return cls(build_recommendation_engine(verbose=verbose))

    def recommend(
        self,
        target_current_a,
        target_pf,
        open_circuit_line_voltage_v,
        loads_connection='auto',
        top_k=10,
        reference_pdf_name=None,
        topology='three_phase',
    ):
        rec = inverse_recommend_configs(
            target_current_a=target_current_a,
            target_pf=target_pf,
            open_circuit_line_voltage_v=open_circuit_line_voltage_v,
            fit_result=self.fit_result,
            loads_connection=loads_connection,
            top_k=max(top_k * 5, 30),
            topology=topology,
        )
        rec = enrich_recommendations_with_history(
            rec,
            history_library=self.history_library,
            reference_pdf_name=reference_pdf_name,
        )
        rec = rec.sort_values(['final_score', 'score', 'I_err_pct'], key=lambda s: np.abs(s) if s.name == 'I_err_pct' else s)
        return rec.head(top_k).reset_index(drop=True)

    def recommend_by_pdf_name(
        self,
        pdf_name,
        target_pf,
        open_circuit_line_voltage_v,
        loads_connection='auto',
        top_k=10,
    ):
        parsed = parse_pdf_target(pdf_name)
        if not np.isfinite(parsed['target_current_a']):
            raise ValueError(f'无法从 pdf_name 解析目标电流: {pdf_name}')
        rec = self.recommend(
            target_current_a=parsed['target_current_a'],
            target_pf=target_pf,
            open_circuit_line_voltage_v=open_circuit_line_voltage_v,
            loads_connection=loads_connection,
            top_k=top_k,
            reference_pdf_name=pdf_name,
            topology=parsed['topology'],
        )
        rec['pdf_name'] = pdf_name
        rec['rated_voltage_v'] = parsed['rated_voltage_v']
        rec['phases'] = parsed['phases']
        rec['topology_raw'] = parsed['topology_raw']
        return rec


def inverse_recommend_configs(
    target_current_a,
    target_pf,
    open_circuit_line_voltage_v,
    fit_result,
    loads_connection='auto',
    top_k=10,
    top_n_r=40,
    top_n_x=40,
    topology='three_phase',
):
    """
    逆向推荐：给定目标电流/PF/开路电压，输出 Top-K 阻抗配置。

    当前版本采用：
    - 三相平衡推荐
    - 先反算目标总阻抗，再分别搜索最接近的 R/X 路径组合
    - 最后用正向物理模型复算并排序
    """
    modes = ['Primary', 'Primary+After'] if loads_connection == 'auto' else [loads_connection]
    V_model = model_voltage_from_topology(open_circuit_line_voltage_v, topology)
    if not np.isfinite(V_model):
        raise ValueError(f'无法为拓扑 {topology} 计算模型电压')
    results = []

    for mode in modes:
        R_sys, X_sys, system_fit_group = _get_system_params(fit_result, mode, topology=topology)

        Z_target_total = V_model * 1000.0 / target_current_a
        R_total_target = Z_target_total * target_pf
        X_total_target = Z_target_total * np.sqrt(max(0.0, 1.0 - target_pf**2))

        R_ext_target = max(0.0, R_total_target - R_sys)
        X_ext_target = max(0.0, X_total_target - X_sys)

        r_options = enumerate_path_options('resistor', mode).copy()
        x_options = enumerate_path_options('reactor', mode).copy()

        r_options['R_abs_err'] = np.abs(r_options['total_z_mohm'] - R_ext_target)
        x_options['X_abs_err'] = np.abs(x_options['total_z_mohm'] - X_ext_target)

        r_top = r_options.nsmallest(top_n_r, 'R_abs_err').reset_index(drop=True)
        x_top = x_options.nsmallest(top_n_x, 'X_abs_err').reset_index(drop=True)

        for _, r_row in r_top.iterrows():
            for _, x_row in x_top.iterrows():
                R_ext = float(r_row['total_z_mohm'])
                X_ext = float(x_row['total_z_mohm'])
                I_pred, PF_pred, Z_pred = forward_model(R_ext, X_ext, V_model, R_sys, X_sys)

                i_err_pct = 100.0 * (I_pred - target_current_a) / target_current_a
                pf_err = PF_pred - target_pf
                score = abs(i_err_pct) + 100.0 * abs(pf_err) + 0.2 * (
                    abs(R_ext - R_ext_target) + abs(X_ext - X_ext_target)
                )

                results.append({
                    'loads_connection': mode,
                    'topology': topology,
                    'target_current_a': target_current_a,
                    'target_pf': target_pf,
                    'open_circuit_line_voltage_v': open_circuit_line_voltage_v,
                    'V_model_used': float(V_model),
                    'system_fit_group': system_fit_group,
                    'R_sys_used': R_sys,
                    'X_sys_used': X_sys,
                    'R_ext_target': R_ext_target,
                    'X_ext_target': X_ext_target,
                    'reactor_before': _format_switch_for_topology(x_row['reactor_before'], topology),
                    'reactor_after': _format_switch_for_topology(x_row['reactor_after'], topology),
                    'resistor_before': _format_switch_for_topology(r_row['resistor_before'], topology),
                    'resistor_after': _format_switch_for_topology(r_row['resistor_after'], topology),
                    'R_ext_rec': R_ext,
                    'X_ext_rec': X_ext,
                    'I_pred': float(I_pred),
                    'PF_pred': float(PF_pred),
                    'Z_pred': float(Z_pred),
                    'I_err_pct': float(i_err_pct),
                    'PF_err': float(pf_err),
                    'score': float(score),
                })

    result_df = pd.DataFrame(results)
    if len(result_df) == 0:
        return result_df

    dedup_cols = [
        'loads_connection', 'reactor_before', 'resistor_before',
        'reactor_after', 'resistor_after'
    ]
    result_df = result_df.sort_values(['score', 'I_err_pct'], key=lambda s: np.abs(s) if s.name == 'I_err_pct' else s)
    result_df = result_df.drop_duplicates(subset=dedup_cols, keep='first')
    result_df = result_df.sort_values(['score', 'I_err_pct'], key=lambda s: np.abs(s) if s.name == 'I_err_pct' else s)
    return result_df.head(top_k).reset_index(drop=True)


def recommend_from_pdf_name(
    pdf_name,
    target_pf,
    open_circuit_line_voltage_v,
    fit_result,
    loads_connection='auto',
    top_k=10,
):
    """
    从 `pdf_name` 自动解析目标电流后给出推荐。
    """
    parsed = parse_pdf_target(pdf_name)
    if not np.isfinite(parsed['target_current_a']):
        raise ValueError(f'无法从 pdf_name 解析目标电流: {pdf_name}')

    rec = inverse_recommend_configs(
        target_current_a=parsed['target_current_a'],
        target_pf=target_pf,
        open_circuit_line_voltage_v=open_circuit_line_voltage_v,
        fit_result=fit_result,
        loads_connection=loads_connection,
        top_k=top_k,
        topology=parsed['topology'],
    )
    rec['pdf_name'] = pdf_name
    rec['rated_voltage_v'] = parsed['rated_voltage_v']
    rec['phases'] = parsed['phases']
    rec['topology_raw'] = parsed['topology_raw']
    return rec


# ============================================================================
# Step 1 & 2 验证 / 自检
# ============================================================================

def validate_lookup_tables():
    """打印4个查找表的汇总信息并做自检."""
    print('=' * 70)
    print('Step 1: 阻抗查找表验证')
    print('=' * 70)
    for name, (table, blocks) in DEVICE_MAP.items():
        all_keys = set()
        for blk in blocks:
            all_keys.update(blk)
        min_z = sum(min(table[k] for k in blk) for blk in blocks)
        max_z = sum(max(table[k] for k in blk) for blk in blocks)
        n_combos = 1
        for blk in blocks:
            n_combos *= (len(blk) + 1)  # +1 for bypass
        print(f'\n  {name}:')
        print(f'    K编号范围: K{min(all_keys)}-K{max(all_keys)} ({len(all_keys)}个)')
        print(f'    Block数:   {len(blocks)}')
        print(f'    阻抗范围:  {min_z:.3f} ~ {max_z:.3f} mΩ (全选)')
        print(f'    含旁路0:   0 ~ {max_z:.3f} mΩ')
        print(f'    可能组合数: {n_combos} (含旁路)')
        # 校验block内K编号不重叠
        seen = set()
        for i, blk in enumerate(blocks):
            overlap = seen & set(blk)
            if overlap:
                print(f'    ⚠ Block{i+1} K编号与前面重叠: {overlap}')
            seen.update(blk)
        # 校验table keys == block keys
        table_keys = set(table.keys())
        if table_keys != all_keys:
            print(f'    ⚠ 查找表与blocks不一致: 多={table_keys-all_keys}, 缺={all_keys-table_keys}')
        else:
            print(f'    ✓ 查找表与blocks键值一致')


def validate_k_switch_parsing(df: pd.DataFrame):
    """验证K开关解析结果，统计异常."""
    print('\n' + '=' * 70)
    print('Step 2: K开关解析验证')
    print('=' * 70)

    devices = ['reactor_before', 'resistor_before', 'reactor_after', 'resistor_after']
    if 'data_usage' in df.columns:
        has_result = df['data_usage'] == 'model_usable'
    else:
        has_result = df['rms_i_avg_1'].notna()

    for dev in devices:
        table, blocks = DEVICE_MAP[dev]
        all_valid_k = set(table.keys())
        s = df[dev].astype(str).str.strip()
        filled = s[(s != '--') & (s != 'nan') & (s != '')]

        n_total = len(filled)
        n_parse_ok = 0
        n_unknown_k = 0
        unknown_examples = []

        for idx, val in filled.items():
            phases = parse_k_switch_string(val)
            if phases:
                n_parse_ok += 1
                for ph, knums in phases.items():
                    for k in knums:
                        if k not in all_valid_k:
                            n_unknown_k += 1
                            if len(unknown_examples) < 3:
                                unknown_examples.append((val, ph, k))

        print(f'\n  {dev}:')
        print(f'    有值记录数:  {n_total}')
        print(f'    解析成功:    {n_parse_ok} ({100*n_parse_ok/max(n_total,1):.1f}%)')
        print(f'    未知K编号数: {n_unknown_k}')
        if unknown_examples:
            for val, ph, k in unknown_examples:
                print(f'    ⚠ 未知K{k} in phase {ph}: "{val}"')

        # 可建模记录: 阻抗值统计
        sub = df[has_result]
        avg_col = f'{dev}_Z_avg'
        if avg_col in sub.columns:
            valid_z = sub[avg_col].dropna()
            nonzero = valid_z[valid_z > 0]
            print(f'    可建模记录阻抗(mΩ): 非零{len(nonzero)}条, '
                  f'min={nonzero.min():.3f}, max={nonzero.max():.3f}, '
                  f'mean={nonzero.mean():.3f}' if len(nonzero) > 0 else '    全部为0或NaN')

    # 总外部阻抗统计
    sub = df[has_result]
    print(f'\n  === 可建模记录({len(sub)}条)总外部阻抗 ===')
    for c in ['R_ext_avg', 'X_ext_avg', 'Z_ext_avg']:
        v = sub[c].dropna()
        print(f'    {c}: min={v.min():.3f}, max={v.max():.3f}, mean={v.mean():.3f} mΩ')


# ============================================================================
# 主函数
# ============================================================================

if __name__ == '__main__':
    # Step 1: 验证查找表
    validate_lookup_tables()

    # 加载数据
    print('\n\n加载数据...')
    df = load_all_data()
    print(f'总记录数: {len(df)}, 有三相明细结果: {df["rms_i_avg_1"].notna().sum()}')

    # Step 2: 计算阻抗
    print('\n计算阻抗...')
    df = add_impedance_columns(df)
    df = add_data_classification(df)
    print('数据用途分布:')
    print(df['data_usage'].value_counts().to_string())
    validate_k_switch_parsing(df)

    # Step 3: 正向物理模型 — 数据准备 & 初步验证
    print('\n\n' + '=' * 70)
    print('Step 3: 正向物理模型')
    print('=' * 70)
    df_model = prepare_model_data(df)

    # 用单条反算的中位数作为初始估计, 快速验证模型框架
    has_pf = df_model['PF_measured_avg'].notna()
    R_sys_init = df_model.loc[has_pf, 'R_sys_est'].median()
    X_sys_init = df_model.loc[has_pf, 'X_sys_est'].median()
    print(f'\n  初始估计 (单条记录反算中位数):')
    print(f'    R_sys_init = {R_sys_init:.3f} mΩ')
    print(f'    X_sys_init = {X_sys_init:.3f} mΩ')

    # 用初始估计评估模型
    stats_init = evaluate_forward_model(df_model, R_sys_init, X_sys_init, label='初始估计')

    # Step 4: 拟合系统固有阻抗
    fit_result = fit_system_impedance_models(df_model)
    df_model_fit = apply_fitted_system_impedance(df_model, fit_result)

    # PF缺失记录单独评估
    pf_miss = df_model[~has_pf]
    if len(pf_miss) > 0:
        print(f'\n  PF缺失记录 ({len(pf_miss)}条) 单独评估:')
        stats_nopf = evaluate_forward_model(pf_miss, R_sys_init, X_sys_init, label='无PF记录')

    # 展示几条预测 vs 实测 样例
    print('\n\n===== Step 4 拟合后: 预测 vs 实测 样例 (前10条) =====')

    show_cols = ['pdf_name', 'topology', 'result_source', 'I_measured_avg', 'I_pred', 'I_err_%',
                 'PF_measured_avg', 'PF_pred',
                 'R_ext_avg', 'X_ext_avg', 'V_model']
    df_model_fit = df_model_fit.rename(columns={
        'I_pred_fit': 'I_pred',
        'PF_pred_fit': 'PF_pred',
        'Z_pred_fit': 'Z_pred',
        'I_err_fit_%': 'I_err_%',
    })
    print(df_model_fit[show_cols + ['R_sys_fit', 'X_sys_fit']].head(10).to_string(index=False, float_format='%.2f'))

    # Step 5: 模型精度验证
    validation_result = validate_forward_model_accuracy(df_model_fit, fit_result)

    # 保存中间结果
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    output_path = PROCESSED_DATA_DIR / '_processed_data.csv'
    df.to_csv(output_path, index=False, encoding='utf-8-sig')
    model_path = PROCESSED_DATA_DIR / '_model_data.csv'
    df_model_fit.to_csv(model_path, index=False, encoding='utf-8-sig')
    validation_path = PROCESSED_DATA_DIR / '_validation_summary.csv'
    validation_result['summary_df'].to_csv(validation_path, index=False, encoding='utf-8-sig')
    worst_path = PROCESSED_DATA_DIR / '_validation_worst_cases.csv'
    validation_result['worst_cases_df'].to_csv(worst_path, index=False, encoding='utf-8-sig')
    audit_path = DOCS_DIR / '_data_audit_report.md'
    generate_data_audit_report(df, df_model_fit, audit_path)
    offline_path = DOCS_DIR / '_offline_validation_report.md'
    generate_offline_validation_report(df_model_fit, validation_result, fit_result, offline_path)
    print(f'\n中间结果已保存: {output_path} ({len(df)}条)')
    print(f'模型数据已保存: {model_path} ({len(df_model_fit)}条)')
    print(f'验证汇总已保存: {validation_path}')
    print(f'最差样本已保存: {worst_path}')
    print(f'数据审计报告已保存: {audit_path}')
    print(f'离线验证报告已保存: {offline_path}')
