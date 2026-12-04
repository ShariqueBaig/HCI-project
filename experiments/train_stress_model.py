"""Refit `backend/fitted_stress_model.json`.

Two sources:

  python experiments/train_stress_model.py
      Rebuilds the 30 s windows from the raw sessions in `dist/raw data`
      (not committed) and refits.

  python experiments/train_stress_model.py --from-windows
      Refits from the released window table
      `Phase_3_Submission/data/09_window_predictions.csv`. Features there are
      rounded to four decimals, so coefficients differ slightly from a refit
      on the raw sessions, but it needs nothing outside the repo.

Add `--dry-run` to print the fit and compare it with the current file without
writing anything.
"""
import argparse
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'experiments'))

from analyze_study_sessions import (  # noqa: E402
    BACKEND, MOUSE_EXTENDED, TYPING, build_windows, load_session,
    train_and_validate, write_model_json,
)

WINDOWS_CSV = os.path.join(HERE, 'Phase_3_Submission', 'data', '09_window_predictions.csv')
NUMERIC = set(MOUSE_EXTENDED) | set(TYPING) | {'n_moves', 'n_clicks', 'n_keys', 'start_s'}


def windows_from_csv(path=WINDOWS_CSV):
    """Rebuild the in-memory window dicts from the released table."""
    windows = []
    with open(path, encoding='utf-8', newline='') as handle:
        for row in csv.DictReader(handle):
            window = {
                'pid': row['participant_id'], 'arm': row['mode'],
                'start_s': float(row['start_s']), 'phase': row['section'],
                'label': int(row['stress_label']),
                'placeholder': float(row['placeholder_score']) if row['placeholder_score'] else None,
            }
            for name in NUMERIC:
                value = row.get(name)
                window[name] = float(value) if value not in (None, '') else None
            window['mouse_events'] = int(window['n_moves'] or 0) + int(window['n_clicks'] or 0)
            window['keys'] = int(window['n_keys'] or 0)
            windows.append(window)
    return windows


def session_stubs(windows):
    arms = {}
    for window in windows:
        arms[window['pid']] = window['arm']
    return [{'pid': pid, 'arm': arm} for pid, arm in sorted(arms.items())]


def describe(spec):
    for variant, block in spec['models'].items():
        mouse = block['mouse']
        print('  {:<9s} mouse: {} features, {} weights, b={}'.format(
            variant, len(mouse['features']), len(mouse['w']), mouse['b']))
        print('            w =', mouse['w'])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--from-windows', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    if args.from_windows:
        windows = windows_from_csv()
        sessions = session_stubs(windows)
    else:
        sessions = [load_session(i) for i in range(1, 8)]
        windows = build_windows(sessions)
    fit = train_and_validate(windows)

    validation = fit['validation']
    print('windows             :', validation['windows'])
    print('placeholder AUC     :', round(validation['placeholder_auc'], 3))
    print('fitted live AUC     :', round(validation['live_fused_auc'], 4))
    print('fitted extended AUC :', round(validation['extended_fused_auc'], 4))
    print('mouse live AUC      :', round(validation['mouse_live_branch_auc'], 3))
    print('typing branch AUC   :', round(validation['typing_branch_auc'], 3))
    print('matched mouse AUC   :', round(validation['matched_mouse_auc'], 3))
    print('matched typing AUC  :', round(validation['matched_typing_auc'], 3))

    if args.dry_run:
        print('current file:')
        with open(os.path.join(BACKEND, 'fitted_stress_model.json'), encoding='utf-8') as handle:
            describe(json.load(handle))
        print('new fit:')
        describe({'models': {
            'live': {'mouse': fit['models']['mouse_live']},
            'extended': {'mouse': fit['models']['mouse_extended']},
        }})
        return

    provenance = ('refit from the released window table 09_window_predictions.csv '
                  '(features rounded to 4 d.p.)' if args.from_windows else
                  'refit from the raw sessions in dist/raw data')
    spec, path = write_model_json(fit, sessions, provenance=provenance)
    print('wrote               :', path)


if __name__ == '__main__':
    main()
