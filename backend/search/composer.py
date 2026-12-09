"""Stage B: state-conditioned GenUI composer ("then form").

Input: Stage A (canonical claims, state-blind), the active policy, and a short
state summary. Output: a widget spec that may only *select, order and
condense* Stage A -- never add facts (validator.py enforces it).

Two paths, same output shape:
  * LLM  -- the model chooses widgets/props within the policy (OpenRouter JSON).
  * template -- a deterministic layout per policy; used offline, when the LLM
    fails, and to fill any required widget the LLM left out.

For the prompt-only condition (policy 'neutral') the LLM is *not* told the
user's state, so C1 (prompt-only GenUI) vs C2 (state-aware GenUI) differ only
in the state input -- the core comparison of the study.
"""
import json
import time

from backend.search.validator import VISUAL_WIDGETS, normalise_layout, validate_spec, visual_priority

WIDGET_CATALOG = {
    'AnswerCard': '{"text": condensed answer (<= word budget, only facts from the claims), "claim_ids": [...]}',
    'KeyFactsList': '{"title": short heading, "claim_ids": [ids in display order]}',
    'GuidedSteps': '{"title": short heading, "steps": [step index (int, into stage_a.steps) | '
                   '{"text": short imperative from the claims, "claim_ids": [...]}]}',
    'ComparisonTable': '{"columns": [options being compared], "rows": [{"axis": dimension, '
                       '"cells": [one short phrase per column, only facts from the claims]}], "claim_ids": [...]}',
    'ProsCons': '{"subject": what is evaluated, "pros": [claim_ids], "cons": [claim_ids]}',
    'Timeline': '{"items": [{"label": short date/phase, "claim_id": id}]}',
    'SourceList': '{"source_ids": [...], "compact": true|false}',
    'FacetChips': '{"facets": [values copied from key_entities or comparison_axes]}',
    'FollowUpChips': '{"queries": [2-4 natural next searches]}',
    'ClarifierChips': '{"question": one short question, "options": [2-4 short answers]}',
    'QueryTrail': '{} (filled by the system with recent searches)',
    'BreathingNudge': '{} (a small calm-down prompt)',
    'ReadAloud': '{} (a read-aloud button for the answer)',
    'EntityCard': '{} (filled by the system from stage_a.entity; include when stage_a.entity is present)',
    'VisualDiagram': '{} (filled by the system from stage_a.diagram; include when stage_a.diagram is present)',
    'MetricVisual': '{} (filled by the system from stage_a.metrics; include when stage_a.metrics is present)',
}

SYSTEM = (
    "You design the results page of a search engine as a JSON layout made of predefined widgets. "
    "The facts were already extracted (stage_a); you may only SELECT, ORDER and CONDENSE them. "
    "Never add facts, numbers, names or advice that are not in stage_a. Refer to facts by claim_id. "
    "Obey the policy exactly: use only allowed_widgets, include every required widget, respect "
    "answer_word_budget, max_key_facts, max_primary_options, and visual_budget, and match the tone. "
    "When stage_a includes entity, diagram, or metrics, include the corresponding visual widget(s) "
    "(EntityCard, VisualDiagram, MetricVisual) up to policy.visual_budget. "
    "If user_layout_preferences is present, follow its topology, preferred_widgets, compact_sources, and custom_note while staying strictly within policy bounds and stage_a facts. "
    "Return ONLY JSON: {\"topology\": \"stack\"|\"split\"|\"stepper\", \"components\": "
    "[{\"type\": widget, \"region\": \"main\"|\"side\", \"props\": {...}}], "
    "\"custom_widget\": null or {\"title\": str, \"html\": self-contained HTML+inline JS, no external "
    "resources} (ONLY if policy.allow_custom_widget and an interactive view genuinely helps), "
    "\"rationale\": one sentence on why this layout fits}. "
    "topology: stack = one column; split = main column plus a side column; stepper = one guided column."
)


def _compact_stage_a(stage_a):
    out = {
        'tldr': stage_a.get('tldr', ''),
        'intent': stage_a.get('intent', 'general'),
        'claims': [{'id': c['id'], 'text': c['text'], 'importance': c['importance']}
                   for c in stage_a.get('claims', [])],
        'steps': list(enumerate(stage_a.get('steps', []))),
        'key_entities': stage_a.get('key_entities', []),
        'comparison_axes': stage_a.get('comparison_axes', []),
    }
    if stage_a.get('entity'):
        e = stage_a['entity']
        out['entity'] = {'name': e.get('name'), 'kind': e.get('kind'),
                         'has_image': bool(e.get('image_url')), 'n_facts': len(e.get('facts') or [])}
    if stage_a.get('diagram'):
        d = stage_a['diagram']
        out['diagram'] = {'title': d.get('title'), 'kind': d.get('kind'),
                          'n_nodes': len(d.get('nodes') or [])}
    if stage_a.get('metrics'):
        m = stage_a['metrics']
        out['metrics'] = {'title': m.get('title'), 'n_items': len(m.get('items') or [])}
    return out


def build_messages(query, stage_a, sources, policy, state_summary=None, history=None):
    pol = {k: policy[k] for k in ('name', 'answer_word_budget', 'reading_level', 'max_primary_options',
                                   'max_key_facts', 'visual_budget', 'required_widgets', 'allowed_widgets',
                                   'density', 'tone', 'show_facets', 'show_sources_inline', 'proactive',
                                   'allow_custom_widget', 'topology') if k in policy}
    payload = {
        'query': query,
        'policy': pol,
        'widget_props': {w: WIDGET_CATALOG[w] for w in policy['allowed_widgets'] if w in WIDGET_CATALOG},
        'stage_a': _compact_stage_a(stage_a),
        'sources': [{'id': s['id'], 'title': s.get('title', '')} for s in sources],
    }
    # Fixed parts first, changing parts last (prefix caching): earlier searches,
    # then the user's state. History is one line per earlier search.
    if history:
        payload['earlier_searches'] = list(history)[-10:]
    if policy.get('user_preference'):
        pref = policy['user_preference']
        pref_view = {k: pref[k] for k in ('label', 'preferred_widgets', 'hidden_widgets', 'compact_sources', 'custom_note')
                     if pref.get(k) not in (None, '', [])}
        if pref_view:
            payload['user_layout_preferences'] = pref_view
    if state_summary:
        payload['user_state'] = state_summary       # omitted for the prompt-only condition
    return [{'role': 'system', 'content': SYSTEM},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]


# ----------------------------------------------------------------- templates --

def _by_importance(stage_a, n, min_imp=1):
    cl = [c for c in stage_a.get('claims', []) if c['importance'] >= min_imp]
    cl = sorted(cl, key=lambda c: -c['importance'])[:n]
    order = {c['id']: i for i, c in enumerate(stage_a.get('claims', []))}
    return [c['id'] for c in sorted(cl, key=lambda c: order[c['id']])]


def _first_sentence(text):
    for sep in ('. ', '? ', '! '):
        if sep in text:
            return text.split(sep)[0] + sep.strip()
    return text


def _pick_visual_widgets(stage_a, policy):
    """Return ordered list of available, allowed visual widgets up to policy.visual_budget."""
    budget = int(policy.get('visual_budget', 2))
    if budget <= 0:
        return []
    allowed = set(policy.get('allowed_widgets', []))
    pref_w = set((policy.get('user_preference') or {}).get('preferred_widgets') or [])
    has_diag = bool(isinstance(stage_a.get('diagram'), dict)
                    and len(stage_a['diagram'].get('nodes') or []) >= 2)
    if not has_diag and 'VisualDiagram' in pref_w:
        has_diag = len(stage_a.get('steps') or []) >= 2 or len(stage_a.get('claims') or []) >= 2
    avail = {
        'EntityCard': bool(isinstance(stage_a.get('entity'), dict) and stage_a['entity'].get('name')
                           and (stage_a['entity'].get('image_url') or stage_a['entity'].get('facts'))),
        'VisualDiagram': has_diag,
        'MetricVisual': bool(isinstance(stage_a.get('metrics'), dict)
                             and (stage_a['metrics'].get('items') or [])),
    }
    picked = []
    for w in visual_priority(stage_a.get('intent')):
        if w in allowed and avail.get(w):
            picked.append(w)
            if len(picked) >= budget:
                break
    return picked


def template_spec(stage_a, policy, sources, trail=None):
    """Deterministic layout for a policy, in raw (pre-validation) spec form."""
    name = policy['name']
    steps = stage_a.get('steps', [])
    src = [s['id'] for s in sources]
    tldr = stage_a.get('tldr', '')
    axes, ents = stage_a.get('comparison_axes', []), stage_a.get('key_entities', [])
    C = []

    def add(t, props=None, region='main'):
        C.append({'type': t, 'region': region, 'props': props or {}})

    def step_widget(n, title):
        if steps:
            add('GuidedSteps', {'title': title, 'steps': list(range(min(n, len(steps))))})
        else:
            add('GuidedSteps', {'title': title,
                                'steps': [{'claim_ids': [i]} for i in _by_importance(stage_a, n, 2)]})

    visuals = _pick_visual_widgets(stage_a, policy)
    if policy.get('user_preference'):
        allowed = set(policy.get('allowed_widgets') or [])
        pref = policy['user_preference']
        preferred = set(pref.get('preferred_widgets') or [])
        topology = policy.get('topology', 'stack')
        compact_src = policy.get('compact_sources')
        if compact_src is None:
            compact_src = (topology == 'split' or policy.get('density') == 'sparse')
        if 'QueryTrail' in allowed and trail:
            add('QueryTrail')
        if 'EntityCard' in visuals and topology != 'split':
            add('EntityCard')
        ans_text = _first_sentence(tldr) if policy.get('answer_word_budget', 120) <= 60 else tldr
        add('AnswerCard', {'text': ans_text})
        for vw in visuals:
            if vw != 'EntityCard':
                add(vw)
        if 'ReadAloud' in (policy.get('required_widgets') or []) and 'ReadAloud' in allowed:
            add('ReadAloud')
        if 'GuidedSteps' in allowed and (steps or 'GuidedSteps' in preferred or topology == 'stepper'):
            step_cap = 3 if policy.get('density') == 'sparse' else 8
            step_widget(step_cap, 'Start here' if steps else 'Key points')
        if 'KeyFactsList' in allowed and (not steps or 'KeyFactsList' in preferred or topology != 'stepper'):
            add('KeyFactsList', {'title': 'Key facts',
                                 'claim_ids': _by_importance(stage_a, policy.get('max_key_facts', 6))})
        facets = (axes + ents)[:8]
        if policy.get('show_facets') and 'FacetChips' in allowed and facets:
            add('FacetChips', {'facets': facets}, region='side' if topology == 'split' else 'main')
        if (policy.get('proactive') or {}).get('clarifiers') and 'ClarifierChips' in allowed and len(axes) >= 2:
            add('ClarifierChips', {'question': 'What matters most to you?', 'options': axes[:4]})
        if (policy.get('proactive') or {}).get('breathing_nudge') and 'BreathingNudge' in allowed:
            add('BreathingNudge')
        if 'FollowUpChips' in preferred and 'FollowUpChips' in allowed and (ents or axes):
            q_base = ents[0] if ents else ''
            fqs = ['{} {}'.format(q_base, a).strip() for a in (axes + ents[1:])[:3] if a]
            if fqs:
                add('FollowUpChips', {'queries': fqs}, region='side' if topology == 'split' else 'main')
        if 'EntityCard' in visuals and topology == 'split':
            add('EntityCard', region='side')
        src_cap = 3 if policy.get('density') == 'sparse' else len(src)
        add('SourceList', {'source_ids': src[:src_cap], 'compact': bool(compact_src)},
            region='side' if topology == 'split' else 'main')
        return {'topology': topology, 'components': C,
                'rationale': 'Customized {} layout.'.format(pref.get('label') or policy['label'].lower())}

    if name == 'overwhelmed':
        if 'EntityCard' in visuals:
            add('EntityCard')
        add('AnswerCard', {'text': _first_sentence(tldr)})
        for vw in visuals:
            if vw != 'EntityCard':
                add(vw)
        step_widget(3, 'Start here' if steps else 'What matters most')
        add('BreathingNudge')
        add('SourceList', {'source_ids': src[:3], 'compact': True})
        topology = 'stepper'
    elif name == 'fatigued':
        if 'EntityCard' in visuals:
            add('EntityCard')
        add('AnswerCard', {'text': tldr})
        for vw in visuals:
            if vw != 'EntityCard':
                add(vw)
        add('ReadAloud')
        add('KeyFactsList', {'title': 'In short', 'claim_ids': _by_importance(stage_a, 4, 2)})
        add('SourceList', {'source_ids': src, 'compact': True})
        topology = 'stack'
    elif name == 'disoriented':
        add('QueryTrail')
        if 'EntityCard' in visuals:
            add('EntityCard')
        add('AnswerCard', {'text': tldr})
        for vw in visuals:
            if vw != 'EntityCard':
                add(vw)
        if steps:
            step_widget(5, 'Step by step')
        else:
            add('KeyFactsList', {'title': 'Key facts', 'claim_ids': _by_importance(stage_a, 5)})
        if len(axes) >= 2:
            add('ClarifierChips', {'question': 'What matters most to you?', 'options': axes[:4]})
        add('SourceList', {'source_ids': src})
        topology = 'stack'
    elif name == 'energized':
        add('AnswerCard', {'text': tldr})
        for vw in visuals:
            if vw != 'EntityCard':
                add(vw)
        facets = (axes + ents)[:8]
        if facets:
            add('FacetChips', {'facets': facets})
        if steps:
            step_widget(8, 'Steps')
        add('KeyFactsList', {'title': 'Explore the facts', 'claim_ids': _by_importance(stage_a, 10)})
        if 'EntityCard' in visuals:
            add('EntityCard', region='side')
        add('SourceList', {'source_ids': src}, region='side')
        topology = 'split'
    elif name == 'focused':
        add('AnswerCard', {'text': tldr})
        for vw in visuals:
            if vw != 'EntityCard':
                add(vw)
        if steps:
            step_widget(8, 'Steps')
        add('KeyFactsList', {'title': 'Key facts', 'claim_ids': _by_importance(stage_a, 10)})
        if 'EntityCard' in visuals:
            add('EntityCard', region='side')
        add('SourceList', {'source_ids': src, 'compact': True}, region='side')
        topology = 'split'
    else:   # neutral / prompt-only
        if 'EntityCard' in visuals:
            add('EntityCard')
        add('AnswerCard', {'text': tldr})
        for vw in visuals:
            if vw != 'EntityCard':
                add(vw)
        if steps:
            step_widget(8, 'Steps')
        add('KeyFactsList', {'title': 'Key facts', 'claim_ids': _by_importance(stage_a, policy['max_key_facts'])})
        add('SourceList', {'source_ids': src})
        topology = 'stack'
    return {'topology': topology, 'components': C,
            'rationale': 'Template layout for the {} rules.'.format(policy['label'].lower())}


def _merge_required(spec, report, stage_a, policy, sources, query, trail):
    """Add required widgets the LLM left out, taken from the template."""
    missing = list(report.get('missing_required') or [])
    present = {c['type'] for c in spec['components']}
    pro = policy.get('proactive', {})
    if pro.get('clarifiers') and len(stage_a.get('comparison_axes', [])) >= 2 and 'ClarifierChips' not in present:
        missing.append('ClarifierChips')
    if pro.get('breathing_nudge') and 'BreathingNudge' not in present:
        missing.append('BreathingNudge')
    facets_available = stage_a.get('key_entities') or stage_a.get('comparison_axes')
    if policy.get('show_facets') and facets_available and 'FacetChips' not in present:
        missing.append('FacetChips')
    if not missing:
        return spec
    tpl, _ = validate_spec(template_spec(stage_a, policy, sources, trail), stage_a, policy, sources, query, trail)
    comps = list(spec['components'])
    for w in missing:
        c = next((x for x in tpl['components'] if x['type'] == w), None)
        if c:
            if w == 'QueryTrail':
                pos = 0
            elif w == 'AnswerCard':
                pos = 1 if comps and comps[0]['type'] == 'QueryTrail' else 0
            elif w == 'SourceList' or not any(x['type'] == 'SourceList' for x in comps):
                pos = len(comps)
            else:       # keep sources last
                pos = next(i for i, x in enumerate(comps) if x['type'] == 'SourceList')
            comps.insert(pos, dict(c))
            report['fixes'].append('added required {} from template'.format(w))
    for i, c in enumerate(comps, 1):
        c['id'] = 'w{}'.format(i)
    report['missing_required'] = []
    topology = normalise_layout(comps, policy)
    return dict(spec, components=comps, topology=topology)


def _ensure_visuals(spec, report, stage_a, policy, sources, query, trail):
    """If Stage A confirmed a visual (entity w/ image, diagram, or metrics) and
    the LLM layout omitted all visuals, insert the top-priority allowed one."""
    comps = list(spec['components'])
    if any(c['type'] in VISUAL_WIDGETS for c in comps):
        return spec
    candidates = _pick_visual_widgets(stage_a, policy)
    if not candidates:
        return spec
    ent = stage_a.get('entity')
    has_strong_visual = (
        (isinstance(ent, dict) and bool(ent.get('image_url')))
        or bool(stage_a.get('diagram'))
        or bool(stage_a.get('metrics'))
    )
    if not has_strong_visual:
        return spec
    tpl, _ = validate_spec(template_spec(stage_a, policy, sources, trail), stage_a, policy, sources, query, trail)
    for w in candidates:
        c = next((x for x in tpl['components'] if x['type'] == w), None)
        if not c:
            continue
        if w == 'EntityCard':
            if policy.get('topology') == 'split':
                pos = next((i for i, x in enumerate(comps) if x['type'] == 'SourceList'), len(comps))
            else:
                pos = 1 if comps and comps[0]['type'] == 'QueryTrail' else 0
        else:
            ans_idx = next((i for i, x in enumerate(comps) if x['type'] == 'AnswerCard'), -1)
            pos = ans_idx + 1 if ans_idx >= 0 else 0
        comps.insert(pos, dict(c))
        report['fixes'].append('added {} from Stage A visual'.format(w))
        break
    for i, c in enumerate(comps, 1):
        c['id'] = 'w{}'.format(i)
    topology = normalise_layout(comps, policy)
    return dict(spec, components=comps, topology=topology)


class Composer:
    def __init__(self, llm=None):
        self.llm = llm

    def compose(self, query, stage_a, sources, policy, state_summary=None, trail=None, use_llm=True,
                history=None, pinned_model=None, temperature=0.2):
        t0 = time.perf_counter()
        meta = {'policy': policy['name'], 'source': 'template', 'model': None, 'note': '',
                'tokens': dict(policy['tokens'])}   # applied to this layout only, client-side
        raw = None
        if not stage_a.get('claims'):
            spec = {'topology': 'stack', 'components': [], 'custom_widget': None,
                    'rationale': 'No results.'}
            return dict(spec, **meta, report={}, ms=0)
        if use_llm and self.llm is not None and getattr(self.llm, 'key', ''):
            try:
                kw = {'max_tokens': 3000, 'timeout': 30, 'temperature': temperature}
                if pinned_model:
                    from backend.llm_controller import MODELS as _FALLBACK_MODELS
                    kw['models'] = [pinned_model] + [m for m in _FALLBACK_MODELS if m != pinned_model]
                raw, model = self.llm.complete_json(
                    build_messages(query, stage_a, sources, policy,
                                   None if policy['name'] == 'neutral' else state_summary,
                                   None if policy['name'] == 'neutral' else history),
                    **kw)
                meta.update(source='llm', model=model)
            except Exception as e:
                meta['note'] = 'LLM unavailable ({}); template layout'.format(str(e)[:100])
        if raw is None:
            raw = template_spec(stage_a, policy, sources, trail)
        spec, report = validate_spec(raw, stage_a, policy, sources, query, trail)
        if meta['source'] == 'llm' and len(spec['components']) < 2:
            meta.update(source='template', note='LLM layout was empty after validation; template layout')
            spec, report = validate_spec(template_spec(stage_a, policy, sources, trail),
                                         stage_a, policy, sources, query, trail)
        spec = _merge_required(spec, report, stage_a, policy, sources, query, trail)
        spec = _ensure_visuals(spec, report, stage_a, policy, sources, query, trail)
        meta['ms'] = round((time.perf_counter() - t0) * 1000)
        return dict(spec, **meta, report=report)


def state_summary_from(fused):
    """What the composer is told about the user (never raw sensor values)."""
    if not fused:
        return None
    return {'state': fused.get('committed_state') or fused.get('state'),
            'confidence': fused.get('confidence'),
            'why': fused.get('evidence', [])[:3]}
