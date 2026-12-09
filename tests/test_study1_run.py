"""Use-case tests for the Study 1 (N = 36) build.

They exercise the things the protocol actually promises: the pre-registered
schedule, block start/end atomicity and gating, yoked pre-flight, per-session
delete, efficiency/baseline maths, typing-error maths and the report card.
"""
import csv
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import paths as paths_mod
from backend import research
from backend import study_design as sd
from backend.daemon_controller import AuraController
from backend.search.live_state import LiveStateStore
from backend.search.providers import FixtureProvider, ProviderChain
from backend.search.research_bridge import ResearchBridge
from backend.search.server import create_app
from backend.search.synthesis import StageA

TOKEN = 'tok-study1'
CONDITIONS = {'control', 'intervention', 'yoked'}


def fixture_doc(task_id, task_set='S2', kind='explain'):
    return {
        'id': task_id,
        'task_set': task_set,
        'type': kind,
        'query': task_id.replace('-', ' '),
        'task': 'Task for ' + task_id,
        'sources': [{'id': 's1', 'title': 'Doc', 'url': 'https://www.example.org/doc',
                     'snippet': 'abc', 'content': 'abc about ' + task_id}],
        'stageA': {
            'tldr': 'Short summary.',
            'tldr_source_ids': ['s1'],
            'claims': [{'id': 'c1', 'text': 'Short summary.', 'source_ids': ['s1'], 'importance': 3}],
            'key_entities': ['x'], 'comparison_axes': ['speed'], 'steps': [],
            'used_llm': True, 'model': 'pinned',
        },
    }


class TempEnv:
    """Temp data root + fixtures for every Study 1 task id in both forms."""

    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix='aura_study1_')
        self.saved = {k: getattr(research, k) for k in
                      ('DATA_ROOT', 'CONSENT_FILE', 'SALT_FILE', 'SESSIONS_DIR')}
        research.DATA_ROOT = os.path.join(self.dir, 'data')
        research.CONSENT_FILE = os.path.join(research.DATA_ROOT, 'consent.json')
        research.SALT_FILE = os.path.join(research.DATA_ROOT, '.salt')
        research.SESSIONS_DIR = os.path.join(research.DATA_ROOT, 'sessions')
        self.fx_dir = os.path.join(self.dir, 'fixtures')
        os.makedirs(self.fx_dir, exist_ok=True)
        for task_id in set(sd.FORM_A_TASKS) | set(sd.FORM_B_TASKS):
            with open(os.path.join(self.fx_dir, task_id + '.json'), 'w', encoding='utf-8') as f:
                json.dump(fixture_doc(task_id), f)
        self.patcher = patch.object(paths_mod, 'base_dir', return_value=self.dir)
        self.patcher.start()
        return self

    def __exit__(self, *exc):
        self.patcher.stop()
        for k, v in self.saved.items():
            setattr(research, k, v)
        shutil.rmtree(self.dir, ignore_errors=True)


def rows(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class DesignTableTests(unittest.TestCase):
    def test_all_36_codes_map_to_the_registered_schedule(self):
        codes = sd.all_codes()
        self.assertEqual(len(codes), 36)
        seen = set()
        for code in codes:
            plan = sd.plan_for(code)
            self.assertEqual(len(plan['blocks']), 6)
            self.assertIn(plan['form'], ('A', 'B'))
            self.assertEqual(plan['order_row'], 'R{}'.format((int(code[1:]) - 1) % 6 + 1))
            for b in plan['blocks']:
                self.assertIn(b['condition'], CONDITIONS)
                self.assertIn(b['pressure'], ('calm', 'pressure'))
                self.assertEqual(b['time_limit_s'], 120 if b['pressure'] == 'pressure' else None)
                expected = sd.task_id_for(plan['form'], b['task_slot'])
                self.assertEqual(b['task_id'], expected)
                seen.add((b['condition'], b['pressure']))
            self.assertEqual([b['block_id'] for b in plan['blocks']],
                             ['B1', 'B2', 'B3', 'B4', 'B5', 'B6'])
            self.assertEqual([b['block_id'] for b in plan['blocks'] if b['sus']], ['B2', 'B4', 'B6'])
        # 3 conditions x 2 pressures are all present
        self.assertEqual(seen, {(c, p) for c in CONDITIONS for p in ('calm', 'pressure')})

    def test_forms_follow_the_cycles(self):
        for code in ('P01', 'P06', 'P13', 'P18', 'P25', 'P30'):
            self.assertEqual(sd.plan_for(code)['form'], 'A')
        for code in ('P07', 'P12', 'P19', 'P24', 'P31', 'P36'):
            self.assertEqual(sd.plan_for(code)['form'], 'B')

    def test_next_block_skips_completed_blocks(self):
        plan = sd.plan_for('P01')
        self.assertEqual(sd.next_block(plan, [])['block_id'], 'B1')
        self.assertEqual(sd.next_block(plan, ['B1', 'B2'])['block_id'], 'B3')
        self.assertIsNone(sd.next_block(plan, ['B1', 'B2', 'B3', 'B4', 'B5', 'B6']))

    def test_bad_codes_are_rejected(self):
        for bad in ('P00', 'P37', 'X01', ''):
            with self.assertRaises(ValueError):
                sd.plan_for(bad)


class BlockProtocolTests(unittest.TestCase):
    def _app(self, env):
        store = LiveStateStore()
        ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True)
        chain = ProviderChain(FixtureProvider([env.fx_dir]))
        app = create_app(store, TOKEN, ui_dist=None, chain=chain, stage_a=StageA(None),
                         controller=ctrl)
        return TestClient(app), ctrl

    def test_plan_endpoint_reports_consent_and_schedule(self):
        with TempEnv() as env:
            client, ctrl = self._app(env)
            h = {'X-Aura-Token': TOKEN}
            try:
                r = client.get('/api/study/plan?code=P01', headers=h)
                self.assertEqual(r.status_code, 200, r.text)
                plan = r.json()
                self.assertEqual(plan['order_row'], 'R1')
                self.assertEqual(plan['form'], 'A')
                self.assertEqual(plan['next']['block_id'], 'B1')
                self.assertTrue(plan['consent_issue'])
                self.assertEqual(client.get('/api/study/plan?code=P99', headers=h).status_code, 422)
            finally:
                self._restore(ctrl)

    def test_block_start_is_atomic_and_end_requires_sus(self):
        with TempEnv() as env:
            client, ctrl = self._app(env)
            h = {'X-Aura-Token': TOKEN}
            try:
                research.give_consent('P01')
                start = client.post('/api/study/block/start', json={'code': 'P01', 'block_id': 'B1'},
                                    headers=h)
                self.assertEqual(start.status_code, 200, start.text)
                body = start.json()
                self.assertEqual(body['block']['condition'], 'control')
                self.assertEqual(ctrl.settings['study_condition'], 'control')
                self.assertEqual(ctrl.settings['study_task_set'], sd.FORM_A_TASKS[0])
                self.assertFalse(ctrl.settings['ambient_enabled'])
                self.assertEqual(ctrl.settings['study_pin_model'], 'openai/gpt-4.1-nano')
                self.assertTrue(body['recording']['recording'])

                # Out of order: B3 while B1 is still running / not done
                self.assertEqual(client.post('/api/study/block/start',
                                             json={'code': 'P01', 'block_id': 'B3'},
                                             headers=h).status_code, 409)

                # B1 has no SUS: ending works and finalizes
                end = client.post('/api/study/block/end',
                                  json={'code': 'P01', 'block_id': 'B1', 'perceived_stress': 4,
                                        'mood': 6}, headers=h)
                self.assertEqual(end.status_code, 200, end.text)
                self.assertEqual(end.json()['state'], 'finalized')

                # B2 closes arm 1 -> SUS gating
                self.assertEqual(client.post('/api/study/block/start',
                                             json={'code': 'P01', 'block_id': 'B2'},
                                             headers=h).status_code, 200)
                blocked = client.post('/api/study/block/end',
                                      json={'code': 'P01', 'block_id': 'B2'}, headers=h)
                self.assertEqual(blocked.status_code, 409)
                self.assertIn('SUS', blocked.text)
                sus = client.post('/api/study/survey',
                                  json={'kind': 'sus', 'answers': {'sus_items': [4] * 10}},
                                  headers=h)
                self.assertEqual(sus.status_code, 200, sus.text)
                done = client.post('/api/study/block/end',
                                   json={'code': 'P01', 'block_id': 'B2', 'perceived_stress': 5,
                                         'mood': 5}, headers=h)
                self.assertEqual(done.status_code, 200, done.text)

                plan = client.get('/api/study/plan?code=P01', headers=h).json()
                self.assertEqual(plan['done_block_ids'], ['B1', 'B2'])
                self.assertEqual(plan['next']['block_id'], 'B3')
            finally:
                self._restore(ctrl)

    def test_yoked_block_needs_a_c2_trace(self):
        with TempEnv() as env:
            client, ctrl = self._app(env)
            h = {'X-Aura-Token': TOKEN}
            try:
                research.give_consent('P03')       # R3 starts with a C3 block
                plan = client.get('/api/study/plan?code=P03', headers=h).json()
                self.assertEqual(plan['blocks'][0]['condition'], 'yoked')
                r = client.post('/api/study/block/start',
                                json={'code': 'P03', 'block_id': 'B1'}, headers=h)
                self.assertEqual(r.status_code, 409)
                self.assertIn('C2', r.text)
                # nothing was applied and nothing is recording
                self.assertIsNone(ctrl._collector)
                self.assertNotEqual(ctrl.settings.get('study_condition'), 'yoked')
            finally:
                self._restore(ctrl)

    def test_control_arm_gets_a_non_adaptive_result(self):
        with TempEnv() as env:
            client, ctrl = self._app(env)
            h = {'X-Aura-Token': TOKEN}
            try:
                research.give_consent('P01')
                client.post('/api/study/block/start', json={'code': 'P01', 'block_id': 'B1'},
                            headers=h)
                r = client.post('/api/search', json={'query': 'how does caffeine affect sleep'},
                                headers=h)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertFalse(r.json()['adaptive'])
            finally:
                self._restore(ctrl)

    @staticmethod
    def _restore(ctrl):
        ctrl.settings['participant_code'] = ''
        ctrl.settings['study_condition'] = 'intervention'
        ctrl.settings['ambient_enabled'] = True
        try:
            ctrl.finalize_recording(skip_ratings=True)
        except Exception:
            pass
        ctrl.stop()


class DataLayerTests(unittest.TestCase):
    def test_per_session_delete_keeps_other_sessions_and_writes_a_tombstone(self):
        with TempEnv():
            research.give_consent('P09')
            a = research.ResearchCollector('P09', condition='control')
            a.log_search_event('camera_on')
            a.end({'duration_s': 5, 'avg': 20, 'peak': 30})
            b = research.ResearchCollector('P09', condition='intervention')
            b.log_search_event('camera_on')
            b.end({'duration_s': 5, 'avg': 25, 'peak': 40})
            self.assertEqual(len(research.list_sessions()), 2)

            entry = research.delete_session(a.session_id)
            self.assertIsNotNone(entry)
            self.assertEqual(entry['session_id'], a.session_id)
            remaining = research.list_sessions()
            self.assertEqual(len(remaining), 1)
            self.assertIn(b.session_id, remaining[0])
            self.assertIsNone(research.delete_session('nope'))
            deletions = research.deletion_log()
            self.assertEqual(deletions[-1]['session_id'], a.session_id)

    def test_efficiency_baseline_and_typing_error_math(self):
        with TempEnv() as env:
            research.give_consent('P10')
            col = research.ResearchCollector('P10', condition='intervention')
            bridge = ResearchBridge(lambda: col)
            bridge.start_task('t-one', 'Task', pressure='calm')
            bridge.record_answer_typing({'keys': 100, 'backspaces': 10,
                                        'repeat_backspaces': 0, 'word_deletes': 1,
                                        'chars_typed': 120, 'chars_final': 105})
            scores = bridge.record_survey(
                'task', {'success': 4, 'completed': True, 'baseline_time_s': 60,
                         'sam_valence': 6, 'sam_arousal': 7},
                't-one', 'Answer', task_stats={'duration_s': 30, 'searches': 2, 'rage': 0})
            # weighted corrections = 10 + 1*4 = 14 over 100 keystrokes
            self.assertAlmostEqual(scores['typing_error_rate'], 0.14, places=3)
            self.assertEqual(scores['baseline_time_s'], 60)
            self.assertAlmostEqual(scores['time_ratio'], 0.5, places=3)
            self.assertAlmostEqual(scores['time_saved_pct'], 50.0, places=1)
            self.assertGreater(scores['efficiency'], 0)
            bridge.end_task()
            col.end({'duration_s': 30, 'avg': 40, 'peak': 45})
            out = research.export_dataset(os.path.join(env.dir, 'exp'))
            metrics = [r for r in rows(out['tasks_csv']) if r['event'] == 'metrics']
            self.assertEqual(len(metrics), 1)
            self.assertEqual(metrics[0]['baseline_time_s'], '60.0')
            self.assertEqual(metrics[0]['time_ratio'], '0.5')
            self.assertEqual(metrics[0]['typing_error_rate'], '0.14')
            self.assertTrue(os.path.isfile(out['typing_csv']))
            self.assertEqual(len(rows(out['typing_csv'])), 1)
            self.assertTrue(os.path.isfile(out['camera_csv']))
            surveys = rows(out['surveys_csv'])
            self.assertAlmostEqual(float(surveys[0]['baseline_time_s']), 60.0, places=1)
            self.assertEqual(surveys[0]['kind'], 'task')

    def test_report_card_compares_sensed_and_reported(self):
        with TempEnv():
            research.give_consent('P11')
            col = research.ResearchCollector('P11', condition='intervention')
            bridge = ResearchBridge(lambda: col)
            for i in range(6):
                col.log_tick(float(i), 40.0 + i, 1, {})
            col.log_camera({'face': True, 'valence': -0.4, 'arousal': 0.6,
                            'attention': 0.7, 'cognitive_load': 0.5})
            col.log_camera({'face': False})
            bridge.record_survey('task', {'completed': True, 'sam_valence': 3,
                                          'sam_arousal': 8, 'success': 4},
                                 't-one', 'answer', task_stats={'duration_s': 40, 'searches': 2})
            rep = bridge.block_report()
            self.assertTrue(rep['available'])
            self.assertGreater(rep['mean_stress'], 40)
            self.assertEqual(rep['camera']['samples'], 2)
            self.assertAlmostEqual(rep['camera']['coverage'], 0.5)
            self.assertIn('stress_vs_arousal', rep['agreement'])
            self.assertIn('face_valence_vs_sam', rep['agreement'])
            self.assertTrue(rep['cues'])
            col.end({'duration_s': 40, 'avg': 42, 'peak': 46})

    def test_feedback_is_scored_and_exported(self):
        with TempEnv() as env:
            research.give_consent('P12')
            col = research.ResearchCollector('P12', condition='yoked')
            bridge = ResearchBridge(lambda: col)
            scores = bridge.record_survey('feedback',
                                          {'verdict': 'partly', 'guess_state': 'overwhelmed',
                                           'felt_state': 'tired'}, None, 'note')
            self.assertEqual(scores['accuracy_rating'], 50.0)
            col.end({'duration_s': 10, 'avg': 30, 'peak': 35})
            out = research.export_dataset(os.path.join(env.dir, 'exp2'))
            fb = [r for r in rows(out['surveys_csv']) if r['kind'] == 'feedback']
            self.assertEqual(len(fb), 1)
            self.assertEqual(fb[0]['guess_state'], 'overwhelmed')
            self.assertEqual(fb[0]['accuracy_rating'], '50.0')


if __name__ == '__main__':
    unittest.main()
