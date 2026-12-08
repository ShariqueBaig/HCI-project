"""User-demand layout preferences: per-state policy overlays, contrasting
alternatives, and LLM/keyword feedback-to-preference synthesis.

Preferences modify the *form* (policy bounds, topology, density, widget
priorities) while leaving Stage A's cited facts and content-adaptive visual
triggers (e.g. EntityCard portraits, VisualDiagram, MetricVisual) intact.
"""
import copy
import hashlib
import json
import time

from backend.search.policy import ALL_WIDGETS

ALLOWED_STATES = ('neutral', 'focused', 'overwhelmed', 'fatigued', 'energized', 'disoriented')
PROTECTED_WIDGETS = ('AnswerCard', 'SourceList')
ALLOWED_TOPOLOGIES = ('stack', 'split', 'stepper')
ALLOWED_DENSITIES = ('sparse', 'regular', 'dense')
ALLOWED_PALETTES = ('default', 'ocean', 'emerald', 'amber', 'violet', 'rose', 'mono')
ALLOWED_CARD_STYLES = ('default', 'elevated', 'minimal', 'bordered')
ALLOWED_FONTS = ('sans', 'serif', 'mono')

QUICK_ISSUES = {
    'too_much_text': {
        'label': 'Too much text',
        'patch': {'answer_word_budget': 55, 'max_key_facts': 3, 'density': 'sparse'},
    },
    'want_more_detail': {
        'label': 'Want more detail',
        'patch': {'answer_word_budget': 145, 'max_key_facts': 10, 'density': 'dense'},
    },
    'single_column': {
        'label': 'Single column',
        'patch': {'topology': 'stack'},
    },
    'sources_on_side': {
        'label': 'Sources on the side',
        'patch': {'topology': 'split', 'compact_sources': True},
    },
    'larger_text': {
        'label': 'Larger text',
        'patch': {'typography_scale': 1.20, 'target_scale': 1.22},
    },
    'hide_extra_prompts': {
        'label': 'Hide extra prompts',
        'patch': {'hidden_widgets': ['BreathingNudge', 'ClarifierChips', 'FollowUpChips', 'FacetChips']},
    },
    'more_visuals': {
        'label': 'More visuals & diagrams',
        'patch': {'visual_budget': 3, 'preferred_widgets': ['EntityCard', 'VisualDiagram', 'MetricVisual']},
    },
    'minimal_visuals': {
        'label': 'Fewer visuals',
        'patch': {'visual_budget': 0, 'hidden_widgets': ['EntityCard', 'VisualDiagram', 'MetricVisual']},
    },
    'palette_emerald': {'label': 'Calm Emerald', 'patch': {'palette': 'emerald'}},
    'palette_amber': {'label': 'Warm Amber', 'patch': {'palette': 'amber'}},
    'palette_violet': {'label': 'Deep Violet', 'patch': {'palette': 'violet'}},
    'palette_rose': {'label': 'Soft Rose', 'patch': {'palette': 'rose'}},
    'palette_mono': {'label': 'Monochrome', 'patch': {'palette': 'mono'}},
    'font_serif': {'label': 'Editorial serif font', 'patch': {'font_family': 'serif'}},
    'flat_minimal': {'label': 'Minimal flat cards', 'patch': {'card_style': 'minimal'}},
}

ALTERNATIVE_PRESETS = [
    {
        'id': 'calm_minimal',
        'label': 'Calm & Minimal',
        'description': 'Centered editorial serif column with emerald accents, top 3 takeaways, and flat minimal cards.',
        'badges': ['Centered', 'Emerald · Serif', 'Concise'],
        'preference': {
            'label': 'Calm & Minimal',
            'preset_id': 'calm_minimal',
            'topology': 'stepper',
            'density': 'sparse',
            'palette': 'emerald',
            'card_style': 'minimal',
            'font_family': 'serif',
            'answer_word_budget': 55,
            'max_key_facts': 3,
            'visual_budget': 1,
            'compact_sources': True,
            'hidden_widgets': ['BreathingNudge', 'ClarifierChips', 'FollowUpChips', 'FacetChips'],
            'typography_scale': 1.14,
            'target_scale': 1.18,
        },
    },
    {
        'id': 'structured_split',
        'label': 'Structured Split',
        'description': 'Two-column ocean-blue layout with bordered cards; portrait and compact sources on the right.',
        'badges': ['2-Column Split', 'Ocean · Crisp', 'Side sources'],
        'preference': {
            'label': 'Structured Split',
            'preset_id': 'structured_split',
            'topology': 'split',
            'density': 'regular',
            'palette': 'ocean',
            'card_style': 'bordered',
            'font_family': 'sans',
            'answer_word_budget': 110,
            'max_key_facts': 6,
            'visual_budget': 2,
            'compact_sources': True,
            'preferred_widgets': ['KeyFactsList', 'ComparisonTable', 'EntityCard'],
            'hidden_widgets': ['BreathingNudge'],
        },
    },
    {
        'id': 'visual_guided',
        'label': 'Visual & Guided',
        'description': 'Full-width warm amber stack with elevated cards highlighting portraits, diagrams, and guided steps.',
        'badges': ['Full-Width Stack', 'Warm Amber', 'Visual-first'],
        'preference': {
            'label': 'Visual & Guided',
            'preset_id': 'visual_guided',
            'topology': 'stack',
            'density': 'regular',
            'palette': 'amber',
            'card_style': 'elevated',
            'font_family': 'sans',
            'answer_word_budget': 90,
            'max_key_facts': 5,
            'visual_budget': 3,
            'compact_sources': True,
            'preferred_widgets': ['EntityCard', 'VisualDiagram', 'MetricVisual', 'GuidedSteps'],
            'hidden_widgets': ['BreathingNudge'],
        },
    },
    {
        'id': 'deep_research',
        'label': 'Deep Research',
        'description': 'Dense violet analytical split view with full facts, comparison tables, facets, and follow-ups.',
        'badges': ['2-Column Split', 'Violet · Dense', 'All tools'],
        'preference': {
            'label': 'Deep Research',
            'preset_id': 'deep_research',
            'topology': 'split',
            'density': 'dense',
            'palette': 'violet',
            'card_style': 'bordered',
            'font_family': 'sans',
            'answer_word_budget': 155,
            'max_key_facts': 10,
            'visual_budget': 3,
            'compact_sources': False,
            'preferred_widgets': ['ComparisonTable', 'ProsCons', 'Timeline', 'FacetChips', 'FollowUpChips'],
            'hidden_widgets': ['BreathingNudge'],
        },
    },
]

_VALID_WIDGET_SET = set(ALL_WIDGETS)
_PROTECTED_SET = set(PROTECTED_WIDGETS)


def _clamp_int(val, lo, hi):
    if val is None or isinstance(val, bool):
        return None
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return None


def _clamp_float(val, lo, hi):
    if val is None or isinstance(val, bool):
        return None
    try:
        return round(max(lo, min(hi, float(val))), 2)
    except (TypeError, ValueError):
        return None


def _widget_list(val, exclude=(), cap=10):
    if not isinstance(val, list):
        return []
    out, seen = [], set(exclude)
    for w in val:
        if isinstance(w, str) and w in _VALID_WIDGET_SET and w not in seen:
            seen.add(w)
            out.append(w)
            if len(out) >= cap:
                break
    return out


def sanitise_preference(raw):
    """Validate and clamp a LayoutPreference dict."""
    if not isinstance(raw, dict):
        return {'confirmed': False}
    hidden = _widget_list(raw.get('hidden_widgets'), exclude=_PROTECTED_SET, cap=10)
    preferred = _widget_list(raw.get('preferred_widgets'), exclude=set(hidden), cap=8)
    topo = raw.get('topology')
    dens = raw.get('density')
    pal = raw.get('palette')
    cstyle = raw.get('card_style')
    ffam = raw.get('font_family')
    cs = raw.get('compact_sources')
    out = {
        'confirmed': bool(raw.get('confirmed', False)),
        'label': (raw.get('label') or '').strip()[:48] if isinstance(raw.get('label'), str) else '',
        'preset_id': (raw.get('preset_id') or '').strip()[:32] if isinstance(raw.get('preset_id'), str) else None,
        'topology': topo if topo in ALLOWED_TOPOLOGIES else None,
        'density': dens if dens in ALLOWED_DENSITIES else None,
        'palette': pal if pal in ALLOWED_PALETTES else None,
        'card_style': cstyle if cstyle in ALLOWED_CARD_STYLES else None,
        'font_family': ffam if ffam in ALLOWED_FONTS else None,
        'answer_word_budget': _clamp_int(raw.get('answer_word_budget'), 30, 200),
        'max_key_facts': _clamp_int(raw.get('max_key_facts'), 2, 10),
        'visual_budget': _clamp_int(raw.get('visual_budget'), 0, 3),
        'compact_sources': bool(cs) if isinstance(cs, bool) else None,
        'preferred_widgets': preferred,
        'hidden_widgets': hidden,
        'typography_scale': _clamp_float(raw.get('typography_scale'), 0.90, 1.35),
        'target_scale': _clamp_float(raw.get('target_scale'), 0.95, 1.35),
        'custom_note': (raw.get('custom_note') or '').strip()[:240] if isinstance(raw.get('custom_note'), str) else '',
        'updated_at': float(raw.get('updated_at') or time.time()),
    }
    if not out['preset_id']:
        out['preset_id'] = None
    return out


def has_layout_overrides(pref):
    if not isinstance(pref, dict):
        return False
    return any([
        pref.get('topology') is not None,
        pref.get('density') is not None,
        pref.get('palette') not in (None, 'default'),
        pref.get('card_style') not in (None, 'default'),
        pref.get('font_family') not in (None, 'sans'),
        pref.get('answer_word_budget') is not None,
        pref.get('max_key_facts') is not None,
        pref.get('visual_budget') is not None,
        pref.get('compact_sources') is not None,
        bool(pref.get('preferred_widgets')),
        bool(pref.get('hidden_widgets')),
        pref.get('typography_scale') is not None,
        pref.get('target_scale') is not None,
        bool(pref.get('custom_note')),
    ])


def apply_preference(base_policy, pref):
    """Overlay a user LayoutPreference onto a base cognitive-state policy."""
    pol = copy.deepcopy(base_policy)
    if not isinstance(pref, dict):
        return pol
    clean = sanitise_preference(pref)
    pol['preference_confirmed'] = bool(clean.get('confirmed'))
    if not has_layout_overrides(clean):
        return pol

    if clean['topology'] is not None:
        pol['topology'] = clean['topology']
    if clean['density'] is not None:
        pol['density'] = clean['density']
    if clean['answer_word_budget'] is not None:
        pol['answer_word_budget'] = clean['answer_word_budget']
    if clean['max_key_facts'] is not None:
        pol['max_key_facts'] = clean['max_key_facts']
    if clean['visual_budget'] is not None:
        pol['visual_budget'] = clean['visual_budget']
    if clean['compact_sources'] is not None:
        pol['compact_sources'] = clean['compact_sources']

    tokens = dict(pol.get('tokens') or {})
    if clean['typography_scale'] is not None:
        tokens['typographyScale'] = clean['typography_scale']
    if clean['target_scale'] is not None:
        tokens['targetScale'] = clean['target_scale']
    if clean['palette'] is not None:
        tokens['palette'] = clean['palette']
    if clean['card_style'] is not None:
        tokens['cardStyle'] = clean['card_style']
    if clean['font_family'] is not None:
        tokens['fontFamily'] = clean['font_family']
    pol['tokens'] = tokens

    hidden = set(clean['hidden_widgets'])
    allowed = list(pol.get('allowed_widgets') or [])
    for w in clean['preferred_widgets']:
        if w not in hidden and w not in allowed:
            allowed.append(w)
    pol['allowed_widgets'] = [w for w in allowed if w not in hidden]
    pol['required_widgets'] = [w for w in (pol.get('required_widgets') or []) if w not in hidden]

    pro = dict(pol.get('proactive') or {})
    if 'BreathingNudge' in hidden:
        pro['breathing_nudge'] = False
    if 'ClarifierChips' in hidden:
        pro['clarifiers'] = False
    if 'FollowUpChips' in hidden:
        pro['followups'] = False
    pol['proactive'] = pro
    if 'FacetChips' in hidden:
        pol['show_facets'] = False
    elif 'FacetChips' in clean['preferred_widgets']:
        pol['show_facets'] = True

    pol['user_preference'] = clean
    sig_payload = {k: clean[k] for k in sorted(clean) if k not in ('updated_at', 'confirmed')}
    sig = hashlib.sha1(json.dumps(sig_payload, sort_keys=True).encode()).hexdigest()[:10]
    pol['cache_key'] = '{}:pref:{}'.format(pol['name'], sig)
    return pol


def pick_contrasting_presets(current_policy, count=3):
    """Return `count` presets that contrast with the current layout."""
    cur_topo = current_policy.get('topology', 'stack')
    cur_dens = current_policy.get('density', 'regular')
    cur_vis = int(current_policy.get('visual_budget', 2))
    cur_pid = (current_policy.get('user_preference') or {}).get('preset_id')

    def score(preset):
        p = preset['preference']
        s = 0
        if preset['id'] == cur_pid:
            s -= 10
        if p.get('topology') != cur_topo:
            s += 3
        if p.get('density') != cur_dens:
            s += 2
        if int(p.get('visual_budget', 2)) != cur_vis:
            s += 1
        return -s

    ranked = sorted(ALTERNATIVE_PRESETS, key=score)
    return copy.deepcopy(ranked[:count])


def _merge_patches(base, patch):
    out = dict(base)
    for k, v in patch.items():
        if k in ('preferred_widgets', 'hidden_widgets') and isinstance(v, list):
            cur = list(out.get(k) or [])
            for item in v:
                if item not in cur:
                    cur.append(item)
            out[k] = cur
        else:
            out[k] = v
    if 'hidden_widgets' in out and 'preferred_widgets' in out:
        hid = set(out['hidden_widgets'])
        out['preferred_widgets'] = [w for w in out['preferred_widgets'] if w not in hid]
    return out


def _keyword_patch(feedback):
    low = (feedback or '').lower()
    if not low.strip():
        return {}
    patch = {}
    if any(k in low for k in ('single column', 'one column', 'stack', 'no sidebar')):
        patch['topology'] = 'stack'
    elif any(k in low for k in ('side', 'sidebar', 'split', 'two column', '2 column')):
        patch['topology'] = 'split'
        patch['compact_sources'] = True
    elif any(k in low for k in ('step by step', 'stepper', 'guided')):
        patch['topology'] = 'stepper'

    if any(k in low for k in ('short', 'concise', 'brief', 'less text', 'clutter', 'simpler')):
        patch.update({'answer_word_budget': 55, 'max_key_facts': 3, 'density': 'sparse'})
    elif any(k in low for k in ('detail', 'more info', 'thorough', 'deep', 'longer')):
        patch.update({'answer_word_budget': 145, 'max_key_facts': 10, 'density': 'dense'})

    if any(k in low for k in ('bigger text', 'larger text', 'bigger font', 'larger font', 'hard to read')):
        patch.update({'typography_scale': 1.22, 'target_scale': 1.22})

    hidden = []
    if any(k in low for k in ('breathing', 'nudge', 'calm prompt')):
        hidden.append('BreathingNudge')
    if any(k in low for k in ('no image', 'hide image', 'no photo', 'no visual', 'text only')):
        patch['visual_budget'] = 0
        hidden.extend(['EntityCard', 'VisualDiagram', 'MetricVisual'])
    if hidden:
        patch['hidden_widgets'] = hidden

    preferred = []
    if any(k in low for k in ('bullet', 'key fact', 'points')):
        preferred.append('KeyFactsList')
    if any(k in low for k in ('table', 'compare')):
        preferred.append('ComparisonTable')
    if any(k in low for k in ('diagram', 'visual', 'chart', 'picture', 'photo', 'face')):
        patch.setdefault('visual_budget', 2)
        preferred.extend(['EntityCard', 'VisualDiagram', 'MetricVisual'])
    if preferred:
        patch['preferred_widgets'] = preferred

    if any(k in low for k in ('emerald', 'green', 'sage', 'mint')):
        patch['palette'] = 'emerald'
    elif any(k in low for k in ('amber', 'orange', 'warm', 'gold', 'yellow')):
        patch['palette'] = 'amber'
    elif any(k in low for k in ('violet', 'purple', 'indigo', 'lavender')):
        patch['palette'] = 'violet'
    elif any(k in low for k in ('rose', 'pink', 'coral')):
        patch['palette'] = 'rose'
    elif any(k in low for k in ('ocean', 'blue', 'cyan', 'teal')):
        patch['palette'] = 'ocean'
    elif any(k in low for k in ('mono', 'monochrome', 'black and white', 'grayscale', 'greyscale')):
        patch['palette'] = 'mono'

    if any(k in low for k in ('serif', 'editorial', 'book font')):
        patch['font_family'] = 'serif'
    elif any(k in low for k in ('monospace', 'code font', 'mono font')):
        patch['font_family'] = 'mono'
    elif any(k in low for k in ('sans', 'clean font', 'modern font')):
        patch['font_family'] = 'sans'

    if any(k in low for k in ('flat', 'borderless', 'minimal card')):
        patch['card_style'] = 'minimal'
    elif any(k in low for k in ('elevated', 'soft card')):
        patch['card_style'] = 'elevated'
    elif any(k in low for k in ('bordered', 'outlined', 'sharp')):
        patch['card_style'] = 'bordered'
    return patch


_TRANSLATE_SYSTEM = (
    "You translate a user's UI layout feedback into a JSON LayoutPreference object for an adaptive search UI. "
    "Return ONLY JSON with any relevant keys from: "
    "\"label\" (short 2-4 word name), "
    "\"topology\" (\"stack\"|\"split\"|\"stepper\"|null), "
    "\"density\" (\"sparse\"|\"regular\"|\"dense\"|null), "
    "\"palette\" (\"default\"|\"ocean\"|\"emerald\"|\"amber\"|\"violet\"|\"rose\"|\"mono\"|null), "
    "\"card_style\" (\"default\"|\"elevated\"|\"minimal\"|\"bordered\"|null), "
    "\"font_family\" (\"sans\"|\"serif\"|\"mono\"|null), "
    "\"answer_word_budget\" (int 35-180 or null), "
    "\"max_key_facts\" (int 2-10 or null), "
    "\"visual_budget\" (int 0-3 or null), "
    "\"compact_sources\" (bool or null), "
    "\"preferred_widgets\" (subset of " + ", ".join(ALL_WIDGETS) + "), "
    "\"hidden_widgets\" (subset of widgets to hide, NEVER hide AnswerCard or SourceList), "
    "\"typography_scale\" (float 0.95-1.30 or null), "
    "\"target_scale\" (float 1.0-1.30 or null). "
    "Only set fields the user's feedback asks for; leave others null or []."
)


def synthesize_preference(base_policy, issues=None, feedback='', llm=None, base_preference=None):
    """Build a LayoutPreference from optional base_preference + quick issue chips + free-text feedback."""
    if isinstance(base_preference, dict):
        merged = sanitise_preference(base_preference)
        merged['confirmed'] = False
        merged['preset_id'] = None
        if not merged.get('label'):
            merged['label'] = 'Custom layout'
    else:
        merged = {'label': 'Custom layout'}

    for issue_id in (issues or []):
        spec = QUICK_ISSUES.get(issue_id)
        if spec:
            merged = _merge_patches(merged, spec['patch'])

    text = (feedback or '').strip()
    if text:
        llm_patch = None
        if llm is not None and getattr(llm, 'key', ''):
            try:
                user_msg = json.dumps({
                    'current_policy': {
                        'name': base_policy.get('name'),
                        'topology': base_policy.get('topology'),
                        'density': base_policy.get('density'),
                        'answer_word_budget': base_policy.get('answer_word_budget'),
                        'max_key_facts': base_policy.get('max_key_facts'),
                        'visual_budget': base_policy.get('visual_budget', 2),
                    },
                    'base_preference': merged if isinstance(base_preference, dict) else None,
                    'selected_issues': [QUICK_ISSUES[i]['label'] for i in (issues or []) if i in QUICK_ISSUES],
                    'user_feedback': text[:240],
                }, ensure_ascii=False)
                raw, _ = llm.complete_json(
                    [{'role': 'system', 'content': _TRANSLATE_SYSTEM},
                     {'role': 'user', 'content': user_msg}],
                    max_tokens=450, timeout=15, temperature=0.1,
                )
                if isinstance(raw, dict):
                    llm_patch = raw
            except Exception:
                llm_patch = None
        if llm_patch:
            merged = _merge_patches(merged, llm_patch)
        else:
            merged = _merge_patches(merged, _keyword_patch(text))

    merged['confirmed'] = False
    if text:
        merged['custom_note'] = text[:240]
    return sanitise_preference(merged)
