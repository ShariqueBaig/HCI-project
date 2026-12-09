"""Phase 3 analysis of the Aura UI induced-stress pilot (7 sessions).

Reads `dist/raw data/study-results-P-00N.json` and `dist/raw data/ticks 00N.csv`,
derives behavioural features per phase and per rolling window, fits and
validates the stress model, and writes:

  Phase_3_Submission/data/cleaned_study_data.xlsx   cleaned multi-sheet dataset
  Phase_3_Submission/data/*.csv                     one CSV per table
  Phase_3_Submission/figures/f1..f8.png             300 dpi figures
  Phase_3_Submission/results.json                   every computed number
  Phase_3_Submission/findings.html                  self-contained visual summary
  backend/fitted_stress_model.json                  coefficients for backend/stress_model.py

Run:  python experiments/analyze_study_sessions.py
"""
import base64
import csv
import datetime as dt
import json
import math
import os
import statistics as st

import numpy as np

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(HERE, 'dist', 'raw data')
OUT = os.path.join(HERE, 'Phase_3_Submission')
FIG = os.path.join(OUT, 'figures')
DATA = os.path.join(OUT, 'data')
BACKEND = os.path.join(HERE, 'backend')

PHASES = ['baseline', 'reading', 'timed', 'pressure', 'frustration', 'recovery']
PHASE_NAME = {
    'baseline': 'Baseline Typing', 'reading': 'Reading Comprehension',
    'timed': 'Timed Assessment', 'pressure': 'Performance Pressure',
    'frustration': 'Session Verification', 'recovery': 'Recovery and Feedback',
}
PHASE_SHORT = {
    'baseline': 'Baseline', 'reading': 'Reading', 'timed': 'Timed',
    'pressure': 'Pressure', 'frustration': 'Verification', 'recovery': 'Recovery',
}
SCHEDULED = {'baseline': 180, 'reading': 240, 'timed': 240, 'pressure': 180,
             'frustration': 240, 'recovery': 120}
STRESS_PHASES = {'timed', 'pressure', 'frustration'}
ARMS = {'P-001': 'B', 'P-002': 'A', 'P-003': 'B', 'P-004': 'A',
        'P-005': 'B', 'P-006': 'A', 'P-007': 'B'}
ARM_NAME = {'A': 'Control (A)', 'B': 'Intervention (B)'}
TZ_HOURS = 5              # Asia/Karachi, matches the tick session ids
SCREEN_DIAG = 2203.0      # same normaliser the live app uses

CALM, MILD, ELEV = '#7fae9d', '#d9a054', '#c97070'
INK, MAR, MUT = '#2a1a1c', '#8B1A1F', '#6b5d5f'
ARM_COLOR = {'B': '#8B1A1F', 'A': '#2f6f8f'}
PHASE_COLOR = {
    'baseline': '#8ea9c1', 'reading': '#a8c0a0', 'timed': '#d9a054',
    'pressure': '#c97070', 'frustration': '#a86b8b', 'recovery': '#7fae9d',
}

MOUSE_LIVE = ['dist_s_diag', 'click_rate']
MOUSE_EXTENDED = ['dist_s_diag', 'click_rate', 'v_med', 'reversals_s',
                  'jerk_mean', 'path_eff', 'idle_frac']
TYPING = ['kps', 'err_rate', 'dwell_mean', 'flight_cov', 'pause_rate']
WINDOW_S, STEP_S = 30.0, 5.0


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _f(value, default=None):
    try:
        if value is None or value == '':
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _mean(seq, default=None):
    seq = [x for x in seq if x is not None]
    return float(np.mean(seq)) if seq else default


def _median(seq, default=None):
    seq = [x for x in seq if x is not None]
    return float(np.median(seq)) if seq else default


def _pct(seq, q, default=None):
    seq = [x for x in seq if x is not None]
    return float(np.percentile(seq, q)) if seq else default


def _std(seq, default=None):
    seq = [x for x in seq if x is not None]
    return float(np.std(seq, ddof=1)) if len(seq) > 1 else default


def _safe_div(a, b, default=None):
    if not b:
        return default
    return a / b


def _rank(values):
    values = list(values)
    positions = {}
    for idx, val in enumerate(values):
        positions.setdefault(val, []).append(idx)
    ranks = [0.0] * len(values)
    cursor = 0
    for val in sorted(positions):
        group = positions[val]
        average = cursor + (len(group) + 1) / 2.0
        for idx in group:
            ranks[idx] = average
        cursor += len(group)
    return np.asarray(ranks, dtype=float)


def pearson(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(x) < 3 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def spearman(x, y):
    if len(x) < 3:
        return None
    return pearson(_rank(x), _rank(y))


def permutation_p(x, y, n=4000, seed=7):
    """Two-sided permutation p-value for the Spearman correlation."""
    r = spearman(x, y)
    if r is None:
        return None
    rng = np.random.default_rng(seed)
    y = np.asarray(y, dtype=float)
    hits = 0
    for _ in range(n):
        if abs(spearman(x, rng.permutation(y))) >= abs(r):
            hits += 1
    return (hits + 1) / (n + 1)


def auc(labels, scores):
    labels = np.asarray(labels, dtype=int)
    scores = np.asarray(scores, dtype=float)
    keep = ~np.isnan(scores)
    labels, scores = labels[keep], scores[keep]
    pos, neg = scores[labels == 1], scores[labels == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    better = (pos[:, None] > neg[None, :]).sum()
    ties = (pos[:, None] == neg[None, :]).sum()
    return float((better + 0.5 * ties) / (len(pos) * len(neg)))


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def fit_logistic(X, y, l2=0.05, lr=0.2, iters=2000):
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    w = np.zeros(X.shape[1])
    b = 0.0
    for _ in range(iters):
        p = _sigmoid(X @ w + b)
        w -= lr * (X.T @ (p - y) / len(y) + l2 * w)
        b -= lr * float(np.mean(p - y))
    return w, b


# ---------------------------------------------------------------------------
# session loading
# ---------------------------------------------------------------------------
def _local_start_ms(ms):
    moment = dt.datetime.fromtimestamp(ms / 1000.0, dt.timezone.utc)
    return moment.replace(tzinfo=None) + dt.timedelta(hours=TZ_HOURS)


def load_session(index):
    pid = 'P-{:03d}'.format(index)
    with open(os.path.join(RAW, 'study-results-{}.json'.format(pid)), encoding='utf-8') as fh:
        record = json.load(fh)
    ticks = []
    tick_path = os.path.join(RAW, 'ticks {:03d}.csv'.format(index))
    if os.path.exists(tick_path):
        with open(tick_path, encoding='utf-8-sig', newline='') as fh:
            ticks = list(csv.DictReader(fh))

    telemetry = record['telemetry']
    start_ms = telemetry['sessionStart']
    transitions = telemetry['phaseTransitions']
    marks = [(p['phase'], p['timestamp']) for p in transitions]
    marks.append(('end', telemetry['sessionEnd']))
    slices = []
    for (phase, begin), (_nxt, finish) in zip(marks, marks[1:]):
        slices.append({
            'phase': phase,
            'start_s': (begin - start_ms) / 1000.0,
            'end_s': (finish - start_ms) / 1000.0,
        })
    for window in slices:
        window['duration_s'] = window['end_s'] - window['start_s']
        window['scheduled_s'] = SCHEDULED.get(window['phase'])

    offset = 0.0
    if ticks:
        try:
            daemon = dt.datetime.strptime(ticks[0]['session_id'][:15], '%Y%m%d-%H%M%S')
            offset = (_local_start_ms(start_ms) - daemon).total_seconds()
        except (ValueError, KeyError):
            offset = 0.0

    return {
        'pid': pid,
        'arm': ARMS[pid],
        'record': record,
        'telemetry': telemetry,
        'events': telemetry['events'],
        'responses': record.get('responses') or {},
        'survey': record.get('survey') or {},
        'slices': slices,
        'ticks': ticks,
        'tick_offset_s': offset,
        'duration_s': record['timestamps']['durationSeconds'],
        'started': _local_start_ms(start_ms),
    }


def session_events(session, begin, end):
    lo = session['telemetry']['sessionStart'] + begin * 1000.0
    hi = session['telemetry']['sessionStart'] + end * 1000.0
    return [e for e in session['events'] if lo <= e['timestamp'] < hi]


# ---------------------------------------------------------------------------
# feature extraction
# ---------------------------------------------------------------------------
def mouse_features(events, duration):
    moves = [e for e in events if e['type'] == 'mousemove' and 'x' in e and 'y' in e]
    clicks = [e for e in events if e['type'] == 'click']
    out = {
        'n_moves': len(moves), 'n_clicks': len(clicks),
        'v_med': None, 'v_p90': None, 'v_peak': None, 'accel_mean': None,
        'jerk_mean': None, 'reversals_s': None, 'path_eff': None,
        'dist_s': None, 'dist_s_diag': None, 'click_rate': None,
        'ici_med': None, 'idle_frac': None,
    }
    if duration and duration > 0:
        out['click_rate'] = len(clicks) * 60.0 / duration
    if len(clicks) > 1:
        gaps = [(b['timestamp'] - a['timestamp']) / 1000.0 for a, b in zip(clicks, clicks[1:])]
        out['ici_med'] = _median([g for g in gaps if g >= 0])

    segments = []
    for a, b in zip(moves, moves[1:]):
        gap = (b['timestamp'] - a['timestamp']) / 1000.0
        if gap <= 0 or gap > 0.5:
            continue
        dx, dy = b['x'] - a['x'], b['y'] - a['y']
        dist = math.hypot(dx, dy)
        if dist <= 0:
            continue
        segments.append({'gap': gap, 'dist': dist, 'dx': dx, 'dy': dy,
                         'speed': dist / gap, 'ts': b['timestamp']})
    if not segments:
        return out

    speeds = [s['speed'] for s in segments]
    out['v_med'] = _median(speeds)
    out['v_p90'] = _pct(speeds, 90)
    out['v_peak'] = max(speeds)

    accels = []
    for prev, cur in zip(segments, segments[1:]):
        accels.append(abs(cur['speed'] - prev['speed']) / max(cur['gap'], 1e-3))
    out['accel_mean'] = _mean(accels)
    jerk = []
    for prev, cur in zip(accels, accels[1:]):
        jerk.append(abs(cur - prev) / max(0.016, 1e-3))
    out['jerk_mean'] = _mean(jerk)

    reversals = 0
    for prev, cur in zip(segments, segments[1:]):
        if prev['dx'] * cur['dx'] + prev['dy'] * cur['dy'] < 0:
            reversals += 1
    if duration and duration > 0:
        out['reversals_s'] = reversals / duration

    path = sum(s['dist'] for s in segments)
    if duration and duration > 0:
        out['dist_s'] = path / duration
        out['dist_s_diag'] = (path / duration) / SCREEN_DIAG

    # Path efficiency per second: net displacement over path length.
    buckets = {}
    for seg in segments:
        buckets.setdefault(int(seg['ts'] // 1000), []).append(seg)
    efficiencies = []
    for group in buckets.values():
        if len(group) < 3:
            continue
        total = sum(s['dist'] for s in group)
        net = math.hypot(sum(s['dx'] for s in group), sum(s['dy'] for s in group))
        if total > 0:
            efficiencies.append(net / total)
    out['path_eff'] = _mean(efficiencies)

    if duration and duration > 0:
        occupied = len({int(m['timestamp'] // 1000) for m in moves})
        out['idle_frac'] = max(0.0, 1.0 - occupied / max(1.0, round(duration)))
    return out


def typing_features(events, duration):
    downs = [e for e in events if e['type'] == 'keydown']
    out = {
        'n_keys': len(downs), 'kps': None, 'err_rate': None, 'dwell_mean': None,
        'dwell_std': None, 'flight_mean': None, 'flight_std': None,
        'flight_cov': None, 'iki_med': None, 'iki_p90': None, 'pause_rate': None,
    }
    if not downs:
        return out
    if duration and duration > 0:
        out['kps'] = len(downs) / duration
    backspaces = [e for e in downs if e.get('key') in ('Backspace', 'Delete')]
    out['err_rate'] = len(backspaces) / len(downs)

    pending, dwells, flights, last_up = {}, [], [], None
    for event in events:
        if event['type'] == 'keydown':
            if last_up is not None:
                gap = (event['timestamp'] - last_up) / 1000.0
                if 0 < gap < 2.0:
                    flights.append(gap)
            pending.setdefault(event.get('key'), event['timestamp'])
        elif event['type'] == 'keyup':
            key = event.get('key')
            if key in pending:
                dwell = (event['timestamp'] - pending.pop(key)) / 1000.0
                if 0 <= dwell <= 2.0:
                    dwells.append(dwell)
            last_up = event['timestamp']

    out['dwell_mean'] = _mean(dwells)
    out['dwell_std'] = _std(dwells)
    out['flight_mean'] = _mean(flights)
    out['flight_std'] = _std(flights)
    if out['flight_mean'] and len(flights) >= 3:
        out['flight_cov'] = out['flight_std'] / out['flight_mean']

    gaps = [(b['timestamp'] - a['timestamp']) / 1000.0
            for a, b in zip(downs, downs[1:])]
    if gaps:
        out['iki_med'] = _median(gaps)
        out['iki_p90'] = _pct(gaps, 90)
        out['pause_rate'] = sum(1 for g in gaps if g > 2.0) / len(gaps)
    return out


def aura_features(session, begin, end):
    ticks = session['ticks']
    offset = session['tick_offset_s']
    lo, hi = begin + offset, end + offset
    rows = [r for r in ticks if lo <= _f(r['t'], -1e9) < hi]
    if not rows:
        return {'score_mean': None, 'score_p90': None, 'score_max': None,
                'pct_above_calm': None, 'brightness_min': None,
                'brightness_max': None, 'ticks': 0}
    scores = [_f(r['score'], 0.0) for r in rows]
    tiers = [_f(r['tier'], 0.0) for r in rows]
    bright = [_f(r['brightness']) for r in rows if _f(r['brightness']) is not None]
    return {
        'score_mean': _mean(scores),
        'score_p90': _pct(scores, 90),
        'score_max': max(scores),
        'pct_above_calm': 100.0 * sum(1 for t in tiers if t > 0) / len(tiers),
        'brightness_min': min(bright) if bright else None,
        'brightness_max': max(bright) if bright else None,
        'ticks': len(rows),
    }


# ---------------------------------------------------------------------------
# tables
# ---------------------------------------------------------------------------
def build_dataset(sessions):
    phase_rows = []
    for session in sessions:
        for window in session['slices']:
            events = session_events(session, window['start_s'], window['end_s'])
            mouse = mouse_features(events, window['duration_s'])
            typing = typing_features(events, window['duration_s'])
            aura = aura_features(session, window['start_s'], window['end_s'])
            row = {
                'participant_id': session['pid'],
                'mode': session['arm'],
                'mode_label': ARM_NAME[session['arm']],
                'phase': window['phase'],
                'phase_name': PHASE_NAME[window['phase']],
                'phase_number': PHASES.index(window['phase']) + 1,
                'is_stress_phase': window['phase'] in STRESS_PHASES,
                'duration_s': round(window['duration_s'], 1),
                'scheduled_s': window['scheduled_s'],
                'time_used_pct': round(100.0 * window['duration_s'] / window['scheduled_s'], 1)
                if window['scheduled_s'] else None,
            }
            row.update({k: (round(v, 4) if isinstance(v, float) else v) for k, v in mouse.items()})
            row.update({k: (round(v, 4) if isinstance(v, float) else v) for k, v in typing.items()})
            row.update({k: (round(v, 3) if isinstance(v, float) else v) for k, v in aura.items()})
            phase_rows.append(row)

    session_rows = []
    for session in sessions:
        survey = session['survey']
        timed = session['responses'].get('timed') or []
        pressure = session['responses'].get('pressure') or []
        codes = session['responses'].get('verificationCodes') or []
        mine = [r for r in phase_rows if r['participant_id'] == session['pid']]
        session_rows.append({
            'participant_id': session['pid'],
            'mode': session['arm'],
            'mode_label': ARM_NAME[session['arm']],
            'started_local': session['started'].strftime('%Y-%m-%d %H:%M:%S'),
            'duration_s': session['duration_s'],
            'duration_min': round(session['duration_s'] / 60.0, 1),
            'active_seconds': round(sum(r['duration_s'] or 0 for r in mine), 1),
            'time_used_pct': round(100.0 * sum(r['duration_s'] or 0 for r in mine)
                                   / sum(SCHEDULED.values()), 1),
            'tick_offset_s': round(session['tick_offset_s'], 2),
            'ticks_logged': sum(r['ticks'] or 0 for r in mine),
            'baseline_chars_typed': len(session['responses'].get('baselineCopy') or ''),
            'keypresses': session['telemetry']['keyPresses'],
            'backspaces': session['telemetry']['backspaces'],
            'mouse_moves': session['telemetry']['mouseMoves'],
            'mouse_clicks': session['telemetry']['mouseClicks'],
            'timed_correct': sum(1 for a in timed if a.get('correct')) if timed else None,
            'timed_answered': len(timed),
            'pressure_correct': sum(1 for a in pressure if a.get('correct')) if pressure else None,
            'pressure_answered': len(pressure),
            'verification_codes_ok': sum(1 for c in codes if c.get('matched')) if codes else None,
            'interruptions_shown': sum(1 for e in session['events']
                                       if e['type'] == 'interruption_shown'),
            'survey_stress_0_10': survey.get('stress'),
            'survey_difficulty_0_10': survey.get('difficulty'),
            'survey_focus_0_10': survey.get('focus'),
            'survey_feedback': survey.get('feedback') or '',
            'flag_incomplete': 'pressure block answered 0 of 6' if not pressure else '',
            'flag_note': 'excluded from pressure accuracy; retained elsewhere'
            if not pressure else '',
        })
    return session_rows, phase_rows


def build_tick_rows(sessions):
    rows = []
    for session in sessions:
        lookup = []
        for window in session['slices']:
            lookup.append((window['phase'], window['start_s'], window['end_s']))
        for tick in session['ticks']:
            elapsed = _f(tick['t'], 0.0) - session['tick_offset_s']
            phase = None
            for name, begin, end in lookup:
                if begin <= elapsed < end:
                    phase = name
                    break
            rows.append({
                'participant_id': session['pid'],
                'mode': session['arm'],
                'session_id': tick.get('session_id'),
                'elapsed_s': round(elapsed, 3),
                'phase': phase or 'outside_session',
                'score': _f(tick['score'], 0.0),
                'tier': int(_f(tick['tier'], 0.0)),
                'label': tick.get('label'),
                'brightness': _f(tick['brightness']),
                'breathing': _f(tick['breathing'], 0.0),
                'simulated': _f(tick['simulated'], 0.0),
                'error_rate': _f(tick['error_rate'], 0.0),
                'keys_per_second': _f(tick['keys_per_second'], 0.0),
                'mean_dwell': _f(tick['mean_dwell'], 0.0),
                'mean_flight': _f(tick['mean_flight'], 0.0),
                'flight_count': _f(tick['flight_count'], 0.0),
                'mouse_distance': _f(tick['mouse_distance'], 0.0),
                'mouse_clicks': _f(tick['mouse_clicks'], 0.0),
            })
    return rows


def build_score_pivot(phase_rows):
    rows = []
    pids = sorted({r['participant_id'] for r in phase_rows})
    for pid in pids:
        mine = [r for r in phase_rows if r['participant_id'] == pid]
        row = {'participant_id': pid, 'mode': mine[0]['mode']}
        for name in PHASES:
            hit = next((r for r in mine if r['phase'] == name), None)
            row[name] = hit['score_mean'] if hit else None
        rows.append(row)
    pooled = {'participant_id': 'ALL', 'mode': 'pooled'}
    for name in PHASES:
        values = [r[name] for r in rows if r.get(name) is not None]
        pooled[name] = round(float(np.mean(values)), 2) if values else None
    rows.append(pooled)
    for arm in ('A', 'B'):
        subset = [r for r in rows if r.get('mode') == arm]
        row = {'participant_id': 'mode_{}'.format(arm), 'mode': arm}
        for name in PHASES:
            values = [r[name] for r in subset if r.get(name) is not None]
            row[name] = round(float(np.mean(values)), 2) if values else None
        rows.append(row)
    return rows


CORR_VARS = [
    ('score_mean', 'Placeholder score'),
    ('keys_per_min', 'Keys/min'),
    ('backspace_pct', 'Backspace %'),
    ('iki_med', 'Median inter-key (s)'),
    ('pause_rate', 'Pause rate'),
    ('dwell_ms', 'Mean dwell (ms)'),
    ('v_med', 'Mouse speed (px/s)'),
    ('reversals_s', 'Direction reversals/s'),
    ('jerk_mean', 'Jerk'),
    ('path_eff', 'Path efficiency'),
    ('click_rate', 'Clicks/min'),
    ('idle_frac', 'Idle fraction'),
    ('accuracy', 'Accuracy'),
]


def derive_corr_values(phase_rows):
    for row in phase_rows:
        if row.get('kps') is not None:
            row['keys_per_min'] = round(row['kps'] * 60.0, 2)
        else:
            row['keys_per_min'] = None
        row['backspace_pct'] = round(100.0 * row['err_rate'], 2) if row.get('err_rate') is not None else None
        row['dwell_ms'] = round(1000.0 * row['dwell_mean'], 1) if row.get('dwell_mean') is not None else None
    return phase_rows


def correlation_table(phase_rows):
    rows = []
    for i, (key_a, label_a) in enumerate(CORR_VARS):
        for key_b, label_b in CORR_VARS[i + 1:]:
            pairs = [(r.get(key_a), r.get(key_b)) for r in phase_rows]
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            if len(pairs) < 4:
                continue
            xs = [p[0] for p in pairs]
            ys = [p[1] for p in pairs]
            r_s = spearman(xs, ys)
            rows.append({
                'variable_a': label_a, 'variable_b': label_b,
                'n': len(pairs),
                'spearman_r': round(r_s, 3) if r_s is not None else None,
                'pearson_r': round(pearson(xs, ys), 3) if pearson(xs, ys) is not None else None,
                'permutation_p': round(permutation_p(xs, ys), 4),
            })
    return rows


def phase_summary_table(phase_rows):
    """Per-phase pooled summary with arm split."""
    rows = []
    for name in PHASES:
        subset = [r for r in phase_rows if r['phase'] == name]
        row = {
            'phase': name, 'phase_name': PHASE_NAME[name],
            'n': len(subset),
            'duration_mean_s': round(float(np.mean([r['duration_s'] for r in subset])), 1),
        }
        for key in ('keys_per_min', 'backspace_pct', 'iki_med', 'pause_rate',
                    'v_med', 'reversals_s', 'jerk_mean', 'path_eff',
                    'click_rate', 'idle_frac', 'score_mean', 'score_max'):
            row[key] = _mean([r.get(key) for r in subset])
            if row[key] is not None:
                row[key] = round(row[key], 3)
        for arm in ('A', 'B'):
            arm_rows = [r for r in subset if r['mode'] == arm]
            row['score_mean_mode_{}'.format(arm)] = (
                round(_mean([r.get('score_mean') for r in arm_rows]) or 0.0, 3)
                if arm_rows else None)
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# model
# ---------------------------------------------------------------------------
def build_windows(sessions):
    windows = []
    for session in sessions:
        total = session['duration_s']
        start = 0.0
        while start + WINDOW_S <= total + 0.5:
            end = start + WINDOW_S
            events = session_events(session, start, end)
            mouse = mouse_features(events, WINDOW_S)
            typing = typing_features(events, WINDOW_S)
            aura = aura_features(session, start, end)
            phase = None
            for window in session['slices']:
                if window['start_s'] <= (start + end) / 2.0 < window['end_s']:
                    phase = window['phase']
                    break
            row = {
                'pid': session['pid'], 'arm': session['arm'],
                'start_s': start, 'phase': phase,
                'label': 1 if phase in STRESS_PHASES else 0,
                'placeholder': aura['score_mean'],
                'mouse_events': int(mouse['n_moves'] or 0) + int(mouse['n_clicks'] or 0),
                'keys': int(typing['n_keys'] or 0),
            }
            row.update(mouse)
            row.update(typing)
            windows.append(row)
            start += STEP_S
    return windows


def _feature_matrix(windows, names):
    return np.asarray([[np.nan if w.get(n) is None else float(w[n]) for n in names]
                       for w in windows], dtype=float)


def _fill_and_scale(matrix, mu, sd):
    filled = np.where(np.isnan(matrix), mu, matrix)
    return (filled - mu) / sd


def train_and_validate(windows):
    """Fit every branch, validate leave-one-participant-out, return everything."""
    pids = sorted({w['pid'] for w in windows})
    result = {'models': {}, 'validation': {}}

    def baseline_stats(names):
        pool = [w for w in windows if w['phase'] == 'baseline']
        matrix = _feature_matrix(pool, names)
        mu = np.nanmean(matrix, axis=0)
        sd = np.nanstd(matrix, axis=0)
        mu = np.where(np.isnan(mu), 0.0, mu)
        sd = np.where((np.isnan(sd)) | (sd < 1e-9), 1.0, sd)
        return mu, sd

    def branch(key, name_list, present):
        mu, sd = baseline_stats(name_list)
        X = _fill_and_scale(_feature_matrix(windows, name_list), mu, sd)
        y = np.asarray([w['label'] for w in windows], dtype=int)
        mask = np.asarray([present(w) for w in windows], dtype=bool)
        # Leave-one-participant-out predictions.
        oof = np.full(len(windows), np.nan)
        fold_auc = {}
        for held in pids:
            train = mask & np.asarray([w['pid'] != held for w in windows])
            test = mask & np.asarray([w['pid'] == held for w in windows])
            if train.sum() < 20 or test.sum() < 5:
                continue
            w, b = fit_logistic(X[train], y[train])
            oof[test] = _sigmoid(X[test] @ w + b)
            fold_auc[held] = auc(y[test], oof[test])
        w, b = fit_logistic(X[mask], y[mask])
        # Keyed by an explicit name. Keying on name_list[0] made the live and
        # extended mouse branches (same first feature) overwrite each other.
        result['models'][key] = {
            'features': name_list,
            'w': [round(float(v), 4) for v in w],
            'b': round(float(b), 4),
            'mu': [round(float(v), 5) for v in mu],
            'sd': [round(float(v), 5) for v in sd],
        }
        return {'oof': oof, 'mask': mask, 'fold_auc': fold_auc, 'mu': mu, 'sd': sd}

    live_mouse = branch('mouse_live', MOUSE_LIVE, lambda w: w['mouse_events'] >= 10)
    ext_mouse = branch('mouse_extended', MOUSE_EXTENDED, lambda w: w['mouse_events'] >= 10)
    typing = branch('typing', TYPING, lambda w: w['keys'] >= 8)

    y = np.asarray([w['label'] for w in windows], dtype=int)

    def fuse(primary, weight_primary=1.0, secondary=None, weight_secondary=0.6):
        preds = np.full(len(windows), np.nan)
        for i in range(len(windows)):
            parts = []
            if primary['mask'][i] and not np.isnan(primary['oof'][i]):
                parts.append((primary['oof'][i], weight_primary))
            if secondary is not None and secondary['mask'][i] and not np.isnan(secondary['oof'][i]):
                parts.append((secondary['oof'][i], weight_secondary))
            if parts:
                preds[i] = sum(p * wt for p, wt in parts) / sum(wt for _, wt in parts)
        return preds

    live_pred = fuse(live_mouse, secondary=typing)
    ext_pred = fuse(ext_mouse, secondary=typing)

    placeholder = np.asarray([np.nan if w['placeholder'] is None else w['placeholder']
                              for w in windows], dtype=float)

    result['validation'] = {
        'windows': len(windows),
        'labels_stress': int(y.sum()),
        'by_participant': {pid: int(sum(1 for w in windows if w['pid'] == pid)) for pid in pids},
        'mouse_live_branch_auc': auc(y, live_mouse['oof']),
        'mouse_extended_branch_auc': auc(y, ext_mouse['oof']),
        'typing_branch_auc': auc(y, typing['oof']),
        'live_fused_auc': auc(y, live_pred),
        'extended_fused_auc': auc(y, ext_pred),
        'placeholder_auc': auc(y, placeholder),
        'fold_auc': {k: (round(v, 3) if v is not None else None)
                     for k, v in live_mouse['fold_auc'].items()},
        'coverage': {
            'mouse_live': int(live_mouse['mask'].sum()),
            'mouse_extended': int(ext_mouse['mask'].sum()),
            'typing': int(typing['mask'].sum()),
        },
    }
    result['predictions'] = {
        'live': live_pred, 'extended': ext_pred, 'placeholder': placeholder, 'labels': y,
        'mouse_extended': ext_mouse['oof'],
    }
    # Task-matched checks: the sections differ in task as well as in stress,
    # so a model can score well by recognising the task. These two contrasts
    # hold the input modality constant.
    def subset_auc(mask, label_of, preds):
        idx = [i for i, w in enumerate(windows) if mask(w)]
        if not idx:
            return None
        return auc([label_of(windows[i]) for i in idx], [preds[i] for i in idx])

    result['validation']['matched_mouse_auc'] = subset_auc(
        lambda w: (w['keys'] or 0) < 8 and w['phase'] in ('reading', 'timed', 'pressure'),
        lambda w: 1 if w['phase'] in ('timed', 'pressure') else 0, ext_pred)
    result['validation']['matched_typing_auc'] = subset_auc(
        lambda w: (w['keys'] or 0) >= 8 and w['phase'] in ('baseline', 'frustration'),
        lambda w: 1 if w['phase'] == 'frustration' else 0, typing['oof'])

    by_phase = {}
    for phase in PHASES:
        idx = [i for i, w in enumerate(windows) if w['phase'] == phase]
        if not idx:
            continue
        def pooled(preds):
            values = [preds[i] for i in idx if not np.isnan(preds[i])]
            return round(float(np.mean(values)) * 100.0, 1) if values else None
        placeholders = [placeholder[i] for i in idx if not np.isnan(placeholder[i])]
        by_phase[phase] = {
            'windows': len(idx),
            'placeholder': round(float(np.mean(placeholders)), 1) if placeholders else None,
            'fitted_live': pooled(live_pred),
            'fitted_extended': pooled(ext_pred),
        }
    result['predicted_by_phase'] = by_phase

    result['stats'] = {'baseline_mu': {n: float(v) for n, v in zip(MOUSE_EXTENDED, ext_mouse['mu'])},
                       'extended_mu': [float(v) for v in ext_mouse['mu']],
                       'extended_sd': [float(v) for v in ext_mouse['sd']]}
    return result


def write_model_json(fit, sessions, provenance=None):
    models = fit['models']
    live_mouse = models['mouse_live']
    ext_mouse = models['mouse_extended']
    typing = models['typing']

    def block(branch, names):
        return {'features': names, 'w': branch['w'], 'b': branch['b'],
                'mu': branch['mu'], 'sd': branch['sd']}

    spec = {
        'version': 1,
        'created': dt.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'),
        'source': 'Aura UI induced-stress pilot, {} sessions ({} intervention, {} control)'.format(
            len(sessions),
            sum(1 for s in sessions if s['arm'] == 'B'),
            sum(1 for s in sessions if s['arm'] == 'A')),
        'notes': ('Coefficients fitted on 30 s windows stepping every 5 s. Stress label = timed, '
                  'pressure or verification phase. Inputs are z-scored against the pooled '
                  'baseline phase, which is a natural-cadence reference, not an ability test. '
                  'Typing weight is dropped when a window contains no keystrokes.'),
        'features': {'mouse_live': MOUSE_LIVE, 'mouse_extended': MOUSE_EXTENDED, 'typing': TYPING},
        'standardisation': {
            'mouse_live': {'mu': live_mouse['mu'], 'sd': live_mouse['sd']},
            'mouse_extended': {'mu': ext_mouse['mu'], 'sd': ext_mouse['sd']},
            'typing': {'mu': typing['mu'], 'sd': typing['sd']},
        },
        'models': {
            'live': {'mouse': block(live_mouse, MOUSE_LIVE), 'typing': block(typing, TYPING),
                     'fusion': {'w_mouse': 1.0, 'w_typing': 0.6}},
            'extended': {'mouse': block(ext_mouse, MOUSE_EXTENDED), 'typing': block(typing, TYPING),
                         'fusion': {'w_mouse': 1.0, 'w_typing': 0.6}},
        },
        'validation': {
            'live_fused_auc': fit['validation']['live_fused_auc'],
            'extended_fused_auc': fit['validation']['extended_fused_auc'],
            'placeholder_auc': fit['validation']['placeholder_auc'],
            'typing_branch_auc': fit['validation']['typing_branch_auc'],
            'mouse_extended_branch_auc': fit['validation']['mouse_extended_branch_auc'],
            'mouse_live_branch_auc': fit['validation']['mouse_live_branch_auc'],
            'matched_mouse_auc': fit['validation'].get('matched_mouse_auc'),
            'matched_typing_auc': fit['validation'].get('matched_typing_auc'),
            'windows': fit['validation']['windows'],
        },
        'abstain': {'min_confidence': 0.35},
        'tiers': {'mild': 30, 'elevated': 60},
    }
    if provenance:
        spec['provenance'] = provenance
    path = os.path.join(BACKEND, 'fitted_stress_model.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(spec, fh, indent=2)
    return spec, path


# ---------------------------------------------------------------------------
# figures
# ---------------------------------------------------------------------------
def _style():
    plt.rcParams.update({
        'font.family': 'DejaVu Sans', 'font.size': 9,
        'axes.edgecolor': '#bbbbbb', 'axes.labelcolor': INK,
        'text.color': INK, 'xtick.color': MUT, 'ytick.color': MUT,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.grid': True, 'grid.color': '#e8e8e8', 'grid.linewidth': 0.7,
        'figure.facecolor': 'white', 'savefig.facecolor': 'white',
    })


def _save(fig, name):
    path = os.path.join(FIG, name)
    fig.savefig(path, dpi=300, bbox_inches='tight')
    plt.close(fig)
    return path


def figure_protocol(sessions):
    fig, ax = plt.subplots(figsize=(9.6, 4.2))
    for row, session in enumerate(sessions):
        left = 0.0
        for window in session['slices']:
            ax.barh(row, window['duration_s'], left=left, height=0.62,
                    color=PHASE_COLOR[window['phase']], edgecolor='white', linewidth=0.8)
            if window['duration_s'] > 58:
                ax.text(left + window['duration_s'] / 2.0, row,
                        PHASE_SHORT[window['phase']], ha='center', va='center',
                        fontsize=6.4, color='white', fontweight='bold')
            left += window['duration_s']
        ax.text(left + 8, row, ARM_NAME[session['arm']], va='center', fontsize=7, color=ARM_COLOR[session['arm']])
    cumulative = np.cumsum([0] + [SCHEDULED[p] for p in PHASES])
    for mark in cumulative[1:-1]:
        ax.axvline(mark, color=MUT, linestyle=(0, (2, 3)), linewidth=0.8, alpha=0.7)
    ax.set_yticks(range(len(sessions)))
    ax.set_yticklabels([s['pid'] for s in sessions])
    ax.invert_yaxis()
    ax.set_xlabel('Seconds from consent (scheduled section boundaries shown as dotted lines)')
    ax.set_title('Section exposure per participant: most sessions ended early', loc='left',
                 fontsize=11, fontweight='bold', color=MAR)
    ax.grid(axis='y', visible=False)
    handles = [Patch(color=PHASE_COLOR[p], label=PHASE_SHORT[p]) for p in PHASES]
    ax.legend(handles=handles, ncol=6, fontsize=7, frameon=False,
              loc='upper center', bbox_to_anchor=(0.5, -0.16))
    return _save(fig, 'f1_protocol_adherence.png')


def _median_line(ax, series_by_phase, color=INK, label='Median'):
    xs = [i for i, vals in enumerate(series_by_phase) if any(v is not None for v in vals)]
    ys = [float(np.median([v for v in series_by_phase[i] if v is not None])) for i in xs]
    ax.plot(xs, ys, color=color, linewidth=2.2, marker='o', markersize=4, label=label, zorder=5)


def figure_behaviour(phase_rows):
    specs = [
        ('keys_per_min', 'Keys per minute', 'typing'),
        ('backspace_pct', 'Backspace share (%)', 'typing'),
        ('iki_med', 'Median inter-key interval (s)', 'typing'),
        ('v_med', 'Mouse speed, median (px/s)', 'mouse'),
        ('reversals_s', 'Direction reversals per second', 'mouse'),
        ('click_rate', 'Clicks per minute', 'mouse'),
    ]
    fig, axes = plt.subplots(2, 3, figsize=(11.6, 6.0))
    pids = sorted({r['participant_id'] for r in phase_rows})
    for ax, (key, label, _kind) in zip(axes.ravel(), specs):
        series = []
        for idx, name in enumerate(PHASES):
            values = [r.get(key) for r in phase_rows if r['phase'] == name]
            series.append([v for v in values if v is not None])
        for pid in pids:
            vals = []
            for name in PHASES:
                hit = next((r for r in phase_rows if r['participant_id'] == pid and r['phase'] == name), None)
                vals.append(hit.get(key) if hit else None)
            if any(v is not None for v in vals):
                arm = ARMS[pid]
                ax.plot(range(len(PHASES)), [np.nan if v is None else v for v in vals],
                        color=ARM_COLOR[arm], alpha=0.35, linewidth=1.0,
                        marker='o', markersize=2.5)
        _median_line(ax, series)
        ax.set_xticks(range(len(PHASES)))
        ax.set_xticklabels([PHASE_SHORT[p] for p in PHASES], rotation=30, ha='right', fontsize=7.5)
        ax.set_title(label, fontsize=9.5, loc='left')
        if key == 'keys_per_min':
            ax.set_yscale('log')
            ax.set_ylim(8, None)
    fig.suptitle('Behavioural response by section', x=0.02, ha='left',
                 fontsize=12, fontweight='bold', color=MAR)
    fig.text(0.02, 0.925, 'Thin lines are participants (crimson = intervention arm, blue = control); '
             'the black line is the cohort median.', fontsize=8, color=MUT)
    fig.tight_layout(rect=[0, 0, 1, 0.89])
    return _save(fig, 'f2_behaviour_by_phase.png')


def figure_mouse_map(phase_rows):
    fig, ax = plt.subplots(figsize=(7.2, 5.0))
    for name in PHASES:
        pts = [(r['v_med'], r['reversals_s'], r['participant_id'])
               for r in phase_rows if r['phase'] == name
               and r.get('v_med') is not None and r.get('reversals_s') is not None]
        if not pts:
            continue
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=52,
                   color=PHASE_COLOR[name], edgecolor='white', linewidth=0.8,
                   label=PHASE_SHORT[name], zorder=3)
    ax.set_xlabel('Median mouse speed (px/s)')
    ax.set_ylabel('Direction reversals per second')
    ax.set_title('Mouse kinematics separate the induced sections', loc='left',
                 fontsize=11, fontweight='bold', color=MAR)
    ax.legend(fontsize=7.5, frameon=False, ncol=2)
    ax.annotate('calmer, slower, more back-and-forth', xy=(0.02, 0.94), xycoords='axes fraction',
                fontsize=7.5, color=MUT)
    return _save(fig, 'f3_mouse_phase_map.png')


def figure_heatmap(phase_rows, corr_rows):
    keys = [c[0] for c in CORR_VARS]
    labels = [c[1] for c in CORR_VARS]
    n = len(keys)
    matrix = np.full((n, n), np.nan)
    counts = np.zeros((n, n))
    for i in range(n):
        matrix[i, i] = 1.0
        counts[i, i] = len(phase_rows)
    for row in corr_rows:
        i = labels.index(row['variable_a'])
        j = labels.index(row['variable_b'])
        matrix[i, j] = matrix[j, i] = row['spearman_r']
        counts[i, j] = counts[j, i] = row['n']

    fig, ax = plt.subplots(figsize=(8.4, 7.0))
    im = ax.imshow(np.ma.masked_invalid(matrix), cmap='RdBu_r', vmin=-1, vmax=1)
    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels(labels, rotation=45, ha='right', fontsize=7.2)
    ax.set_yticklabels(labels, fontsize=7.2)
    for i in range(n):
        for j in range(n):
            if np.isnan(matrix[i, j]):
                ax.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, color='#f2f2f2', zorder=2))
                continue
            ax.text(j, i, '{:.2f}'.format(matrix[i, j]), ha='center', va='center',
                    fontsize=6.0, color='white' if abs(matrix[i, j]) > 0.55 else INK)
    ax.grid(False)
    fig.colorbar(im, ax=ax, shrink=0.75, label='Spearman rho')
    ax.set_title('Signal relationships across 42 participant-sections', loc='left',
                 fontsize=11, fontweight='bold', color=MAR)
    fig.text(0.02, 0.945, 'Grey cells: fewer than 6 paired observations (typing absent in click-only sections).',
             fontsize=7.5, color=MUT)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    return _save(fig, 'f4_correlation_heatmap.png')


def figure_selfreport(sessions, phase_rows):
    composites = []
    for session in sessions:
        mine = [r for r in phase_rows if r['participant_id'] == session['pid']
                and r['phase'] in STRESS_PHASES]
        value = _mean([r.get('accel_mean') for r in mine])
        composites.append({'pid': session['pid'], 'arm': session['arm'],
                           'stress': session.get('survey', {}).get('stress'),
                           'composite': value})
    pts = [c for c in composites if c['stress'] is not None and c['composite'] is not None]
    fig, ax = plt.subplots(figsize=(6.8, 4.6))
    for arm in ('B', 'A'):
        subset = [p for p in pts if p['arm'] == arm]
        ax.scatter([p['stress'] for p in subset], [p['composite'] for p in subset],
                   s=70, color=ARM_COLOR[arm], edgecolor='white', label=ARM_NAME[arm], zorder=3)
    for point in pts:
        ax.annotate(point['pid'], (point['stress'], point['composite']),
                    textcoords='offset points', xytext=(6, 4), fontsize=7, color=MUT)
    if len(pts) >= 3:
        r = spearman([p['stress'] for p in pts], [p['composite'] for p in pts])
        ax.text(0.03, 0.95, 'Spearman rho = {:.2f} (n = {})'.format(r, len(pts)),
                transform=ax.transAxes, fontsize=8.5, color=INK)
    ax.set_xlabel('Post-session self-reported stress (0-10)')
    ax.set_ylabel('Mean mouse acceleration in stress sections')
    ax.set_title('Self-report against movement agitation', loc='left',
                 fontsize=11, fontweight='bold', color=MAR)
    ax.legend(fontsize=7.5, frameon=False)
    return _save(fig, 'f5_selfreport_vs_behaviour.png')


def figure_timelines(sessions, score_rows):
    fig, axes = plt.subplots(4, 2, figsize=(11.4, 8.4), sharex=True)
    axes = axes.ravel()
    for ax, session in zip(axes, sessions):
        rows = [r for r in score_rows if r['participant_id'] == session['pid']]
        for window in session['slices']:
            ax.axvspan(window['start_s'], window['end_s'], color=PHASE_COLOR[window['phase']],
                       alpha=0.18, linewidth=0)
        ax.plot([r['elapsed_s'] for r in rows], [r['score'] for r in rows],
                color=ARM_COLOR[session['arm']], linewidth=0.9)
        ax.set_ylim(0, 100)
        ax.set_title('{}  ·  {}'.format(session['pid'], ARM_NAME[session['arm']]),
                     fontsize=8.5, loc='left')
        ax.tick_params(labelsize=7)
        for window in session['slices']:
            if window['duration_s'] > 70:
                ax.text((window['start_s'] + window['end_s']) / 2.0, 92,
                        PHASE_SHORT[window['phase']][:4], ha='center', fontsize=5.6, color=MUT)
    for ax in axes[len(sessions):]:
        ax.axis('off')
    axes[-1].set_xlabel('Seconds from consent')
    axes[-2].set_xlabel('Seconds from consent')
    fig.suptitle('Placeholder score across each session', x=0.02, ha='left',
                 fontsize=12, fontweight='bold', color=MAR)
    fig.text(0.02, 0.94, 'The deployed score peaks while participants copy-type and reads zero during '
             'the red-countdown sections, where no keystrokes occur.', fontsize=8, color=MUT)
    fig.tight_layout(rect=[0, 0, 1, 0.925])
    return _save(fig, 'f6_score_timelines.png')


def figure_accuracy(sessions):
    fig, ax = plt.subplots(figsize=(6.4, 4.6))
    for session in sessions:
        timed = session['responses'].get('timed') or []
        pressure = session['responses'].get('pressure') or []
        if not timed or not pressure:
            continue
        a = 100.0 * sum(1 for x in timed if x.get('correct')) / len(timed)
        b = 100.0 * sum(1 for x in pressure if x.get('correct')) / len(pressure)
        ax.plot([0, 1], [a, b], marker='o', color=ARM_COLOR[session['arm']], alpha=0.65, linewidth=1.3)
        ax.annotate(session['pid'], (1, b), textcoords='offset points', xytext=(6, -2),
                    fontsize=7, color=MUT)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(['Timed section', 'Pressure section'])
    ax.set_xlim(-0.2, 1.35)
    ax.set_ylabel('Accuracy (% of 6 questions)')
    ax.set_title('Accuracy under comparative framing', loc='left',
                 fontsize=11, fontweight='bold', color=MAR)
    ax.legend(handles=[Patch(color=ARM_COLOR['B'], label=ARM_NAME['B']),
                       Patch(color=ARM_COLOR['A'], label=ARM_NAME['A'])],
              fontsize=7.5, frameon=False, loc='lower left')
    return _save(fig, 'f7_accuracy_slope.png')


def figure_model(fit, spec):
    labels = fit['predictions']['labels']
    curves = [
        ('Placeholder formula', fit['predictions']['placeholder'], '#8a8a8a', '--'),
        ('Fitted, live features', fit['predictions']['live'], ARM_COLOR['A'], '-'),
        ('Fitted, extended mouse', fit['predictions']['extended'], ARM_COLOR['B'], '-'),
    ]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.6, 4.8), gridspec_kw={'width_ratios': [1, 1.25]})
    for name, scores, color, style in curves:
        grid = np.linspace(0, 1, 101)
        tprs = []
        for thr in grid:
            pred = np.where(np.isnan(scores), np.nan, (scores >= thr).astype(float))
            valid = ~np.isnan(pred)
            tp = np.nansum((pred == 1) & (labels == 1))
            fp = np.nansum((pred == 1) & (labels == 0))
            pos = np.sum((labels == 1) & valid)
            neg = np.sum((labels == 0) & valid)
            tprs.append((fp / neg, tp / pos) if neg and pos else (0, 0))
        xs = [t[0] for t in tprs]
        ys = [t[1] for t in tprs]
        value = auc(labels, scores)
        ax1.plot(xs, ys, color=color, linestyle=style, linewidth=2,
                 label='{} (AUC {:.2f})'.format(name, value if value else float('nan')))
    ax1.plot([0, 1], [0, 1], color='#cccccc', linewidth=0.9)
    ax1.set_xlabel('False positive rate')
    ax1.set_ylabel('True positive rate')
    ax1.set_title('Leave-one-participant-out detection', loc='left', fontsize=10, fontweight='bold')
    ax1.legend(fontsize=7.2, frameon=False, loc='lower right')

    branch = spec['models']['extended']['mouse']
    typing = spec['models']['extended']['typing']
    names = branch['features'] + typing['features']
    weights = branch['w'] + typing['w']
    colors = ['#8B1A1F'] * len(branch['w']) + ['#2f6f8f'] * len(typing['w'])
    order = np.argsort(weights)
    ax2.barh([names[i] for i in order], [weights[i] for i in order],
             color=[colors[i] for i in order], height=0.66)
    ax2.axvline(0, color=INK, linewidth=0.8)
    ax2.set_xlabel('Standardised logistic weight')
    ax2.set_title('What the data says matters (extended model)', loc='left',
                  fontsize=10, fontweight='bold')
    ax2.grid(axis='y', visible=False)
    ax2.legend(handles=[Patch(color='#8B1A1F', label='mouse branch'),
                        Patch(color='#2f6f8f', label='typing branch')],
               fontsize=7.2, frameon=False, loc='lower right')
    fig.suptitle('Validation of the fitted scorer against the placeholder', x=0.02, ha='left',
                 fontsize=12, fontweight='bold', color=MAR)
    fig.tight_layout(rect=[0, 0, 1, 0.92])
    return _save(fig, 'f8_model_validation.png')


# ---------------------------------------------------------------------------
# writers
# ---------------------------------------------------------------------------
READ_ME = [
    ('00_Read_Me', 'participant_id', '-', 'Pseudonymous code typed by the participant (P-001 .. P-007).'),
    ('00_Read_Me', 'mode', '-', 'A = control arm (prompt-only, no ambient changes). B = intervention arm (adaptive UI).'),
    ('01_Sessions', 'active_seconds', 's', 'Sum of the six recorded section durations (excludes consent screen).'),
    ('01_Sessions', 'time_used_pct', 's', 'Active seconds as a share of the 1200 s programme; below 100% means sections were advanced early.'),
    ('01_Sessions', 'tick_offset_s', 's', 'Seconds between the AuraUI daemon start and the page start, used to join tick logs to sections.'),
    ('01_Sessions', 'ticks_logged', '-', 'Number of 3 Hz AuraUI ticks falling inside recorded sections.'),
    ('01_Sessions', 'timed_correct / pressure_correct', 'count', 'Correct answers out of 6. Pressure is blank for P-006, who never reached that block.'),
    ('02_Phases', 'duration_s', 's', 'Actual time spent in the section.'),
    ('02_Phases', 'is_stress_phase', 'bool', '1 for timed, pressure and verification sections (the induced-stress set).'),
    ('02_Phases', 'n_moves / n_clicks', 'count', 'Recorded mousemove and click events in the section.'),
    ('02_Phases', 'v_med / v_p90 / v_peak', 'px/s', 'Median, 90th percentile and maximum pointer speed over segments shorter than 0.5 s.'),
    ('02_Phases', 'accel_mean', 'px/s^2', 'Mean absolute change in speed between consecutive movement segments.'),
    ('02_Phases', 'jerk_mean', 'px/s^3', 'Mean absolute change in acceleration; a jitter measure.'),
    ('02_Phases', 'reversals_s', 'count/s', 'Direction changes over 90 degrees per second of section time.'),
    ('02_Phases', 'path_eff', '0-1', 'Net displacement divided by path length within 1 s bins; low values mean back-and-forth movement.'),
    ('02_Phases', 'dist_s / dist_s_diag', 'px/s', 'Pointer travel per second, raw and divided by a 2203 px screen diagonal.'),
    ('02_Phases', 'click_rate', 'per min', 'Clicks per minute of section time.'),
    ('02_Phases', 'ici_med', 's', 'Median interval between consecutive clicks.'),
    ('02_Phases', 'idle_frac', '0-1', 'Share of one-second bins in the section with no pointer movement.'),
    ('02_Phases', 'n_keys', 'count', 'Keydown events. Zero in timed and pressure sections, which are answered by button.'),
    ('02_Phases', 'kps', 'keys/s', 'Keydowns per second.'),
    ('02_Phases', 'err_rate', '0-1', 'Backspace and Delete presses as a share of keydowns.'),
    ('02_Phases', 'dwell_mean / dwell_std', 's', 'Keydown-to-keyup duration, matched per physical key.'),
    ('02_Phases', 'flight_mean / flight_std', 's', 'Gap between one key release and the next key press, capped at 2 s.'),
    ('02_Phases', 'flight_cov', 'ratio', 'Flight-time coefficient of variation, std / mean (needs 3+ samples).'),
    ('02_Phases', 'iki_med / iki_p90', 's', 'Median and 90th percentile gap between consecutive keydowns, pauses included.'),
    ('02_Phases', 'pause_rate', '0-1', 'Share of keystroke gaps longer than 2 s.'),
    ('02_Phases', 'score_mean / score_p90 / score_max', '0-100', 'Placeholder AuraUI score during the section (reference baseline, not ground truth).'),
    ('02_Phases', 'pct_above_calm', '%', 'Share of section ticks above tier 0.'),
    ('03_Ticks_Cleaned', 'elapsed_s', 's', 'Tick time converted to seconds from consent.'),
    ('03_Ticks_Cleaned', 'phase', '-', 'Section the tick falls in, or outside_session when it precedes or follows recording.'),
    ('03_Ticks_Cleaned', 'score / tier', '0-100 / 0-2', 'Placeholder score and its tier at that instant.'),
    ('03_Ticks_Cleaned', 'brightness', '%', 'Ambient brightness target the app requested at that tick.'),
    ('04_Score_vs_Phase', 'per participant', '0-100', 'Mean placeholder score per section; last rows pool the cohort and each arm.'),
    ('05_Correlations', 'spearman_r', '-', 'Rank correlation over participant-sections with both values present.'),
    ('05_Correlations', 'permutation_p', '-', 'Two-sided permutation p-value (4000 shuffles). Exploratory: n is small.'),
    ('06_Group_Stats', 'phase', '-', 'Pooled per-section summary with the arm split for the placeholder score.'),
    ('07_Model_Coefficients', 'w', '-', 'Standardised logistic weights; inputs are z-scored against the baseline section.'),
    ('07_Model_Coefficients', 'validation', 'AUC', 'Leave-one-participant-out AUC on 30 s windows.'),
]

CAVEATS = [
    ('Data', 'Seven sessions, all on one machine on 3 December 2026. This is a pilot; every statistic is exploratory.'),
    ('Sections', 'Most participants advanced early, so section duration varies (see 01_Sessions.time_used_pct).'),
    ('Order', 'Section order was fixed, so section effects cannot be separated from time-on-task or fatigue.'),
    ('Typing', 'Timed and pressure sections are answered by button; they contain no keystrokes, which is why mouse kinematics are used there.'),
    ('Arms', 'Four intervention and three control participants; no formal between-arm test is possible at this size.'),
    ('P-006', 'Never answered the pressure block and spent the full 240 s in verification. Kept, and excluded only from pressure accuracy.'),
    ('Score', 'The AuraUI score recorded here is a provisional placeholder, used as a reference baseline, not as ground truth.'),
    ('Label', 'Stress labels come from the induced sections, not from a physiological or validated self-report reference.'),
]


def write_xlsx(tables):
    wb = Workbook()
    wb.remove(wb.active)
    header_fill = PatternFill('solid', fgColor='8B1A1F')
    header_font = Font(color='FFFFFF', bold=True)
    for name, rows in tables:
        sheet = wb.create_sheet(name[:31])
        if not rows:
            sheet['A1'] = 'no rows'
            continue
        headers = list(rows[0].keys())
        sheet.append(headers)
        for cell in sheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(vertical='center', wrap_text=True)
        for row in rows:
            sheet.append([row.get(h) for h in headers])
        for idx, header in enumerate(headers, start=1):
            width = max(11, min(30, len(str(header)) + 4))
            sheet.column_dimensions[get_column_letter(idx)].width = width
        sheet.freeze_panes = 'A2'
        sheet.auto_filter.ref = sheet.dimensions
    path = os.path.join(DATA, 'cleaned_study_data.xlsx')
    wb.save(path)
    return path


def write_csv(name, rows):
    path = os.path.join(DATA, name)
    if not rows:
        return path
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_html(paths, summary, model_spec):
    def img(path):
        with open(path, 'rb') as fh:
            data = base64.b64encode(fh.read()).decode('ascii')
        return 'data:image/png;base64,{}'.format(data)

    phase_table = ''.join(
        '<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>'.format(
            r['phase_name'], r['n'],
            '-' if r['keys_per_min'] is None else '{:.1f}'.format(r['keys_per_min']),
            '-' if r['v_med'] is None else '{:.0f}'.format(r['v_med']),
            '-' if r['score_mean'] is None else '{:.1f}'.format(r['score_mean']))
        for r in summary['phase_summary'])

    cards = ''.join(
        '<div class="card"><span>{}</span><strong>{}</strong><small>{}</small></div>'.format(
            c['label'], c['value'], c['note']) for c in summary['cards'])

    sections = ''.join(
        '<figure><img src="{}" alt="{}"><figcaption>{}</figcaption></figure>'.format(
            img(path), title, caption)
        for path, title, caption in summary['figures'])

    html = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Aura UI pilot findings</title>
<style>
:root {{ --mar:#8B1A1F; --ink:#2a1a1c; --mut:#6b5d5f; --line:#e2dede; }}
body {{ font-family: Georgia, 'Times New Roman', serif; margin:0; background:#faf8f7; color:var(--ink); }}
header {{ padding:48px 8vw 28px; border-bottom:3px solid var(--mar); background:white; }}
h1 {{ margin:0 0 6px; font-size:30px; color:var(--mar); }}
header p {{ margin:4px 0; color:var(--mut); font-size:14px; }}
main {{ padding:32px 8vw 64px; }}
h2 {{ font-size:20px; color:var(--mar); margin-top:44px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px; margin:26px 0; }}
.card {{ background:white; border:1px solid var(--line); border-radius:6px; padding:16px; }}
.card span {{ display:block; font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:var(--mut); }}
.card strong {{ display:block; font-size:26px; margin:6px 0 2px; }}
.card small {{ color:var(--mut); font-size:11.5px; }}
table {{ border-collapse:collapse; width:100%; font-size:13px; margin:18px 0; background:white; }}
th, td {{ border-bottom:1px solid var(--line); padding:8px 10px; text-align:left; }}
th {{ background:#f2eeee; font-size:11px; letter-spacing:.06em; text-transform:uppercase; }}
figure {{ margin:26px 0; background:white; border:1px solid var(--line); border-radius:6px; padding:14px; }}
figure img {{ width:100%; height:auto; }}
figcaption {{ font-size:12.5px; color:var(--mut); margin-top:10px; }}
.note {{ border-left:4px solid var(--mar); background:white; padding:14px 18px; font-size:14px; }}
footer {{ padding:24px 8vw 48px; color:var(--mut); font-size:12px; border-top:1px solid var(--line); }}
</style></head><body>
<header>
<h1>Aura UI pilot: what the induced-stress sections did to behaviour</h1>
<p>Seven sessions · four intervention (B) · three control (A) · 3 December 2026 · IBA Karachi</p>
<p>Exploratory analysis of a pilot. The AuraUI score shown throughout is the provisional placeholder, used as a reference baseline.</p>
</header>
<main>
{cards}
<h2>Per-section summary</h2>
<table><thead><tr><th>Section</th><th>n</th><th>Keys/min</th><th>Mouse speed (px/s)</th><th>Placeholder score</th></tr></thead>
<tbody>{phase_table}</tbody></table>
<h2>Figures</h2>
{sections}
<h2>What the model uses</h2>
<p class="note">Two branches, fused by availability: mouse kinematics run in every section, typing features join only when keystrokes exist. Inputs are z-scored against each participant's own baseline, so the baseline acts as a personal cadence reference rather than an ability test. When a window holds no evidence at all the scorer abstains instead of reporting calm.</p>
<table><thead><tr><th>Branch</th><th>Features</th><th>Weight on fusion</th></tr></thead><tbody>
<tr><td>Mouse</td><td>{mouse_features}</td><td>1.0</td></tr>
<tr><td>Typing</td><td>{typing_features}</td><td>0.6 (when present)</td></tr>
</tbody></table>
</main>
<footer>Generated by experiments/analyze_study_sessions.py · cleaned data in Phase_3_Submission/data · numbers in results.json</footer>
</body></html>""".format(
        cards=cards,
        phase_table=phase_table,
        sections=sections,
        mouse_features=', '.join(model_spec['features']['mouse_extended']),
        typing_features=', '.join(model_spec['features']['typing']),
    )
    with open(paths, 'w', encoding='utf-8') as fh:
        fh.write(html)
    return paths


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def efficiency_table(export_dir):
    """Condition x pressure time / efficiency / typing-error table.

    Reads the Study 1 export (tasks.csv written by backend/research.py) so a
    block's task time, ISO efficiency, time saved against the no-app baseline
    and answer-box typing error rate can be compared across arms and pressure.
    Writes ``time_efficiency.csv`` into the same folder.
    """
    import csv as _csv
    path = os.path.join(export_dir, 'tasks.csv')
    if not os.path.isfile(path):
        raise SystemExit('no tasks.csv in {} - export the study data first'.format(export_dir))

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    buckets = {}
    with open(path, encoding='utf-8', newline='') as fh:
        for r in _csv.DictReader(fh):
            if r.get('event') != 'metrics':
                continue
            key = (r.get('condition') or '?', r.get('pressure') or '?')
            b = buckets.setdefault(key, {'n': 0, 'dur': [], 'eff': [], 'saved': [],
                                         'terr': [], 'cpm': []})
            b['n'] += 1
            for src, dst in (('duration_s', 'dur'), ('efficiency', 'eff'),
                             ('time_saved_pct', 'saved'), ('typing_error_rate', 'terr'),
                             ('chars_per_min', 'cpm')):
                x = num(r.get(src))
                if x is not None:
                    b[dst].append(x)

    def mean(values):
        return round(sum(values) / len(values), 2) if values else None

    out_rows = []
    print('\nCondition x pressure (tasks with post-task metrics)')
    print('  {:<12s} {:<9s} {:>3s} {:>8s} {:>10s} {:>9s} {:>10s} {:>10s}'.format(
        'condition', 'pressure', 'n', 'time_s', 'efficiency', 'saved_%', 'typing_err%', 'chars/min'))
    for (cond, pressure), b in sorted(buckets.items()):
        terr = mean([100.0 * x for x in b['terr']])
        row = {'condition': cond, 'pressure': pressure, 'n': b['n'],
               'mean_time_s': mean(b['dur']), 'mean_efficiency': mean(b['eff']),
               'mean_time_saved_pct': mean(b['saved']),
               'mean_typing_error_pct': terr, 'mean_chars_per_min': mean(b['cpm'])}
        out_rows.append(row)
        print('  {:<12s} {:<9s} {:>3d} {:>8s} {:>10s} {:>9s} {:>10s} {:>10s}'.format(
            cond, pressure, b['n'], row['mean_time_s'], row['mean_efficiency'],
            row['mean_time_saved_pct'], row['mean_typing_error_pct'], row['mean_chars_per_min']))

    dest = os.path.join(export_dir, 'time_efficiency.csv')
    if out_rows:
        with open(dest, 'w', encoding='utf-8', newline='') as fh:
            w = _csv.DictWriter(fh, fieldnames=list(out_rows[0].keys()))
            w.writeheader()
            w.writerows(out_rows)
        print('\n  wrote', dest)
    return out_rows


def main():
    _style()
    os.makedirs(FIG, exist_ok=True)
    os.makedirs(DATA, exist_ok=True)

    sessions = [load_session(i) for i in range(1, 8)]
    session_rows, phase_rows = build_dataset(sessions)
    derive_corr_values(phase_rows)
    tick_rows = build_tick_rows(sessions)
    score_pivot = build_score_pivot(phase_rows)
    corr_rows = correlation_table(phase_rows)
    phase_summary = phase_summary_table(phase_rows)

    windows = build_windows(sessions)
    fit = train_and_validate(windows)
    model_spec, model_path = write_model_json(fit, sessions)
    predictions = fit['predictions']

    accuracy_rows = []
    for session in sessions:
        for phase in ('timed', 'pressure'):
            answers = session['responses'].get(phase) or []
            accuracy_rows.append({
                'participant_id': session['pid'], 'mode': session['arm'], 'phase': phase,
                'answered': len(answers),
                'correct': sum(1 for a in answers if a.get('correct')) if answers else None,
                'accuracy_pct': round(100.0 * sum(1 for a in answers if a.get('correct')) / len(answers), 1)
                if answers else None,
            })
    acc_lookup = {(r['participant_id'], r['phase']): r['accuracy_pct'] for r in accuracy_rows}
    for row in phase_rows:
        row['accuracy'] = acc_lookup.get((row['participant_id'], row['phase']))

    model_rows = []
    for variant in ('live', 'extended'):
        for branch in ('mouse', 'typing'):
            block = model_spec['models'][variant][branch]
            for name, weight in zip(block['features'], block['w']):
                model_rows.append({
                    'model': variant, 'branch': branch, 'feature': name,
                    'weight': weight, 'intercept': block['b'],
                    'validation_auc': model_spec['validation'].get('{}_fused_auc'.format(variant)),
                })
    for key, label in (('placeholder_auc', 'Placeholder formula'),
                       ('live_fused_auc', 'Fitted, live features'),
                       ('extended_fused_auc', 'Fitted, extended mouse'),
                       ('mouse_extended_branch_auc', 'Mouse branch only'),
                       ('typing_branch_auc', 'Typing branch only')):
        model_rows.append({
            'model': 'comparison', 'branch': '-', 'feature': label,
            'weight': None, 'intercept': None,
            'validation_auc': model_spec['validation'].get(key),
        })

    window_rows = []
    for idx, window in enumerate(windows):
        row = {
            'participant_id': window['pid'],
            'mode': window['arm'],
            'start_s': round(window['start_s'], 1),
            'section': window['phase'] or 'outside',
            'stress_label': window['label'],
            'placeholder_score': window['placeholder'],
            'fitted_live': None if np.isnan(predictions['live'][idx])
            else round(float(predictions['live'][idx]) * 100.0, 1),
            'fitted_extended': None if np.isnan(predictions['extended'][idx])
            else round(float(predictions['extended'][idx]) * 100.0, 1),
        }
        for key in ('n_moves', 'n_clicks', 'v_med', 'reversals_s', 'jerk_mean',
                    'path_eff', 'dist_s_diag', 'click_rate', 'idle_frac',
                    'n_keys', 'kps', 'err_rate', 'dwell_mean', 'flight_cov', 'pause_rate'):
            value = window.get(key)
            row[key] = round(value, 4) if isinstance(value, float) else value
        window_rows.append(row)

    tables = [
        ('00_Read_Me', [{'sheet': s, 'column': c, 'unit': u, 'definition': d} for s, c, u, d in READ_ME]),
        ('00_Caveats', [{'topic': t, 'detail': d} for t, d in CAVEATS]),
        ('01_Sessions', session_rows),
        ('02_Phases', phase_rows),
        ('03_Ticks_Cleaned', tick_rows),
        ('04_Score_vs_Phase', score_pivot),
        ('05_Correlations', corr_rows),
        ('06_Group_Stats', phase_summary),
        ('07_Model_Coefficients', model_rows),
        ('08_Accuracy', accuracy_rows),
        ('09_Window_Predictions', window_rows),
    ]
    xlsx_path = write_xlsx(tables)
    for name, rows in tables:
        if name.startswith('00'):
            continue
        write_csv('{}_{}.csv'.format(name.split('_')[0], name.split('_', 1)[1].lower()), rows)

    figures = [
        (figure_protocol(sessions), 'Protocol adherence',
         'Bars are actual section durations. Dotted lines are the scheduled boundaries. Most participants advanced early, so exposure is not equal across sections.'),
        (figure_behaviour(phase_rows), 'Behavioural response by section',
         'Typing collapses in frustration while pauses and backspacing rise; pointer speed falls and direction changes multiply as the click-only sections load up.'),
        (figure_mouse_map(phase_rows), 'Mouse kinematics by section',
         'Each point is one participant in one section. Baseline and reading sit bottom-right (fast, direct); timed, pressure and verification move up and left.'),
        (figure_heatmap(phase_rows, corr_rows), 'Signal relationships',
         'Spearman correlations across 42 participant-sections. Typing features are unavailable in click-only sections, so those cells use fewer observations.'),
        (figure_selfreport(sessions, phase_rows), 'Self-report against movement',
         'Post-session stress against mean pointer acceleration in the stress sections. With seven points this is descriptive only.'),
        (figure_timelines(sessions, tick_rows), 'Placeholder score timelines',
         'Every session is shown. The score rises during copy-typing and sits at zero through the red-countdown sections.'),
        (figure_accuracy(sessions), 'Accuracy across the two assessment sections',
         'Timed versus comparative-framing accuracy, per participant.'),
        (figure_model(fit, model_spec), 'Model validation',
         'Leave-one-participant-out ROC for the placeholder, the live-feature model and the extended mouse model, with the fitted weights.'),
    ]

    cards = [
        {'label': 'Sessions analysed', 'value': '7', 'note': '4 intervention, 3 control'},
        {'label': 'Keystrokes in timer sections', 'value': '0', 'note': 'button-only answers by design'},
        {'label': 'Placeholder AUC', 'value': '{:.2f}'.format(model_spec['validation']['placeholder_auc'] or 0),
         'note': 'typing-volume heuristic'},
        {'label': 'Fitted AUC (live)', 'value': '{:.2f}'.format(model_spec['validation']['live_fused_auc'] or 0),
         'note': 'leave-one-participant-out'},
        {'label': 'Fitted AUC (extended)', 'value': '{:.2f}'.format(model_spec['validation']['extended_fused_auc'] or 0),
         'note': 'adds pointer kinematics'},
    ]

    results = {
        'dataset': {
            'sessions': len(sessions),
            'arms': {arm: sum(1 for s in sessions if s['arm'] == arm) for arm in ('A', 'B')},
            'participants': [s['pid'] for s in sessions],
            'phase_rows': len(phase_rows),
            'tick_rows': len(tick_rows),
            'window_count': len(windows),
            'tick_offsets_s': {s['pid']: round(s['tick_offset_s'], 2) for s in sessions},
            'mean_time_used_pct': round(float(np.mean([r['time_used_pct'] for r in phase_rows
                                                      if r['time_used_pct'] is not None])), 1),
        },
        'phase_summary': phase_summary,
        'score_pivot': score_pivot,
        'accuracy': accuracy_rows,
        'correlations': corr_rows,
        'survey': [{k: s['survey'].get(k) for k in ('stress', 'difficulty', 'focus')}
                   for s in sessions],
        'model': model_spec['validation'],
        'model_coverage': fit['validation']['coverage'],
        'predicted_by_phase': fit.get('predicted_by_phase'),
        'fold_auc': fit['validation']['fold_auc'],
        'figures': [os.path.relpath(p, OUT).replace('\\', '/') for p, _, _ in figures],
        'cards': cards,
    }
    with open(os.path.join(OUT, 'results.json'), 'w', encoding='utf-8') as fh:
        json.dump(results, fh, indent=2)

    summary = {'cards': cards,
               'phase_summary': phase_summary,
               'figures': [(p, t, c) for p, t, c in figures]}
    write_html(os.path.join(OUT, 'findings.html'), summary, model_spec)

    print('sessions          :', len(sessions))
    print('phase rows        :', len(phase_rows))
    print('tick rows         :', len(tick_rows))
    print('windows           :', len(windows))
    print('tick offsets (s)  :', {s['pid']: round(s['tick_offset_s'], 1) for s in sessions})
    print('placeholder AUC   :', model_spec['validation']['placeholder_auc'])
    print('fitted live AUC   :', model_spec['validation']['live_fused_auc'])
    print('fitted ext  AUC   :', model_spec['validation']['extended_fused_auc'])
    print('typing branch AUC :', model_spec['validation']['typing_branch_auc'])
    print('matched mouse AUC :', model_spec['validation']['matched_mouse_auc'])
    print('matched typing AUC:', model_spec['validation']['matched_typing_auc'])
    print('coverage          :', fit['validation']['coverage'])
    print('wrote             :', xlsx_path)
    print('wrote             :', model_path)
    print('wrote             :', os.path.join(OUT, 'results.json'))
    print('wrote             :', os.path.join(OUT, 'findings.html'))
    for path, _, _ in figures:
        print('figure            :', os.path.basename(path))


if __name__ == '__main__':
    import sys as _sys
    if len(_sys.argv) > 2 and _sys.argv[1] == '--efficiency':
        efficiency_table(_sys.argv[2])
    else:
        main()
