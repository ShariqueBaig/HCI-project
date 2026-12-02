"""Offline technical evaluation of the Aura Search "facts, then form" pipeline.

For every recorded study task (search_fixtures/) and every presentation policy
(neutral + 5 states) this script runs Stage A once (state-blind) and Stage B
per policy, then measures:

  * truth invariance   -- share of specs whose referenced claim ids are a
                          subset of the Stage A claim ids (target 100 %)
  * ungrounded phrases -- phrases the validator had to remove/replace
  * layout divergence  -- Jaccard distance of each layout's widget set from
                          the neutral (prompt-only) layout, words shown,
                          claims shown, topology
  * Stage B latency    -- composer time (ms)

Usage:
    python experiments/offline_eval.py               # template composer, no network
    python experiments/offline_eval.py --llm --runs 3   # OpenRouter Stage A + B
Writes paper/data/offline_eval_<mode>.json
"""
import argparse
import json
import os
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend.search.composer import Composer  # noqa: E402
from backend.search.policy import get_policy  # noqa: E402
from backend.search.providers import FixtureProvider  # noqa: E402
from backend.search.synthesis import StageA  # noqa: E402
from backend.search.validator import referenced_claims  # noqa: E402

POLICIES = ('neutral', 'focused', 'overwhelmed', 'fatigued', 'energized', 'disoriented')


def words_shown(spec, stage_a):
    """Approximate words on screen: answer text plus the text of every claim shown."""
    n = 0
    for c in spec.get('components', []):
        p = c.get('props') or {}
        if c.get('type') == 'AnswerCard' and isinstance(p.get('text'), str):
            n += len(p['text'].split())
    texts = {c['id']: c['text'] for c in stage_a.get('claims', [])}
    for cid in referenced_claims(spec):
        n += len(texts.get(cid, '').split())
    return n


def jaccard_distance(a, b):
    a, b = set(a), set(b)
    return 0.0 if not (a | b) else 1 - len(a & b) / len(a | b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--llm', action='store_true', help='use OpenRouter for Stage A and Stage B')
    ap.add_argument('--model', default=None, help='pin a single OpenRouter model id')
    ap.add_argument('--runs', type=int, default=1)
    args = ap.parse_args()

    llm = None
    if args.llm:
        import backend.llm_controller as lc
        if args.model:
            lc.MODELS[:] = [args.model]
        llm = lc.LLMController()
    fixtures = FixtureProvider()
    tasks = fixtures.list()
    rows = []
    for run in range(args.runs):
        stage_a_engine = StageA(llm)
        composer = Composer(llm)
        for t in tasks:
            res = fixtures.search(t['query'], task_id=t['id'])
            sources = [s.to_dict() for s in res.sources]
            t0 = time.perf_counter()
            a = stage_a_engine.run(t['query'], sources)
            ms_a = round((time.perf_counter() - t0) * 1000)
            a_ids = {c['id'] for c in a.get('claims', [])}
            neutral_widgets = None
            for pname in POLICIES:
                pol = get_policy(pname)
                spec = composer.compose(t['query'], a, sources, pol, use_llm=bool(llm),
                                        state_summary={'state': pname, 'confidence': 0.8, 'why': []})
                shown = set(referenced_claims(spec))
                widgets = [c['type'] for c in spec.get('components', [])]
                if pname == 'neutral':
                    neutral_widgets = widgets
                rep = spec.get('report') or {}
                rows.append({
                    'run': run, 'task': t['id'], 'policy': pname,
                    'stageA_llm': bool(a.get('used_llm')), 'stageA_model': a.get('model'),
                    'stageB_source': spec.get('source'), 'stageB_model': spec.get('model'),
                    'n_claims': len(a_ids), 'claims_shown': len(shown),
                    'invariant': shown <= a_ids,
                    'ungrounded_removed': int(rep.get('ungrounded_before_fix') or 0),
                    'widgets': widgets, 'n_widgets': len(widgets),
                    'topology': spec.get('topology'),
                    'words': words_shown(spec, a),
                    'divergence_vs_neutral': round(jaccard_distance(widgets, neutral_widgets), 3),
                    'ms_stageA': ms_a, 'ms_stageB': spec.get('ms'),
                })

    def agg(policy):
        r = [x for x in rows if x['policy'] == policy]
        return {
            'n': len(r),
            'invariance_rate': round(sum(x['invariant'] for x in r) / len(r), 3),
            'ungrounded_removed_total': sum(x['ungrounded_removed'] for x in r),
            'words_mean': round(statistics.mean(x['words'] for x in r), 1),
            'claims_shown_mean': round(statistics.mean(x['claims_shown'] for x in r), 2),
            'widgets_mean': round(statistics.mean(x['n_widgets'] for x in r), 2),
            'divergence_mean': round(statistics.mean(x['divergence_vs_neutral'] for x in r), 3),
            'topologies': sorted({x['topology'] for x in r}),
            'ms_stageB_median': statistics.median(x['ms_stageB'] or 0 for x in r),
            'stageB_llm_share': round(sum(x['stageB_source'] == 'llm' for x in r) / len(r), 2),
        }

    summary = {p: agg(p) for p in POLICIES}
    overall = {
        'specs': len(rows),
        'tasks': len(tasks),
        'runs': args.runs,
        'invariance_rate': round(sum(x['invariant'] for x in rows) / len(rows), 3),
        'ungrounded_removed_total': sum(x['ungrounded_removed'] for x in rows),
        'specs_needing_repair': sum(1 for x in rows if x['ungrounded_removed'] > 0),
        'ms_stageA_median': statistics.median(x['ms_stageA'] for x in rows),
        'ms_stageB_p50': statistics.median(x['ms_stageB'] or 0 for x in rows),
        'ms_stageB_p90': sorted(x['ms_stageB'] or 0 for x in rows)[int(0.9 * (len(rows) - 1))],
        'stageA_models': sorted({str(x['stageA_model']) for x in rows}),
        'stageB_models': sorted({str(x['stageB_model']) for x in rows}),
    }
    out_dir = os.path.join(ROOT, 'paper', 'data')
    os.makedirs(out_dir, exist_ok=True)
    mode = 'llm' if llm else 'template'
    path = os.path.join(out_dir, 'offline_eval_{}.json'.format(mode))
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'overall': overall, 'per_policy': summary, 'rows': rows}, f, indent=1)
    print(json.dumps({'overall': overall, 'per_policy': summary}, indent=1))
    print('wrote', path)


if __name__ == '__main__':
    main()
