"""Bridge from Aura Search into Aura's own research recorder.

Aura owns recording: the Privacy (consent) and "Record session" controls in the
desktop window create a research.ResearchCollector. The search server only
*writes into that collector* through `get_collector()`; with no active,
consented recording, nothing is written anywhere. All records go into the same
hash-chained session file as Aura's stress ticks, so one session = one file.

Study tasks: while a task is active, every search in it uses that task's
recorded sources (FixtureProvider), whatever words the participant types, so
participants see the same evidence (reproducibility) but still type their own
queries (the typing signal).
"""
import threading
import time

from backend.study_metrics import (compute_cv_sam_alignment, compute_iso_metrics,
                                   compute_raw_tlx, compute_sus, stress_sam_alignment)

SUS_LEN = 10


class ResearchBridge:
    def __init__(self, get_collector=None):
        self._get = get_collector or (lambda: None)
        self._lock = threading.Lock()
        self.task = None          # {'id', 'task', 'started', 'searches', 'rage', ...}
        self._session_collector = None
        self._completed_ids = []
        self._sus_done = False
        self._typing = self._empty_typing()
        self._last_ended = None

    @staticmethod
    def _empty_typing():
        return {'keys': 0.0, 'backspaces': 0.0, 'deletes': 0.0, 'error_rate': 0.0,
                'chars_typed': 0.0, 'chars_final': 0.0, 'chars_per_min': 0.0,
                'corrections_per_100_chars': 0.0, '_first_ts': None, '_last_ts': None}

    def _sync_session_locked(self, c):
        if c is not self._session_collector:
            self._session_collector = c
            self._completed_ids = []
            self._sus_done = False

    # -------------------------------------------------------------- state --
    def collector(self):
        c = self._get()
        return c if (c is not None and not getattr(c, 'closed', False)) else None

    @property
    def recording(self):
        return self.collector() is not None

    def status(self):
        c = self.collector()
        with self._lock:
            self._sync_session_locked(c)
            t = dict(self.task) if self.task else None
            completed = list(self._completed_ids)
            sus_done = bool(self._sus_done)
        if t:
            t['elapsed_s'] = round(time.time() - t['started'], 1)
        return {
            'recording': c is not None,
            'task': t,
            'completed_task_ids': completed,
            'sus_done': sus_done,
        }

    # --------------------------------------------------------------- tasks --
    def start_task(self, task_id, task_text, pressure=None, block_id=None, task_set=None, time_limit_s=None):
        with self._lock:
            if self.task:
                self._end_locked('abandon')
            self._typing = self._empty_typing()
            self.task = {'id': task_id, 'task': task_text, 'started': time.time(),
                         'searches': 0, 'rage': 0, 'pressure': pressure,
                         'block_id': block_id, 'task_set': task_set,
                         'time_limit_s': time_limit_s, 'timed_out': False}
        c = self.collector()
        if c:
            c.log_task('start', task_id, task_text, pressure=pressure, block_id=block_id, task_set=task_set)
        return self.status()

    def mark_timeout(self):
        with self._lock:
            if not self.task or self.task.get('timed_out'):
                return False
            self.task['timed_out'] = True
            tid = self.task['id']
        c = self.collector()
        if c:
            c.log_search_event('task_timeout', target=tid)
        return True

    def end_task(self):
        with self._lock:
            return self._end_locked('end')

    def abandon_task(self):
        with self._lock:
            return self._end_locked('abandon')

    def _end_locked(self, event):
        t = self.task
        if not t:
            return None
        self.task = None
        duration = round(time.time() - t['started'], 1)
        self._last_ended = dict(t, duration_s=duration)
        c = self.collector()
        if c:
            c.log_task(event, t['id'], t['task'], duration_s=duration, searches=t['searches'],
                       pressure=t.get('pressure'), block_id=t.get('block_id'),
                       task_set=t.get('task_set'), timed_out=bool(t.get('timed_out')))
        return dict(t, duration_s=duration)

    def active_task_id(self):
        with self._lock:
            return self.task['id'] if self.task else None

    # ------------------------------------------------------------- records --
    def record_search(self, rec, spec, snap):
        with self._lock:
            if self.task:
                self.task['searches'] += 1
            task_id = self.task['id'] if self.task else None
        c = self.collector()
        if not c:
            return
        fused = (snap or {}).get('fused') or {}
        typing = (snap or {}).get('typing') or {}
        report = spec.get('report') or {}
        domains = []
        for s in rec.get('sources', []):
            d = (s.get('url') or '').split('/')[2:3]
            if d and d[0] not in domains:
                domains.append(d[0].replace('www.', ''))
        upref = (rec.get('policy') or {}).get('user_preference')
        c.log_search({
            'search_id': rec['search_id'], 'task_id': task_id, 'query': rec['query'],
            'condition': rec.get('condition'), 'adaptive': rec.get('adaptive'),
            'policy': (rec.get('policy') or {}).get('name'), 'state': fused.get('committed_state'),
            'confidence': fused.get('confidence'), 'stress': fused.get('stress'),
            'camera': 'camera' in (fused.get('sources') or []),
            'camera_valence': (fused.get('contributions') or {}).get('camera_valence'),
            'camera_arousal': (fused.get('contributions') or {}).get('camera_arousal'),
            'reformulation': rec.get('reformulation'), 'query_uncertain': rec.get('query_uncertain'),
            'query_typing': (typing.get('features') or {}) if typing.get('fresh') else {},
            'provider': rec.get('provider'), 'source_domains': domains,
            'n_claims': len(rec['stageA'].get('claims', [])), 'claims_shown': spec.get('claims_shown'),
            'widgets': [w['type'] for w in spec.get('components', [])], 'topology': spec.get('topology'),
            'layout_source': spec.get('source'),
            'layout_customized': bool(upref),
            'layout_palette': ((spec.get('tokens') or {}).get('palette') or 'default'),
            'model_facts': rec['stageA'].get('model'),
            'model_layout': spec.get('model'), 'ungrounded_removed': report.get('ungrounded_before_fix'),
            'evaluative_cells': report.get('evaluative_cells'), 'timings_ms': rec.get('timings_ms'),
        })

    def record_event(self, kind, search_id=None, target=None, origin=None, reason=None, latency_s=None):
        if kind == 'rage_click':
            with self._lock:
                if self.task:
                    self.task['rage'] += 1
        c = self.collector()
        if c:
            c.log_search_event(kind, search_id, target, origin, reason, latency_s)

    def record_camera_sample(self, sample, state=None):
        '''One ~1 Hz face sample from the state hub (numeric fields only).'''
        c = self.collector()
        if not c:
            return False
        payload = dict(sample or {})
        if state:
            payload['engine_state'] = state
        c.log_camera(payload)
        return True

    def record_anticipation(self, entry):
        """Listener for Anticipator decisions (proposal/accept/dismiss/undo/...)."""
        self.record_event(entry.get('kind'), entry.get('search_id'), entry.get('target'),
                          entry.get('from'), entry.get('reason'), entry.get('latency_s'))

    # -------------------------------------------------- answer-box typing --
    def record_answer_typing(self, window):
        """Accumulate and store answer-box typing metrics (timing/counts only)."""
        w = dict(window or {})
        keys = float(w.get('keys') or 0)
        weighted = (float(w.get('backspaces') or 0)
                    + 3.0 * float(w.get('repeat_backspaces') or 0)
                    + 4.0 * float(w.get('word_deletes') or 0))
        now = time.time()
        with self._lock:
            t = self._typing
            t['_first_ts'] = t['_first_ts'] or now
            t['_last_ts'] = now
            t['keys'] += keys
            t['backspaces'] += float(w.get('backspaces') or 0)
            t['deletes'] += float(w.get('word_deletes') or 0)
            t['_weighted'] = t.get('_weighted', 0.0) + weighted
            # Frontend sends cumulative typedRef.current, so take max rather than summing snapshots
            t['chars_typed'] = max(t['chars_typed'], float(w.get('chars_typed') or 0))
            t['chars_final'] = float(w.get('chars_final') or 0)
            span_s = t['_last_ts'] - t['_first_ts']
            if span_s >= 1.0:
                elapsed_min = span_s / 60.0
            elif self.task:
                elapsed_min = max(0.05, (now - self.task['started']) / 60.0)
            else:
                elapsed_min = 0.05
            t['error_rate'] = round(min(1.0, t['_weighted'] / max(t['keys'], 1.0)), 4)
            t['chars_per_min'] = round(t['chars_typed'] / elapsed_min, 1)
            t['corrections_per_100_chars'] = round(
                100.0 * (t['backspaces'] + t['deletes']) / max(t['chars_typed'], 1.0), 2)
            snapshot = {k: v for k, v in t.items() if not k.startswith('_')}
            task_id = self.task['id'] if self.task else (self._last_ended['id'] if self._last_ended else None)
        c = self.collector()
        if c:
            c.log_typing(dict(snapshot, task_id=task_id, keys=keys,
                              backspaces=w.get('backspaces'), deletes=w.get('word_deletes'),
                              chars_final=w.get('chars_final')))
        return dict(snapshot, task_id=task_id)

    def typing_snapshot(self):
        with self._lock:
            return {k: v for k, v in self._typing.items() if not k.startswith('_')}

    # ------------------------------------------------------------- surveys --
    def record_survey(self, kind, answers, task_id=None, answer_text='', task_stats=None):
        """Score and store a questionnaire. Returns the computed scores."""
        scores = {}
        if kind == 'feedback':
            rating = answers.get('accuracy_rating')
            if rating is not None:
                scores['accuracy_rating'] = max(0.0, min(100.0, float(rating)))
            else:
                verdict = str(answers.get('verdict') or '').strip().lower()
                scores['accuracy_rating'] = {'yes': 100.0, 'partly': 50.0, 'no': 0.0}.get(verdict)
        elif kind == 'sus':
            items = answers.get('sus_items') or []
            if len(items) != SUS_LEN:
                raise ValueError('SUS needs 10 answers')
            scores['sus'] = compute_sus(items)
        elif kind == 'task':
            raw_tlx = compute_raw_tlx(answers)
            if raw_tlx is not None:
                scores['raw_tlx'] = raw_tlx
            if task_stats:
                raw_success = answers.get('success')
                success_val = 3.0 if raw_success is None else float(raw_success)
                eff, effect = compute_iso_metrics(
                    completed=bool(answers.get('completed')),
                    task_accuracy=(success_val - 1.0) * 25.0,     # 1..5 -> 0..100
                    error_count=0, time_sec=task_stats.get('duration_s', 0),
                    clicks=max(1, task_stats.get('searches', 1)), rage_clicks=task_stats.get('rage', 0))
                scores.update(efficiency=eff, effectiveness=effect, success=success_val)
                duration = float(task_stats.get('duration_s') or 0.0 or 0.001)
                baseline = answers.get('baseline_time_s')
                metrics = {'efficiency': eff, 'effectiveness': effect, 'success': success_val,
                           'duration_s': task_stats.get('duration_s'),
                           'searches': task_stats.get('searches'),
                           'timed_out': bool(task_stats.get('timed_out')),
                           'searches_per_min': round(float(task_stats.get('searches') or 0)
                                                     / max(duration / 60.0, 0.01), 2)}
                if baseline not in (None, '', 0):
                    try:
                        base = float(baseline)
                    except (TypeError, ValueError):
                        base = None
                    if base and base > 0:
                        scores['baseline_time_s'] = round(base, 1)
                        scores['time_ratio'] = round(duration / base, 3)
                        scores['time_saved_pct'] = round(100.0 * (base - duration) / base, 1)
                        metrics.update(baseline_time_s=round(base, 1),
                                       time_ratio=scores['time_ratio'],
                                       time_saved_pct=scores['time_saved_pct'])
                with self._lock:
                    typing = {k: v for k, v in self._typing.items() if not k.startswith('_')}
                if typing.get('keys'):
                    metrics.update(typing_error_rate=typing['error_rate'],
                                   typing_keys=typing['keys'],
                                   typing_backspaces=typing['backspaces'] + typing['deletes'],
                                   chars_typed=typing['chars_typed'],
                                   chars_final=typing['chars_final'],
                                   chars_per_min=typing['chars_per_min'])
                    scores['typing_error_rate'] = typing['error_rate']
                    scores['chars_per_min'] = typing['chars_per_min']
                if c_pre := self.collector():
                    c_pre.log_task_metrics(task_id, metrics)
        c = self.collector()
        if c:
            c.log_survey(kind, task_id, answers, scores, answer_text)
        with self._lock:
            self._sync_session_locked(c)
            if c and kind == 'task' and task_id and task_id not in self._completed_ids:
                self._completed_ids.append(task_id)
            elif c and kind == 'sus':
                self._sus_done = True
        return scores

    # ---------------------------------------------------------- report card --
    def block_report(self):
        '''Participant-facing report card for the block in progress.

        Compares what Aura sensed (stress, face, states seen) with what the
        participant reported (SAM / stress), so the participant can judge whether
        the app read them correctly.
        '''
        c = self.collector()
        if c is None:
            return {'available': False, 'reason': 'no recording in progress'}
        from backend import research as research_mod
        full = research_mod._read_session_full(c.session_path)
        ticks, cams = full['tick'], full['camera']
        searches, surveys = full['search'], full['survey']
        duration = max([float(t.get('t') or 0.0) for t in ticks] or [0.0])
        scores = [float(t.get('score') or 0.0) for t in ticks]
        mean_stress = round(sum(scores) / len(scores), 1) if scores else None
        tier_s = [0.0, 0.0, 0.0]
        for i, t in enumerate(ticks):
            step = (float(ticks[i + 1].get('t') or duration) - float(t.get('t') or 0.0)) \
                if i + 1 < len(ticks) else 0.0
            tier_s[int(t.get('tier') or 0)] += max(0.0, step)
        states = {}
        for s in searches:
            key = s.get('state') or 'unknown'
            states[key] = states.get(key, 0) + 1
        faces = [x for x in cams if x.get('face')]
        mean_valence = round(sum(float(x.get('valence') or 0.0) for x in faces) / len(faces), 3) if faces else None
        mean_arousal = round(sum(float(x.get('arousal') or 0.0) for x in faces) / len(faces), 3) if faces else None
        coverage = round(len(faces) / len(cams), 3) if cams else 0.0
        task_surveys = [s for s in surveys if s.get('kind') == 'task']
        last = (task_surveys[-1].get('answers') or {}) if task_surveys else {}
        sam_valence = last.get('sam_valence')
        sam_arousal = last.get('sam_arousal')
        agreement = {}
        if sam_arousal is not None and mean_stress is not None:
            agreement['stress_vs_arousal'] = stress_sam_alignment(mean_stress, sam_arousal)
        if sam_valence is not None and mean_valence is not None:
            agreement['face_valence_vs_sam'] = compute_cv_sam_alignment(mean_valence, sam_valence)
        typing = self.typing_snapshot()
        cues = []
        if mean_stress is not None:
            cues.append('Typing and mouse rhythm: mean stress {:.0f}/100'.format(mean_stress))
        if faces:
            cues.append('Camera: face present {:.0f}% of the block'.format(coverage * 100.0))
        if states:
            top = max(states.items(), key=lambda kv: kv[1])
            cues.append('Most sensed state: {} ({} searches)'.format(top[0], top[1]))
        if typing.get('chars_typed'):
            cues.append('Your typing: {:.0f} chars/min, {:.1f}% corrections'.format(
                typing.get('chars_per_min') or 0.0, 100.0 * (typing.get('error_rate') or 0.0)))
        return {
            'available': True,
            'session_id': c.session_id,
            'block_id': (full['header'] or {}).get('block_id'),
            'condition': (full['header'] or {}).get('condition'),
            'pressure': (full['header'] or {}).get('pressure'),
            'duration_s': round(duration, 1),
            'mean_stress': mean_stress,
            'tier_s': [round(x, 1) for x in tier_s],
            'states': states,
            'searches': len(searches),
            'tasks_done': len(self._completed_ids),
            'camera': {'samples': len(cams), 'coverage': coverage,
                       'mean_valence': mean_valence, 'mean_arousal': mean_arousal},
            'self_report': {'sam_valence': sam_valence, 'sam_arousal': sam_arousal,
                            'sam_dominance': last.get('sam_dominance'),
                            'success': last.get('success'), 'trust': last.get('trust')},
            'agreement': agreement,
            'typing': typing,
            'cues': cues,
        }
