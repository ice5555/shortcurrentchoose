import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import impedance_model as im

# Rebuild pipeline artifacts needed for recommendation
print('Loading data...')
df = im.load_all_data()
df = im.add_impedance_columns(df)
df_model = im.prepare_model_data(df)
fit_result = im.fit_system_impedance_models(df_model)

# Example 1: known target from pdf_name
pdf_name = 'CAL-6kA-3P(400V).pdf'
sub = df_model[df_model['pdf_name'] == pdf_name]
open_circuit_line_voltage_v = float(sub['rms_open_circuit_voltage'].median()) if len(sub) else 428.0
target_pf = float(sub['PF_measured_avg'].median()) if len(sub) else 0.67

print('\n=== Example recommendation ===')
print('pdf_name =', pdf_name)
print('open_circuit_line_voltage_v =', round(open_circuit_line_voltage_v, 3))
print('target_pf =', round(target_pf, 4))
rec = im.recommend_from_pdf_name(
    pdf_name=pdf_name,
    target_pf=target_pf,
    open_circuit_line_voltage_v=open_circuit_line_voltage_v,
    fit_result=fit_result,
    loads_connection='auto',
    top_k=5,
)
print(rec[['loads_connection','I_pred','PF_pred','I_err_pct','PF_err','reactor_before','resistor_before','reactor_after','resistor_after']].to_string(index=False, float_format='%.3f'))

# Example 2: direct target input
print('\n=== Direct target example ===')
rec2 = im.inverse_recommend_configs(
    target_current_a=7500,
    target_pf=0.48,
    open_circuit_line_voltage_v=425.0,
    fit_result=fit_result,
    loads_connection='auto',
    top_k=5,
)
print(rec2[['loads_connection','I_pred','PF_pred','I_err_pct','PF_err','reactor_before','resistor_before','reactor_after','resistor_after']].to_string(index=False, float_format='%.3f'))
