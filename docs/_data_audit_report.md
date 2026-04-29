# Data Audit Report

## Summary

- Total processed records: 983
- Model usable records: 957
- Pending review records: 22
- History-only records: 4
- Invalid records: 0

## Data Usage

| data_usage     | count |
| -------------- | ----- |
| model_usable   | 957   |
| pending_review | 22    |
| history_only   | 4     |

## Topology

| topology    | history_only | model_usable | pending_review |
| ----------- | ------------ | ------------ | -------------- |
| single_path | 4            | 581          | 0              |
| three_phase | 0            | 376          | 0              |
| two_pole    | 0            | 0            | 22             |

## Result Source

| result_source | history_only | model_usable | pending_review |
| ------------- | ------------ | ------------ | -------------- |
| headline      | 0            | 581          | 22             |
| missing       | 4            | 0            | 0              |
| phase_detail  | 0            | 376          | 0              |

## Split

| split      | history_only | model_usable | pending_review |
| ---------- | ------------ | ------------ | -------------- |
| test       | 0            | 82           | 1              |
| train      | 4            | 535          | 17             |
| validation | 0            | 340          | 4              |

## Source Workbook

| source                   | history_only | model_usable | pending_review |
| ------------------------ | ------------ | ------------ | -------------- |
| 2F_CAL_20260324 (1).xlsx | 0            | 18           | 1              |
| 预期波.xlsx                 | 0            | 31           | 1              |
| 预期波2.xlsx                | 0            | 64           | 0              |
| 预期波2024.xlsx             | 4            | 504          | 16             |
| 预期波2025年1月到9月 (2).xlsx   | 0            | 340          | 4              |

## Pending Review Samples

| pdf_name                 | topology | topology_raw | rms_symmetrical_current | power_factor | rms_open_circuit_voltage | loads_connection | data_issues                   | source                   |
| ------------------------ | -------- | ------------ | ----------------------- | ------------ | ------------------------ | ---------------- | ----------------------------- | ------------------------ |
| CAL-5kA-2P(415V).pdf     | two_pole | 2P           | 5038.0                  | 0.66         | 418.6                    | Primary          | pending_two_pole_voltage_rule | 预期波.xlsx                 |
| CAL-15kA-2P(415V).pdf    | two_pole | 2P           | 15098.0                 | 0.29         | 444.7                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-6kA-2P(400V).pdf     | two_pole | 2P           | 6150.0                  | 0.66         | 425.8                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-1500A-2P(240V).pdf   | two_pole | 2P           | 1514.0                  | 0.96         | 439.0                    | Primary+After    | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-10kA-2P(415V).pdf    | two_pole | 2P           | 10161.0                 | 0.47         | 439.1                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-7.5kA-2P(415V).pdf   | two_pole | 2P           | 7598.0                  | 0.47         | 436.9                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-7.5kA-2P(415V).pdf   | two_pole | 2P           | 7633.0                  | 0.47         | 438.1                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-1500A-2P(415V).pdf   | two_pole | 2P           | 1512.0                  | 0.96         | 437.1                    | Primary+After    | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-1500A-2P(415V).pdf   | two_pole | 2P           | 1517.0                  | 0.95         | 439.1                    | Primary+After    | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-7.5kA-2P(415V).pdf   | two_pole | 2P           | 7659.0                  | 0.46         | 438.7                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-10kA-2P(415V).pdf    | two_pole | 2P           | 10157.0                 | 0.46         | 438.8                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-7.5kA-2P(415V).pdf   | two_pole | 2P           | 7589.0                  | 0.46         | 438.5                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-1500A-2P(400V).pdf   | two_pole | 2P           | 1515.0                  | 0.94         | 423.5                    | Primary+After    | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-6kA-2P(400~410V).pdf | two_pole | 2P           | 6126.0                  | 0.69         | 407.1                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-6kA-2P(400~410V).pdf | two_pole | 2P           | 6126.0                  | 0.69         | 407.1                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-10KA-2P (415V).pdf   | two_pole | 2P           | 10204.0                 | 0.49         | 442.8                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-7.5KA-2P (415V).pdf  | two_pole | 2P           | 7582.0                  | 0.48         | 442.2                    | Primary          | pending_two_pole_voltage_rule | 预期波2024.xlsx             |
| CAL-7.5kA-2P(415V).pdf   | two_pole | 2P           | 7591.0                  | 0.47         | 437.8                    | Primary          | pending_two_pole_voltage_rule | 预期波2025年1月到9月 (2).xlsx   |
| CAL-15kA-2P(415V).pdf    | two_pole | 2P           | 15160.0                 | 0.28         | 443.2                    | Primary          | pending_two_pole_voltage_rule | 预期波2025年1月到9月 (2).xlsx   |
| CAL-10kA-2P(400V).pdf    | two_pole | 2P           | 10122.0                 | 0.45         | 429.1                    | Primary          | pending_two_pole_voltage_rule | 预期波2025年1月到9月 (2).xlsx   |
| CAL-7.5kA-2P(400V).pdf   | two_pole | 2P           | 7580.0                  | 0.48         | 425.0                    | Primary          | pending_two_pole_voltage_rule | 预期波2025年1月到9月 (2).xlsx   |
| CAL-5kA-2P(415V).pdf     | two_pole | 2P           | 5038.0                  | 0.66         | 418.6                    | Primary          | pending_two_pole_voltage_rule | 2F_CAL_20260324 (1).xlsx |

## Invalid Samples

No invalid samples.
