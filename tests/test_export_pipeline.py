"""End-to-end tests for participant code flow, logging accuracy, and CSV/ZIP exports."""
import csv
import io
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import paths as paths_mod
from backend import research
from backend.daemon_controller import AuraController
from backend.firebase_sync import FirebaseSync
from backend.search.live_state import LiveStateStore
from backend.search.providers import FixtureProvider, ProviderChain
from backend.search.server import create_app
from backend.search.synthesis import StageA
from backend.study_metrics import TLX_SUBSCALES

TOKEN = 'tok-export'


class TempEnv:
    def __enter__(self):
        self.dir = tempfile.mkdtemp(prefix='aura_export_pipe_')
        self.saved = {k: getattr(research, k) for k in ('DATA_ROOT', 'CONSENT_FILE', 'SALT_FILE', 'SESSIONS_DIR')}
        research.DATA_ROOT = os.path.join(self.dir, 'data')
        research.CONSENT_FILE = os.path.join(research.DATA_ROOT, 'consent.json')
        research.SALT_FILE = os.path.join(research.DATA_ROOT, '.salt')
        research.SESSIONS_DIR = os.path.join(research.DATA_ROOT, 'sessions')
        self.fx_dir = os.path.join(self.dir, 'fixtures')
        os.makedirs(self.fx_dir, exist_ok=True)
        for tid, q, ttext in (
            ('t-one', 'how does caffeine affect sleep', 'Explain caffeine sleep'),
            ('t-two', 'solid state drive vs hard disk drive', 'Compare SSD vs HDD'),
        ):
            with open(os.path.join(self.fx_dir, tid + '.json'), 'w', encoding='utf-8') as f:
                json.dump({
                    'id': tid,
                    'task_set': 'S1',
                    'type': 'explain',
                    'query': q,
                    'task': ttext,
                    'sources': [
                        {'id': 's1', 'title': 'Doc', 'url': 'https://www.example.org/doc', 'snippet': 'abc', 'content': 'abc'}
                    ],
                    'stageA': {
                        'tldr': 'Short summary.',
                        'tldr_source_ids': ['s1'],
                        'claims': [{'id': 'c1', 'text': 'Short summary.', 'source_ids': ['s1'], 'importance': 3}],
                        'key_entities': ['caffeine'],
                        'comparison_axes': ['speed'],
                        'steps': [],
                        'used_llm': True,
                        'model': 'pinned',
                    },
                }, f)
        self.patcher = patch.object(paths_mod, 'base_dir', return_value=self.dir)
        self.patcher.start()
        return self

    def __exit__(self, *exc):
        self.patcher.stop()
        for k, v in self.saved.items():
            setattr(research, k, v)
        shutil.rmtree(self.dir, ignore_errors=True)


def _read_csv(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class ExportPipelineTests(unittest.TestCase):
    def test_full_recording_lifecycle_and_export_accuracy(self):
        with TempEnv() as env:
            store = LiveStateStore()
            ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True)
            # Note: Settings.__init__ uses SETTINGS_FILE computed at import time; keep persist=True for consent/sessions
            # but avoid polluting workspace settings.json by restoring participant_code in finally.
            orig_code = ctrl.settings.get('participant_code', '')
            try:
                chain = ProviderChain(FixtureProvider([env.fx_dir]))
                app = create_app(store, TOKEN, ui_dist=None, chain=chain, stage_a=StageA(None), controller=ctrl)
                client = TestClient(app)
                h = {'X-Aura-Token': TOKEN}

                # 1. Consent + participant code -> pseudonym visibility
                r_con = client.post('/api/app/consent/grant', json={'participant_code': 'P07', 'store_queries': True}, headers=h)
                self.assertEqual(r_con.status_code, 200)
                con_info = r_con.json()
                expected_pseudo = research.pseudonym('P07')
                self.assertEqual(con_info['participant_code'], 'P07')
                self.assertEqual(con_info['pseudonym'], expected_pseudo)
                self.assertFalse(con_info['pseudonym_mismatch'])

                # Pseudonym mismatch blocks start_recording
                ctrl.settings.data['participant_code'] = 'P99'
                self.assertTrue(ctrl.consent_info()['pseudonym_mismatch'])
                r_bad_start = client.post('/api/app/recording/start', headers=h)
                self.assertEqual(r_bad_start.status_code, 403)
                ctrl.settings.data['participant_code'] = 'P07'

                # Configure study metadata including order_row
                client.post('/api/app/settings', json={
                    'study_condition': 'intervention',
                    'ambient_enabled': False,
                    'study_pressure': 'pressure',
                    'study_block_id': 'B1',
                    'study_task_set': 'S1',
                    'study_order_row': 'R2',
                }, headers=h)

                # 2. Start recording and log ticks
                r_start = client.post('/api/app/recording/start', headers=h)
                self.assertEqual(r_start.status_code, 200)
                feats = {'keys_per_second': 3.5, 'error_rate': 0.04, 'mean_dwell': 0.11,
                         'std_dwell': 0.02, 'mean_flight': 0.14, 'std_flight': 0.03,
                         'flight_count': 10, 'mouse_distance': 500.0, 'mouse_clicks': 2}
                ctrl.poll_once(features=feats)
                ctrl.poll_once(features=feats)
                rec_st = ctrl.recording_status()
                self.assertGreaterEqual(rec_st['ticks_logged'], 2)
                self.assertEqual(rec_st['tick_errors'], 0)

                # 3. Typing telemetry + Search + Behavior + Search interaction events
                client.post('/api/telemetry/typing', json={
                    'events': [
                        {'d': 100.0, 'u': 190.0, 'k': 'n'},
                        {'d': 250.0, 'u': 340.0, 'k': 'n'},
                        {'d': 410.0, 'u': 500.0, 'k': 'n'},
                    ],
                    'now': 520.0,
                }, headers=h)
                app.state.hub.tick()
                r_task1 = client.post('/api/study/task/start', json={'task_id': 't-one'}, headers=h)
                self.assertEqual(r_task1.status_code, 200)

                r_srch = client.post('/api/search', json={'query': 'how does caffeine affect sleep'}, headers=h)
                self.assertEqual(r_srch.status_code, 200)
                sid = r_srch.json()['search_id']

                for btype in ('scroll_thrash', 'hover_abandon', 'rage_click', 'backtrack'):
                    self.assertEqual(client.post('/api/behavior', json={'type': btype}, headers=h).status_code, 200)
                for kind in ('source_open', 'facet', 'followup', 'clarifier'):
                    r_ev = client.post('/api/search/event', json={'kind': kind, 'search_id': sid, 'target': 'x'}, headers=h)
                    self.assertEqual(r_ev.status_code, 200)
                    self.assertTrue(r_ev.json()['recorded'])

                self.assertEqual(client.post('/api/study/task/end', headers=h).status_code, 200)
                ans = {k: 50 for k in TLX_SUBSCALES}
                ans.update({'completed': True, 'success': 4, 'sam_valence': 6, 'sam_arousal': 5, 'sam_dominance': 6})
                self.assertEqual(client.post('/api/study/survey', json={
                    'kind': 'task', 'task_id': 't-one', 'answers': ans, 'answer_text': 'Caffeine blocks adenosine.'
                }, headers=h).status_code, 200)
                self.assertEqual(client.post('/api/study/survey', json={
                    'kind': 'sus', 'answers': {'sus_items': [4, 2, 4, 2, 4, 2, 4, 2, 4, 2]}
                }, headers=h).status_code, 200)

                # Start second task and leave it open across finalize -> should auto-abandon
                self.assertEqual(client.post('/api/study/task/start', json={'task_id': 't-two'}, headers=h).status_code, 200)
                self.assertEqual(client.post('/api/app/recording/stop', headers=h).status_code, 200)
                self.assertEqual(client.post('/api/app/recording/finalize', json={
                    'perceived_stress': 5, 'mood': 6, 'note': 'Felt fine', 'reflection': 'Steady pace.'
                }, headers=h).status_code, 200)
                self.assertIsNone(app.state.research.active_task_id())

                # 4. Lookup endpoint & Audit
                r_lk = client.get('/api/app/study/pseudonym?code=p07', headers=h)
                self.assertEqual(r_lk.status_code, 200)
                self.assertEqual(r_lk.json()['pseudonym'], expected_pseudo)
                self.assertEqual(r_lk.json()['sessions']['finalized'], 1)

                # 5. Export to folder and verify all 6 CSVs + manifest
                r_exp = client.post('/api/app/study/export', json={}, headers=h)
                self.assertEqual(r_exp.status_code, 200)
                exp = r_exp.json()
                self.assertEqual(exp['sessions'], 1)
                self.assertEqual(exp['participants'], 1)
                self.assertTrue(exp['all_chains_ok'])

                sess_rows = _read_csv(exp['sessions_csv'])
                self.assertEqual(len(sess_rows), 1)
                self.assertEqual(sess_rows[0]['pseudonym'], expected_pseudo)
                self.assertEqual(sess_rows[0]['order_row'], 'R2')
                self.assertEqual(sess_rows[0]['complete'], 'True')
                self.assertEqual(sess_rows[0]['chain_ok'], 'True')
                self.assertEqual(sess_rows[0]['search_searches'], '1')
                self.assertEqual(sess_rows[0]['search_sus_mean'], '75.0')

                tick_rows = _read_csv(exp['ticks_csv'])
                self.assertGreaterEqual(len(tick_rows), 2)
                for tr in tick_rows:
                    self.assertEqual(tr['pseudonym'], expected_pseudo)
                    self.assertEqual(tr['condition'], 'intervention')
                    self.assertEqual(tr['pressure'], 'pressure')
                    self.assertEqual(tr['block_id'], 'B1')
                    self.assertLess(float(tr['t']), 60.0)

                search_rows = _read_csv(exp['searches_csv'])
                self.assertEqual(len(search_rows), 1)
                self.assertEqual(search_rows[0]['order_row'], 'R2')
                self.assertEqual(search_rows[0]['source_domains'], 'example.org')
                self.assertNotEqual(search_rows[0]['typing_mean_dwell'], '')

                ev_rows = _read_csv(exp['search_events_csv'])
                ev_kinds = {e['kind'] for e in ev_rows}
                for expected_k in ('scroll_thrash', 'hover_abandon', 'rage_click', 'backtrack',
                                   'source_open', 'facet', 'followup', 'clarifier'):
                    self.assertIn(expected_k, ev_kinds)
                self.assertTrue(all(e['order_row'] == 'R2' for e in ev_rows))

                task_rows = _read_csv(exp['tasks_csv'])
                lifecycle = [(r['task_id'], r['event']) for r in task_rows if r['event'] != 'metrics']
                self.assertEqual(lifecycle,
                                 [('t-one', 'start'), ('t-one', 'end'), ('t-two', 'start'), ('t-two', 'abandon')])
                # Post-task outcome row (efficiency, baseline, typing error rate)
                metrics = [r for r in task_rows if r['event'] == 'metrics']
                self.assertEqual([r['task_id'] for r in metrics], ['t-one'])
                self.assertNotEqual(metrics[0]['efficiency'], '')
                self.assertTrue(all(r['order_row'] == 'R2' for r in task_rows))

                sv_rows = _read_csv(exp['surveys_csv'])
                self.assertEqual(len(sv_rows), 2)
                self.assertEqual(sv_rows[0]['task_set'], 'S1')
                self.assertEqual(sv_rows[0]['order_row'], 'R2')

                with open(exp['manifest_json'], encoding='utf-8') as mf:
                    manifest = json.load(mf)
                self.assertEqual(manifest['pseudonyms'], [expected_pseudo])
                self.assertNotIn('P07', json.dumps(manifest))

                # 6. Export ZIP
                r_zip = client.get('/api/app/study/export.zip', headers=h)
                self.assertEqual(r_zip.status_code, 200)
                self.assertEqual(r_zip.headers['X-Aura-Export-Sessions'], '1')
                with zipfile.ZipFile(io.BytesIO(r_zip.content)) as zf:
                    self.assertIn('export_manifest.json', zf.namelist())
                    self.assertIn('ticks.csv', zf.namelist())
            finally:
                ctrl._close_log(sync=False)
                ctrl.settings.data['participant_code'] = orig_code

    def test_incomplete_sessions_dedupe_purge_and_firebase_metadata(self):
        with TempEnv() as env:
            research.give_consent('P10')
            c1 = research.ResearchCollector('P10', condition='yoked', metadata={
                'ambient_enabled': False, 'pressure': 'calm', 'block_id': 'B3',
                'task_set': 'S2', 'order_row': 'R4', 'pinned_model': 'openai/gpt-4.1-nano',
            })
            c1.log_tick(0.5, 25.0, 0, {'keys_per_second': 2.0})
            c1.log_search({'search_id': 's1', 'query': 'q', 'condition': None})
            c1.log_task('start', 't1', 'Task', pressure=None, block_id='', task_set=None)
            c1.set_journal('A note mentioning "summary" inside text' + 'x' * 5000, 'Reflection')
            c1.end({'duration_s': 10.0, 'avg': 25.0, 'peak': 25.0})

            # Duplicate copy of c1 under another filename -> dedupe=True must emit only 1 session
            dup_path = c1.session_path.replace('.jsonl', '_copy.jsonl')
            shutil.copyfile(c1.session_path, dup_path)

            # Incomplete session (no summary)
            c2 = research.ResearchCollector('P10', condition='control')
            c2.log_tick(0.2, 15.0, 0, {'keys_per_second': 1.0})
            c2.close()

            au = research.audit()
            self.assertEqual(au['sessions'], 3)
            self.assertEqual(au['finalized'], 2)
            self.assertEqual(au['incomplete'], 1)

            exp_default = research.export_dataset(os.path.join(env.dir, 'exp1'))
            self.assertEqual(exp_default['sessions'], 1)
            self.assertEqual(exp_default['skipped'], 1)

            # Non-clobbering metadata check
            s_rows = _read_csv(exp_default['searches_csv'])
            self.assertEqual(s_rows[0]['condition'], 'yoked')
            t_rows = _read_csv(exp_default['tasks_csv'])
            self.assertEqual(t_rows[0]['pressure'], 'calm')
            self.assertEqual(t_rows[0]['block_id'], 'B3')
            self.assertEqual(t_rows[0]['task_set'], 'S2')

            # Include incomplete
            exp_inc = research.export_dataset(os.path.join(env.dir, 'exp2'), include_incomplete=True)
            self.assertEqual(exp_inc['sessions'], 2)
            sess_rows = _read_csv(exp_inc['sessions_csv'])
            self.assertEqual(sorted(r['complete'] for r in sess_rows), ['False', 'True'])

            # FirebaseSync _finalised & metadata
            self.assertTrue(FirebaseSync._finalised(c1.session_path))
            self.assertFalse(FirebaseSync._finalised(c2.session_path))
            hdr, ticks, summ = research._read_session(c1.session_path)
            fs = FirebaseSync.__new__(FirebaseSync)
            fs._uid = 'u1'
            doc = fs.build_document(hdr, ticks, summ)
            self.assertEqual(doc['order_row'], 'R4')
            self.assertEqual(doc['block_id'], 'B3')
            self.assertEqual(doc['pressure'], 'calm')

            # purge_all removes .synced markers too
            with open(c1.session_path + '.synced', 'w', encoding='utf-8') as mf:
                mf.write('1')
            removed = research.purge_all()
            self.assertEqual(removed, 3)
            self.assertFalse(os.path.exists(c1.session_path + '.synced'))


if __name__ == '__main__':
    unittest.main()
