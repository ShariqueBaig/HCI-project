"""Refit `backend/fitted_stress_model.json` from the raw study sessions.

Run this after adding sessions to `dist/raw data`; it rebuilds the same
30 s windows the analysis uses, refits both branches, re-runs the
leave-one-participant-out validation and rewrites the coefficient file.

Run:  python experiments/train_stress_model.py
"""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, 'experiments'))

from analyze_study_sessions import (  # noqa: E402
    build_windows, load_session, train_and_validate, write_model_json,
)


def main():
    sessions = [load_session(i) for i in range(1, 8)]
    windows = build_windows(sessions)
    fit = train_and_validate(windows)
    spec, path = write_model_json(fit, sessions)

    validation = spec['validation']
    print('windows             :', validation['windows'])
    print('placeholder AUC     :', validation['placeholder_auc'])
    print('fitted live AUC     :', validation['live_fused_auc'])
    print('fitted extended AUC :', validation['extended_fused_auc'])
    print('typing branch AUC   :', validation['typing_branch_auc'])
    print('matched mouse AUC   :', validation['matched_mouse_auc'])
    print('matched typing AUC  :', validation['matched_typing_auc'])
    print('wrote               :', path)


if __name__ == '__main__':
    main()
