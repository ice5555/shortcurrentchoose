import argparse
from pathlib import Path

import impedance_model as im


def main():
    parser = argparse.ArgumentParser(description='Short-circuit impedance switching recommendation CLI')
    parser.add_argument('--pdf-name', type=str, default=None, help='Target pdf_name, e.g. CAL-6kA-3P(400V).pdf')
    parser.add_argument('--target-current', type=float, default=None, help='Target current in A')
    parser.add_argument('--target-pf', type=float, required=True, help='Target power factor')
    parser.add_argument('--voltage', type=float, required=True, help='Open-circuit line voltage in V')
    parser.add_argument('--loads-connection', type=str, default='auto', choices=['auto', 'Primary', 'Primary+After'])
    parser.add_argument('--topology', type=str, default='three_phase',
                        choices=['three_phase', 'single_path'],
                        help='Topology for direct target recommendation. Ignored when --pdf-name is used.')
    parser.add_argument('--top-k', type=int, default=10)
    parser.add_argument('--output', type=str, default=None, help='Optional CSV output path')
    parser.add_argument('--verbose', action='store_true', help='Print model build diagnostics')
    args = parser.parse_args()

    if args.pdf_name is None and args.target_current is None:
        raise SystemExit('Either --pdf-name or --target-current must be provided.')

    engine = im.RecommendationEngine.build(verbose=args.verbose)

    if args.pdf_name is not None:
        rec = engine.recommend_by_pdf_name(
            pdf_name=args.pdf_name,
            target_pf=args.target_pf,
            open_circuit_line_voltage_v=args.voltage,
            loads_connection=args.loads_connection,
            top_k=args.top_k,
        )
    else:
        rec = engine.recommend(
            target_current_a=args.target_current,
            target_pf=args.target_pf,
            open_circuit_line_voltage_v=args.voltage,
            loads_connection=args.loads_connection,
            top_k=args.top_k,
            topology=args.topology,
        )

    show_cols = [
        'topology', 'loads_connection', 'V_model_used', 'system_fit_group',
        'I_pred', 'PF_pred', 'I_err_pct', 'PF_err',
        'history_same_pdf_count', 'history_impedance_count', 'history_config_count',
        'final_score', 'reactor_before', 'resistor_before', 'reactor_after', 'resistor_after'
    ]
    show_cols = [c for c in show_cols if c in rec.columns]
    print('\n=== Recommendation Top-K ===')
    print(rec[show_cols].to_string(index=False, float_format='%.4f'))

    if args.output:
        output_path = Path(args.output)
        rec.to_csv(output_path, index=False, encoding='utf-8-sig')
        print(f'\nSaved recommendations to: {output_path}')


if __name__ == '__main__':
    main()
