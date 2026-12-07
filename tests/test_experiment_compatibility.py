"""End-to-end compatibility tests for Study 0 / Study 1 experiment workflows."""
import argparse
import csv
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import daemon_controller, paths as paths_mod, research
from backend.daemon_controller import AuraController
from backend.search.live_state import LiveStateStore
from backend.search.providers import FixtureProvider, ProviderChain
from backend.search.server import create_app
from backend.search.synthesis import StageA
from backend.stress_engine import DEFAULT_SETTINGS, StressEngine
from backend.study_metrics import TLX_SUBSCALES
from tools import lab_setup

TOKEN = 'tok-compat'


class TempStudyEnv:
    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix='aura_exp_compat_')
        self.saved_research = {
            k: getattr(research, k)
            for k in ('DATA_ROOT', 'CONSENT_FILE', 'SALT_FILE', 'SESSIONS_DIR')
        }
        self.saved_settings_file = daemon_controller.SETTINGS_FILE
        self.saved_lab = {
            k: getattr(lab_setup, k)
            for k in ('DATA_DIR', 'SALT_FILE', 'SETTINGS', 'SPOTIFY_CACHE')
        }

        research.DATA_ROOT = os.path.join(self.dir, 'data')
        research.CONSENT_FILE = os.path.join(research.DATA_ROOT, 'consent.json')
        research.SALT_FILE = os.path.join(research.DATA_ROOT, '.salt')
        research.SESSIONS_DIR = os.path.join(research.DATA_ROOT, 'sessions')
        daemon_controller.SETTINGS_FILE = os.path.join(self.dir, 'settings.json')

        lab_setup.DATA_DIR = self.dir
        lab_setup.SALT_FILE = os.path.join(self.dir, 'lab_salt.txt')
        lab_setup.SETTINGS = os.path.join(self.dir, 'settings.json')
        lab_setup.SPOTIFY_CACHE = os.path.join(self.dir, '.cache')

        self.patcher = patch.object(paths_mod, 'base_dir', return_value=self.dir)
        self.patcher.start()
        return self

    def __exit__(self, *exc):
        self.patcher.stop()
        for k, v in self.saved_research.items():
            setattr(research, k, v)
        daemon_controller.SETTINGS_FILE = self.saved_settings_file
        for k, v in self.saved_lab.items():
            setattr(lab_setup, k, v)
        shutil.rmtree(self.dir, ignore_errors=True)


def _read_csv(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class ExperimentCompatibilityTests(unittest.TestCase):
    def test_runtime_model_mode_switch_and_session_provenance(self):
        with TempStudyEnv() as env:
            engine = StressEngine(dict(DEFAULT_SETTINGS))
            self.assertEqual(engine.model_mode, 'formula')
            engine.settings['model_mode'] = 'fitted'
            self.assertEqual(engine.reload_mode(), 'fitted')

            store = LiveStateStore()
            ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True)
            app = create_app(store, TOKEN, ui_dist=None, stage_a=StageA(None), controller=ctrl)
            client = TestClient(app)
            h = {'X-Aura-Token': TOKEN}

            client.post('/api/app/consent/grant', json={'participant_code': 'P01', 'store_queries': True}, headers=h)
            r_set = client.post('/api/app/settings', json={
                'model_mode': 'fitted',
                'study_condition': 'intervention',
                'ambient_enabled': False,
                'study_pressure': 'pressure',
                'study_block_id': 'P-B1',
                'study_order_row': '1',
            }, headers=h)
            self.assertEqual(r_set.status_code, 200)
            self.assertEqual(ctrl.engine.model_mode, 'fitted')
            self.assertEqual(ctrl.app_status()['study']['model_mode'], 'fitted')

            self.assertEqual(client.post('/api/app/recording/start', headers=h).status_code, 200)
            ctrl.poll_once(features={
                'keys_per_second': 3.0, 'error_rate': 0.05, 'mean_dwell': 0.12,
                'std_dwell': 0.02, 'mean_flight': 0.15, 'std_flight': 0.04,
                'flight_count': 8, 'mouse_distance': 600.0, 'mouse_clicks': 2,
            })
            self.assertEqual(client.post('/api/app/recording/stop', headers=h).status_code, 200)
            self.assertEqual(client.post('/api/app/recording/finalize', json={
                'perceived_stress': 4, 'mood': 6,
            }, headers=h).status_code, 200)

            exp = research.export_dataset(os.path.join(env.dir, 'exports'))
            rows = _read_csv(exp['sessions_csv'])
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['model_mode'], 'fitted')

    def test_start_recording_resets_overrides_simulation_and_yoked_index(self):
        with TempStudyEnv():
            store = LiveStateStore()
            ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True)
            app = create_app(store, TOKEN, ui_dist=None, stage_a=StageA(None), controller=ctrl)
            client = TestClient(app)
            h = {'X-Aura-Token': TOKEN}

            client.post('/api/app/consent/grant', json={'participant_code': 'P02', 'store_queries': True}, headers=h)
            client.post('/api/app/comfort', json={'view_mode_override': 'overwhelmed', 'auto_adapt': False}, headers=h)
            client.post('/api/simulate', json={'state': 'overwhelmed', 'duration_s': 45}, headers=h)
            client.post('/api/app/study/yoked', json={'policies': ['overwhelmed', 'focused']}, headers=h)
            app.state.hub.advance_yoked()
            self.assertEqual(app.state.hub.yoked_status()['index'], 1)

            client.post('/api/app/settings', json={'study_condition': 'yoked', 'ambient_enabled': False}, headers=h)
            self.assertEqual(client.post('/api/app/recording/start', headers=h).status_code, 200)
            try:
                self.assertEqual(ctrl.settings.get('view_mode_override'), '')
                self.assertTrue(ctrl.settings.get('auto_adapt'))
                self.assertEqual(ctrl._sim_ticks, 0)
                self.assertIsNone(app.state.hub.simulation_status())
                self.assertEqual(app.state.hub.yoked_status()['index'], 0)
            finally:
                ctrl._close_log(sync=False)

    def test_yoked_sync_selects_chronologically_latest_c2_session(self):
        with TempStudyEnv():
            research.give_consent('Z_OLD')
            old_c = research.ResearchCollector('Z_OLD', condition='intervention')
            old_c.log_search({'search_id': 'old1', 'query': 'q1', 'policy': 'fatigued'})
            old_c.end({'duration_s': 5})

            time.sleep(0.05)
            research.give_consent('A_NEW')
            new_c = research.ResearchCollector('A_NEW', condition='intervention')
            new_c.log_search({'search_id': 'new1', 'query': 'q2', 'policy': 'overwhelmed'})
            new_c.log_search({'search_id': 'new2', 'query': 'q3', 'policy': 'disoriented'})
            new_c.end({'duration_s': 5})

            # Force mtimes to make chronological order unambiguous even on coarse filesystems
            now = time.time()
            os.utime(old_c.session_path, (now - 120, now - 120))
            os.utime(new_c.session_path, (now - 10, now - 10))
            # Ensure filename timestamp also orders new_c after old_c
            old_renamed = os.path.join(os.path.dirname(old_c.session_path), '20261201-100000-aaaaaa.jsonl')
            new_renamed = os.path.join(os.path.dirname(new_c.session_path), '20261201-110000-bbbbbb.jsonl')
            os.replace(old_c.session_path, old_renamed)
            os.replace(new_c.session_path, new_renamed)

            store = LiveStateStore()
            ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True)
            app = create_app(store, TOKEN, ui_dist=None, stage_a=StageA(None), controller=ctrl)
            client = TestClient(app)
            r = client.post('/api/app/study/yoked', json={}, headers={'X-Aura-Token': TOKEN})
            self.assertEqual(r.status_code, 200)
            data = r.json()
            self.assertEqual(data['source'], '20261201-110000-bbbbbb.jsonl')
            self.assertEqual(data['schedule'], ['overwhelmed', 'disoriented'])

    def test_study_task_filtering_for_study0_and_study1(self):
        with TempStudyEnv():
            store = LiveStateStore()
            ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True)
            repo_fixtures = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'search_fixtures')
            chain = ProviderChain(FixtureProvider([repo_fixtures]))
            app = create_app(store, TOKEN, ui_dist=None, chain=chain, stage_a=StageA(None), controller=ctrl)
            client = TestClient(app)
            h = {'X-Aura-Token': TOKEN}

            # Blank -> all 12 in canonical order S1..S4
            r_all = client.get('/api/study', headers=h).json()
            self.assertEqual(len(r_all['tasks']), 12)
            self.assertEqual([t['task_set'] for t in r_all['tasks']], ['S1']*3 + ['S2']*3 + ['S3']*3 + ['S4']*3)

            # Set code -> 3 tasks
            client.post('/api/app/settings', json={'study_task_set': 'S2'}, headers=h)
            r_s2 = client.get('/api/study', headers=h).json()
            self.assertEqual([t['task_set'] for t in r_s2['tasks']], ['S2', 'S2', 'S2'])

            # Study 0 two-task comma list -> exact 2 tasks in given order
            client.post('/api/app/settings', json={
                'study_task_set': 'how-does-caffeine-affect-sleep,solid-state-drive-vs-hard-disk-drive',
            }, headers=h)
            r_s0 = client.get('/api/study', headers=h).json()
            self.assertEqual([t['id'] for t in r_s0['tasks']], [
                'how-does-caffeine-affect-sleep',
                'solid-state-drive-vs-hard-disk-drive',
            ])

            # Study 1 single task ID -> exact 1 task
            client.post('/api/app/settings', json={'study_task_set': 'how-to-treat-minor-burn'}, headers=h)
            r_s1 = client.get('/api/study', headers=h).json()
            self.assertEqual([t['id'] for t in r_s1['tasks']], ['how-to-treat-minor-burn'])

    def test_lab_setup_prepare_and_reset_v2_fields(self):
        with TempStudyEnv() as env:
            # Seed stale calibration + overrides
            lab_setup.save_settings({
                'participant_code': 'OLD',
                'is_calibrated': 1,
                'baseline_kps': 4.1,
                'view_mode_override': 'overwhelmed',
                'auto_adapt': False,
            })
            rc = lab_setup.cmd_prepare(argparse.Namespace(
                code='P05',
                condition='yoked',
                isolate_search=True,
                pressure='pressure',
                block_id='B2',
                task_set='S1',
                order_row='R3',
                keep_calibration=False,
                force=True,
                skip_sync_check=True,
            ))
            self.assertEqual(rc, 0)
            s = lab_setup.load_settings()
            self.assertEqual(s['participant_code'], 'P05')
            self.assertEqual(s['study_condition'], 'yoked')
            self.assertFalse(s['ambient_enabled'])
            self.assertEqual(s['study_pressure'], 'pressure')
            self.assertEqual(s['study_block_id'], 'B2')
            self.assertEqual(s['study_task_set'], 'S1')
            self.assertEqual(s['study_order_row'], 'R3')
            self.assertEqual(s['is_calibrated'], 0)
            self.assertEqual(s['baseline_kps'], 0.0)
            self.assertEqual(s['view_mode_override'], '')
            self.assertTrue(s['auto_adapt'])

            rc_reset = lab_setup.cmd_reset(argparse.Namespace(wipe_sessions=False))
            self.assertEqual(rc_reset, 0)
            s2 = lab_setup.load_settings()
            self.assertEqual(s2['participant_code'], '')
            self.assertEqual(s2['study_block_id'], '')
            self.assertEqual(s2['study_order_row'], '')
            self.assertEqual(s2['is_calibrated'], 0)

    def test_end_to_end_c2_then_c3_yoked_export_non_empty(self):
        with TempStudyEnv() as env:
            store = LiveStateStore()
            ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True)
            repo_fixtures = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'search_fixtures')
            chain = ProviderChain(FixtureProvider([repo_fixtures]))
            app = create_app(store, TOKEN, ui_dist=None, chain=chain, stage_a=StageA(None), controller=ctrl)
            client = TestClient(app)
            h = {'X-Aura-Token': TOKEN}

            client.post('/api/app/consent/grant', json={'participant_code': 'P11', 'store_queries': True}, headers=h)

            # Block 1: C2 State-aware
            client.post('/api/app/settings', json={
                'study_condition': 'intervention',
                'ambient_enabled': False,
                'study_pressure': 'pressure',
                'study_block_id': 'B1',
                'study_task_set': 'how-does-caffeine-affect-sleep',
                'study_order_row': 'R1',
            }, headers=h)
            client.post('/api/app/recording/start', headers=h)
            ctrl.poll_once()
            client.post('/api/study/task/start', json={'task_id': 'how-does-caffeine-affect-sleep'}, headers=h)
            client.post('/api/search', json={'query': 'caffeine sleep adenosine'}, headers=h)
            client.post('/api/behavior', json={'type': 'hesitation'}, headers=h)
            client.post('/api/study/task/end', headers=h)
            ans = {k: 45 for k in TLX_SUBSCALES}
            ans.update({'completed': True, 'success': 4, 'sam_valence': 6, 'sam_arousal': 5, 'sam_dominance': 6})
            client.post('/api/study/survey', json={
                'kind': 'task', 'task_id': 'how-does-caffeine-affect-sleep',
                'answers': ans, 'answer_text': 'Caffeine blocks adenosine receptors and reduces deep sleep.',
            }, headers=h)
            client.post('/api/study/survey', json={
                'kind': 'sus', 'answers': {'sus_items': [4, 2, 4, 2, 4, 2, 4, 2, 4, 2]},
            }, headers=h)
            client.post('/api/app/recording/stop', headers=h)
            client.post('/api/app/recording/finalize', json={'perceived_stress': 4, 'mood': 7}, headers=h)

            # Block 2: C3 Yoked replay synced from Block 1
            client.post('/api/app/lab/unlock', headers=h)
            r_y = client.post('/api/app/study/yoked', json={}, headers=h)
            self.assertEqual(r_y.status_code, 200)
            client.post('/api/app/settings', json={
                'study_condition': 'yoked',
                'ambient_enabled': False,
                'study_pressure': 'calm',
                'study_block_id': 'B2',
                'study_task_set': 'how-does-mri-imaging-work',
                'study_order_row': 'R1',
            }, headers=h)
            client.post('/api/app/recording/start', headers=h)
            ctrl.poll_once()
            client.post('/api/study/task/start', json={'task_id': 'how-does-mri-imaging-work'}, headers=h)
            client.post('/api/search', json={'query': 'how does mri work'}, headers=h)
            client.post('/api/study/task/end', headers=h)
            client.post('/api/study/survey', json={
                'kind': 'task', 'task_id': 'how-does-mri-imaging-work',
                'answers': ans, 'answer_text': 'MRI aligns protons with magnetic fields and radio pulses.',
            }, headers=h)
            client.post('/api/app/recording/stop', headers=h)
            client.post('/api/app/recording/finalize', json={'perceived_stress': 3, 'mood': 7}, headers=h)

            au = research.audit()
            self.assertTrue(au['chain_ok'])
            self.assertEqual(au['finalized'], 2)

            exp = research.export_dataset(os.path.join(env.dir, 'exports'))
            self.assertEqual(exp['sessions'], 2)
            for key in ('sessions_csv', 'ticks_csv', 'searches_csv', 'search_events_csv', 'tasks_csv', 'surveys_csv'):
                rows = _read_csv(exp[key])
                self.assertGreaterEqual(len(rows), 1, key)


if __name__ == '__main__':
    unittest.main()
