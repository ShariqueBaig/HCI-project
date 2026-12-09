"""Verification tests for pre-trial study fixes and literature-aligned tokens."""
import csv
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from backend import research
from backend.daemon_controller import AuraController, V2_DEFAULTS
from backend.search.composer import Composer
from backend.search.hub import StateHub
from backend.search.live_state import LiveStateStore, build_snapshot
from backend.search.policy import get_policy, policy_for
from backend.search.providers import FixtureProvider, ProviderChain
from backend.search.research_bridge import ResearchBridge
from backend.search.server import create_app
from backend.search.synthesis import StageA
from backend.study_metrics import TLX_SUBSCALES, compute_raw_tlx


class LiteratureTokenTests(unittest.TestCase):
    def test_default_polarity_is_light(self):
        # Piepenbrock et al. (2013, 2014): positive polarity default
        self.assertEqual(V2_DEFAULTS['theme'], 'light')

    def test_typography_and_target_scales_match_literature_bounds(self):
        # Rello et al. (2016) + WCAG 1.4.12: 1.5 <= lineHeight < 1.8; WCAG 2.5.5 AAA: >=44px at 36px base
        for name in ('neutral', 'focused', 'overwhelmed', 'fatigued', 'energized', 'disoriented'):
            lh = get_policy(name)['tokens']['lineHeight']
            self.assertGreaterEqual(lh, 1.5, name)
            self.assertLess(lh, 1.8, name)
        for name in ('overwhelmed', 'fatigued'):
            ts = get_policy(name)['tokens']['targetScale']
            self.assertGreaterEqual(36.0 * ts, 44.0, name)
        self.assertGreater(get_policy('fatigued')['tokens']['typographyScale'],
                           get_policy('overwhelmed')['tokens']['typographyScale'])


class ConditionDecouplingAndYokedTests(unittest.TestCase):
    def test_ambient_isolation_disables_dnd_and_nudges_without_disabling_search(self):
        ctrl = AuraController(standalone=True, persist=False)
        ctrl.update_engine_settings({'study_condition': 'intervention', 'ambient_enabled': False})
        ctrl.engine.smoothed = 85.0
        feats = {'keys_per_second': 6.0, 'error_rate': 0.25, 'mean_dwell': 0.22,
                 'mean_flight': 0.09, 'std_flight': 0.12, 'flight_count': 8,
                 'mouse_distance': 16000, 'mouse_clicks': 12}
        ctrl.poll_once(features=feats, now=1000.0)
        ctrl.poll_once(features=feats, now=1020.0)
        self.assertFalse(ctrl._blocking())
        self.assertIsNone(ctrl._active_nudge)
        self.assertEqual(ctrl.live_state.get()['condition'], 'intervention')

    def test_auto_music_volume_defaults_across_all_tiers(self):
        for k in ('vol_calm', 'vol_mild', 'vol_elev'):
            self.assertIn(k, V2_DEFAULTS)
        ctrl = AuraController(standalone=True, persist=False)
        ctrl._audio_available = lambda: True
        ctrl.update_engine_settings({'study_condition': 'intervention', 'ambient_enabled': True})
        ctrl.set_comfort(auto_music=True)
        feats = {'keys_per_second': 2.5, 'error_rate': 0.02, 'mean_dwell': 0.10,
                 'mean_flight': 0.16, 'std_flight': 0.03, 'flight_count': 8,
                 'mouse_distance': 400.0, 'mouse_clicks': 1}
        for score, expected_vol in ((10.0, 70), (45.0, 55), (75.0, 35)):
            ctrl.engine.smoothed = score
            ctrl.poll_once(features=feats, now=1000.0)
            self.assertEqual(ctrl._vol_target, expected_vol)

    def test_yoked_condition_uses_schedule_and_ignores_user_state(self):
        store = LiveStateStore()
        store.set(build_snapshot(score=12.0, tier=0, features={}, condition='yoked', calibrated=True))
        hub = StateHub(store)
        hub.set_yoked_schedule(['overwhelmed', 'energized'], source='test-trace')
        snap1 = hub.tick(now=100.0)
        self.assertTrue(snap1['adaptive'])
        self.assertEqual(snap1['policy']['name'], 'overwhelmed')
        hub.advance_yoked()
        snap2 = hub.tick(now=101.0)
        self.assertEqual(snap2['policy']['name'], 'energized')
        self.assertEqual(policy_for('overwhelmed', 'yoked', yoked_policy='fatigued')['name'], 'fatigued')


class FrozenStageAAndPinnedComposerTests(unittest.TestCase):
    def test_pinned_model_and_zero_temp_passed_to_llm(self):
        calls = []

        class SpyLLM:
            key = 'k'

            def complete_json(self, messages, **kwargs):
                calls.append(kwargs)
                return {'topology': 'stack', 'components': [
                    {'type': 'AnswerCard', 'props': {'text': 'SSDs are fast.'}},
                    {'type': 'SourceList', 'props': {'source_ids': ['s1']}},
                ]}, kwargs.get('models', ['default'])[0]

        stage_a = {'tldr': 'SSDs are fast.', 'tldr_source_ids': ['s1'],
                   'claims': [{'id': 'c1', 'text': 'SSDs are fast.', 'source_ids': ['s1'], 'importance': 3}],
                   'key_entities': [], 'comparison_axes': [], 'steps': []}
        sources = [{'id': 's1', 'title': 'SSD', 'url': 'https://e/ssd', 'snippet': ''}]
        spec = Composer(SpyLLM()).compose('ssd', stage_a, sources, get_policy('focused'),
                                          pinned_model='openai/gpt-4.1-nano', temperature=0.0)
        self.assertEqual(calls[0]['models'][0], 'openai/gpt-4.1-nano')
        self.assertEqual(calls[0]['temperature'], 0.0)
        self.assertEqual(spec['model'], 'openai/gpt-4.1-nano')

    def test_frozen_stage_a_in_fixture_skips_synthesis(self):
        class FailStageA:
            def run(self, query, sources):
                raise AssertionError('Should use frozen Stage A from fixture')

        with tempfile.TemporaryDirectory() as tmp:
            fx_path = os.path.join(tmp, 't1.json')
            with open(fx_path, 'w', encoding='utf-8') as f:
                json.dump({
                    'id': 't1', 'task_set': 'S1', 'type': 'explain',
                    'query': 'test q', 'task': 'Explain: test',
                    'sources': [{'id': 's1', 'title': 'Doc', 'url': 'https://e/1', 'snippet': 'abc', 'content': 'abc'}],
                    'stageA': {
                        'tldr': 'Frozen claim text.', 'tldr_source_ids': ['s1'],
                        'claims': [{'id': 'c1', 'text': 'Frozen claim text.', 'source_ids': ['s1'], 'importance': 3}],
                        'key_entities': [], 'comparison_axes': [], 'steps': [], 'used_llm': True, 'model': 'pinned',
                    },
                }, f)
            store = LiveStateStore()
            store.set(build_snapshot(score=20, tier=0, features={}, condition='intervention', calibrated=True))
            app = create_app(store, 'tok', chain=ProviderChain(FixtureProvider([tmp])),
                             stage_a=FailStageA(), composer=Composer(None))
            client = TestClient(app)
            r = client.post('/api/search', json={'query': 'test q'}, headers={'X-Aura-Token': 'tok'})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()['stageA']['tldr'], 'Frozen claim text.')
            self.assertTrue(r.json()['stageA'].get('frozen'))


class RawTlxAndMetadataExportTests(unittest.TestCase):
    def test_six_subscale_raw_tlx_and_pressure_export(self):
        tmp = tempfile.mkdtemp(prefix='aura_tlx_')
        saved = {k: getattr(research, k) for k in ('DATA_ROOT', 'CONSENT_FILE', 'SALT_FILE', 'SESSIONS_DIR')}
        try:
            research.DATA_ROOT = os.path.join(tmp, 'data')
            research.CONSENT_FILE = os.path.join(research.DATA_ROOT, 'consent.json')
            research.SALT_FILE = os.path.join(research.DATA_ROOT, '.salt')
            research.SESSIONS_DIR = os.path.join(research.DATA_ROOT, 'sessions')
            research.give_consent('P99')
            col = research.ResearchCollector('P99', condition='yoked', metadata={
                'ambient_enabled': False, 'pressure': 'pressure', 'block_id': 'B2',
                'task_set': 'S2', 'order_row': '3', 'pinned_model': 'openai/gpt-4.1-nano',
            })
            bridge = ResearchBridge(lambda: col)
            bridge.start_task('t1', 'Explain something', pressure='pressure', block_id='B2', task_set='S2', time_limit_s=120)
            bridge.mark_timeout()
            stats = bridge.end_task()
            self.assertEqual(stats['time_limit_s'], 120)
            ans = {k: 60 for k in TLX_SUBSCALES}
            ans.update({'completed': True, 'success': 4, 'sam_valence': 5, 'sam_arousal': 7, 'sam_dominance': 4})
            res = bridge.record_survey('task', ans, task_id='t1', answer_text='A concise valid answer.', task_stats=stats)
            self.assertEqual(res['raw_tlx'], 60.0)
            self.assertEqual(compute_raw_tlx(ans), 60.0)
            col.end({'duration_s': 125})
            out = research.export_dataset(os.path.join(tmp, 'exports'))
            with open(out['surveys_csv'], encoding='utf-8', newline='') as f:
                sv = list(csv.DictReader(f))[0]
            self.assertEqual(sv['raw_tlx'], '60.0')
            self.assertEqual(sv['tlx_temporal'], '60.0')
            self.assertEqual(sv['pressure'], 'pressure')
            self.assertEqual(sv['block_id'], 'B2')
            with open(out['tasks_csv'], encoding='utf-8', newline='') as f:
                t_rows = list(csv.DictReader(f))
            self.assertEqual(t_rows[-1]['timed_out'], 'True')
        finally:
            for k, v in saved.items():
                setattr(research, k, v)
            shutil.rmtree(tmp, ignore_errors=True)


class StudyFixtureCompletenessTests(unittest.TestCase):
    def test_twelve_study_fixtures_across_four_sets(self):
        fix_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'search_fixtures')
        files = sorted(f for f in os.listdir(fix_dir) if f.endswith('.json'))
        self.assertGreaterEqual(len(files), 12)
        sets = {}
        for fn in files:
            with open(os.path.join(fix_dir, fn), encoding='utf-8') as f:
                d = json.load(f)
            self.assertIn(d.get('task_set'), ('S1', 'S2', 'S3', 'S4'), fn)
            self.assertIn(d.get('type'), ('explain', 'compare', 'how-to'), fn)
            self.assertTrue(d.get('answer_key'), fn)
            self.assertGreaterEqual(len(d.get('sources') or []), 3, fn)
            self.assertGreaterEqual(len((d.get('stageA') or {}).get('claims') or []), 3, fn)
            sets.setdefault(d['task_set'], set()).add(d['type'])
        for s in ('S1', 'S2', 'S3', 'S4'):
            self.assertEqual(sets.get(s), {'explain', 'compare', 'how-to'}, s)


class WindowLaunchTests(unittest.TestCase):
    def test_edge_app_launch_omits_create_no_window_and_uses_new_window(self):
        from unittest.mock import MagicMock, patch
        import subprocess
        from backend.search import window as win_mod

        fake_proc = MagicMock()
        fake_proc.poll.return_value = None
        with patch.object(win_mod, '_has_pywebview', return_value=False), \
             patch.object(win_mod, '_edge_path', return_value=r'C:\Edge\msedge.exe'), \
             patch.object(win_mod.subprocess, 'Popen', return_value=fake_proc) as popen_mock:
            method = win_mod.open_search_window('http://127.0.0.1:8765/?t=abc', force_new=True)
        self.assertEqual(method, 'edge-app')
        args, kwargs = popen_mock.call_args
        self.assertIn('--new-window', args[0])
        self.assertIn('--app=http://127.0.0.1:8765/?t=abc', args[0])
        self.assertNotEqual(kwargs.get('creationflags', 0), getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000))


if __name__ == '__main__':
    unittest.main()
