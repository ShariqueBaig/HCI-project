"""Independent validity audit of the Phase 3 pilot, from the committed data only.

Needs nothing outside the repo (the raw study files are not committed):
  Phase_3_Submission/data/09_window_predictions.csv   941 windows, labels + predictions
  Phase_3_Submission/data/03_ticks_cleaned.csv        15k daemon ticks with the live features

It answers four questions the analysis report does not:
  1. How much of the headline AUC is "is this the copy-typing baseline?" or
     "how far into the session is it?" rather than strain?
  2. How well does the fitted model do on the contrast that is not confounded
     with typing, and does a single feature beat it?
  3. What does the *live* StressEngine (formula and fitted) read in each section?
  4. Is the shipped coefficient file internally consistent?

Run:  python experiments/audit_pilot_validity.py
"""
import csv
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DATA = os.path.join(ROOT, 'Phase_3_Submission', 'data')
STRESS = ('timed', 'pressure', 'frustration')


def read_csv(name):
    with open(os.path.join(DATA, name), encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def num(value):
    if value in (None, '', 'nan'):
        return np.nan
    return float(value)


def auc(labels, scores):
    labels = np.asarray(labels, dtype=int)
    scores = np.asarray(scores, dtype=float)
    keep = ~np.isnan(scores)
    labels, scores = labels[keep], scores[keep]
    pos, neg = scores[labels == 1], scores[labels == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float('nan')
    better = (pos[:, None] > neg[None, :]).sum()
    ties = (pos[:, None] == neg[None, :]).sum()
    return float((better + 0.5 * ties) / (len(pos) * len(neg)))


def column(rows, name):
    return np.asarray([num(r[name]) for r in rows], dtype=float)


def section_auc(rows, mask, label_fn, scores):
    idx = [i for i, r in enumerate(rows) if mask(r)]
    return auc([label_fn(rows[i]) for i in idx], scores[idx]), len(idx)


def window_audit(rows):
    print('=' * 72)
    print('1-2. WINDOW-LEVEL VALIDITY (941 windows, 7 participants)')
    print('=' * 72)
    y = np.asarray([int(r['stress_label']) for r in rows])
    sec = np.asarray([r['section'] for r in rows])
    pid = np.asarray([r['participant_id'] for r in rows])
    scores = {
        'placeholder': column(rows, 'placeholder_score'),
        'fitted_live': column(rows, 'fitted_live'),
        'fitted_extended': column(rows, 'fitted_extended'),
    }
    print('\nHeadline (as reported):')
    for k, v in scores.items():
        print('  {:<16s} AUC {:.3f}'.format(k, auc(y, v)))

    rng = np.random.default_rng(1)
    pids = sorted(set(pid))
    print('\nParticipant-bootstrap 95% CI (1000 resamples):')
    for k in ('fitted_live', 'fitted_extended'):
        boots = []
        for _ in range(1000):
            chosen = rng.choice(pids, len(pids))
            idx = np.concatenate([np.where(pid == p)[0] for p in chosen])
            a = auc(y[idx], scores[k][idx])
            if not np.isnan(a):
                boots.append(a)
        print('  {:<16s} {}'.format(k, np.percentile(boots, [2.5, 97.5]).round(3)))

    start = column(rows, 'start_s')
    not_base = (sec != 'baseline').astype(int)
    print('\nConfounds (the label is nearly a function of these):')
    print('  seconds since session start alone     AUC {:.3f}'.format(auc(y, start)))
    print('  fitted_extended: "not baseline"       AUC {:.3f}'.format(auc(not_base, scores['fitted_extended'])))
    print('  fitted_live:     "not baseline"       AUC {:.3f}'.format(auc(not_base, scores['fitted_live'])))

    keep = sec != 'baseline'
    print('\nBaseline windows removed (stress vs reading/recovery only, n={}):'.format(int(keep.sum())))
    for k, v in scores.items():
        print('  {:<16s} AUC {:.3f}'.format(k, auc(y[keep], v[keep])))
    for name in ('reversals_s', 'pause_rate', 'dist_s_diag', 'click_rate'):
        print('  single {:<11s} AUC {:.3f}'.format(name, auc(y[keep], column(rows, name)[keep])))

    print('\nMean fitted score by section (reading is the low-load control):')
    for s in ('baseline', 'reading', 'timed', 'pressure', 'frustration', 'recovery'):
        m = sec == s
        for k in ('fitted_live', 'fitted_extended'):
            v = scores[k][m]
            v = v[~np.isnan(v)]
            print('  {:<12s} {:<16s} mean {:5.1f}   >=60: {:3.0f}%   n={}'.format(
                s, k, v.mean(), 100 * (v >= 60).mean(), len(v)))

    n_keys = np.nan_to_num(column(rows, 'n_keys'))
    matched = (n_keys < 8) & np.isin(sec, ('reading', 'timed', 'pressure'))
    lab = (sec != 'reading').astype(int)
    print('\nTask-matched pointer-only contrast (reading 0 vs timed/pressure 1, n={}):'.format(int(matched.sum())))
    print('  fitted_extended        AUC {:.3f}'.format(auc(lab[matched], scores['fitted_extended'][matched])))
    print('  fitted_live            AUC {:.3f}'.format(auc(lab[matched], scores['fitted_live'][matched])))
    for name in ('reversals_s', 'dist_s_diag', 'click_rate', 'v_med', 'idle_frac'):
        print('  single {:<12s}  AUC {:.3f}'.format(name, auc(lab[matched], column(rows, name)[matched])))


def _fit_logistic(X, y, l2=0.05, lr=0.2, iters=2000):
    w = np.zeros(X.shape[1])
    b = 0.0
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-np.clip(X @ w + b, -30, 30)))
        w -= lr * (X.T @ (p - y) / len(y) + l2 * w)
        b -= lr * float(np.mean(p - y))
    return w, b


def pointer_refit(rows):
    """Leave-one-participant-out refit on the task-matched pointer contrast."""
    sec = np.asarray([r['section'] for r in rows])
    pid = np.asarray([r['participant_id'] for r in rows])
    n_keys = np.nan_to_num(column(rows, 'n_keys'))
    keep = (n_keys < 8) & np.isin(sec, ('reading', 'timed', 'pressure'))
    y = (sec != 'reading').astype(float)
    print()
    print('Leave-one-participant-out refit, pointer-only reading vs timed/pressure:')
    for feats in (['reversals_s'], ['reversals_s', 'click_rate'],
                  ['dist_s_diag', 'click_rate', 'v_med', 'reversals_s', 'jerk_mean', 'path_eff', 'idle_frac']):
        X = np.column_stack([column(rows, f) for f in feats])
        ok = keep & ~np.isnan(X).any(axis=1)
        mu, sd = X[ok].mean(axis=0), X[ok].std(axis=0, ddof=1)
        sd[sd == 0] = 1.0
        Z = (X - mu) / sd
        oof = np.full(len(rows), np.nan)
        for p in sorted(set(pid)):
            tr = ok & (pid != p)
            te = ok & (pid == p)
            if te.sum() == 0:
                continue
            w, b = _fit_logistic(Z[tr], y[tr])
            oof[te] = 1.0 / (1.0 + np.exp(-(Z[te] @ w + b)))
        print('  {:<75s} AUC {:.3f}  (n={})'.format(', '.join(feats), auc(y[ok], oof[ok]), int(ok.sum())))


def engine_replay(ticks):
    from backend.stress_engine import DEFAULT_SETTINGS, StressEngine

    print()
    print('=' * 72)
    print('3. LIVE ENGINE REPLAY ON THE LOGGED DAEMON TICKS')
    print('=' * 72)
    ticks = [t for t in ticks if t['phase'] != 'outside_session']
    diag = 2203.0

    idle = {}
    for t in ticks:
        busy = num(t['keys_per_second']) < 0.2 and num(t['mouse_distance']) / diag < 1.36
        idle.setdefault(t['phase'], []).append(busy)
    print('\nShare of ticks the engine treats as idle before any model is consulted:')
    for p in ('baseline', 'reading', 'timed', 'pressure', 'frustration', 'recovery'):
        print('  {:<12s} {:5.1f}%'.format(p, 100 * np.mean(idle[p])))

    def replay(mode):
        by_pid = {}
        for t in ticks:
            by_pid.setdefault(t['participant_id'], []).append(t)
        rows = []
        for ts in by_pid.values():
            engine = StressEngine(dict(DEFAULT_SETTINGS, model_mode=mode))
            for t in ts:
                engine.update({
                    'keys_per_second': num(t['keys_per_second']),
                    'mouse_distance': num(t['mouse_distance']),
                    'mouse_clicks': num(t['mouse_clicks']),
                    'mean_dwell': num(t['mean_dwell']),
                    'error_rate': num(t['error_rate']),
                    'flight_count': num(t['flight_count']),
                    # std_flight is not in the exported ticks, so flight CoV
                    # cannot be computed. Zeroing mean_flight makes the adapter
                    # treat it as unmeasured (neutral) instead of CoV = 0.
                    'mean_flight': 0.0,
                    'std_flight': 0.0,
                })
                rows.append((t['phase'], engine.score, engine.tier,
                             bool(getattr(engine, 'abstained', False))))
        return rows

    logged = [(t['phase'], num(t['score']), int(float(t['tier']))) for t in ticks]
    for label, rows in (('logged formula score', [(p, s, tr, False) for p, s, tr in logged]),
                        ('fitted mode, real engine', replay('fitted'))):
        phases = np.asarray([r[0] for r in rows])
        score = np.asarray([r[1] for r in rows])
        tier = np.asarray([r[2] for r in rows])
        y = np.isin(phases, STRESS).astype(int)
        nb = phases != 'baseline'
        print('\n{}  (AUC all {:.3f}, excluding baseline {:.3f})'.format(
            label, auc(y, score), auc(y[nb], score[nb])))
        for p in ('baseline', 'reading', 'timed', 'pressure', 'frustration', 'recovery'):
            m = phases == p
            print('  {:<12s} mean {:5.1f}   Calm {:5.1f}%'.format(p, score[m].mean(), 100 * (tier[m] == 0).mean()))


def model_consistency():
    print()
    print('=' * 72)
    print('4. SHIPPED COEFFICIENT FILE')
    print('=' * 72)
    with open(os.path.join(ROOT, 'backend', 'fitted_stress_model.json'), encoding='utf-8') as fh:
        spec = json.load(fh)
    problems = []
    for variant, block in spec['models'].items():
        branch = block['mouse']
        n_feat, n_w = len(branch['features']), len(branch['w'])
        print('  {:<9s} mouse branch: {} features, {} weights, {} mu values'.format(
            variant, n_feat, n_w, len(branch['mu'])))
        if not (n_feat == n_w == len(branch['mu'])):
            problems.append('{} mouse branch is not self-consistent'.format(variant))
    if problems:
        print('  PROBLEMS:', '; '.join(problems))
    else:
        print('  consistent')
    return problems


def main():
    rows = read_csv('09_window_predictions.csv')
    window_audit(rows)
    pointer_refit(rows)
    engine_replay(read_csv('03_ticks_cleaned.csv'))
    model_consistency()


if __name__ == '__main__':
    main()
