"""Exploratory Data Analysis (EDA) for the 9 December 2026 Aura UI Study.

Reads raw SHA-256 hash-chained `.jsonl` logs, `settings.json`, `consent.json`,
and `journal.json` directly from `experiments/9 december experiments/AuraUI_P*`.
(Does NOT rely on `exports/` because P01's export folder is stale.)

Outputs:
  experiments/dec9_analysis/data/*.csv       Cleaned relational tables
  experiments/dec9_analysis/figures/*.png    6 high-DPI (300 dpi) figures
  experiments/dec9_analysis/results.json     All computed statistics

Run:
  python experiments/analyze_dec9_study.py
"""
import csv
import datetime as dt
import glob
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from backend import research

EXP_ROOT = os.path.join(HERE, '9 december experiments')
OUT_DIR = os.path.join(HERE, 'dec9_analysis')
DATA_DIR = os.path.join(OUT_DIR, 'data')
FIG_DIR = os.path.join(OUT_DIR, 'figures')

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(FIG_DIR, exist_ok=True)

TASK_TYPE_MAP = {
    'how-does-caffeine-affect-sleep': 'explain',
    'solid-state-drive-vs-hard-disk-drive': 'compare',
    'how-to-start-composting-at-home': 'how-to',
    'how-does-mri-imaging-work': 'explain',
    'heat-pump-vs-gas-furnace': 'compare',
    'how-to-perform-cpr-adult': 'how-to',
    'how-does-insulin-regulate-blood-sugar': 'explain',
    'lithium-ion-vs-lfp-battery': 'compare',
    'how-to-purify-water-emergency': 'how-to',
    'how-does-gps-determine-location': 'explain',
    'lcd-vs-oled-display': 'compare',
    'how-to-treat-minor-burn': 'how-to',
}

# Exploratory 3-criterion keyword rubric proxy from PLAYBOOK §8
# (Explicitly an automated lexical proxy, NOT blind dual human rating.)
RUBRIC_CRITERIA = {
    'how-does-caffeine-affect-sleep': [
        ['adenosine', 'receptor', 'block'],
        ['delay', 'onset', 'total sleep', 'less sleep', 'stay awake', 'fall asleep', 'insomnia'],
        ['deep sleep', 'slow-wave', 'slow wave', 'rem', 'quality', 'architecture'],
    ],
    'solid-state-drive-vs-hard-disk-drive': [
        ['flash', 'no moving', 'solid', 'faster', 'speed', 'shock', 'durab'],
        ['platter', 'spinning', 'magnetic', 'cheaper', 'cost', 'capacity', 'gb', 'tb'],
        ['student', 'laptop', 'portab', 'battery', 'recommend', 'better', 'suit'],
    ],
    'how-to-start-composting-at-home': [
        ['green', 'brown', 'nitrogen', 'carbon', 'scrap', 'leaves', 'leaf'],
        ['moist', 'water', 'damp', 'turn', 'aerat', 'oxygen', 'air'],
        ['decompos', 'humus', 'soil', 'dark', 'crumb', 'months', 'garden'],
    ],
    'how-does-mri-imaging-work': [
        ['magnet', 'proton', 'hydrogen', 'align'],
        ['radio', 'rf', 'pulse', 'signal', 'relax', 'emit'],
        ['gradient', 'computer', 'reconstruct', 'image', 'soft tissue', 'radiation'],
    ],
    'heat-pump-vs-gas-furnace': [
        ['move', 'transfer', 'electric', 'cool', 'efficien', 'mild', 'moderate'],
        ['burn', 'gas', 'combust', 'cold', 'sub-zero', 'freezing', 'extreme'],
        ['climate', 'cost', 'install', 'emission', 'upfront', 'depend'],
    ],
    'how-to-perform-cpr-adult': [
        ['respons', 'breath', 'call', '911', 'emergency', 'help'],
        ['center of chest', 'chest', 'compression', '100', '120', 'hard and fast', 'inch', 'cm'],
        ['recoil', 'aed', 'continue', 'rescue', 'arrive'],
    ],
    'how-does-insulin-regulate-blood-sugar': [
        ['pancrea', 'beta', 'eat', 'meal', 'rise', 'high'],
        ['muscle', 'fat', 'liver', 'absorb', 'uptake', 'enter', 'cell'],
        ['glycogen', 'store', 'storage', 'inhibit', 'stop', 'release', 'lower'],
    ],
    'lithium-ion-vs-lfp-battery': [
        ['nmc', 'nickel', 'cobalt', 'density', 'range', 'lighter', 'cost'],
        ['lfp', 'iron', 'phosphate', 'cycle', 'life', 'thermal', 'safe', 'cheaper'],
        ['long-range', 'long range', 'standard', 'durab', 'ev', 'vehicle'],
    ],
    'how-to-purify-water-emergency': [
        ['filter', 'cloth', 'settle', 'cloudy', 'debris', 'strain'],
        ['boil', 'rolling', '1 min', 'one min', '3 min', 'three min'],
        ['bleach', 'chlorine', 'tablet', 'disinfect', '30 min', 'drop'],
    ],
    'how-does-gps-determine-location': [
        ['satellite', 'radio', 'signal', 'orbit', 'broadcast', 'timestamp'],
        ['time', 'distance', 'speed of light', 'travel'],
        ['trilaterat', 'triangulat', 'four', '4', '3d', 'clock'],
    ],
    'lcd-vs-oled-display': [
        ['oled', 'pixel', 'emit', 'true black', 'contrast', 'burn-in', 'burn in'],
        ['lcd', 'backlight', 'no burn', 'bright', 'cheaper', 'cost', 'office'],
        ['dark', 'media', 'budget', 'static', 'battery', 'depend'],
    ],
    'how-to-treat-minor-burn': [
        ['cool', 'running water', '10', '20', 'not ice'],
        ['ring', 'cloth', 'blister', 'pop', 'remove', 'tight'],
        ['dress', 'cover', 'sterile', 'non-stick', 'butter', 'oil', 'ointment'],
    ],
}


def score_rubric_proxy(task_id, text):
    if not text or not isinstance(text, str):
        return np.nan
    low = text.lower()
    criteria = RUBRIC_CRITERIA.get(task_id)
    if not criteria:
        return np.nan
    pts = 0
    for kws in criteria:
        if any(kw in low for kw in kws):
            pts += 1
    return float(pts)


def safe_float(v):
    if v is None or v == '':
        return np.nan
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan


def cohens_dz(x, y):
    """Paired Cohen's d_z = mean(x - y) / sd(x - y)."""
    diff = np.asarray(x, dtype=float) - np.asarray(y, dtype=float)
    diff = diff[~np.isnan(diff)]
    if len(diff) < 2:
        return np.nan
    sd = np.std(diff, ddof=1)
    if sd < 1e-12:
        return 0.0
    return float(np.mean(diff) / sd)


def paired_tests(x, y):
    """Return N, mean_x, sd_x, mean_y, sd_y, mean_diff, ci95_low, ci95_high, t_p, wilcoxon_p, dz."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = ~(np.isnan(x) | np.isnan(y))
    x, y = x[ok], y[ok]
    n = len(x)
    if n == 0:
        return {'n': 0}
    diff = x - y
    md = float(np.mean(diff))
    sd_d = float(np.std(diff, ddof=1)) if n > 1 else np.nan
    se_d = sd_d / math.sqrt(n) if n > 1 else np.nan
    t_crit = float(stats.t.ppf(0.975, df=n - 1)) if n > 1 else np.nan
    ci_lo = md - t_crit * se_d if n > 1 else np.nan
    ci_hi = md + t_crit * se_d if n > 1 else np.nan
    t_stat, t_p = (stats.ttest_rel(x, y) if n >= 2 else (np.nan, np.nan))
    try:
        if n >= 3 and np.any(diff != 0):
            w_stat, w_p = stats.wilcoxon(diff, zero_method='wilcox')
        else:
            w_stat, w_p = np.nan, np.nan
    except Exception:
        w_stat, w_p = np.nan, np.nan
    return {
        'n': int(n),
        'mean_x': round(float(np.mean(x)), 4),
        'sd_x': round(float(np.std(x, ddof=1)), 4) if n > 1 else None,
        'median_x': round(float(np.median(x)), 4),
        'mean_y': round(float(np.mean(y)), 4),
        'sd_y': round(float(np.std(y, ddof=1)), 4) if n > 1 else None,
        'median_y': round(float(np.median(y)), 4),
        'mean_diff': round(md, 4),
        'sd_diff': round(sd_d, 4) if not np.isnan(sd_d) else None,
        'ci95_low': round(ci_lo, 4) if not np.isnan(ci_lo) else None,
        'ci95_high': round(ci_hi, 4) if not np.isnan(ci_hi) else None,
        't_stat': round(float(t_stat), 4) if not np.isnan(t_stat) else None,
        't_p': round(float(t_p), 5) if not np.isnan(t_p) else None,
        'wilcoxon_p': round(float(w_p), 5) if not np.isnan(w_p) else None,
        'cohens_dz': round(cohens_dz(x, y), 4) if n >= 2 else None,
    }


def tost_paired(x, y, low_bound, high_bound):
    """Two One-Sided Tests (TOST) on paired difference (x - y)."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = ~(np.isnan(x) | np.isnan(y))
    x, y = x[ok], y[ok]
    n = len(x)
    if n < 3:
        return {'n': int(n), 'equivalent': False}
    diff = x - y
    md = float(np.mean(diff))
    se = float(np.std(diff, ddof=1)) / math.sqrt(n)
    if se < 1e-12:
        return {'n': int(n), 'mean_diff': md, 'tost_p': 0.0, 'equivalent': low_bound < md < high_bound}
    t_lo = (md - low_bound) / se
    p_lo = float(stats.t.sf(t_lo, df=n - 1))
    t_hi = (high_bound - md) / se
    p_hi = float(stats.t.sf(t_hi, df=n - 1))
    p_tost = max(p_lo, p_hi)
    # 90% CI for TOST
    t90 = float(stats.t.ppf(0.95, df=n - 1))
    ci90_lo = md - t90 * se
    ci90_hi = md + t90 * se
    return {
        'n': int(n),
        'mean_diff': round(md, 4),
        'se_diff': round(se, 4),
        'ci90_low': round(ci90_lo, 4),
        'ci90_high': round(ci90_hi, 4),
        'low_bound': low_bound,
        'high_bound': high_bound,
        'p_lower': round(p_lo, 5),
        'p_upper': round(p_hi, 5),
        'tost_p': round(p_tost, 5),
        'equivalent_at_05': bool(p_tost < 0.05),
    }


def fit_fe_ols(df, outcome, include_interaction=True):
    """Within-participant fixed-effects OLS:
    outcome ~ C(condition)[ref=control] + C(pressure)[ref=calm] + (interaction)
              + block_order + C(task_type) + C(participant_id)
    Returns parameter estimates, SEs, t, p, 95% CI, N, R2.
    """
    cols = [outcome, 'condition', 'pressure', 'effective_block_order', 'task_type', 'participant_id']
    sub = df[cols].dropna().copy()
    if len(sub) < 15:
        return {'n': int(len(sub)), 'error': 'insufficient rows'}

    y = sub[outcome].astype(float).values
    X_dict = {}
    X_dict['intercept'] = np.ones(len(sub))
    X_dict['cond_intervention'] = (sub['condition'] == 'intervention').astype(float).values
    if (sub['condition'] == 'yoked').sum() > 0:
        X_dict['cond_yoked'] = (sub['condition'] == 'yoked').astype(float).values
    X_dict['pres_pressure'] = (sub['pressure'] == 'pressure').astype(float).values
    if include_interaction:
        X_dict['int_x_pressure'] = X_dict['cond_intervention'] * X_dict['pres_pressure']
        if 'cond_yoked' in X_dict:
            X_dict['yoked_x_pressure'] = X_dict['cond_yoked'] * X_dict['pres_pressure']
    X_dict['block_order'] = sub['effective_block_order'].astype(float).values - 1.0
    for tt in sorted(sub['task_type'].unique()):
        if tt != 'explain':
            X_dict[f'task_{tt}'] = (sub['task_type'] == tt).astype(float).values

    pids = sorted(sub['participant_id'].unique())
    for p in pids[1:]:
        X_dict[f'pid_{p}'] = (sub['participant_id'] == p).astype(float).values

    names = list(X_dict.keys())
    X = np.column_stack([X_dict[k] for k in names])
    # Check rank / OLS via lstsq
    beta, _, rank, _ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    n, k = X.shape
    dof = max(1, n - rank)
    s2 = float(np.sum(resid ** 2)) / dof
    cov = s2 * np.linalg.pinv(X.T @ X)
    se = np.sqrt(np.maximum(np.diag(cov), 0.0))
    t_vals = np.where(se > 1e-12, beta / se, 0.0)
    p_vals = 2.0 * stats.t.sf(np.abs(t_vals), df=dof)
    t_crit = float(stats.t.ppf(0.975, df=dof))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - float(np.sum(resid ** 2)) / ss_tot if ss_tot > 0 else np.nan

    terms = {}
    for i, nm in enumerate(names):
        if nm.startswith('pid_'):
            continue
        terms[nm] = {
            'beta': round(float(beta[i]), 4),
            'se': round(float(se[i]), 4),
            'ci95_low': round(float(beta[i] - t_crit * se[i]), 4),
            'ci95_high': round(float(beta[i] + t_crit * se[i]), 4),
            't': round(float(t_vals[i]), 3),
            'p': round(float(p_vals[i]), 5),
        }
    return {
        'n': int(n),
        'n_participants': int(len(pids)),
        'dof': int(dof),
        'r2': round(float(r2), 4) if not np.isnan(r2) else None,
        'terms': terms,
    }


def ingest_all():
    participants_rows = []
    sessions_rows = []
    tasks_rows = []
    searches_rows = []
    search_events_rows = []
    sus_rows = []
    camera_rows = []
    journal_rows = []
    all_tick_scores = []
    all_tick_tiers = []
    all_tick_pres = []

    folders = sorted(d for d in os.listdir(EXP_ROOT) if os.path.isdir(os.path.join(EXP_ROOT, d)))
    seen_journals = set()

    for folder in folders:
        pid = folder.replace('AuraUI_', '')
        pdir = os.path.join(EXP_ROOT, folder)
        settings_p = os.path.join(pdir, 'settings.json')
        consent_p = os.path.join(pdir, 'data', 'consent.json')
        journal_p = os.path.join(pdir, 'journal.json')

        settings = json.load(open(settings_p, encoding='utf-8')) if os.path.exists(settings_p) else {}
        consent = json.load(open(consent_p, encoding='utf-8')) if os.path.exists(consent_p) else {}

        jsonls = sorted(glob.glob(os.path.join(pdir, 'data', 'sessions', '*', '*.jsonl')))

        if os.path.exists(journal_p):
            try:
                jlist = json.load(open(journal_p, encoding='utf-8'))
                if isinstance(jlist, list):
                    for idx, je in enumerate(jlist):
                        note = (je.get('note') or '').strip()
                        refl = (je.get('reflection') or '').strip()
                        if note or refl:
                            key = (pid, je.get('time'), note)
                            if key not in seen_journals:
                                seen_journals.add(key)
                                st_obj = je.get('stats') or {}
                                journal_rows.append({
                                    'participant_id': pid,
                                    'source': 'journal.json',
                                    'time': je.get('time'),
                                    'duration_s': st_obj.get('duration_s'),
                                    'score_avg': st_obj.get('avg'),
                                    'score_peak': st_obj.get('peak'),
                                    'note': note,
                                    'reflection': refl,
                                })
            except Exception as e:
                print(f'[warn] journal parse error {pid}: {e}')

        valid_block_counter = 0
        p_valid_sessions = 0
        p_total_tasks = 0
        p_total_searches = 0

        for seq, jf in enumerate(jsonls, start=1):
            chain_ok, _ = research.verify_session(jf)
            d = research._read_session_full(jf)
            hdr = d['header']
            summ = d['summary']
            ticks = d['tick']
            searches = d['search']
            sevents = d['search_event']
            tasks_ev = d['task']
            surveys = d['survey']
            cams = d['camera']
            typs = d['typing']

            sid = hdr.get('session_id') or os.path.basename(jf)[:-6]
            cond = hdr.get('condition')
            pres = hdr.get('pressure')
            blk = hdr.get('block_id')
            orow = hdr.get('order_row')
            tset = hdr.get('task_set')
            dur_s = safe_float(summ.get('duration_s'))

            task_surveys = [s for s in surveys if s.get('kind') == 'task']
            sus_surveys = [s for s in surveys if s.get('kind') == 'sus']
            fb_surveys = [s for s in surveys if s.get('kind') == 'feedback']
            has_tasks = len(task_surveys) > 0
            is_short_restart = (not has_tasks) or (not np.isnan(dur_s) and dur_s < 90.0 and len(task_surveys) == 0)

            if has_tasks:
                valid_block_counter += 1
                eff_order = valid_block_counter
                p_valid_sessions += 1
            else:
                eff_order = np.nan

            # Collect tick stats
            t_scores = [safe_float(t.get('score')) for t in ticks]
            t_scores = [x for x in t_scores if not np.isnan(x)]
            t_tiers = [int(t.get('tier', 0)) for t in ticks]
            if has_tasks and t_scores:
                all_tick_scores.extend(t_scores)
                all_tick_tiers.extend(t_tiers)
                all_tick_pres.extend([pres] * len(t_scores))

            ts_arr = summ.get('tier_s') or [np.nan, np.nan, np.nan]
            sr = summ.get('self_report') or {}
            j_summ = summ.get('journal') or {}
            if j_summ.get('note') or j_summ.get('reflection'):
                key = (pid, hdr.get('started'), (j_summ.get('note') or '').strip())
                if key not in seen_journals:
                    seen_journals.add(key)
                    journal_rows.append({
                        'participant_id': pid,
                        'source': f'session_summary:{sid}',
                        'time': hdr.get('started'),
                        'duration_s': dur_s,
                        'score_avg': summ.get('score_mean'),
                        'score_peak': summ.get('score_peak'),
                        'note': (j_summ.get('note') or '').strip(),
                        'reflection': (j_summ.get('reflection') or '').strip(),
                    })

            sessions_rows.append({
                'participant_id': pid,
                'settings_code': settings.get('participant_code'),
                'pseudonym': hdr.get('pseudonym'),
                'session_id': sid,
                'seq': seq,
                'effective_block_order': eff_order,
                'has_tasks': has_tasks,
                'is_short_restart': is_short_restart,
                'chain_ok': chain_ok,
                'started': hdr.get('started'),
                'ended': summ.get('ended'),
                'condition': cond,
                'pressure': pres,
                'block_id': blk,
                'order_row': orow,
                'task_set': tset,
                'ambient_enabled': hdr.get('ambient_enabled'),
                'model_mode': hdr.get('model_mode'),
                'pinned_model': hdr.get('pinned_model'),
                'duration_s': dur_s,
                'ticks': len(ticks),
                'score_mean': safe_float(summ.get('score_mean')),
                'score_peak': safe_float(summ.get('score_peak')),
                'calm_s': safe_float(ts_arr[0]),
                'mild_s': safe_float(ts_arr[1]),
                'elevated_s': safe_float(ts_arr[2]),
                'episodes': summ.get('episodes'),
                'breathing': summ.get('breathing'),
                'sr_stress': safe_float(sr.get('stress_0_10')),
                'sr_valence': safe_float(sr.get('valence_0_10')),
                'n_searches': len(searches),
                'n_task_surveys': len(task_surveys),
                'n_sus_surveys': len(sus_surveys),
                'n_camera': len(cams),
                'n_typing': len(typs),
                'sus_mean': safe_float((summ.get('search') or {}).get('sus_mean')),
            })

            # SUS rows
            for s in sus_surveys:
                sc = s.get('scores') or {}
                ans = s.get('answers') or {}
                sus_rows.append({
                    'participant_id': pid,
                    'session_id': sid,
                    'effective_block_order': eff_order,
                    'condition': cond,
                    'pressure': pres,
                    'block_id': blk,
                    'order_row': orow,
                    't': safe_float(s.get('t')),
                    'sus': safe_float(sc.get('sus')),
                    'sus_items': '|'.join(str(int(x)) for x in (ans.get('sus_items') or [])),
                })

            # Camera summary per session
            if cams:
                faces = [bool(c.get('face')) for c in cams]
                face_cams = [c for c in cams if c.get('face')]
                dom_counts = Counter(c.get('dominant') for c in face_cams if c.get('dominant'))
                camera_rows.append({
                    'participant_id': pid,
                    'session_id': sid,
                    'condition': cond,
                    'pressure': pres,
                    'n_samples': len(cams),
                    'n_face_detected': sum(faces),
                    'face_rate': round(sum(faces) / len(cams), 4),
                    'valence_mean': round(float(np.mean([c.get('valence', np.nan) for c in face_cams])), 4) if face_cams else np.nan,
                    'arousal_mean': round(float(np.mean([c.get('arousal', np.nan) for c in face_cams])), 4) if face_cams else np.nan,
                    'attention_mean': round(float(np.mean([c.get('attention', np.nan) for c in face_cams])), 4) if face_cams else np.nan,
                    'cog_load_mean': round(float(np.mean([c.get('cognitive_load', np.nan) for c in face_cams])), 4) if face_cams else np.nan,
                    'dominant_top': dom_counts.most_common(1)[0][0] if dom_counts else None,
                    'dominant_counts': json.dumps(dict(dom_counts)),
                })

            # Searches
            for r in searches:
                tm = r.get('timings_ms') or {}
                qt = r.get('query_typing') or {}
                searches_rows.append({
                    'participant_id': pid,
                    'session_id': sid,
                    'effective_block_order': eff_order,
                    'condition': cond,
                    'pressure': pres,
                    'block_id': blk,
                    't': safe_float(r.get('t')),
                    'search_id': r.get('search_id'),
                    'task_id': r.get('task_id'),
                    'adaptive': r.get('adaptive'),
                    'policy': r.get('policy'),
                    'state': r.get('state'),
                    'confidence': safe_float(r.get('confidence')),
                    'stress': safe_float(r.get('stress')),
                    'camera': r.get('camera'),
                    'reformulation': r.get('reformulation'),
                    'query_uncertain': r.get('query_uncertain'),
                    'provider': r.get('provider'),
                    'n_sources': len(r.get('source_domains') or []),
                    'n_claims': r.get('n_claims'),
                    'n_claims_shown': len(r.get('claims_shown') or []),
                    'layout_source': r.get('layout_source'),
                    'model_facts': r.get('model_facts'),
                    'model_layout': r.get('model_layout'),
                    'ungrounded_removed': r.get('ungrounded_removed'),
                    'evaluative_cells': r.get('evaluative_cells'),
                    'ms_retrieval': safe_float(tm.get('retrieval')),
                    'ms_stageA': safe_float(tm.get('stageA')),
                    'ms_stageB': safe_float(tm.get('stageB')),
                    'ms_total': safe_float(tm.get('total')),
                    'typing_kps': safe_float(qt.get('keys_per_second')),
                    'typing_error_rate': safe_float(qt.get('error_rate')),
                })
                p_total_searches += 1

            # Search events
            for r in sevents:
                search_events_rows.append({
                    'participant_id': pid,
                    'session_id': sid,
                    'effective_block_order': eff_order,
                    'condition': cond,
                    'pressure': pres,
                    'block_id': blk,
                    't': safe_float(r.get('t')),
                    'kind': r.get('kind'),
                    'search_id': r.get('search_id'),
                    'target': r.get('target'),
                    'from': r.get('from'),
                    'latency_s': safe_float(r.get('latency_s')),
                    'reason': r.get('reason'),
                })

            # Index task start/end/metrics by task_id
            starts_by_tid = defaultdict(list)
            ends_by_tid = defaultdict(list)
            metrics_by_tid = defaultdict(list)
            for te in tasks_ev:
                ev = te.get('event')
                tid = te.get('task_id')
                if ev == 'start':
                    starts_by_tid[tid].append(te)
                elif ev == 'end':
                    ends_by_tid[tid].append(te)
                elif ev == 'metrics':
                    metrics_by_tid[tid].append(te)

            # Match each task survey with its task start/end/metrics
            for s in task_surveys:
                tid = s.get('task_id')
                t_surv = safe_float(s.get('t'))
                ans = s.get('answers') or {}
                sc = s.get('scores') or {}
                atext = (s.get('answer_text') or '').strip()

                # Find matching end & metrics (closest prior or equal)
                cand_ends = [e for e in ends_by_tid.get(tid, []) if safe_float(e.get('t')) <= t_surv + 5.0]
                end_ev = cand_ends[-1] if cand_ends else (ends_by_tid.get(tid, [{}])[-1] if ends_by_tid.get(tid) else {})
                t_end = safe_float(end_ev.get('t'))

                cand_starts = [st for st in starts_by_tid.get(tid, []) if (np.isnan(t_end) or safe_float(st.get('t')) <= t_end)]
                start_ev = cand_starts[-1] if cand_starts else {}
                t_start = safe_float(start_ev.get('t'))

                cand_mets = [m for m in metrics_by_tid.get(tid, []) if abs(safe_float(m.get('t')) - t_surv) < 10.0]
                met_ev = cand_mets[-1] if cand_mets else (metrics_by_tid.get(tid, [{}])[-1] if metrics_by_tid.get(tid) else {})

                # Task-window tick aggregation [t_start, t_surv]
                if not np.isnan(t_start):
                    w_ticks = [tk for tk in ticks if t_start <= safe_float(tk.get('t')) <= t_surv]
                else:
                    w_ticks = []
                if w_ticks:
                    ws = [safe_float(tk.get('score')) for tk in w_ticks]
                    wt = [int(tk.get('tier', 0)) for tk in w_ticks]
                    wkps = [safe_float((tk.get('feat') or {}).get('keys_per_second')) for tk in w_ticks]
                    werr = [safe_float((tk.get('feat') or {}).get('error_rate')) for tk in w_ticks]
                    wmd = [safe_float((tk.get('feat') or {}).get('mouse_distance')) for tk in w_ticks]
                    wmc = [safe_float((tk.get('feat') or {}).get('mouse_clicks')) for tk in w_ticks]
                    tick_mean = float(np.nanmean(ws))
                    tick_peak = float(np.nanmax(ws))
                    tick_pct_calm = 100.0 * sum(1 for x in wt if x == 0) / len(wt)
                    tick_pct_mild = 100.0 * sum(1 for x in wt if x == 1) / len(wt)
                    tick_pct_elev = 100.0 * sum(1 for x in wt if x == 2) / len(wt)
                    tick_kps = float(np.nanmean(wkps))
                    tick_err = float(np.nanmean(werr))
                    tick_mdist = float(np.nanmean(wmd))
                    tick_mclicks = float(np.nansum(wmc))
                else:
                    tick_mean = tick_peak = tick_pct_calm = tick_pct_mild = tick_pct_elev = np.nan
                    tick_kps = tick_err = tick_mdist = tick_mclicks = np.nan

                # Task-window searches
                w_searches = [sr_r for sr_r in searches if sr_r.get('task_id') == tid]
                dom_state = Counter(sr_r.get('state') for sr_r in w_searches).most_common(1)
                dom_policy = Counter(sr_r.get('policy') for sr_r in w_searches).most_common(1)

                words = len(re.findall(r'\b\w+\b', atext)) if atext else 0
                r_proxy = score_rubric_proxy(tid, atext)
                dur_task = safe_float(end_ev.get('duration_s')) or safe_float(met_ev.get('duration_s'))
                r_per_min = (r_proxy / (dur_task / 60.0)) if (not np.isnan(r_proxy) and not np.isnan(dur_task) and dur_task > 0) else np.nan

                tasks_rows.append({
                    'participant_id': pid,
                    'session_id': sid,
                    'effective_block_order': eff_order,
                    'condition': cond,
                    'pressure': pres,
                    'block_id': blk,
                    'order_row': orow,
                    'task_set': tset,
                    'task_id': tid,
                    'task_type': TASK_TYPE_MAP.get(tid, 'unknown'),
                    't_start': t_start,
                    't_end': t_end,
                    't_survey': t_surv,
                    'duration_s': dur_task,
                    'timed_out': bool(end_ev.get('timed_out', False)),
                    'n_searches_end': end_ev.get('searches'),
                    'n_searches_matched': len(w_searches),
                    'dominant_state': dom_state[0][0] if dom_state else None,
                    'dominant_policy': dom_policy[0][0] if dom_policy else None,
                    'baseline_time_s': safe_float(met_ev.get('baseline_time_s')),
                    'time_ratio': safe_float(met_ev.get('time_ratio')),
                    'time_saved_pct': safe_float(met_ev.get('time_saved_pct')),
                    'efficiency': safe_float(sc.get('efficiency')) if not np.isnan(safe_float(sc.get('efficiency'))) else safe_float(met_ev.get('efficiency')),
                    'effectiveness': safe_float(sc.get('effectiveness')) if not np.isnan(safe_float(sc.get('effectiveness'))) else safe_float(met_ev.get('effectiveness')),
                    'chars_typed': safe_float(met_ev.get('chars_typed')),
                    'chars_final': safe_float(met_ev.get('chars_final')),
                    'chars_per_min': safe_float(sc.get('chars_per_min')) if not np.isnan(safe_float(sc.get('chars_per_min'))) else safe_float(met_ev.get('chars_per_min')),
                    'typing_error_rate': safe_float(sc.get('typing_error_rate')) if not np.isnan(safe_float(sc.get('typing_error_rate'))) else safe_float(met_ev.get('typing_error_rate')),
                    'typing_keys': safe_float(met_ev.get('typing_keys')),
                    'typing_backspaces': safe_float(met_ev.get('typing_backspaces')),
                    'completed': ans.get('completed'),
                    'sam_valence': safe_float(ans.get('sam_valence')),
                    'sam_arousal': safe_float(ans.get('sam_arousal')),
                    'sam_dominance': safe_float(ans.get('sam_dominance')),
                    'tlx_mental': safe_float(ans.get('tlx_mental')),
                    'tlx_physical': safe_float(ans.get('tlx_physical')),
                    'tlx_temporal': safe_float(ans.get('tlx_temporal')),
                    'tlx_performance': safe_float(ans.get('tlx_performance')),
                    'tlx_effort': safe_float(ans.get('tlx_effort')),
                    'tlx_frustration': safe_float(ans.get('tlx_frustration')),
                    'raw_tlx': safe_float(sc.get('raw_tlx')),
                    'control': safe_float(ans.get('control')),
                    'trust': safe_float(ans.get('trust')),
                    'personalization': safe_float(ans.get('personalization')),
                    'success': safe_float(ans.get('success')),
                    'answer_chars': len(atext),
                    'answer_words': words,
                    'is_substantial_answer': words >= 5,
                    'rubric_proxy_score': r_proxy,
                    'rubric_per_min': r_per_min,
                    'tick_n': len(w_ticks),
                    'tick_score_mean': tick_mean,
                    'tick_score_peak': tick_peak,
                    'tick_pct_calm': tick_pct_calm,
                    'tick_pct_mild': tick_pct_mild,
                    'tick_pct_elevated': tick_pct_elev,
                    'tick_kps_mean': tick_kps,
                    'tick_err_mean': tick_err,
                    'tick_mouse_dist_mean': tick_mdist,
                    'tick_mouse_clicks_sum': tick_mclicks,
                    'sr_stress': safe_float(sr.get('stress_0_10')),
                    'sr_valence': safe_float(sr.get('valence_0_10')),
                    'answer_text': atext,
                })
                p_total_tasks += 1

        participants_rows.append({
            'participant_id': pid,
            'settings_code': settings.get('participant_code'),
            'code_collision': pid == 'P17' and settings.get('participant_code') == 'P12',
            'consent_granted': consent.get('granted'),
            'consent_version': consent.get('version'),
            'pseudonym': consent.get('pseudonym'),
            'is_calibrated': settings.get('is_calibrated'),
            'baseline_kps': safe_float(settings.get('baseline_kps')),
            'baseline_cov': safe_float(settings.get('baseline_cov')),
            'baseline_err': safe_float(settings.get('baseline_err')),
            'baseline_dwell': safe_float(settings.get('baseline_dwell')),
            'n_jsonl_sessions': len(jsonls),
            'n_valid_sessions': p_valid_sessions,
            'n_task_surveys': p_total_tasks,
            'n_searches': p_total_searches,
            'has_journal': os.path.exists(journal_p),
        })

    dfs = {
        'participants': pd.DataFrame(participants_rows),
        'sessions': pd.DataFrame(sessions_rows),
        'tasks': pd.DataFrame(tasks_rows),
        'searches': pd.DataFrame(searches_rows),
        'search_events': pd.DataFrame(search_events_rows),
        'surveys_sus': pd.DataFrame(sus_rows),
        'camera_summary': pd.DataFrame(camera_rows),
        'journal_notes': pd.DataFrame(journal_rows),
    }
    for name, df in dfs.items():
        df.to_csv(os.path.join(DATA_DIR, f'{name}.csv'), index=False)

    tick_bundle = {
        'scores': np.asarray(all_tick_scores, dtype=float),
        'tiers': np.asarray(all_tick_tiers, dtype=int),
        'pressures': np.asarray(all_tick_pres),
    }
    return dfs, tick_bundle


def compute_results(dfs, tick_bundle):
    p_df = dfs['participants']
    s_df = dfs['sessions']
    t_df = dfs['tasks']
    sr_df = dfs['searches']
    ev_df = dfs['search_events']
    sus_df = dfs['surveys_sus']
    cam_df = dfs['camera_summary']
    j_df = dfs['journal_notes']

    valid_s = s_df[s_df['has_tasks']].copy()

    # Merge SUS into valid_s (already has sus_mean, or compute from sus_df)
    res = {}

    # 1. Audit
    cond_order_ct = pd.crosstab(valid_s['effective_block_order'], valid_s['condition']).to_dict()
    cell_tasks = t_df.groupby(['condition', 'pressure']).size().to_dict()
    cell_sess = valid_s.groupby(['condition', 'pressure']).size().to_dict()

    res['audit'] = {
        'total_station_folders': int(len(p_df)),
        'active_participants': int((p_df['n_valid_sessions'] > 0).sum()),
        'unused_stations': p_df[p_df['n_valid_sessions'] == 0]['participant_id'].tolist(),
        'full_4block_participants': int((p_df['n_valid_sessions'] >= 4).sum()),
        'partial_participants': p_df[(p_df['n_valid_sessions'] > 0) & (p_df['n_valid_sessions'] < 4)][['participant_id', 'n_valid_sessions', 'n_task_surveys']].to_dict('records'),
        'total_jsonl_sessions': int(len(s_df)),
        'valid_task_sessions': int(len(valid_s)),
        'short_restart_sessions': int((~s_df['has_tasks']).sum()),
        'chains_ok': int(s_df['chain_ok'].sum()),
        'total_tasks': int(len(t_df)),
        'total_searches': int(len(sr_df)),
        'total_search_events': int(len(ev_df)),
        'total_sus_surveys': int(len(sus_df)),
        'ambient_enabled_true': int((s_df['ambient_enabled'] == True).sum()),
        'ambient_enabled_false': int((s_df['ambient_enabled'] == False).sum()),
        'layout_source_counts': sr_df['layout_source'].value_counts(dropna=False).to_dict(),
        'model_mode_counts': s_df['model_mode'].value_counts(dropna=False).to_dict(),
        'cell_tasks': {f'{k[0]}_{k[1]}': int(v) for k, v in cell_tasks.items()},
        'cell_sessions': {f'{k[0]}_{k[1]}': int(v) for k, v in cell_sess.items()},
        'condition_by_block_order': {str(k): {str(kk): int(vv) for kk, vv in v.items()} for k, v in cond_order_ct.items()},
    }

    # 2. Manipulation check (Pressure vs Calm, within-subject participant means)
    manip_vars_task = [
        'tlx_temporal', 'raw_tlx', 'tlx_mental', 'tlx_physical', 'tlx_performance',
        'tlx_effort', 'tlx_frustration', 'sam_arousal', 'sam_valence', 'sam_dominance',
        'duration_s', 'chars_per_min', 'typing_error_rate', 'answer_words',
        'rubric_proxy_score', 'tick_score_mean', 'tick_score_peak',
    ]
    manip_res = {}
    p_pres = t_df.groupby(['participant_id', 'pressure'])[manip_vars_task].mean().unstack('pressure')
    for var in manip_vars_task:
        if ('pressure' in p_pres[var].columns) and ('calm' in p_pres[var].columns):
            manip_res[var] = paired_tests(p_pres[var]['pressure'], p_pres[var]['calm'])
    # Session-level sr_stress, sr_valence
    s_pres = valid_s.groupby(['participant_id', 'pressure'])[['sr_stress', 'sr_valence', 'score_mean', 'score_peak']].mean().unstack('pressure')
    for var in ['sr_stress', 'sr_valence', 'score_mean', 'score_peak']:
        if ('pressure' in s_pres[var].columns) and ('calm' in s_pres[var].columns):
            manip_res[f'session_{var}'] = paired_tests(s_pres[var]['pressure'], s_pres[var]['calm'])
    res['manipulation_check'] = manip_res

    # 3. RQ1: Condition x Pressure cell summaries & paired contrasts
    rq1_vars = [
        'duration_s', 'time_ratio', 'efficiency', 'effectiveness',
        'answer_words', 'rubric_proxy_score', 'rubric_per_min',
        'raw_tlx', 'tlx_mental', 'tlx_temporal', 'tlx_effort', 'tlx_frustration',
        'sam_valence', 'sam_arousal', 'sam_dominance',
        'control', 'trust', 'personalization', 'success',
        'typing_error_rate', 'chars_per_min',
    ]
    cell_means = {}
    for (c, p), grp in t_df.groupby(['condition', 'pressure']):
        key = f'{c}_{p}'
        cell_means[key] = {'n_tasks': int(len(grp))}
        for v in rq1_vars:
            vals = grp[v].dropna()
            cell_means[key][v] = {
                'mean': round(float(vals.mean()), 3) if len(vals) else None,
                'sd': round(float(vals.std(ddof=1)), 3) if len(vals) > 1 else None,
                'median': round(float(vals.median()), 3) if len(vals) else None,
            }
    # SUS by condition x pressure
    sus_cells = {}
    for (c, p), grp in sus_df.groupby(['condition', 'pressure']):
        vals = grp['sus'].dropna()
        sus_cells[f'{c}_{p}'] = {
            'n': int(len(vals)),
            'mean': round(float(vals.mean()), 2) if len(vals) else None,
            'sd': round(float(vals.std(ddof=1)), 2) if len(vals) > 1 else None,
            'median': round(float(vals.median()), 2) if len(vals) else None,
        }
    sus_by_cond = {}
    for c, grp in sus_df.groupby('condition'):
        vals = grp['sus'].dropna()
        sus_by_cond[c] = {
            'n': int(len(vals)),
            'mean': round(float(vals.mean()), 2) if len(vals) else None,
            'sd': round(float(vals.std(ddof=1)), 2) if len(vals) > 1 else None,
            'median': round(float(vals.median()), 2) if len(vals) else None,
        }

    # Paired C2 vs C1 (overall, calm, pressure)
    paired_c2_c1 = {'overall': {}, 'calm': {}, 'pressure': {}}
    p_cond = t_df.groupby(['participant_id', 'condition'])[rq1_vars].mean().unstack('condition')
    for v in rq1_vars:
        if ('intervention' in p_cond[v].columns) and ('control' in p_cond[v].columns):
            paired_c2_c1['overall'][v] = paired_tests(p_cond[v]['intervention'], p_cond[v]['control'])
    for p_lvl in ('calm', 'pressure'):
        sub_t = t_df[t_df['pressure'] == p_lvl]
        pc = sub_t.groupby(['participant_id', 'condition'])[rq1_vars].mean().unstack('condition')
        for v in rq1_vars:
            if ('intervention' in pc[v].columns) and ('control' in pc[v].columns):
                paired_c2_c1[p_lvl][v] = paired_tests(pc[v]['intervention'], pc[v]['control'])

    # SUS paired C2 vs C1
    sus_pc = sus_df.groupby(['participant_id', 'condition'])['sus'].mean().unstack('condition')
    if ('intervention' in sus_pc.columns) and ('control' in sus_pc.columns):
        paired_c2_c1['overall']['sus'] = paired_tests(sus_pc['intervention'], sus_pc['control'])
    for p_lvl in ('calm', 'pressure'):
        sub_sus = sus_df[sus_df['pressure'] == p_lvl].groupby(['participant_id', 'condition'])['sus'].mean().unstack('condition')
        if ('intervention' in sub_sus.columns) and ('control' in sub_sus.columns):
            paired_c2_c1[p_lvl]['sus'] = paired_tests(sub_sus['intervention'], sub_sus['control'])

    # Paired C2 vs C3 (yoked, N=4)
    paired_c2_c3 = {}
    for v in rq1_vars:
        if ('intervention' in p_cond[v].columns) and ('yoked' in p_cond[v].columns):
            paired_c2_c3[v] = paired_tests(p_cond[v]['intervention'], p_cond[v]['yoked'])
    if ('intervention' in sus_pc.columns) and ('yoked' in sus_pc.columns):
        paired_c2_c3['sus'] = paired_tests(sus_pc['intervention'], sus_pc['yoked'])

    # Order-adjusted Fixed-Effects OLS models
    fe_outcomes = ['duration_s', 'raw_tlx', 'control', 'trust', 'personalization',
                   'rubric_proxy_score', 'typing_error_rate', 'chars_per_min', 'sam_arousal']
    fe_models = {}
    for out in fe_outcomes:
        fe_models[out] = {
            'with_interaction': fit_fe_ols(t_df, out, include_interaction=True),
            'main_effects': fit_fe_ols(t_df, out, include_interaction=False),
        }

    # Block order trajectory
    order_traj = {}
    for bo, grp in t_df.groupby('effective_block_order'):
        order_traj[int(bo)] = {
            'n_tasks': int(len(grp)),
            'duration_s': round(float(grp['duration_s'].mean()), 2),
            'raw_tlx': round(float(grp['raw_tlx'].mean()), 2),
            'chars_per_min': round(float(grp['chars_per_min'].mean()), 2),
            'rubric_proxy_score': round(float(grp['rubric_proxy_score'].mean()), 2),
        }

    # 4. RQ2: Calm Non-Inferiority (TOST)
    calm_t = t_df[t_df['pressure'] == 'calm'].groupby(['participant_id', 'condition'])['duration_s'].mean().unstack('condition')
    calm_dur_ok = calm_t[['intervention', 'control']].dropna() if ('intervention' in calm_t.columns and 'control' in calm_t.columns) else pd.DataFrame()
    if len(calm_dur_ok) >= 3:
        mean_c1_dur = float(calm_dur_ok['control'].mean())
        tost_dur = tost_paired(calm_dur_ok['intervention'], calm_dur_ok['control'], -0.15 * mean_c1_dur, 0.15 * mean_c1_dur)
        tost_dur['c1_calm_mean_s'] = round(mean_c1_dur, 2)
    else:
        tost_dur = {'n': 0}

    calm_sus = sus_df[sus_df['pressure'] == 'calm'].groupby(['participant_id', 'condition'])['sus'].mean().unstack('condition')
    calm_sus_ok = calm_sus[['intervention', 'control']].dropna() if ('intervention' in calm_sus.columns and 'control' in calm_sus.columns) else pd.DataFrame()
    tost_sus = tost_paired(calm_sus_ok['intervention'], calm_sus_ok['control'], -5.0, 5.0) if len(calm_sus_ok) >= 3 else {'n': int(len(calm_sus_ok))}

    res['rq1_conditions'] = {
        'cell_means': cell_means,
        'sus_cells': sus_cells,
        'sus_by_condition': sus_by_cond,
        'paired_c2_vs_c1': paired_c2_c1,
        'paired_c2_vs_c3': paired_c2_c3,
        'fe_models': fe_models,
        'block_order_trajectory': order_traj,
    }
    res['rq2_tost_calm'] = {
        'sus_margin_5pt': tost_sus,
        'duration_margin_15pct': tost_dur,
    }

    # 5. RQ3: Sensing & Construct Validity
    sc_arr = tick_bundle['scores']
    tr_arr = tick_bundle['tiers']
    # Within-participant demeaned correlations on task-level
    telem_vars = ['tick_score_mean', 'tick_score_peak', 'tick_kps_mean', 'tick_err_mean',
                  'tick_mouse_dist_mean', 'typing_error_rate', 'chars_per_min']
    subj_vars = ['sam_arousal', 'sam_valence', 'raw_tlx', 'tlx_temporal', 'tlx_frustration']
    rm_corrs = {}
    t_dm = t_df.copy()
    for col in telem_vars + subj_vars:
        t_dm[f'{col}_dm'] = t_dm[col] - t_dm.groupby('participant_id')[col].transform('mean')
    for tv in telem_vars:
        rm_corrs[tv] = {}
        for sv in subj_vars:
            sub_pair = t_dm[[f'{tv}_dm', f'{sv}_dm']].dropna()
            if len(sub_pair) >= 10:
                r, p = stats.pearsonr(sub_pair[f'{tv}_dm'], sub_pair[f'{sv}_dm'])
                rm_corrs[tv][sv] = {'r': round(float(r), 4), 'p': round(float(p), 5), 'n': int(len(sub_pair))}

    cal_df = p_df[p_df['is_calibrated'] == 1]
    res['rq3_sensing'] = {
        'ticks_total': int(len(sc_arr)),
        'tick_score_mean': round(float(np.mean(sc_arr)), 3),
        'tick_score_median': round(float(np.median(sc_arr)), 3),
        'tick_score_p90': round(float(np.percentile(sc_arr, 90)), 3),
        'tick_score_max': round(float(np.max(sc_arr)), 3),
        'pct_zero_score': round(100.0 * float(np.mean(sc_arr == 0.0)), 2),
        'pct_tier_calm': round(100.0 * float(np.mean(tr_arr == 0)), 2),
        'pct_tier_mild': round(100.0 * float(np.mean(tr_arr == 1)), 2),
        'pct_tier_elevated': round(100.0 * float(np.mean(tr_arr == 2)), 2),
        'search_states': sr_df['state'].value_counts().to_dict(),
        'search_policies_by_cond': pd.crosstab(sr_df['condition'], sr_df['policy']).to_dict(),
        'within_participant_correlations': rm_corrs,
        'camera_summary': cam_df.to_dict('records'),
        'calibration_stats': {
            'n_calibrated': int(len(cal_df)),
            'baseline_kps_mean': round(float(cal_df['baseline_kps'].mean()), 3),
            'baseline_cov_mean': round(float(cal_df['baseline_cov'].mean()), 3),
            'baseline_err_mean': round(float(cal_df['baseline_err'].mean()), 4),
            'baseline_dwell_mean': round(float(cal_df['baseline_dwell'].mean()), 4),
        },
    }

    # 6. RQ4: Agency, Friction, Grounding & Pipeline
    ev_counts = ev_df['kind'].value_counts().to_dict()
    ev_by_cond = pd.crosstab(ev_df['condition'], ev_df['kind']).to_dict()
    n_prop = ev_counts.get('proposal', 0)
    n_acc = ev_counts.get('accept', 0)

    # Friction per task by condition
    task_counts_by_cond = t_df['condition'].value_counts().to_dict()
    friction_kinds = ['hover_abandon', 'rage_click', 'scroll_thrash', 'backtrack', 'source_open']
    friction_rates = {}
    for c in ('control', 'intervention', 'yoked'):
        nt = task_counts_by_cond.get(c, 0)
        friction_rates[c] = {'n_tasks': int(nt)}
        sub_ev = ev_df[ev_df['condition'] == c]
        vc = sub_ev['kind'].value_counts().to_dict()
        for fk in friction_kinds:
            cnt = int(vc.get(fk, 0))
            friction_rates[c][fk] = {'count': cnt, 'per_task': round(cnt / nt, 3) if nt else 0.0}

    res['rq4_agency_pipeline'] = {
        'event_counts': {k: int(v) for k, v in ev_counts.items()},
        'proposal_accept_rate': round(n_acc / n_prop, 4) if n_prop else None,
        'friction_per_task_by_condition': friction_rates,
        'pipeline_searches': int(len(sr_df)),
        'provider_counts': sr_df['provider'].value_counts().to_dict(),
        'layout_source_counts': sr_df['layout_source'].value_counts().to_dict(),
        'ungrounded_removed_zero_pct': round(100.0 * float((sr_df['ungrounded_removed'] == 0).mean()), 2),
        'evaluative_cells_mean': round(float(sr_df['evaluative_cells'].mean()), 3),
        'ms_retrieval_mean': round(float(sr_df['ms_retrieval'].mean()), 1),
        'ms_stageA_mean': round(float(sr_df['ms_stageA'].mean()), 1),
        'ms_stageB_mean': round(float(sr_df['ms_stageB'].mean()), 1),
        'ms_total_mean': round(float(sr_df['ms_total'].mean()), 1),
        'ms_total_median': round(float(sr_df['ms_total'].median()), 1),
    }

    # 7. RQ5: Journal notes
    res['rq5_journal'] = {
        'n_notes': int(len(j_df)),
        'n_participants_with_notes': int(j_df['participant_id'].nunique()) if len(j_df) else 0,
        'notes': j_df[['participant_id', 'time', 'note']].to_dict('records') if len(j_df) else [],
    }

    with open(os.path.join(OUT_DIR, 'results.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, indent=2, default=str)
    return res


def make_figures(dfs, tick_bundle, res):
    plt.rcParams.update({
        'font.size': 10,
        'axes.titlesize': 11,
        'axes.titleweight': 'bold',
        'axes.spines.top': False,
        'axes.spines.right': False,
        'figure.facecolor': 'white',
    })
    C_COL = {'control': '#3b6e8c', 'intervention': '#8B1A1F', 'yoked': '#d98a2b'}
    P_COL = {'calm': '#4d8b75', 'pressure': '#c95b5b'}

    s_df = dfs['sessions']
    valid_s = s_df[s_df['has_tasks']].copy()
    t_df = dfs['tasks']
    sr_df = dfs['searches']
    ev_df = dfs['search_events']
    sus_df = dfs['surveys_sus']

    # --- FIG 1: Study Design & Block Order Skew ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 6), gridspec_kw={'width_ratios': [1.4, 1]})
    pids = [f'P{i:02d}' for i in range(1, 23)]
    grid = np.full((22, 4), np.nan)
    labels_mat = [['' for _ in range(4)] for _ in range(22)]
    cmap_idx = {'control': 0, 'intervention': 1, 'yoked': 2}
    for i, p in enumerate(pids):
        sub = valid_s[valid_s['participant_id'] == p].sort_values('effective_block_order')
        for _, row in sub.iterrows():
            bo = int(row['effective_block_order'])
            if 1 <= bo <= 4:
                grid[i, bo - 1] = cmap_idx.get(row['condition'], np.nan)
                c_short = {'control': 'C1', 'intervention': 'C2', 'yoked': 'C3'}.get(row['condition'], '?')
                p_short = 'Calm' if row['pressure'] == 'calm' else 'Pres'
                labels_mat[i][bo - 1] = f'{c_short}\n{p_short}'

    from matplotlib.colors import ListedColormap
    cmap = ListedColormap([C_COL['control'], C_COL['intervention'], C_COL['yoked']])
    masked = np.ma.masked_invalid(grid)
    cmap.set_bad('#eeeeee')
    ax1.imshow(masked, cmap=cmap, aspect='auto', vmin=0, vmax=2, alpha=0.82)
    for i in range(22):
        for j in range(4):
            txt = labels_mat[i][j] or '—'
            col = 'white' if labels_mat[i][j] else '#888888'
            ax1.text(j, i, txt, ha='center', va='center', fontsize=7.5, fontweight='bold', color=col)
    ax1.set_xticks(range(4))
    ax1.set_xticklabels([f'Block {b}' for b in range(1, 5)])
    ax1.set_yticks(range(22))
    ax1.set_yticklabels(pids, fontsize=8.5)
    ax1.set_title('A. Actual Condition x Pressure by Participant & Block')
    ax1.legend(handles=[
        Patch(facecolor=C_COL['control'], label='C1 Control'),
        Patch(facecolor=C_COL['intervention'], label='C2 State-aware'),
        Patch(facecolor=C_COL['yoked'], label='C3 Yoked'),
    ], loc='upper right', bbox_to_anchor=(1.0, 1.11), ncol=3, frameon=False, fontsize=8.5)

    ct = pd.crosstab(valid_s['effective_block_order'], valid_s['condition'])
    x = np.arange(1, 5)
    w = 0.25
    for idx, cond in enumerate(['control', 'intervention', 'yoked']):
        vals = [ct.loc[b, cond] if (b in ct.index and cond in ct.columns) else 0 for b in range(1, 5)]
        bars = ax2.bar(x + (idx - 1) * w, vals, width=w, color=C_COL[cond], label=cond.title())
        for bar in bars:
            h = bar.get_height()
            if h > 0:
                ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.3, str(int(h)), ha='center', va='bottom', fontsize=8)
    ax2.set_xticks(x)
    ax2.set_xticklabels([f'Block {b}' for b in range(1, 5)])
    ax2.set_ylabel('Number of Task-Bearing Sessions')
    ax2.set_title('B. Severe Block-Order Skew (C2 Early, C1 Late)')
    ax2.legend(frameon=False)
    fig.suptitle('Dec 9 Study Design Audit: 20 Active Participants, 73 Valid Sessions, 219 Tasks', fontsize=13, fontweight='bold', y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(os.path.join(FIG_DIR, 'fig1_study_design_and_order.png'), dpi=300)
    plt.close(fig)

    # --- FIG 2: Manipulation Check (Calm vs Pressure) ---
    fig, axes = plt.subplots(2, 3, figsize=(13, 8))
    m_specs = [
        ('tlx_temporal', 'TLX Temporal Demand (0-100)', 'task'),
        ('raw_tlx', 'Raw NASA-TLX (0-100)', 'task'),
        ('sam_arousal', 'SAM Arousal (1-9)', 'task'),
        ('duration_s', 'Task Duration (seconds)', 'task'),
        ('sr_stress', 'Post-Block Perceived Stress (0-10)', 'session'),
        ('tick_score_mean', 'StressEngine Mean Score (0-100)', 'task'),
    ]
    for ax, (var, title, lvl) in zip(axes.flat, m_specs):
        src = valid_s if lvl == 'session' else t_df
        piv = src.groupby(['participant_id', 'pressure'])[var].mean().unstack('pressure')[['calm', 'pressure']].dropna()
        for _, row in piv.iterrows():
            ax.plot([0, 1], [row['calm'], row['pressure']], color='#bbbbbb', lw=1.0, zorder=1)
        ax.scatter(np.zeros(len(piv)), piv['calm'], color=P_COL['calm'], s=35, zorder=2, label='Calm')
        ax.scatter(np.ones(len(piv)), piv['pressure'], color=P_COL['pressure'], s=35, zorder=2, label='2m Timer')
        ax.plot([0, 1], [piv['calm'].mean(), piv['pressure'].mean()], color='#111111', lw=2.5, marker='D', markersize=6, zorder=3)
        stat_k = f'session_{var}' if lvl == 'session' else var
        st_info = res['manipulation_check'].get(stat_k, {})
        p_txt = f"p={st_info.get('t_p', np.nan):.4f}" if st_info.get('t_p') is not None else ''
        dz_txt = f"dz={st_info.get('cohens_dz', np.nan):.2f}" if st_info.get('cohens_dz') is not None else ''
        ax.set_xticks([0, 1])
        ax.set_xticklabels(['Calm', '2m Timer'])
        ax.set_xlim(-0.35, 1.35)
        ax.set_title(f'{title}\n(N={len(piv)}, {p_txt}, {dz_txt})', fontsize=9.5)
    fig.suptitle('Manipulation Check: 2-Minute Timer Strongly Increases Temporal Demand, Workload & Speed', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(FIG_DIR, 'fig2_manipulation_check.png'), dpi=300)
    plt.close(fig)

    # --- FIG 3: Condition x Pressure Outcomes ---
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 8))
    c_specs = [
        ('duration_s', 'Task Duration (s)', t_df),
        ('raw_tlx', 'Raw NASA-TLX (0-100)', t_df),
        ('sus', 'SUS Usability Score (0-100)', sus_df),
        ('control', 'Perceived Control (1-7)', t_df),
        ('personalization', 'Perceived Personalization (1-7)', t_df),
        ('rubric_proxy_score', 'Exploratory Rubric Proxy (0-3)', t_df),
    ]
    conds = ['control', 'intervention', 'yoked']
    c_lbls = ['C1\nControl', 'C2\nState-aware', 'C3\nYoked']
    for ax, (var, title, src) in zip(axes.flat, c_specs):
        x = np.arange(3)
        w = 0.34
        for j, pres in enumerate(['calm', 'pressure']):
            means, sems, ns = [], [], []
            for c in conds:
                vals = src[(src['condition'] == c) & (src['pressure'] == pres)][var].dropna()
                means.append(vals.mean() if len(vals) else 0)
                sems.append(vals.std(ddof=1) / math.sqrt(len(vals)) if len(vals) > 1 else 0)
                ns.append(len(vals))
            pos = x + (j - 0.5) * w
            bars = ax.bar(pos, means, width=w, yerr=sems, capsize=3, color=P_COL[pres], alpha=0.88,
                          label='Calm' if pres == 'calm' else '2m Timer')
            for b, m, n in zip(bars, means, ns):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + (max(sems) * 0.15 + 0.02 * max(means)),
                        f'{m:.1f}\n(n={n})', ha='center', va='bottom', fontsize=7)
        ax.set_xticks(x)
        ax.set_xticklabels(c_lbls, fontsize=8.5)
        ax.set_title(title, fontsize=10)
        if var == 'duration_s':
            ax.legend(frameon=False, fontsize=8.5)
    fig.suptitle('RQ1 Unadjusted Outcomes by Interface Condition and Time Pressure (Mean +/- SE)', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(FIG_DIR, 'fig3_condition_outcomes.png'), dpi=300)
    plt.close(fig)

    # --- FIG 4: Block-Order Confound & Unadjusted vs Order-Adjusted Estimates ---
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(14.5, 4.8))
    for cond in ['control', 'intervention', 'yoked']:
        sub = t_df[t_df['condition'] == cond].groupby('effective_block_order')['duration_s'].agg(['mean', 'sem'])
        if len(sub):
            ax1.errorbar(sub.index, sub['mean'], yerr=sub['sem'], marker='o', lw=2, capsize=3, color=C_COL[cond], label=cond.title())
    ax1.set_xticks([1, 2, 3, 4])
    ax1.set_xlabel('Chronological Block Order')
    ax1.set_ylabel('Mean Task Duration (s)')
    ax1.set_title('A. Practice Effect on Task Duration')
    ax1.legend(frameon=False, fontsize=8.5)

    for cond in ['control', 'intervention', 'yoked']:
        sub = t_df[t_df['condition'] == cond].groupby('effective_block_order')['raw_tlx'].agg(['mean', 'sem'])
        if len(sub):
            ax2.errorbar(sub.index, sub['mean'], yerr=sub['sem'], marker='o', lw=2, capsize=3, color=C_COL[cond], label=cond.title())
    ax2.set_xticks([1, 2, 3, 4])
    ax2.set_xlabel('Chronological Block Order')
    ax2.set_ylabel('Mean Raw NASA-TLX')
    ax2.set_title('B. Workload Trajectory Across Blocks')

    # Forest plot: unadjusted paired vs FE order-adjusted C2 - C1 (standardized or raw scaled)
    forest_vars = [
        ('duration_s', 'Duration (s / 10)', 0.1),
        ('raw_tlx', 'Raw TLX (/ 5)', 0.2),
        ('control', 'Control (1-7)', 1.0),
        ('trust', 'Trust (1-7)', 1.0),
        ('personalization', 'Personalization (1-7)', 1.0),
        ('rubric_proxy_score', 'Rubric Proxy (0-3)', 1.0),
    ]
    y_pos = np.arange(len(forest_vars))
    for i, (v, lbl, scale) in enumerate(forest_vars):
        unadj = res['rq1_conditions']['paired_c2_vs_c1']['overall'].get(v, {})
        adj = res['rq1_conditions']['fe_models'][v]['main_effects']['terms'].get('cond_intervention', {})
        if unadj.get('mean_diff') is not None:
            ax3.errorbar(unadj['mean_diff'] * scale, i + 0.14,
                         xerr=[[max(0, (unadj['mean_diff'] - unadj['ci95_low']) * scale)],
                               [max(0, (unadj['ci95_high'] - unadj['mean_diff']) * scale)]],
                         fmt='o', color='#888888', capsize=3, label='Unadjusted Paired' if i == 0 else '')
        if adj.get('beta') is not None:
            ax3.errorbar(adj['beta'] * scale, i - 0.14,
                         xerr=[[max(0, (adj['beta'] - adj['ci95_low']) * scale)],
                               [max(0, (adj['ci95_high'] - adj['beta']) * scale)]],
                         fmt='s', color='#8B1A1F', capsize=3, label='Order-Adjusted FE' if i == 0 else '')
    ax3.axvline(0, color='#333333', ls='--', lw=1)
    ax3.set_yticks(y_pos)
    ax3.set_yticklabels([f[1] for f in forest_vars], fontsize=8.5)
    ax3.set_xlabel('C2 (State-aware) minus C1 (Control) [95% CI]')
    ax3.set_title('C. Unadjusted vs Order-Adjusted C2 - C1')
    ax3.legend(frameon=False, fontsize=8, loc='lower right')

    fig.suptitle('Order Confound Audit: Block-1-to-4 Practice Shifts Unadjusted C2 vs C1 Duration', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(FIG_DIR, 'fig4_order_confound.png'), dpi=300)
    plt.close(fig)

    # --- FIG 5: Sensing & State Validity ---
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15, 4.8))
    sc_arr = tick_bundle['scores']
    pr_arr = tick_bundle['pressures']
    for pres in ('calm', 'pressure'):
        vals = sc_arr[pr_arr == pres]
        ax1.hist(vals, bins=30, range=(0, 100), density=True, alpha=0.5, color=P_COL[pres], label=f'{pres.title()} (mean={vals.mean():.1f})')
    ax1.axvline(30, color='#7fae9d', ls='--', lw=1.2, label='Mild (>=30)')
    ax1.axvline(60, color='#c95b5b', ls='--', lw=1.2, label='Elevated (>=60)')
    ax1.set_xlabel('StressEngine Score (0-100)')
    ax1.set_ylabel('Density')
    ax1.set_title(f'A. 103k Ticks: {res["rq3_sensing"]["pct_zero_score"]:.1f}% Zero, {res["rq3_sensing"]["pct_tier_calm"]:.1f}% Calm')
    ax1.legend(frameon=False, fontsize=7.5)

    st_counts = sr_df['state'].value_counts()
    ax2.barh(st_counts.index[::-1], st_counts.values[::-1], color='#4a6fa5')
    for i, (k, v) in enumerate(zip(st_counts.index[::-1], st_counts.values[::-1])):
        ax2.text(v + 3, i, f'{v} ({100*v/len(sr_df):.1f}%)', va='center', fontsize=8.5)
    ax2.set_xlim(0, max(st_counts.values) * 1.28)
    ax2.set_xlabel('Number of Searches (N=242)')
    ax2.set_title('B. Live State Classification (0% Overwhelmed)')

    telem_vars = ['tick_score_mean', 'tick_kps_mean', 'tick_err_mean', 'typing_error_rate', 'chars_per_min']
    subj_vars = ['sam_arousal', 'sam_valence', 'raw_tlx', 'tlx_temporal', 'tlx_frustration']
    mat = np.zeros((len(telem_vars), len(subj_vars)))
    pmat = np.ones((len(telem_vars), len(subj_vars)))
    for i, tv in enumerate(telem_vars):
        for j, sv in enumerate(subj_vars):
            d = res['rq3_sensing']['within_participant_correlations'].get(tv, {}).get(sv, {})
            mat[i, j] = d.get('r', 0.0)
            pmat[i, j] = d.get('p', 1.0)
    im = ax3.imshow(mat, cmap='RdBu_r', vmin=-0.5, vmax=0.5, aspect='auto')
    for i in range(len(telem_vars)):
        for j in range(len(subj_vars)):
            star = '*' if pmat[i, j] < 0.05 else ''
            ax3.text(j, i, f'{mat[i, j]:+.2f}{star}', ha='center', va='center', fontsize=8,
                     color='white' if abs(mat[i, j]) > 0.3 else 'black')
    ax3.set_xticks(range(len(subj_vars)))
    ax3.set_xticklabels(['Arousal', 'Valence', 'Raw TLX', 'Temporal', 'Frustr.'], rotation=25, ha='right', fontsize=8)
    ax3.set_yticks(range(len(telem_vars)))
    ax3.set_yticklabels(['Tick Score', 'Tick KPS', 'Tick Err', 'Ans Err', 'Ans CPM'], fontsize=8)
    ax3.set_title('C. Within-Participant Correlations (* p<.05)')
    fig.colorbar(im, ax=ax3, fraction=0.046, pad=0.04)

    fig.suptitle('RQ3 Construct & Sensing Validity: StressEngine Floor Effect vs Answer-Box Typing Signals', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(FIG_DIR, 'fig5_sensing_and_state_validity.png'), dpi=300)
    plt.close(fig)

    # --- FIG 6: Agency, Friction & Pipeline ---
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(14.5, 4.8))
    ev_c = res['rq4_agency_pipeline']['event_counts']
    funnel_lbls = ['Proposals\n(C2)', 'Expired', 'Superseded', 'Accepted', 'Standard\nView', 'Counterfactual\n(C1)']
    funnel_vals = [ev_c.get('proposal', 0), ev_c.get('expired', 0), ev_c.get('superseded', 0),
                   ev_c.get('accept', 0), ev_c.get('standard_view', 0), ev_c.get('counterfactual', 0)]
    f_cols = ['#8B1A1F', '#999999', '#bbbbbb', '#2e7d32', '#1976d2', '#3b6e8c']
    bars = ax1.bar(range(len(funnel_lbls)), funnel_vals, color=f_cols)
    for b, v in zip(bars, funnel_vals):
        ax1.text(b.get_x() + b.get_width() / 2, v + 1, str(v), ha='center', va='bottom', fontsize=8.5, fontweight='bold')
    ax1.set_xticks(range(len(funnel_lbls)))
    ax1.set_xticklabels(funnel_lbls, fontsize=8)
    ax1.set_ylabel('Event Count')
    ax1.set_title('A. Mixed-Initiative Proposal Funnel (3.1% Accept)')

    f_kinds = ['hover_abandon', 'rage_click', 'source_open', 'scroll_thrash']
    x = np.arange(len(f_kinds))
    w = 0.25
    for idx, cond in enumerate(['control', 'intervention', 'yoked']):
        fr = res['rq4_agency_pipeline']['friction_per_task_by_condition'][cond]
        vals = [fr[fk]['per_task'] for fk in f_kinds]
        ax2.bar(x + (idx - 1) * w, vals, width=w, color=C_COL[cond], label=cond.title())
    ax2.set_xticks(x)
    ax2.set_xticklabels(['Hover\nAbandon', 'Rage\nClick', 'Source\nOpen', 'Scroll\nThrash'], fontsize=8)
    ax2.set_ylabel('Events per Task')
    ax2.set_title('B. Behavioral Friction & Engagement per Task')
    ax2.legend(frameon=False, fontsize=8)

    stages = ['Retrieval', 'Stage A\n(Facts)', 'Stage B\n(Layout)', 'Total\nPipeline']
    lat_means = [
        res['rq4_agency_pipeline']['ms_retrieval_mean'],
        res['rq4_agency_pipeline']['ms_stageA_mean'],
        res['rq4_agency_pipeline']['ms_stageB_mean'],
        res['rq4_agency_pipeline']['ms_total_mean'],
    ]
    bars3 = ax3.bar(stages, lat_means, color=['#5c80bc', '#4d8b75', '#d98a2b', '#2a1a1c'])
    for b, v in zip(bars3, lat_means):
        ax3.text(b.get_x() + b.get_width() / 2, v + 40, f'{v:.0f} ms', ha='center', va='bottom', fontsize=8.5)
    ax3.set_ylabel('Mean Latency (ms)')
    ax3.set_title('C. Search Pipeline Latency (100% Template Fallback)')

    fig.suptitle('RQ4 Agency, Friction & Pipeline Performance Across 242 Searches', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(FIG_DIR, 'fig6_agency_friction_pipeline.png'), dpi=300)
    plt.close(fig)


def main():
    print('Ingesting raw Dec 9 JSONL sessions...')
    dfs, tick_bundle = ingest_all()
    print(f"Loaded {len(dfs['participants'])} station folders, {len(dfs['sessions'])} sessions, "
          f"{len(dfs['tasks'])} tasks, {len(dfs['searches'])} searches, {len(tick_bundle['scores'])} ticks.")
    print('Computing statistical analyses...')
    res = compute_results(dfs, tick_bundle)
    print('Generating 6 figures...')
    make_figures(dfs, tick_bundle, res)
    print(f'Done! Outputs written to {OUT_DIR}')


if __name__ == '__main__':
    main()
