"""Tests for per-state layout preferences, contrasting alternatives, and dynamic customization."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from backend.daemon_controller import AuraController
from backend.search.composer import Composer
from backend.search.live_state import LiveStateStore, build_snapshot
from backend.search.policy import get_policy
from backend.search.preferences import (
    ALTERNATIVE_PRESETS,
    apply_preference,
    pick_contrasting_presets,
    sanitise_preference,
    synthesize_preference,
)
from backend.search.providers import FixtureProvider, MediaCandidate, ProviderChain, SearchResult, Source
from backend.search.server import create_app
from backend.search.synthesis import StageA

TOKEN = 'tok-pref'


class PreferenceUnitTests(unittest.TestCase):
    def test_sanitise_clamps_and_protects_core_widgets(self):
        p = sanitise_preference({
            'confirmed': True,
            'topology': 'invalid',
            'density': 'sparse',
            'answer_word_budget': 999,
            'max_key_facts': 0,
            'visual_budget': 9,
            'hidden_widgets': ['AnswerCard', 'SourceList', 'BreathingNudge'],
            'preferred_widgets': ['BreathingNudge', 'KeyFactsList'],
            'typography_scale': 5.0,
        })
        self.assertIsNone(p['topology'])
        self.assertEqual(p['density'], 'sparse')
        self.assertEqual(p['answer_word_budget'], 200)
        self.assertEqual(p['max_key_facts'], 2)
        self.assertEqual(p['visual_budget'], 3)
        self.assertEqual(p['hidden_widgets'], ['BreathingNudge'])
        self.assertEqual(p['preferred_widgets'], ['KeyFactsList'])
        self.assertEqual(p['typography_scale'], 1.35)

    def test_apply_preference_overlays_policy_per_state(self):
        base = get_policy('overwhelmed')
        pol = apply_preference(base, {
            'confirmed': True,
            'topology': 'split',
            'compact_sources': True,
            'hidden_widgets': ['BreathingNudge'],
            'visual_budget': 2,
        })
        self.assertEqual(pol['topology'], 'split')
        self.assertTrue(pol['compact_sources'])
        self.assertNotIn('BreathingNudge', pol['allowed_widgets'])
        self.assertNotIn('BreathingNudge', pol['required_widgets'])
        self.assertFalse(pol['proactive']['breathing_nudge'])
        self.assertEqual(pol['visual_budget'], 2)
        self.assertIn(':pref:', pol['cache_key'])

    def test_contrasting_presets_returns_three_distinct_options(self):
        alts = pick_contrasting_presets(get_policy('overwhelmed'), count=3)
        self.assertEqual(len(alts), 3)
        self.assertEqual(len({a['id'] for a in alts}), 3)
        self.assertEqual(len({a['preference']['palette'] for a in ALTERNATIVE_PRESETS}), 4)

    def test_palette_card_style_font_family_propagate_to_tokens(self):
        base = get_policy('focused')
        pol = apply_preference(base, {
            'confirmed': True,
            'palette': 'emerald',
            'card_style': 'minimal',
            'font_family': 'serif',
        })
        self.assertEqual(pol['tokens']['palette'], 'emerald')
        self.assertEqual(pol['tokens']['cardStyle'], 'minimal')
        self.assertEqual(pol['tokens']['fontFamily'], 'serif')

    def test_synthesize_preference_offline_combines_chips_and_keywords(self):
        pref = synthesize_preference(
            get_policy('focused'),
            issues=['too_much_text', 'hide_extra_prompts'],
            feedback='Please put sources on the side in a split layout and show diagrams',
            llm=None,
        )
        self.assertFalse(pref['confirmed'])
        self.assertEqual(pref['topology'], 'split')
        self.assertEqual(pref['answer_word_budget'], 55)
        self.assertIn('BreathingNudge', pref['hidden_widgets'])
        self.assertIn('VisualDiagram', pref['preferred_widgets'])


class PreferenceEndpointTests(unittest.TestCase):
    def setUp(self):
        class DualWiki:
            def search(self, q, k=5):
                if 'ada' in q.lower():
                    return SearchResult(
                        q, 'wikipedia',
                        [Source('s1', 'Ada Lovelace', 'https://en.wikipedia.org/wiki/Ada_Lovelace', 's',
                                'Ada Lovelace was an English mathematician born in 1815 who wrote the first algorithm.')],
                        media=[MediaCandidate('m1', 'https://upload.wikimedia.org/ada.jpg',
                                              'Portrait of Ada Lovelace', 'Ada Lovelace', 'wikipedia', 'upload.wikimedia.org')],
                    )
                return SearchResult(
                    q, 'wikipedia',
                    [Source('s1', 'Salary negotiation', 'https://en.wikipedia.org/wiki/Negotiation', 's',
                            'Prepare market salary data before negotiating. Focus on total compensation and timing.')],
                    media=[],
                )

        class NoTavily:
            available = False

        self.store = LiveStateStore()
        self.ctrl = AuraController(standalone=True, persist=False, live_state=self.store)
        chain = ProviderChain(FixtureProvider(['/nonexistent']), NoTavily(), DualWiki())
        self.client = TestClient(create_app(
            self.store, TOKEN, ui_dist=None, chain=chain,
            stage_a=StageA(None), composer=Composer(None), controller=self.ctrl,
        ))
        self.h = {'X-Aura-Token': TOKEN}

    def _live(self, score, tier, condition='intervention'):
        self.store.set(build_snapshot(score=score, tier=tier, features={}, condition=condition, calibrated=True))

    def test_sticky_preference_sticks_and_adapts_to_new_content_with_image(self):
        self._live(85, 2, 'intervention')  # overwhelmed
        # Search 1: no image
        r1 = self.client.post('/api/search', json={'query': 'how to negotiate salary'}, headers=self.h).json()
        self.assertEqual(r1['policy']['name'], 'overwhelmed')
        self.assertEqual(r1['spec']['topology'], 'stepper')
        self.assertNotIn('EntityCard', [c['type'] for c in r1['spec']['components']])

        # User requests 3 alternatives & saves split layout without BreathingNudge
        alts = self.client.post('/api/search/{}/alternatives'.format(r1['search_id']), json={}, headers=self.h)
        self.assertEqual(alts.status_code, 200)
        self.assertEqual(len(alts.json()['alternatives']), 3)
        for alt in alts.json()['alternatives']:
            self.assertTrue(alt['spec']['report']['truth_invariant'])

        save = self.client.post('/api/layout-preferences', json={
            'state': 'overwhelmed',
            'search_id': r1['search_id'],
            'action': 'custom',
            'preference': {
                'label': 'Split Calm',
                'topology': 'split',
                'compact_sources': True,
                'hidden_widgets': ['BreathingNudge'],
                'visual_budget': 2,
            },
        }, headers=self.h)
        self.assertEqual(save.status_code, 200)
        self.assertEqual(save.json()['spec']['topology'], 'split')
        self.assertNotIn('BreathingNudge', [c['type'] for c in save.json()['spec']['components']])

        # Search 2: Ada Lovelace (has portrait!) -> preference sticks AND EntityCard dynamically appears
        r2 = self.client.post('/api/search', json={'query': 'Who is Ada Lovelace'}, headers=self.h).json()
        self.assertEqual(r2['spec']['topology'], 'split')
        types2 = [c['type'] for c in r2['spec']['components']]
        self.assertIn('EntityCard', types2)
        self.assertNotIn('BreathingNudge', types2)
        self.assertTrue(r2['policy'].get('preference_confirmed'))

        # Reset restores default overwhelmed stepper
        rst = self.client.post('/api/layout-preferences/reset', json={
            'state': 'overwhelmed', 'search_id': r2['search_id'],
        }, headers=self.h)
        self.assertEqual(rst.status_code, 200)
        self.assertEqual(rst.json()['spec']['topology'], 'stepper')
        self.assertEqual(rst.json()['preferences'], {})

    def test_customize_endpoint_and_study_isolation(self):
        self._live(20, 0, 'intervention')  # focused
        r = self.client.post('/api/search', json={'query': 'how to negotiate salary'}, headers=self.h).json()
        cust = self.client.post('/api/search/{}/customize'.format(r['search_id']), json={
            'state': 'focused',
            'issues': ['too_much_text', 'single_column'],
            'feedback': 'Make text larger',
        }, headers=self.h)
        self.assertEqual(cust.status_code, 200)
        d = cust.json()
        self.assertEqual(d['spec']['topology'], 'stack')
        self.assertEqual(d['policy']['answer_word_budget'], 55)

        # Tweaking a base alternative preserves its palette/topology while adding requested tweaks
        tweak = self.client.post('/api/search/{}/customize'.format(r['search_id']), json={
            'state': 'focused',
            'issues': ['palette_amber', 'font_serif'],
            'feedback': '',
            'base_preference': {
                'label': 'Structured Split',
                'topology': 'split',
                'palette': 'ocean',
                'compact_sources': True,
            },
        }, headers=self.h)
        self.assertEqual(tweak.status_code, 200)
        td = tweak.json()
        self.assertEqual(td['spec']['topology'], 'split')
        self.assertEqual(td['spec']['tokens']['palette'], 'amber')
        self.assertEqual(td['spec']['tokens']['fontFamily'], 'serif')

        # Save preference for neutral/focused, then switch to Control A -> preference must be ignored
        self.client.post('/api/layout-preferences', json={
            'state': 'neutral',
            'preference': {'topology': 'split', 'label': 'My Split'},
        }, headers=self.h)
        self.client.post('/api/app/settings', json={'study_condition': 'control'}, headers=self.h)
        self._live(20, 0, 'control')
        self.ctrl._hub.tick()
        r_ctrl = self.client.post('/api/search', json={'query': 'how to negotiate salary'}, headers=self.h).json()
        self.assertEqual(r_ctrl['spec']['topology'], 'stack')
        save_ctrl = self.client.post('/api/layout-preferences', json={
            'state': 'neutral', 'preference': {'topology': 'split'},
        }, headers=self.h)
        self.assertEqual(save_ctrl.status_code, 403)

    def test_followup_resolution_and_image_filter_and_research_export(self):
        import csv
        import shutil
        import tempfile
        from backend import research
        from backend.search.providers import _is_usable_image_url
        from tests.test_experiment_compatibility import TempStudyEnv

        self.assertTrue(_is_usable_image_url('https://faculty.iba.edu.pk/images/avatar/afshan.jpg'))
        self.assertFalse(_is_usable_image_url('https://site.com/default-avatar.png'))
        self.assertFalse(_is_usable_image_url('https://site.com/favicon.ico'))

        self._live(20, 0, 'intervention')
        r = self.client.post('/api/search', json={'query': 'Who is Ada Lovelace'}, headers=self.h).json()
        fu = self.client.post('/api/search/{}/followup'.format(r['search_id']), json={
            'question': 'what did she invent?',
        }, headers=self.h)
        self.assertEqual(fu.status_code, 200)
        self.assertIn('ada lovelace', fu.json()['resolved_query'].lower())

        with TempStudyEnv() as env:
            research.give_consent('P99')
            c = research.ResearchCollector('P99', condition='intervention')
            c.log_search({'search_id': 's1', 'query': 'q', 'layout_customized': True, 'layout_palette': 'emerald'})
            c.log_search_event('layout_pref_custom', 's1', target='focused')
            c.log_search_event('why_layout_open', 's1', target='focused')
            c.log_search_event('save_takeaway', 's1', target='q')
            c.log_search_event('followup_bar', 's1', target='q2')
            c.end({'duration_s': 5})
            exp = research.export_dataset(os.path.join(env.dir, 'exports'))
            with open(exp['searches_csv'], encoding='utf-8', newline='') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]['layout_customized'], 'True')
            self.assertEqual(rows[0]['layout_palette'], 'emerald')
            with open(exp['search_events_csv'], encoding='utf-8', newline='') as f:
                kinds = {row['kind'] for row in csv.DictReader(f)}
            self.assertTrue({'layout_pref_custom', 'why_layout_open', 'save_takeaway', 'followup_bar'} <= kinds)


if __name__ == '__main__':
    unittest.main()
