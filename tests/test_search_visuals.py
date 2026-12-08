"""Tests for grounded visual entity recognition, diagrams, and metrics."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.search.composer import Composer, template_spec
from backend.search.policy import POLICY_NAMES, get_policy
from backend.search.providers import (
    MediaCandidate,
    ProviderChain,
    SearchResult,
    Source,
    TavilyProvider,
    WikipediaProvider,
    _is_usable_image_url,
)
from backend.search.synthesis import sanitise
from backend.search.validator import validate_spec


MEDIA = [
    {
        'id': 'm1',
        'url': 'https://upload.wikimedia.org/wikipedia/commons/a/a4/Ada_Lovelace_portrait.jpg',
        'description': 'Ada Lovelace: English mathematician and writer.',
        'title': 'Ada Lovelace',
        'source': 'wikipedia',
        'domain': 'upload.wikimedia.org',
    },
    {
        'id': 'm2',
        'url': 'https://example.org/photos/analytical_engine.jpg',
        'description': 'Diagram of the Analytical Engine.',
        'title': 'Analytical Engine',
        'source': 'tavily',
        'domain': 'example.org',
    },
]

SOURCES = [
    {
        'id': 's1',
        'title': 'Ada Lovelace',
        'url': 'https://en.wikipedia.org/wiki/Ada_Lovelace',
        'snippet': 'Ada Lovelace was born in 1815 and wrote the first computer algorithm.',
        'content': 'Coffee has 95 mg of caffeine, espresso has 63 mg, and matcha has 70 mg per serving.',
    },
    {
        'id': 's2',
        'title': 'Caffeine comparison',
        'url': 'https://example.org/caffeine',
        'snippet': 'Brewed coffee averages 95 mg per 8 oz cup.',
        'content': '',
    },
]


class MediaParsingTests(unittest.TestCase):
    def test_junk_image_urls_filtered(self):
        self.assertFalse(_is_usable_image_url('https://site.com/favicon.ico'))
        self.assertFalse(_is_usable_image_url('https://site.com/assets/logo.png'))
        self.assertFalse(_is_usable_image_url('https://site.com/badge.svg'))
        self.assertFalse(_is_usable_image_url('ftp://site.com/photo.jpg'))
        self.assertTrue(_is_usable_image_url('https://upload.wikimedia.org/photo.jpg'))

    def test_tavily_parse_extracts_and_filters_images(self):
        data = {
            'results': [{'title': 'Ada', 'url': 'https://a.com/ada', 'content': 'Ada Lovelace bio.'}],
            'images': [
                {'url': 'https://a.com/logo.png', 'description': 'Site logo'},
                {'url': 'https://a.com/ada-portrait.jpg', 'description': 'Portrait of Ada Lovelace'},
                'https://a.com/babbage.jpg',
            ],
        }
        res = TavilyProvider.parse('Who is Ada Lovelace', data, 5)
        self.assertEqual(len(res.media), 2)
        self.assertEqual(res.media[0].id, 'm1')
        self.assertEqual(res.media[0].url, 'https://a.com/ada-portrait.jpg')
        self.assertIn('Ada Lovelace', res.media[0].description)
        self.assertEqual(res.media[1].url, 'https://a.com/babbage.jpg')

    def test_wikipedia_parse_extracts_pageimages(self):
        s = {'query': {'search': [{'pageid': 1}]}}
        x = {
            'query': {
                'pages': {
                    '1': {
                        'title': 'Ada Lovelace',
                        'extract': 'Augusta Ada King was an English mathematician.',
                        'fullurl': 'https://en.wikipedia.org/wiki/Ada_Lovelace',
                        'thumbnail': {
                            'source': 'https://upload.wikimedia.org/ada.jpg',
                            'width': 400,
                            'height': 500,
                        },
                    }
                }
            }
        }
        res = WikipediaProvider.parse('Ada Lovelace', s, x, 5)
        self.assertEqual(len(res.media), 1)
        self.assertEqual(res.media[0].url, 'https://upload.wikimedia.org/ada.jpg')
        self.assertEqual(res.media[0].source, 'wikipedia')

    def test_chain_merges_parallel_wikipedia_media_with_tavily(self):
        class FakeTavily:
            available = True

            def search(self, q, k=6):
                return SearchResult(
                    q, 'tavily',
                    [Source('s1', 'T', 'https://t.com', 'snip')],
                    media=[MediaCandidate('m1', 'https://t.com/pic.jpg', 'Web pic', '', 'tavily', 't.com')],
                )

        class FakeWikiWithLookup:
            def lookup_media(self, q, k=3):
                return [MediaCandidate('m1', 'https://upload.wikimedia.org/p.jpg', 'Wiki portrait', 'Person', 'wikipedia')]

        from backend.search.providers import FixtureProvider
        res = ProviderChain(FixtureProvider(['/nonexistent']), FakeTavily(), FakeWikiWithLookup()).search('Who is X')
        self.assertEqual(res.provider, 'tavily')
        self.assertEqual(len(res.media), 2)
        self.assertEqual(res.media[0].source, 'wikipedia')
        self.assertEqual(res.media[0].id, 'm1')
        self.assertEqual(res.media[1].id, 'm2')


class StageAVisualSanitiseTests(unittest.TestCase):
    def test_sanitise_resolves_media_and_rejects_invented_ids(self):
        raw = {
            'tldr': 'Ada Lovelace wrote the first computer algorithm.',
            'tldr_source_ids': ['s1'],
            'claims': [{'text': 'Ada Lovelace was born in 1815.', 'source_ids': ['s1'], 'importance': 3}],
            'intent': 'person',
            'entity': {
                'name': 'Ada Lovelace',
                'kind': 'person',
                'subtitle': 'English mathematician',
                'image_id': 'm1',
                'image_caption': 'Portrait of Ada Lovelace',
                'facts': [
                    {'label': 'Born', 'value': '1815', 'source_ids': ['s1']},
                    {'label': 'Fake', 'value': 'Invented', 'source_ids': ['s99']},
                ],
            },
            'gallery': [
                {'image_id': 'm1', 'caption': 'Duplicate of entity image'},
                {'image_id': 'm2', 'caption': 'Analytical Engine'},
                {'image_id': 'm99', 'caption': 'Hallucinated image'},
            ],
            'diagram': {
                'title': 'Algorithm Flow',
                'kind': 'flow',
                'nodes': [
                    {'id': 'n1', 'label': 'Input numbers', 'detail': 'Initial state', 'source_ids': ['s1']},
                    {'id': 'n2', 'label': 'Loop step', 'detail': 'Repeat operation', 'source_ids': ['s1']},
                    {'id': 'n3', 'label': 'Invented node', 'detail': 'Bad', 'source_ids': ['s99']},
                ],
                'edges': [{'from': 'n1', 'to': 'n2', 'label': 'feeds'}],
            },
            'metrics': {
                'title': 'Caffeine per cup',
                'unit': 'mg',
                'items': [
                    {'label': 'Coffee', 'value': 95, 'display': '95 mg', 'source_ids': ['s1']},
                    {'label': 'Hallucinated', 'value': 999, 'display': '999 mg', 'source_ids': ['s99']},
                ],
            },
        }
        out = sanitise(raw, ['s1', 's2'], media=MEDIA)
        self.assertEqual(out['intent'], 'person')
        self.assertEqual(out['entity']['image_url'], MEDIA[0]['url'])
        self.assertEqual(len(out['entity']['facts']), 1)
        self.assertEqual([g['image_id'] for g in out['gallery']], ['m2'])
        self.assertEqual(len(out['diagram']['nodes']), 2)
        self.assertEqual(len(out['metrics']['items']), 1)

    def test_hallucinated_image_id_becomes_null(self):
        raw = {
            'tldr': 'Test.',
            'tldr_source_ids': ['s1'],
            'claims': [{'text': 'Test claim.', 'source_ids': ['s1']}],
            'entity': {'name': 'X', 'kind': 'person', 'subtitle': 'Creator', 'image_id': 'm999', 'facts': []},
        }
        out = sanitise(raw, ['s1'], media=MEDIA)
        self.assertIsNone(out['entity']['image_url'])


class ValidatorAndComposerVisualTests(unittest.TestCase):
    def _stage_a_full(self, intent='person'):
        return {
            'tldr': 'Ada Lovelace was an English mathematician born in 1815.',
            'tldr_source_ids': ['s1'],
            'claims': [
                {'id': 'c1', 'text': 'Ada Lovelace was born in 1815.', 'source_ids': ['s1'], 'importance': 3},
                {'id': 'c2', 'text': 'Coffee has 95 mg of caffeine and espresso has 63 mg.', 'source_ids': ['s1'], 'importance': 2},
            ],
            'key_entities': ['Ada Lovelace'],
            'comparison_axes': [],
            'steps': [],
            'intent': intent,
            'entity': {
                'name': 'Ada Lovelace', 'kind': 'person', 'subtitle': 'English mathematician',
                'image_id': 'm1', 'image_url': MEDIA[0]['url'], 'image_caption': 'Ada Lovelace',
                'image_source': 'wikipedia', 'image_domain': 'upload.wikimedia.org',
                'facts': [
                    {'label': 'Born', 'value': '1815', 'source_ids': ['s1']},
                    {'label': 'Field', 'value': 'Mathematics', 'source_ids': ['s1']},
                    {'label': 'Known for', 'value': 'First algorithm', 'source_ids': ['s1']},
                ],
            },
            'gallery': [{'image_id': 'm2', 'url': MEDIA[1]['url'], 'caption': 'Engine', 'source': 'tavily', 'domain': 'example.org'}],
            'diagram': {
                'title': 'How it works', 'kind': 'flow',
                'nodes': [
                    {'id': 'n1', 'label': 'Step A', 'detail': 'First', 'source_ids': ['s1']},
                    {'id': 'n2', 'label': 'Step B', 'detail': 'Second', 'source_ids': ['s1']},
                    {'id': 'n3', 'label': 'Step C', 'detail': 'Third', 'source_ids': ['s1']},
                    {'id': 'n4', 'label': 'Step D', 'detail': 'Fourth', 'source_ids': ['s1']},
                ],
                'edges': [{'from': 'n1', 'to': 'n2', 'label': ''}],
            },
            'metrics': {
                'title': 'Caffeine', 'unit': 'mg',
                'items': [
                    {'label': 'Coffee', 'value': 95, 'display': '95 mg', 'source_ids': ['s1']},
                    {'label': 'Espresso', 'value': 63, 'display': '63 mg', 'source_ids': ['s1']},
                    {'label': 'Fake', 'value': 777, 'display': '777 mg', 'source_ids': ['s1']},
                ],
            },
        }

    def test_overwhelmed_visual_budget_and_modes(self):
        sa = self._stage_a_full(intent='person')
        raw = {
            'components': [
                {'type': 'AnswerCard', 'props': {}},
                {'type': 'EntityCard', 'props': {}},
                {'type': 'VisualDiagram', 'props': {}},
                {'type': 'MetricVisual', 'props': {}},
                {'type': 'SourceList', 'props': {}},
            ]
        }
        spec, rep = validate_spec(raw, sa, get_policy('overwhelmed'), SOURCES, 'Ada Lovelace')
        vis = [c for c in spec['components'] if c['type'] in ('EntityCard', 'VisualDiagram', 'MetricVisual')]
        self.assertEqual([c['type'] for c in vis], ['EntityCard'])
        self.assertEqual(vis[0]['props']['variant'], 'compact')
        self.assertEqual(len(vis[0]['props']['facts']), 1)
        self.assertEqual(vis[0]['props']['gallery'], [])
        self.assertTrue(any('visual_budget' in d for d in rep['dropped']))

    def test_metric_visual_drops_ungrounded_numbers(self):
        sa = self._stage_a_full(intent='quantitative')
        raw = {'components': [{'type': 'AnswerCard', 'props': {}}, {'type': 'MetricVisual', 'props': {}}, {'type': 'SourceList', 'props': {}}]}
        spec, rep = validate_spec(raw, sa, get_policy('focused'), SOURCES, 'caffeine')
        mv = next(c for c in spec['components'] if c['type'] == 'MetricVisual')
        self.assertEqual([it['label'] for it in mv['props']['items']], ['Coffee', 'Espresso'])
        self.assertEqual(mv['props']['mode'], 'bars')
        self.assertEqual(rep['ungrounded_before_fix'], 1)

    def test_entity_card_placed_in_side_for_split_policies(self):
        sa = self._stage_a_full(intent='person')
        spec, _ = validate_spec(template_spec(sa, get_policy('focused'), SOURCES), sa, get_policy('focused'), SOURCES)
        self.assertEqual(spec['topology'], 'split')
        ent = next(c for c in spec['components'] if c['type'] == 'EntityCard')
        self.assertEqual(ent['region'], 'side')
        self.assertEqual(ent['props']['variant'], 'standard')

    def test_composer_surfaces_visual_if_llm_omits_it(self):
        class StubLLM:
            key = 'k'

            def complete_json(self, messages, **kw):
                return {'components': [{'type': 'AnswerCard', 'props': {}}, {'type': 'SourceList', 'props': {}}]}, 'stub'

        sa = self._stage_a_full(intent='person')
        out = Composer(StubLLM()).compose('Ada Lovelace', sa, SOURCES, get_policy('focused'), {'state': 'focused'})
        types = [c['type'] for c in out['components']]
        self.assertIn('EntityCard', types)
        self.assertEqual(types[-1], 'SourceList')

    def test_all_policies_render_cleanly_with_visuals(self):
        sa = self._stage_a_full(intent='process')
        for name in POLICY_NAMES:
            pol = get_policy(name)
            spec, rep = validate_spec(template_spec(sa, pol, SOURCES, ['q']), sa, pol, SOURCES, 'q', ['q'])
            self.assertFalse(rep['missing_required'], (name, rep['missing_required']))

    def test_visual_preference_synthesizes_grounded_diagram_when_missing(self):
        from backend.search.preferences import apply_preference
        plain_sa = {
            'tldr': 'GPS uses satellites and signal timing.',
            'tldr_source_ids': ['s1'],
            'claims': [
                {'id': 'c1', 'text': 'Satellites broadcast timing signals.', 'source_ids': ['s1'], 'importance': 3},
                {'id': 'c2', 'text': 'Receivers compute distance from travel time.', 'source_ids': ['s1'], 'importance': 2},
            ],
            'key_entities': [], 'comparison_axes': [], 'steps': [],
        }
        pol = apply_preference(get_policy('focused'), {
            'preferred_widgets': ['VisualDiagram'],
            'visual_budget': 2,
        })
        spec, rep = validate_spec(template_spec(plain_sa, pol, SOURCES, ['q']), plain_sa, pol, SOURCES, 'q', ['q'])
        self.assertIn('VisualDiagram', [c['type'] for c in spec['components']])
        self.assertTrue(rep['truth_invariant'])

    def test_all_twelve_study_fixtures_render_grounded_visuals(self):
        import json
        fix_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'search_fixtures')
        files = sorted(f for f in os.listdir(fix_dir) if f.endswith('.json'))
        self.assertEqual(len(files), 12)
        for fn in files:
            with open(os.path.join(fix_dir, fn), encoding='utf-8') as f:
                fx = json.load(f)
            sa = fx['stageA']
            for pname in POLICY_NAMES:
                pol = get_policy(pname)
                spec, rep = validate_spec(template_spec(sa, pol, fx['sources'], [fx['query']]),
                                          sa, pol, fx['sources'], fx['query'], [fx['query']])
                self.assertTrue(rep['truth_invariant'], (fn, pname))
                self.assertEqual(rep['ungrounded_before_fix'], 0, (fn, pname, rep['grounding_failures']))
                self.assertTrue(
                    any(c['type'] in ('VisualDiagram', 'MetricVisual') for c in spec['components']),
                    (fn, pname),
                )


if __name__ == '__main__':
    unittest.main()
