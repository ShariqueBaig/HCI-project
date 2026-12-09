"""Deep-Dive Forensic Analysis (Modules 1-4) for the 9 December 2026 Aura UI Study.

Reads raw SHA-256 verified `.jsonl` logs, `settings.json`, and cleaned tables
from `experiments/dec9_analysis/data/` to extract maximum behavioral, typing,
proposal-timing, baseline-normalized telemetry, offline `fitted` model replay,
webcam, SUS item-level, and per-participant insights.

Outputs:
  experiments/dec9_analysis/data/task_substages.csv
  experiments/dec9_analysis/data/answer_audit.csv
  experiments/dec9_analysis/data/proposal_autopsy.csv
  experiments/dec9_analysis/data/sus_items_decomposed.csv
  experiments/dec9_analysis/data/participant_profiles.csv
  experiments/dec9_analysis/deep_dive_results.json
  experiments/dec9_analysis/figures/fig7_substages_and_typing_forensics.png
  experiments/dec9_analysis/figures/fig8_proposal_timing_and_friction.png
  experiments/dec9_analysis/figures/fig9_baseline_telemetry_replay_camera.png
  experiments/dec9_analysis/figures/fig10_sus_items_and_participant_profiles.png

Run:
  python experiments/deep_dive_dec9.py
"""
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
import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from backend import research
from backend.stress_engine import DEFAULT_SETTINGS, StressEngine

EXP_ROOT = os.path.join(HERE, '9 december experiments')
OUT_DIR = os.path.join(HERE, 'dec9_analysis')
DATA_DIR = os.path.join(OUT_DIR, 'data')
FIG_DIR = os.path.join(OUT_DIR, 'figures')

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(FIG_DIR, exist_ok=True)

TASK_PROMPTS = {
    'how-does-caffeine-affect-sleep': 'find out how caffeine changes sleep',
    'solid-state-drive-vs-hard-disk-drive': 'decide which storage type suits a student laptop',
    'how-to-start-composting-at-home': 'list the steps to begin composting',
    'how-does-mri-imaging-work': 'how does mri produce images of the body',
    'heat-pump-vs-gas-furnace': 'decide between a heat pump and a gas furnace for home heating',
    'how-to-perform-cpr-adult': 'list the key steps to perform cpr on an adult',
    'how-does-insulin-regulate-blood-sugar': 'how does insulin regulate blood sugar in the body',
    'lithium-ion-vs-lfp-battery': 'compare nmc and lfp lithium-ion batteries for electric vehicles',
    'how-to-purify-water-emergency': 'list the steps to purify drinking water in an emergency',
    'how-does-gps-determine-location': 'how do gps satellites determine a receiver position',
    'lcd-vs-oled-display': 'decide between an lcd and an oled display for a laptop',
    'how-to-treat-minor-burn': 'list the first-aid steps to treat a minor burn',
}

SUS_QUESTIONS = [
    '1. Would use frequently (+)',
    '2. Unnecessarily complex (-)',
    '3. Easy to use (+)',
    '4. Need technical support (-)',
    '5. Well integrated (+)',
    '6. Too much inconsistency (-)',
    '7. Learn very quickly (+)',
    '8. Very cumbersome (-)',
    '9. Felt very confident (+)',
    '10. Needed to learn a lot (-)',
]


def sf(v):
    if v is None or v == '':
        return np.nan
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan


def paired_summary(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = ~(np.isnan(x) | np.isnan(y))
    x, y = x[ok], y[ok]
    n = len(x)
    if n < 2:
        return {'n': int(n)}
    d = x - y
    md = float(np.mean(d))
    sd = float(np.std(d, ddof=1))
    dz = md / sd if sd > 1e-12 else 0.0
    t_stat, t_p = stats.ttest_rel(x, y)
    try:
        w_p = float(stats.wilcoxon(d, zero_method='wilcox')[1]) if (n >= 3 and np.any(d != 0)) else np.nan
    except Exception:
        w_p = np.nan
    return {
        'n': int(n),
        'mean_x': round(float(np.mean(x)), 4),
        'mean_y': round(float(np.mean(y)), 4),
        'mean_diff': round(md, 4),
        't_p': round(float(t_p), 5),
        'wilcoxon_p': round(w_p, 5) if not np.isnan(w_p) else None,
        'cohens_dz': round(float(dz), 4),
    }


def auc_binary(labels, scores):
    labels = np.asarray(labels, dtype=int)
    scores = np.asarray(scores, dtype=float)
    ok = ~np.isnan(scores)
    labels, scores = labels[ok], scores[ok]
    pos, neg = scores[labels == 1], scores[labels == 0]
    if len(pos) == 0 or len(neg) == 0:
        return np.nan
    better = (pos[:, None] > neg[None, :]).sum()
    ties = (pos[:, None] == neg[None, :]).sum()
    return float((better + 0.5 * ties) / (len(pos) * len(neg)))


def run_all():
    tasks_df = pd.read_csv(os.path.join(DATA_DIR, 'tasks.csv'))
    sess_df = pd.read_csv(os.path.join(DATA_DIR, 'sessions.csv'))
    part_df = pd.read_csv(os.path.join(DATA_DIR, 'participants.csv'))
    searches_df = pd.read_csv(os.path.join(DATA_DIR, 'searches.csv'))
    ev_df = pd.read_csv(os.path.join(DATA_DIR, 'search_events.csv'))
    sus_df = pd.read_csv(os.path.join(DATA_DIR, 'surveys_sus.csv'))

    # Map (participant_id, session_id) -> raw jsonl records & settings
    raw_sessions = {}
    settings_by_pid = {}
    for folder in sorted(os.listdir(EXP_ROOT)):
        pdir = os.path.join(EXP_ROOT, folder)
        if not os.path.isdir(pdir):
            continue
        pid = folder.replace('AuraUI_', '')
        sp = os.path.join(pdir, 'settings.json')
        settings_by_pid[pid] = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}
        for jf in sorted(glob.glob(os.path.join(pdir, 'data', 'sessions', '*', '*.jsonl'))):
            d = research._read_session_full(jf)
            sid = d['header'].get('session_id') or os.path.basename(jf)[:-6]
            raw_sessions[(pid, sid)] = d

    # =========================================================================
    # MODULE 1 & 3: Task Sub-Stages, True Typing/Paste, Baseline Telemetry,
    #               Offline Fitted StressEngine Replay & Camera Alignment
    # =========================================================================
    substage_rows = []
    answer_audit_rows = []
    tick_replay_pairs = []  # (pressure, formula_score, fitted_score, participant_id)
    ambient_sess_rows = []
    cam_task_rows = []

    # Pre-replay each valid session once for speed & state continuity
    valid_sess_keys = set(zip(sess_df[sess_df['has_tasks']]['participant_id'],
                              sess_df[sess_df['has_tasks']]['session_id']))
    replayed_by_sess = {}
    for (pid, sid) in sorted(valid_sess_keys):
        d = raw_sessions[(pid, sid)]
        ticks = d['tick']
        st_cfg = settings_by_pid.get(pid, {})
        eng_cfg = dict(DEFAULT_SETTINGS)
        eng_cfg['model_mode'] = 'fitted'
        for bk in ('baseline_cov', 'baseline_err', 'baseline_kps', 'baseline_dwell', 'screen_diag_px'):
            if st_cfg.get(bk):
                eng_cfg[bk] = float(st_cfg[bk])
        engine = StressEngine(eng_cfg)

        sess_fitted = []
        sess_formula = []
        sess_bright = []
        hdr_pres = d['header'].get('pressure')
        hdr_cond = d['header'].get('condition')
        hdr_amb = d['header'].get('ambient_enabled')
        for tk in ticks:
            feat = tk.get('feat') or {}
            f_score = sf(tk.get('score'))
            br = sf((tk.get('int') or {}).get('brightness'))
            sess_bright.append(br)
            # Replay through fitted engine
            engine.update({
                'keys_per_second': float(feat.get('keys_per_second') or 0.0),
                'mouse_distance': float(feat.get('mouse_distance') or 0.0),
                'mouse_clicks': float(feat.get('mouse_clicks') or 0.0),
                'mean_dwell': float(feat.get('mean_dwell') or 0.0),
                'error_rate': float(feat.get('error_rate') or 0.0),
                'flight_count': float(feat.get('flight_count') or 0.0),
                'mean_flight': float(feat.get('mean_flight') or 0.0),
                'std_flight': float(feat.get('std_flight') or 0.0),
            })
            fit_sc = float(engine.score)
            fit_tr = int(engine.tier)
            sess_fitted.append((sf(tk.get('t')), fit_sc, fit_tr, f_score, int(tk.get('tier', 0)), feat))
            sess_formula.append(f_score)
            tick_replay_pairs.append((hdr_pres, f_score, fit_sc, int(tk.get('tier', 0)), fit_tr))
        replayed_by_sess[(pid, sid)] = sess_fitted

        br_arr = np.asarray([b for b in sess_bright if not np.isnan(b)])
        if len(br_arr):
            ambient_sess_rows.append({
                'participant_id': pid,
                'session_id': sid,
                'condition': hdr_cond,
                'pressure': hdr_pres,
                'ambient_enabled': hdr_amb,
                'n_ticks': len(br_arr),
                'bright_min': float(np.min(br_arr)),
                'bright_max': float(np.max(br_arr)),
                'pct_dimmed_below_80': round(100.0 * float(np.mean(br_arr < 80)), 2),
                'pct_dimmed_below_70': round(100.0 * float(np.mean(br_arr < 70)), 2),
            })

    # Process each task row
    for _, trow in tasks_df.iterrows():
        pid = trow['participant_id']
        sid = trow['session_id']
        tid = trow['task_id']
        t_start = sf(trow['t_start'])
        t_end = sf(trow['t_end'])
        t_surv = sf(trow['t_survey'])

        d = raw_sessions.get((pid, sid), {})
        searches = d.get('search', [])
        typings = d.get('typing', [])
        cams = d.get('camera', [])
        st_cfg = settings_by_pid.get(pid, {})
        is_cal = st_cfg.get('is_calibrated', 0) == 1
        diag_px = float(st_cfg.get('screen_diag_px') or 2203.0)

        # Matching searches for this task
        w_sr = [s for s in searches if s.get('task_id') == tid]
        if not w_sr and not np.isnan(t_start) and not np.isnan(t_end):
            w_sr = [s for s in searches if t_start - 1.0 <= sf(s.get('t')) <= t_end + 1.0]
        t_first_search = min([sf(s.get('t')) for s in w_sr]) if w_sr else np.nan

        # Matching typing windows for this task (answer box lives inside post-task modal [t_end, t_survey])
        w_typ = [tp for tp in typings if tp.get('task_id') == tid]
        if not w_typ and not np.isnan(t_start) and not np.isnan(t_surv):
            w_typ = [tp for tp in typings if t_start <= sf(tp.get('t')) <= t_surv + 1.0]
        w_typ = sorted(w_typ, key=lambda x: sf(x.get('t')))

        if w_typ:
            t_first_typ = sf(w_typ[0].get('t'))
            t_last_typ = sf(w_typ[-1].get('t'))
            true_writing_s = max(1.0, t_last_typ - t_first_typ)
            cf_seq = [float(tp.get('chars_final') or 0.0) for tp in w_typ]
            ky_seq = [float(tp.get('keys') or 0.0) for tp in w_typ]
            bs_seq = [float(tp.get('backspaces') or 0.0) for tp in w_typ]
            dl_seq = [float(tp.get('deletes') or 0.0) for tp in w_typ]
            final_chars = cf_seq[-1]
            max_chars = max(cf_seq)
            revision_drop = max(0.0, max_chars - final_chars)
            true_cpm = (final_chars / true_writing_s) * 60.0
            words = float(trow['answer_words'] or 0)
            true_wpm = (words / true_writing_s) * 60.0

            # Paste detection: single 1Hz jump >= 15 chars with <= 3 keys
            paste_detected = False
            max_step_jump = cf_seq[0] if (cf_seq[0] >= 15 and ky_seq[0] <= 3) else 0.0
            if max_step_jump >= 15:
                paste_detected = True
            for i in range(1, len(cf_seq)):
                dc = cf_seq[i] - cf_seq[i - 1]
                dk = ky_seq[i] - ky_seq[i - 1]
                if dc > max_step_jump:
                    max_step_jump = dc
                if dc >= 15 and dk <= 3:
                    paste_detected = True
            total_corr = bs_seq[-1] + dl_seq[-1]
            corr_per_100 = (total_corr / max(1.0, final_chars)) * 100.0
        else:
            t_first_typ = t_last_typ = true_writing_s = true_cpm = true_wpm = np.nan
            revision_drop = max_step_jump = corr_per_100 = np.nan
            paste_detected = False

        # Sub-stage durations:
        #   query_phase_s   = t_first_search - t_start
        #   reading_phase_s = t_end - t_first_search  (reading results before clicking I'm done)
        #   writing_phase_s = t_last_typing - t_first_typing (typing answer in modal)
        #   survey_phase_s  = t_survey - t_last_typing (completing TLX/SAM sliders after typing)
        q_phase = max(0.0, t_first_search - t_start) if (not np.isnan(t_first_search) and not np.isnan(t_start)) else np.nan
        r_phase = max(0.0, t_end - t_first_search) if (not np.isnan(t_end) and not np.isnan(t_first_search)) else np.nan
        w_phase = true_writing_s if not np.isnan(true_writing_s) else np.nan
        s_phase = max(0.0, t_surv - t_last_typ) if (not np.isnan(t_surv) and not np.isnan(t_last_typ)) else (
            max(0.0, t_surv - t_end) if (not np.isnan(t_surv) and not np.isnan(t_end)) else np.nan)

        # Personalized baseline-normalized telemetry & fitted replay for this task window [t_start, t_end]
        sess_rep = replayed_by_sess.get((pid, sid), [])
        lo_t = t_start if not np.isnan(t_start) else 0.0
        hi_t = t_end if not np.isnan(t_end) else t_surv
        w_rep = [x for x in sess_rep if lo_t <= x[0] <= hi_t]

        if w_rep:
            fit_scores = [x[1] for x in w_rep]
            fit_tiers = [x[2] for x in w_rep]
            fitted_mean = float(np.mean(fit_scores))
            fitted_peak = float(np.max(fit_scores))
            fitted_pct_elev = 100.0 * sum(1 for t in fit_tiers if t == 2) / len(fit_tiers)

            feats = [x[5] for x in w_rep]
            kps_all = [float(f.get('keys_per_second') or 0.0) for f in feats]
            kps_act = [float(f.get('keys_per_second')) for f in feats if (f.get('keys_per_second') or 0.0) > 0.05]
            err_act = [float(f.get('error_rate')) for f in feats if (f.get('keys_per_second') or 0.0) > 0.05]
            dwl_act = [float(f.get('mean_dwell')) for f in feats if (f.get('mean_dwell') or 0.0) > 0.005]
            cov_act = [float(f.get('std_flight')) / float(f.get('mean_flight'))
                       for f in feats if (f.get('mean_flight') or 0.0) > 0.01 and (f.get('flight_count') or 0.0) >= 3]
            mdist_norm = [float(f.get('mouse_distance') or 0.0) / diag_px for f in feats]
            mclk = [float(f.get('mouse_clicks') or 0.0) for f in feats]

            mouse_active_frac = 100.0 * sum(1 for md in mdist_norm if md > 0) / len(mdist_norm)
            idle_frac = 100.0 * sum(1 for f in feats if (f.get('keys_per_second') or 0) == 0 and (f.get('mouse_distance') or 0) == 0) / len(feats)
            mouse_norm_mean = float(np.mean(mdist_norm))
            mouse_norm_p90 = float(np.percentile(mdist_norm, 90))
            click_sum = float(np.sum(mclk))

            delta_kps = (float(np.mean(kps_act)) - float(st_cfg.get('baseline_kps') or 0.0)) if (is_cal and kps_act) else np.nan
            delta_cov = (float(np.mean(cov_act)) - float(st_cfg.get('baseline_cov') or 0.0)) if (is_cal and cov_act) else np.nan
            delta_err = (float(np.mean(err_act)) - float(st_cfg.get('baseline_err') or 0.0)) if (is_cal and err_act) else np.nan
            delta_dwell = (float(np.mean(dwl_act)) - float(st_cfg.get('baseline_dwell') or 0.0)) if (is_cal and dwl_act) else np.nan
            raw_cov_mean = float(np.mean(cov_act)) if cov_act else np.nan
        else:
            fitted_mean = fitted_peak = fitted_pct_elev = np.nan
            mouse_active_frac = idle_frac = mouse_norm_mean = mouse_norm_p90 = click_sum = np.nan
            delta_kps = delta_cov = delta_err = delta_dwell = raw_cov_mean = np.nan

        # Camera alignment for P01/P04
        w_cam = [c for c in cams if c.get('face') and lo_t <= sf(c.get('t')) <= hi_t]
        if w_cam:
            cam_task_rows.append({
                'participant_id': pid,
                'session_id': sid,
                'condition': trow['condition'],
                'pressure': trow['pressure'],
                'task_id': tid,
                'n_cam': len(w_cam),
                'cam_valence': float(np.mean([sf(c.get('valence')) for c in w_cam])),
                'cam_arousal': float(np.mean([sf(c.get('arousal')) for c in w_cam])),
                'cam_attention': float(np.mean([sf(c.get('attention')) for c in w_cam])),
                'cam_cog_load': float(np.mean([sf(c.get('cognitive_load')) for c in w_cam])),
                'raw_tlx': sf(trow['raw_tlx']),
                'sam_arousal': sf(trow['sam_arousal']),
                'sam_valence': sf(trow['sam_valence']),
            })

        substage_rows.append({
            'participant_id': pid,
            'session_id': sid,
            'effective_block_order': trow['effective_block_order'],
            'condition': trow['condition'],
            'pressure': trow['pressure'],
            'task_id': tid,
            'task_type': trow['task_type'],
            'duration_s': sf(trow['duration_s']),
            'query_phase_s': round(q_phase, 2) if not np.isnan(q_phase) else np.nan,
            'reading_phase_s': round(r_phase, 2) if not np.isnan(r_phase) else np.nan,
            'writing_phase_s': round(w_phase, 2) if not np.isnan(w_phase) else np.nan,
            'survey_phase_s': round(s_phase, 2) if not np.isnan(s_phase) else np.nan,
            'logged_cpm': sf(trow['chars_per_min']),
            'true_cpm': round(true_cpm, 1) if not np.isnan(true_cpm) else np.nan,
            'true_wpm': round(true_wpm, 1) if not np.isnan(true_wpm) else np.nan,
            'paste_detected': bool(paste_detected),
            'max_step_jump': round(max_step_jump, 1) if not np.isnan(max_step_jump) else np.nan,
            'revision_drop': round(revision_drop, 1) if not np.isnan(revision_drop) else np.nan,
            'corr_per_100_chars': round(corr_per_100, 1) if not np.isnan(corr_per_100) else np.nan,
            'answer_words': trow['answer_words'],
            'rubric_proxy_score': sf(trow['rubric_proxy_score']),
            'raw_tlx': sf(trow['raw_tlx']),
            'tlx_temporal': sf(trow['tlx_temporal']),
            'tlx_frustration': sf(trow['tlx_frustration']),
            'sam_arousal': sf(trow['sam_arousal']),
            'sam_valence': sf(trow['sam_valence']),
            'formula_score_mean': sf(trow['tick_score_mean']),
            'fitted_score_mean': round(fitted_mean, 3) if not np.isnan(fitted_mean) else np.nan,
            'fitted_score_peak': round(fitted_peak, 3) if not np.isnan(fitted_peak) else np.nan,
            'fitted_pct_elev': round(fitted_pct_elev, 2) if not np.isnan(fitted_pct_elev) else np.nan,
            'raw_cov_mean': round(raw_cov_mean, 4) if not np.isnan(raw_cov_mean) else np.nan,
            'delta_kps': round(delta_kps, 4) if not np.isnan(delta_kps) else np.nan,
            'delta_cov': round(delta_cov, 4) if not np.isnan(delta_cov) else np.nan,
            'delta_err': round(delta_err, 4) if not np.isnan(delta_err) else np.nan,
            'delta_dwell': round(delta_dwell, 4) if not np.isnan(delta_dwell) else np.nan,
            'mouse_active_frac': round(mouse_active_frac, 2) if not np.isnan(mouse_active_frac) else np.nan,
            'idle_frac': round(idle_frac, 2) if not np.isnan(idle_frac) else np.nan,
            'mouse_norm_mean': round(mouse_norm_mean, 5) if not np.isnan(mouse_norm_mean) else np.nan,
            'mouse_norm_p90': round(mouse_norm_p90, 5) if not np.isnan(mouse_norm_p90) else np.nan,
            'click_sum': click_sum,
        })

        atext = str(trow['answer_text'] or '').strip()
        q_flag = 'ok'
        if trow['answer_words'] < 5:
            q_flag = 'minimal_<5_words'
        elif paste_detected:
            q_flag = 'pasted_answer'
        answer_audit_rows.append({
            'participant_id': pid,
            'condition': trow['condition'],
            'pressure': trow['pressure'],
            'task_id': tid,
            'task_type': trow['task_type'],
            'duration_s': sf(trow['duration_s']),
            'answer_words': trow['answer_words'],
            'true_wpm': round(true_wpm, 1) if not np.isnan(true_wpm) else np.nan,
            'paste_detected': bool(paste_detected),
            'rubric_proxy_score': sf(trow['rubric_proxy_score']),
            'quality_flag': q_flag,
            'answer_text': atext,
        })

    sub_df = pd.DataFrame(substage_rows)
    sub_df.to_csv(os.path.join(DATA_DIR, 'task_substages.csv'), index=False)
    aa_df = pd.DataFrame(answer_audit_rows)
    aa_df.to_csv(os.path.join(DATA_DIR, 'answer_audit.csv'), index=False)

    # Query analysis on searches.csv
    q_prompts_copy = 0
    q_words = []
    for _, sr in searches_df.iterrows():
        tid = sr.get('task_id')
        # read raw query from raw_sessions
        d = raw_sessions.get((sr['participant_id'], sr['session_id']), {})
        match = [x for x in d.get('search', []) if x.get('search_id') == sr.get('search_id')]
        qtxt = (match[0].get('query') or '') if match else ''
        qw = re.findall(r'\b\w+\b', qtxt.lower())
        q_words.append(len(qw))
        ptxt = TASK_PROMPTS.get(tid, '')
        if ptxt and (qtxt.lower().strip() in ptxt or ptxt in qtxt.lower().strip() or len(set(qw) & set(ptxt.split())) >= max(3, len(ptxt.split()) - 1)):
            q_prompts_copy += 1

    # =========================================================================
    # MODULE 2: Proposal Timing, Trigger Reasons & Friction Autopsy
    # =========================================================================
    prop_rows = []
    for (pid, sid), d in sorted(raw_sessions.items()):
        sr_map = {s.get('search_id'): s for s in d.get('search', [])}
        typings = sorted(d.get('typing', []), key=lambda x: sf(x.get('t')))
        ends = [e for e in d.get('task', []) if e.get('event') == 'end']
        starts = [e for e in d.get('task', []) if e.get('event') == 'start']
        hdr = d.get('header', {})
        for ev in d.get('search_event', []):
            kind = ev.get('kind')
            if kind not in ('proposal', 'counterfactual', 'accept', 'dismiss', 'expired', 'superseded', 'standard_view', 'adapted_view'):
                continue
            t_ev = sf(ev.get('t'))
            sr = sr_map.get(ev.get('search_id'), {})
            t_sr = sf(sr.get('t'))
            tid = sr.get('task_id')
            delay_s = t_ev - t_sr if (not np.isnan(t_ev) and not np.isnan(t_sr)) else np.nan
            # Find typing start and task end for this task
            t_typ = [sf(tp.get('t')) for tp in typings if tp.get('task_id') == tid]
            t_first_typ = min(t_typ) if t_typ else np.nan
            t_task_ends = [sf(e.get('t')) for e in ends if e.get('task_id') == tid and sf(e.get('t')) >= (t_sr if not np.isnan(t_sr) else 0)]
            t_task_end = min(t_task_ends) if t_task_ends else np.nan

            if kind in ('proposal', 'counterfactual'):
                if not np.isnan(t_task_end) and t_ev > t_task_end:
                    phase = 'after_task_end'
                elif not np.isnan(t_first_typ) and t_ev >= t_first_typ:
                    phase = 'during_writing'
                else:
                    phase = 'during_reading'
            else:
                phase = None

            prop_rows.append({
                'participant_id': pid,
                'session_id': sid,
                'condition': hdr.get('condition'),
                'pressure': hdr.get('pressure'),
                'kind': kind,
                'search_id': ev.get('search_id'),
                'task_id': tid,
                't_event': t_ev,
                't_search': t_sr,
                'delay_after_search_s': round(delay_s, 2) if not np.isnan(delay_s) else np.nan,
                'timing_phase': phase,
                'from_state': ev.get('from'),
                'target_state': ev.get('target'),
                'latency_s': sf(ev.get('latency_s')),
                'reason': ev.get('reason'),
            })
    prop_df = pd.DataFrame(prop_rows)
    prop_df.to_csv(os.path.join(DATA_DIR, 'proposal_autopsy.csv'), index=False)

    # =========================================================================
    # MODULE 4: SUS 10-Item Decomposition & Participant Profiles
    # =========================================================================
    sus_item_rows = []
    for (pid, sid), d in sorted(raw_sessions.items()):
        hdr = d.get('header', {})
        for s in d.get('survey', []):
            if s.get('kind') != 'sus':
                continue
            items = (s.get('answers') or {}).get('sus_items') or []
            if len(items) != 10:
                continue
            # Brooke 1996: odd items (idx 0,2,4,6,8) -> x-1; even items (idx 1,3,5,7,9) -> 5-x
            contribs = [(items[i] - 1.0) if i % 2 == 0 else (5.0 - items[i]) for i in range(10)]
            usability = sum(contribs[i] for i in (0, 1, 2, 4, 5, 6, 7, 8)) * (100.0 / 32.0)
            learnability = (contribs[3] + contribs[9]) * (100.0 / 8.0)
            row = {
                'participant_id': pid,
                'session_id': sid,
                'condition': hdr.get('condition'),
                'pressure': hdr.get('pressure'),
                'sus_total': round(sum(contribs) * 2.5, 2),
                'sus_usability': round(usability, 2),
                'sus_learnability': round(learnability, 2),
            }
            for i in range(10):
                row[f'item_{i+1}_raw'] = float(items[i])
                row[f'item_{i+1}_contrib'] = float(contribs[i])
            sus_item_rows.append(row)
    sus_dec_df = pd.DataFrame(sus_item_rows)
    sus_dec_df.to_csv(os.path.join(DATA_DIR, 'sus_items_decomposed.csv'), index=False)

    # Participant profiles
    prof_rows = []
    valid_s = sess_df[sess_df['has_tasks']].copy()
    for _, prow in part_df.iterrows():
        pid = prow['participant_id']
        ps = valid_s[valid_s['participant_id'] == pid].sort_values('effective_block_order')
        pt = sub_df[sub_df['participant_id'] == pid]
        psus = sus_dec_df[sus_dec_df['participant_id'] == pid]
        pev = ev_df[ev_df['participant_id'] == pid]

        seq_str = ' -> '.join(f"{r['condition'][:2].upper()}/{r['pressure'][:1].upper()}" for _, r in ps.iterrows())
        first_c = ps.iloc[0]['condition'] if len(ps) else None
        if first_c == 'control':
            og = 'C1-first'
        elif first_c == 'yoked':
            og = 'C3-first'
        elif len(ps) >= 3 and ps.iloc[0]['condition'] == 'intervention' and ps.iloc[1]['condition'] == 'control':
            og = 'Alternating'
        elif first_c == 'intervention':
            og = 'C2-first'
        else:
            og = 'Unused'

        sus_c1 = psus[psus['condition'] == 'control']['sus_total'].mean()
        sus_c2 = psus[psus['condition'] == 'intervention']['sus_total'].mean()
        sus_c3 = psus[psus['condition'] == 'yoked']['sus_total'].mean()
        tlx_c1 = pt[pt['condition'] == 'control']['raw_tlx'].mean()
        tlx_c2 = pt[pt['condition'] == 'intervention']['raw_tlx'].mean()
        ctrl_c1 = tasks_df[(tasks_df['participant_id'] == pid) & (tasks_df['condition'] == 'control')]['control'].mean()
        ctrl_c2 = tasks_df[(tasks_df['participant_id'] == pid) & (tasks_df['condition'] == 'intervention')]['control'].mean()

        prof_rows.append({
            'participant_id': pid,
            'order_group': og,
            'block_sequence': seq_str,
            'n_blocks': int(len(ps)),
            'n_tasks': int(len(pt)),
            'is_calibrated': prow['is_calibrated'],
            'baseline_kps': prow['baseline_kps'],
            'true_wpm_mean': round(float(pt['true_wpm'].mean()), 1) if len(pt) else np.nan,
            'paste_tasks': int(pt['paste_detected'].sum()) if len(pt) else 0,
            'mean_duration_s': round(float(pt['duration_s'].mean()), 1) if len(pt) else np.nan,
            'mean_raw_tlx': round(float(pt['raw_tlx'].mean()), 1) if len(pt) else np.nan,
            'mean_rubric_proxy': round(float(pt['rubric_proxy_score'].mean()), 2) if len(pt) else np.nan,
            'sus_c1': round(float(sus_c1), 1) if not np.isnan(sus_c1) else np.nan,
            'sus_c2': round(float(sus_c2), 1) if not np.isnan(sus_c2) else np.nan,
            'sus_c3': round(float(sus_c3), 1) if not np.isnan(sus_c3) else np.nan,
            'delta_sus_c2_c1': round(float(sus_c2 - sus_c1), 1) if (not np.isnan(sus_c1) and not np.isnan(sus_c2)) else np.nan,
            'delta_tlx_c2_c1': round(float(tlx_c2 - tlx_c1), 1) if (not np.isnan(tlx_c1) and not np.isnan(tlx_c2)) else np.nan,
            'delta_ctrl_c2_c1': round(float(ctrl_c2 - ctrl_c1), 2) if (not np.isnan(ctrl_c1) and not np.isnan(ctrl_c2)) else np.nan,
            'n_proposals': int((pev['kind'] == 'proposal').sum()),
            'n_accepts': int((pev['kind'] == 'accept').sum()),
            'n_rage_clicks': int((pev['kind'] == 'rage_click').sum()),
            'n_source_opens': int((pev['kind'] == 'source_open').sum()),
        })
    prof_df = pd.DataFrame(prof_rows)
    prof_df.to_csv(os.path.join(DATA_DIR, 'participant_profiles.csv'), index=False)

    # =========================================================================
    # AGGREGATE RESULTS JSON
    # =========================================================================
    res = {}

    # Module 1 stats
    stage_cols = ['query_phase_s', 'reading_phase_s', 'writing_phase_s', 'survey_phase_s']
    stage_by_pres = {}
    p_st = sub_df.groupby(['participant_id', 'pressure'])[stage_cols].mean().unstack('pressure')
    for sc in stage_cols:
        if 'pressure' in p_st[sc].columns and 'calm' in p_st[sc].columns:
            stage_by_pres[sc] = paired_summary(p_st[sc]['pressure'], p_st[sc]['calm'])

    stage_by_cond = {}
    for c, grp in sub_df.groupby('condition'):
        stage_by_cond[c] = {sc: round(float(grp[sc].mean()), 2) for sc in stage_cols}

    topic_stats = []
    for tid, grp in sub_df.groupby('task_id'):
        topic_stats.append({
            'task_id': tid,
            'task_type': grp['task_type'].iloc[0],
            'n': int(len(grp)),
            'duration_mean': round(float(grp['duration_s'].mean()), 1),
            'reading_mean': round(float(grp['reading_phase_s'].mean()), 1),
            'writing_mean': round(float(grp['writing_phase_s'].mean()), 1),
            'raw_tlx_mean': round(float(grp['raw_tlx'].mean()), 1),
            'words_mean': round(float(grp['answer_words'].mean()), 1),
            'rubric_mean': round(float(grp['rubric_proxy_score'].mean()), 2),
            'paste_pct': round(100.0 * float(grp['paste_detected'].mean()), 1),
        })
    topic_stats.sort(key=lambda x: x['duration_mean'], reverse=True)

    res['module1_substages_typing'] = {
        'substage_means_overall': {sc: round(float(sub_df[sc].mean()), 2) for sc in stage_cols},
        'substage_medians_overall': {sc: round(float(sub_df[sc].median()), 2) for sc in stage_cols},
        'substage_paired_pressure_vs_calm': stage_by_pres,
        'substage_means_by_condition': stage_by_cond,
        'logged_cpm_median': round(float(sub_df['logged_cpm'].median()), 1),
        'logged_cpm_p95': round(float(sub_df['logged_cpm'].quantile(0.95)), 1),
        'true_cpm_median': round(float(sub_df['true_cpm'].median()), 1),
        'true_cpm_mean': round(float(sub_df['true_cpm'].mean()), 1),
        'true_wpm_median': round(float(sub_df['true_wpm'].median()), 1),
        'true_wpm_mean': round(float(sub_df['true_wpm'].mean()), 1),
        'paste_tasks_count': int(sub_df['paste_detected'].sum()),
        'paste_tasks_pct': round(100.0 * float(sub_df['paste_detected'].mean()), 2),
        'paste_by_condition': {c: round(100.0 * float(g['paste_detected'].mean()), 2) for c, g in sub_df.groupby('condition')},
        'minimal_answers_lt5w': int((aa_df['answer_words'] < 5).sum()),
        'query_words_mean': round(float(np.mean(q_words)), 2),
        'query_near_prompt_copy_pct': round(100.0 * q_prompts_copy / max(1, len(searches_df)), 1),
        'topic_ranking': topic_stats,
    }

    # Module 2 stats
    only_props = prop_df[prop_df['kind'] == 'proposal']
    only_cf = prop_df[prop_df['kind'] == 'counterfactual']
    amb_df = pd.DataFrame(ambient_sess_rows)
    res['module2_proposals_friction'] = {
        'n_proposals': int(len(only_props)),
        'proposal_delay_mean_s': round(float(only_props['delay_after_search_s'].mean()), 2),
        'proposal_delay_median_s': round(float(only_props['delay_after_search_s'].median()), 2),
        'proposal_timing_phases': only_props['timing_phase'].value_counts().to_dict(),
        'proposal_reasons': only_props['reason'].value_counts().to_dict(),
        'proposal_targets': only_props['target_state'].value_counts().to_dict(),
        'counterfactual_timing_phases': only_cf['timing_phase'].value_counts().to_dict(),
        'counterfactual_reasons': only_cf['reason'].value_counts().to_dict(),
        'accepted_events': prop_df[prop_df['kind'] == 'accept'][['participant_id', 'condition', 'pressure', 'task_id', 'delay_after_search_s', 'latency_s', 'target_state']].to_dict('records'),
        'standard_view_events': prop_df[prop_df['kind'] == 'standard_view'][['participant_id', 'condition', 'pressure', 'task_id', 'delay_after_search_s']].to_dict('records'),
        'top_source_open_participants': ev_df[ev_df['kind'] == 'source_open']['participant_id'].value_counts().to_dict(),
        'top_rage_click_participants': ev_df[ev_df['kind'] == 'rage_click']['participant_id'].value_counts().to_dict(),
        'top_hover_abandon_participants': ev_df[ev_df['kind'] == 'hover_abandon']['participant_id'].value_counts().head(8).to_dict(),
        'ambient_sessions_dimmed_count': int((amb_df['pct_dimmed_below_80'] > 0).sum()) if len(amb_df) else 0,
        'ambient_pct_time_dimmed_mean': round(float(amb_df['pct_dimmed_below_80'].mean()), 2) if len(amb_df) else 0.0,
        'ambient_by_condition': {c: round(float(g['pct_dimmed_below_80'].mean()), 2) for c, g in amb_df.groupby('condition')} if len(amb_df) else {},
    }

    # Module 3 stats
    rep_arr = np.asarray([x[2] for x in tick_replay_pairs], dtype=float)
    frm_arr = np.asarray([x[1] for x in tick_replay_pairs], dtype=float)
    rep_tr = np.asarray([x[4] for x in tick_replay_pairs], dtype=int)
    prs_arr = np.asarray([1 if x[0] == 'pressure' else 0 for x in tick_replay_pairs], dtype=int)

    # Personalized & replayed task-level correlations (within-participant demeaned)
    cand_telem = ['formula_score_mean', 'fitted_score_mean', 'fitted_score_peak',
                  'raw_cov_mean', 'delta_kps', 'delta_cov', 'delta_err', 'delta_dwell',
                  'mouse_active_frac', 'idle_frac', 'mouse_norm_mean', 'click_sum']
    subj_targets = ['raw_tlx', 'tlx_temporal', 'tlx_frustration', 'sam_arousal', 'sam_valence']
    dm = sub_df.copy()
    for col in cand_telem + subj_targets:
        dm[f'{col}_dm'] = dm[col] - dm.groupby('participant_id')[col].transform('mean')
    rm_corr_m3 = {}
    for tv in cand_telem:
        rm_corr_m3[tv] = {}
        for sv in subj_targets:
            pair = dm[[f'{tv}_dm', f'{sv}_dm']].dropna()
            if len(pair) >= 15 and pair[f'{tv}_dm'].std() > 1e-12:
                r, p = stats.pearsonr(pair[f'{tv}_dm'], pair[f'{sv}_dm'])
                rm_corr_m3[tv][sv] = {'r': round(float(r), 4), 'p': round(float(p), 5), 'n': int(len(pair))}

    # Paired Pressure vs Calm on personalized & fitted features
    p_m3 = sub_df.groupby(['participant_id', 'pressure'])[cand_telem].mean().unstack('pressure')
    m3_pres_paired = {}
    for tv in cand_telem:
        if 'pressure' in p_m3[tv].columns and 'calm' in p_m3[tv].columns:
            m3_pres_paired[tv] = paired_summary(p_m3[tv]['pressure'], p_m3[tv]['calm'])

    # Webcam task-level correlations
    cam_df = pd.DataFrame(cam_task_rows)
    cam_corrs = {}
    if len(cam_df) >= 5:
        for cf in ['cam_valence', 'cam_arousal', 'cam_attention', 'cam_cog_load']:
            cam_corrs[cf] = {}
            for sf_col in ['raw_tlx', 'sam_arousal', 'sam_valence']:
                r, p = stats.pearsonr(cam_df[cf], cam_df[sf_col])
                cam_corrs[cf][sf_col] = {'r': round(float(r), 3), 'p': round(float(p), 4), 'n': int(len(cam_df))}

    res['module3_telemetry_replay_camera'] = {
        'ticks_replayed': int(len(rep_arr)),
        'formula_tick_mean': round(float(np.mean(frm_arr)), 3),
        'formula_tick_auc_pressure': round(auc_binary(prs_arr, frm_arr), 4),
        'fitted_tick_mean': round(float(np.mean(rep_arr)), 3),
        'fitted_tick_median': round(float(np.median(rep_arr)), 3),
        'fitted_tick_p90': round(float(np.percentile(rep_arr, 90)), 3),
        'fitted_pct_zero': round(100.0 * float(np.mean(rep_arr == 0)), 2),
        'fitted_pct_calm': round(100.0 * float(np.mean(rep_tr == 0)), 2),
        'fitted_pct_mild': round(100.0 * float(np.mean(rep_tr == 1)), 2),
        'fitted_pct_elevated': round(100.0 * float(np.mean(rep_tr == 2)), 2),
        'fitted_tick_auc_pressure': round(auc_binary(prs_arr, rep_arr), 4),
        'paired_pressure_vs_calm_features': m3_pres_paired,
        'within_participant_correlations': rm_corr_m3,
        'camera_tasks_n': int(len(cam_df)),
        'camera_task_correlations': cam_corrs,
        'camera_by_participant': cam_df.groupby('participant_id')[['cam_valence', 'cam_arousal', 'cam_attention', 'cam_cog_load']].mean().round(3).to_dict('index') if len(cam_df) else {},
    }

    # Module 4 stats
    sus_p_cond = sus_dec_df.groupby(['participant_id', 'condition'])[['sus_total', 'sus_usability', 'sus_learnability'] + [f'item_{i}_contrib' for i in range(1, 11)]].mean().unstack('condition')
    sus_paired_items = {}
    for col in ['sus_total', 'sus_usability', 'sus_learnability'] + [f'item_{i}_contrib' for i in range(1, 11)]:
        if 'intervention' in sus_p_cond[col].columns and 'control' in sus_p_cond[col].columns:
            sus_paired_items[col] = paired_summary(sus_p_cond[col]['intervention'], sus_p_cond[col]['control'])

    order_group_summary = {}
    for og, grp in prof_df[prof_df['n_blocks'] > 0].groupby('order_group'):
        order_group_summary[og] = {
            'n_participants': int(len(grp)),
            'pids': grp['participant_id'].tolist(),
            'delta_sus_mean': round(float(grp['delta_sus_c2_c1'].mean()), 2) if grp['delta_sus_c2_c1'].notna().any() else None,
            'delta_tlx_mean': round(float(grp['delta_tlx_c2_c1'].mean()), 2) if grp['delta_tlx_c2_c1'].notna().any() else None,
            'delta_ctrl_mean': round(float(grp['delta_ctrl_c2_c1'].mean()), 2) if grp['delta_ctrl_c2_c1'].notna().any() else None,
        }

    res['module4_sus_and_profiles'] = {
        'sus_paired_c2_vs_c1': sus_paired_items,
        'sus_by_condition_means': sus_dec_df.groupby('condition')[['sus_total', 'sus_usability', 'sus_learnability']].mean().round(2).to_dict('index'),
        'order_group_summary': order_group_summary,
    }

    with open(os.path.join(OUT_DIR, 'deep_dive_results.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, indent=2, default=str)

    # =========================================================================
    # GENERATE 4 HIGH-DPI FIGURES (fig7 - fig10)
    # =========================================================================
    plt.rcParams.update({
        'font.size': 9.5, 'axes.titlesize': 10.5, 'axes.titleweight': 'bold',
        'axes.spines.top': False, 'axes.spines.right': False, 'figure.facecolor': 'white',
    })
    C_COL = {'control': '#3b6e8c', 'intervention': '#8B1A1F', 'yoked': '#d98a2b'}

    # --- FIG 7: Task Sub-Stages, Typing Forensics & Topic Ranking ---
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15.5, 5.2))
    # Panel A: Stacked sub-stages by Condition x Pressure
    groups = [('control', 'calm', 'C1\nCalm'), ('control', 'pressure', 'C1\nPres'),
              ('intervention', 'calm', 'C2\nCalm'), ('intervention', 'pressure', 'C2\nPres'),
              ('yoked', 'calm', 'C3\nCalm'), ('yoked', 'pressure', 'C3\nPres')]
    st_colors = ['#4e79a7', '#f28e2b', '#e15759', '#76b7b2']
    st_names = ['Query', 'Reading', 'Writing', 'Survey']
    bottom = np.zeros(len(groups))
    x = np.arange(len(groups))
    for sc, sn, col in zip(stage_cols, st_names, st_colors):
        vals = [sub_df[(sub_df['condition'] == c) & (sub_df['pressure'] == p)][sc].mean() for c, p, _ in groups]
        vals = np.nan_to_num(vals, nan=0.0)
        ax1.bar(x, vals, bottom=bottom, color=col, label=sn, width=0.6)
        for xi, v, b in zip(x, vals, bottom):
            if v >= 4.0:
                ax1.text(xi, b + v / 2, f'{v:.0f}s', ha='center', va='center', color='white', fontsize=7.5, fontweight='bold')
        bottom += vals
    ax1.set_xticks(x)
    ax1.set_xticklabels([g[2] for g in groups], fontsize=8.5)
    ax1.set_ylabel('Mean Time (seconds)')
    ax1.set_title('A. Task Sub-Stage Breakdown')
    ax1.legend(frameon=False, fontsize=8, loc='upper left')

    # Panel B: Logged vs True CPM (log scale boxplot)
    l_cpm = sub_df['logged_cpm'].dropna()
    t_cpm = sub_df['true_cpm'].dropna()
    bp = ax2.boxplot([l_cpm[l_cpm > 0], t_cpm[t_cpm > 0]], tick_labels=['Logged\n(Buggy)', 'True\n(1Hz Span)'],
                     patch_artist=True, medianprops={'color': 'black', 'lw': 2})
    bp['boxes'][0].set_facecolor('#e15759')
    bp['boxes'][1].set_facecolor('#4d8b75')
    ax2.set_yscale('log')
    ax2.set_ylabel('Characters / Minute (log scale)')
    ax2.set_title(f'B. Typing Speed Bug & Paste ({res["module1_substages_typing"]["paste_tasks_count"]} Pastes)')
    ax2.text(1, l_cpm.median() * 1.25, f'med={l_cpm.median():.0f}', ha='center', fontsize=8, fontweight='bold')
    ax2.text(2, t_cpm.median() * 1.25, f'med={t_cpm.median():.0f}', ha='center', fontsize=8, fontweight='bold')

    # Panel C: 12-Topic Duration & Quality
    ts_df = pd.DataFrame(topic_stats).sort_values('duration_mean')
    y_t = np.arange(len(ts_df))
    short_tids = [t.replace('how-does-', '').replace('how-to-', '').replace('-vs-', ' vs ')[:24] for t in ts_df['task_id']]
    bars = ax3.barh(y_t, ts_df['duration_mean'], color='#5c80bc', alpha=0.85)
    for yi, (_, r) in enumerate(ts_df.iterrows()):
        ax3.text(r['duration_mean'] + 1.5, yi, f"{r['duration_mean']:.0f}s (Q={r['rubric_mean']:.1f})", va='center', fontsize=7.5)
    ax3.set_yticks(y_t)
    ax3.set_yticklabels(short_tids, fontsize=7.5)
    ax3.set_xlim(0, ts_df['duration_mean'].max() * 1.38)
    ax3.set_xlabel('Mean Task Duration (s)')
    ax3.set_title('C. 12-Topic Duration & Rubric Proxy (Q)')

    fig.suptitle('Module 1: Sub-Stage Pacing, Typing-Rate Bug Forensics & Topic Difficulty', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(FIG_DIR, 'fig7_substages_and_typing_forensics.png'), dpi=300)
    plt.close(fig)

    # --- FIG 8: Proposal Timing & Friction Autopsy ---
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15.5, 4.8))
    delays = only_props['delay_after_search_s'].dropna()
    ax1.hist(delays, bins=20, color='#8B1A1F', alpha=0.82, edgecolor='white')
    ax1.axvline(delays.median(), color='black', ls='--', lw=1.5, label=f'Median = {delays.median():.1f}s')
    ax1.set_xlabel('Seconds After Search When Proposal Fired')
    ax1.set_ylabel('Number of Proposals')
    ax1.set_title('A. Proposal Firing Delay (N=64, 3.1% Accepted)')
    ax1.legend(frameon=False, fontsize=8.5)

    # Panel B: Proposal Timing Phase + Reasons
    ph_counts = only_props['timing_phase'].value_counts()
    ax2.bar(ph_counts.index, ph_counts.values, color=['#3b6e8c', '#e15759', '#999999'][:len(ph_counts)])
    for i, (k, v) in enumerate(zip(ph_counts.index, ph_counts.values)):
        ax2.text(i, v + 0.8, f'{v} ({100*v/len(only_props):.0f}%)', ha='center', fontsize=8.5, fontweight='bold')
    ax2.set_ylim(0, max(ph_counts.values) * 1.18)
    ax2.set_ylabel('Number of Proposals')
    ax2.set_title('B. User Activity Phase When Proposal Fired')

    # Panel C: Ambient Dimming % by Condition
    amb_c = amb_df.groupby('condition')['pct_dimmed_below_80'].agg(['mean', 'sem'])
    c_order = [c for c in ['control', 'intervention', 'yoked'] if c in amb_c.index]
    bars_a = ax3.bar(range(len(c_order)), [amb_c.loc[c, 'mean'] for c in c_order],
                     yerr=[amb_c.loc[c, 'sem'] for c in c_order], capsize=4,
                     color=[C_COL[c] for c in c_order], width=0.5)
    for b, c in zip(bars_a, c_order):
        m = amb_c.loc[c, 'mean']
        ax3.text(b.get_x() + b.get_width() / 2, m + amb_c.loc[c, 'sem'] + 0.4, f'{m:.1f}%', ha='center', fontsize=8.5, fontweight='bold')
    ax3.set_xticks(range(len(c_order)))
    ax3.set_xticklabels([c.title() for c in c_order])
    ax3.set_ylim(0, max(amb_c['mean'] + amb_c['sem']) * 1.25 + 1)
    ax3.set_ylabel('% of Session Time Dimmed (<80)')
    ax3.set_title('C. Accidental Ambient Dimming (77/84 Sessions)')

    fig.suptitle('Module 2: Why Proposals Failed (3.1% Accept) & Ambient Dimming Audit', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(FIG_DIR, 'fig8_proposal_timing_and_friction.png'), dpi=300)
    plt.close(fig)

    # --- FIG 9: Baseline Telemetry, Fitted Replay & Webcam ---
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15.5, 4.9))
    ax1.hist(frm_arr, bins=25, range=(0, 100), density=True, alpha=0.55, color='#3b6e8c', label=f'Formula (mean={frm_arr.mean():.1f})')
    ax1.hist(rep_arr, bins=25, range=(0, 100), density=True, alpha=0.55, color='#8B1A1F', label=f'Fitted Replay (mean={rep_arr.mean():.1f})')
    ax1.set_xlabel('Stress Score (0-100)')
    ax1.set_ylabel('Density')
    ax1.set_title('A. Formula vs Fitted Replay (101k Ticks)')
    ax1.legend(frameon=False, fontsize=8)

    # Panel B: Correlation heatmap for personalized & replayed features
    m3_feats = ['fitted_score_mean', 'delta_kps', 'delta_cov', 'delta_err', 'mouse_active_frac', 'idle_frac']
    m3_lbls = ['Fitted Score', 'Δ KPS', 'Δ Flight CoV', 'Δ Error Rate', 'Mouse Active %', 'Idle %']
    sub_lbls = ['Raw TLX', 'Temporal', 'Frustr.', 'Arousal', 'Valence']
    mat = np.zeros((len(m3_feats), len(subj_targets)))
    pmat = np.ones((len(m3_feats), len(subj_targets)))
    for i, fv in enumerate(m3_feats):
        for j, sv in enumerate(subj_targets):
            d = rm_corr_m3.get(fv, {}).get(sv, {})
            mat[i, j] = d.get('r', 0.0)
            pmat[i, j] = d.get('p', 1.0)
    im = ax2.imshow(mat, cmap='RdBu_r', vmin=-0.4, vmax=0.4, aspect='auto')
    for i in range(len(m3_feats)):
        for j in range(len(subj_targets)):
            star = '*' if pmat[i, j] < 0.05 else ''
            ax2.text(j, i, f'{mat[i, j]:+.2f}{star}', ha='center', va='center', fontsize=8,
                     color='white' if abs(mat[i, j]) > 0.25 else 'black')
    ax2.set_xticks(range(len(subj_targets)))
    ax2.set_xticklabels(sub_lbls, rotation=25, ha='right', fontsize=8)
    ax2.set_yticks(range(len(m3_feats)))
    ax2.set_yticklabels(m3_lbls, fontsize=8)
    ax2.set_title('B. Personalized & Mouse Correlations (* p<.05)')
    fig.colorbar(im, ax=ax2, fraction=0.046, pad=0.04)

    # Panel C: Webcam cognitive load vs Raw TLX for P01 & P04
    if len(cam_df):
        for p_id, col in [('P01', '#8B1A1F'), ('P04', '#3b6e8c')]:
            sub_c = cam_df[cam_df['participant_id'] == p_id]
            ax3.scatter(sub_c['cam_cog_load'], sub_c['raw_tlx'], color=col, s=55, alpha=0.85, label=f'{p_id} (n={len(sub_c)})')
        r_cl, p_cl = stats.pearsonr(cam_df['cam_cog_load'], cam_df['raw_tlx'])
        ax3.set_xlabel('Webcam Cognitive Load (mean)')
        ax3.set_ylabel('Task Raw NASA-TLX')
        ax3.set_title(f'C. Webcam CogLoad vs TLX (r={r_cl:+.2f}, p={p_cl:.3f})')
        ax3.legend(frameon=False, fontsize=8.5)

    fig.suptitle('Module 3: Personalized Telemetry, Fitted StressEngine Replay & Webcam Sub-Study', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(FIG_DIR, 'fig9_baseline_telemetry_replay_camera.png'), dpi=300)
    plt.close(fig)

    # --- FIG 10: SUS 10-Item Decomposition & Participant Profiles ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 5.5), gridspec_kw={'width_ratios': [1.15, 1]})
    item_diffs = []
    item_ps = []
    for i in range(1, 11):
        st_i = sus_paired_items.get(f'item_{i}_contrib', {})
        item_diffs.append(st_i.get('mean_diff', 0.0))
        item_ps.append(st_i.get('t_p', 1.0))
    y_i = np.arange(10)
    cols_i = ['#2e7d32' if p < 0.05 else '#888888' for p in item_ps]
    ax1.barh(y_i, item_diffs, color=cols_i, alpha=0.85)
    ax1.axvline(0, color='black', lw=1)
    for yi, (d_val, pv) in enumerate(zip(item_diffs, item_ps)):
        star = '*' if pv < 0.05 else ''
        ax1.text(d_val + (0.04 if d_val >= 0 else -0.04), yi, f'{d_val:+.2f}{star}',
                 ha='left' if d_val >= 0 else 'right', va='center', fontsize=8, fontweight='bold')
    ax1.set_yticks(y_i)
    ax1.set_yticklabels(SUS_QUESTIONS, fontsize=8.5)
    ax1.set_xlim(-0.5, max(item_diffs) * 1.3)
    ax1.set_xlabel('Paired C2 minus C1 Contribution (0-4 scale, green = p < .05)')
    us_d = sus_paired_items['sus_usability']['mean_diff']
    lr_d = sus_paired_items['sus_learnability']['mean_diff']
    ax1.set_title(f'A. SUS Item Drivers (Usability {us_d:+.1f}*, Learnability {lr_d:+.1f})')

    # Panel B: Per-participant Delta SUS waterfall colored by Order Group
    p_sus = prof_df[prof_df['delta_sus_c2_c1'].notna()].sort_values('delta_sus_c2_c1')
    og_cols = {'C1-first': '#3b6e8c', 'Alternating': '#d98a2b', 'C2-first': '#8B1A1F', 'C3-first': '#76b7b2'}
    y_p = np.arange(len(p_sus))
    ax2.barh(y_p, p_sus['delta_sus_c2_c1'], color=[og_cols.get(g, '#888') for g in p_sus['order_group']], alpha=0.88)
    ax2.axvline(0, color='black', lw=1)
    for yi, (_, r) in enumerate(p_sus.iterrows()):
        dv = r['delta_sus_c2_c1']
        ax2.text(dv + (1.2 if dv >= 0 else -1.2), yi, f'{dv:+.1f}', ha='left' if dv >= 0 else 'right', va='center', fontsize=8)
    ax2.set_yticks(y_p)
    ax2.set_yticklabels([f"{r['participant_id']} ({r['order_group']})" for _, r in p_sus.iterrows()], fontsize=8)
    ax2.set_xlim(min(p_sus['delta_sus_c2_c1'].min(), -10) - 12, p_sus['delta_sus_c2_c1'].max() + 14)
    ax2.set_xlabel('Participant ΔSUS (C2 minus C1)')
    ax2.set_title('B. Individual ΔSUS by Condition Order Group (N=13)')

    fig.suptitle('Module 4: What Drove SUS +17.15 & Individual Responder Breakdown', fontsize=12.5, fontweight='bold')
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(os.path.join(FIG_DIR, 'fig10_sus_items_and_participant_profiles.png'), dpi=300)
    plt.close(fig)

    print('Deep dive complete! Saved CSVs, deep_dive_results.json, and fig7-fig10.')


if __name__ == '__main__':
    run_all()
