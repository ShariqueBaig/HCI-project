"""Stage A: grounded, state-blind synthesis ("facts first").

Turns retrieved sources into a canonical set of cited claims. It never sees the
user's state -- that is what guarantees the later state-conditioned stage can
only change the *form* of the answer, never the facts (docs/AURA_SEARCH_PLAN.md
section 4). Output (`StageA`):

    {tldr, tldr_source_ids, claims[{id, text, source_ids, importance}],
     key_entities[], comparison_axes[], steps[], used_llm, model, note}

Every claim must cite at least one retrieved source; anything else is dropped
by `sanitise`. With no OpenRouter key (or when every model fails), an
extractive fallback builds the same structure from source sentences, so search
always returns something.
"""
import json
import math
import re
import threading
from collections import OrderedDict

MAX_SOURCES = 6
SOURCE_CHARS = 1600
MAX_CLAIMS = 10

INTENTS = ('person', 'place', 'object', 'process', 'comparison', 'quantitative',
           'history', 'definition', 'how_to', 'general')
DIAGRAM_KINDS = ('flow', 'cycle', 'cause_effect', 'hierarchy')
ENTITY_KINDS = ('person', 'place', 'organization', 'object', 'concept')

SYSTEM = (
    "You are the fact-synthesis stage of a search engine. You receive a user query, "
    "numbered web sources, and optionally numbered candidate images. Produce ONLY a JSON object with these keys:\n"
    '  "tldr": one or two plain sentences that directly answer the query,\n'
    '  "tldr_source_ids": source ids supporting the tldr,\n'
    '  "claims": 4-10 items {"text": one self-contained factual sentence, '
    '"source_ids": ["s1", ...], "importance": 1|2|3 (3 = essential to the answer)},\n'
    '  "key_entities": up to 6 short names (products, people, concepts) the answer is about,\n'
    '  "comparison_axes": up to 5 short dimensions along which options differ (empty if not a comparison),\n'
    '  "steps": if the query asks how to do, make, start, fix or choose something, 3-8 ordered '
    'imperative steps drawn from the sources (each one short sentence); otherwise [],\n'
    '  "intent": one of "person"|"place"|"object"|"process"|"comparison"|"quantitative"|"history"|"definition"|"how_to"|"general",\n'
    '  "entity": null or {"name": str, "kind": "person"|"place"|"organization"|"object"|"concept", '
    '"subtitle": 3-12 word role/identity from sources, "image_id": "m1"|null, "image_caption": short caption, '
    '"facts": up to 5 items {"label": short key, "value": short fact from sources, "source_ids": ["s1"]}}. '
    'Populate entity when the query is primarily about a specific person, place, organization, product/object, or named concept. '
    'IMAGE CONFIRMATION: ONLY pick an image_id from Candidate images when its description clearly depicts the exact query subject '
    '(e.g. the person\'s portrait/face, place, or object). Reject logos, stock graphics, wrong people, or decorative banners; set image_id to null if unsure or if a photo does not help,\n'
    '  "gallery": [] or up to 3 items {"image_id": "m...", "caption": short caption} ONLY when multiple distinct visual examples genuinely help (e.g. styles, species, architecture),\n'
    '  "diagram": null or {"title": short heading, "kind": "flow"|"cycle"|"cause_effect"|"hierarchy", '
    '"nodes": 3-6 items {"id": "n1", "label": 2-6 words, "detail": short grounded phrase, "source_ids": ["s1"]}, '
    '"edges": [{"from": "n1", "to": "n2", "label": optional 1-3 words}]}. '
    'Populate diagram whenever the query asks how something works, why something happens, a biological/technical/economic process, cycle, or cause-effect mechanism; otherwise null,\n'
    '  "metrics": null or {"title": short heading, "unit": short unit, '
    '"items": 1-6 items {"label": short label, "value": number, "display": exact short value text from sources, "source_ids": ["s1"]}}. '
    'Populate metrics whenever sources give concrete numeric values that answer or compare items in the query (including quantitative comparisons like mg, prices, speeds, percentages, or sizes); use representative single numbers (e.g. midpoint or average from the source) for value and the exact source text for display; never invent numbers.\n'
    "Rules: use ONLY facts stated in the sources; every claim, entity fact, diagram node, metric item, and tldr must cite "
    "the source ids that state it; never invent sources, image ids, or numbers; neutral tone; do not mention 'the sources' in the text. Write in English."
)


def _sources_block(sources):
    parts = []
    for s in sources[:MAX_SOURCES]:
        text = (s.get('content') or s.get('snippet') or '')[:SOURCE_CHARS]
        parts.append('[{}] {} ({})\n{}'.format(s['id'], s.get('title', ''), s.get('url', ''), text))
    return '\n\n'.join(parts)


def _media_block(media):
    lines = []
    for m in (media or [])[:8]:
        desc = (m.get('description') or m.get('title') or '').strip()
        lines.append('[{}] ({}, {}) {}'.format(
            m.get('id', ''), m.get('source', ''), m.get('domain', ''), desc or 'no description'
        ))
    return '\n'.join(lines)


def build_messages(query, sources, media=None):
    user = 'Query: {}\n\nSources:\n\n{}'.format(query, _sources_block(sources))
    if media:
        user += '\n\nCandidate images:\n' + _media_block(media)
    return [{'role': 'system', 'content': SYSTEM},
            {'role': 'user', 'content': user}]


def _str_list(x, n, maxlen=80):
    if not isinstance(x, list):
        return []
    out = []
    for v in x:
        if isinstance(v, dict):     # models sometimes wrap items: {"step": "..."} / {"name": "..."}
            v = next((w for w in v.values() if isinstance(w, str) and w.strip()), '')
        if isinstance(v, str) and v.strip():
            out.append(v.strip()[:maxlen])
        if len(out) >= n:
            break
    return out


def _sanitise_entity(raw_ent, ids_fn, media_by_id):
    if not isinstance(raw_ent, dict):
        return None
    name = (raw_ent.get('name') or '').strip()[:80]
    if not name:
        return None
    kind = (raw_ent.get('kind') or 'concept').strip().lower()
    if kind not in ENTITY_KINDS:
        kind = 'concept'
    subtitle = (raw_ent.get('subtitle') or '').strip()[:120]
    img_id = raw_ent.get('image_id')
    m = media_by_id.get(img_id) if isinstance(img_id, str) else None
    facts = []
    for f in (raw_ent.get('facts') or [])[:5]:
        if not isinstance(f, dict):
            continue
        label = (f.get('label') or '').strip()[:40]
        val = (f.get('value') or '').strip()[:140]
        sids = list(dict.fromkeys(ids_fn(f.get('source_ids'))))
        if label and val and sids:
            facts.append({'label': label, 'value': val, 'source_ids': sids})
    if not m and not facts and not subtitle:
        return None
    return {
        'name': name,
        'kind': kind,
        'subtitle': subtitle,
        'image_id': m['id'] if m else None,
        'image_url': m['url'] if m else None,
        'image_caption': ((raw_ent.get('image_caption') or m.get('title') or name).strip()[:140]) if m else '',
        'image_source': m.get('source', '') if m else '',
        'image_domain': m.get('domain', '') if m else '',
        'facts': facts,
    }


def _sanitise_gallery(raw_gal, media_by_id, exclude_id=None):
    if not isinstance(raw_gal, list):
        return []
    out, seen = [], set()
    if exclude_id:
        seen.add(exclude_id)
    for item in raw_gal:
        if not isinstance(item, dict):
            continue
        img_id = item.get('image_id')
        if not isinstance(img_id, str) or img_id in seen or img_id not in media_by_id:
            continue
        m = media_by_id[img_id]
        seen.add(img_id)
        out.append({
            'image_id': img_id,
            'url': m['url'],
            'caption': (item.get('caption') or m.get('description') or m.get('title') or '').strip()[:140],
            'source': m.get('source', ''),
            'domain': m.get('domain', ''),
        })
        if len(out) >= 3:
            break
    return out


def _sanitise_diagram(raw_diag, ids_fn):
    if not isinstance(raw_diag, dict):
        return None
    kind = (raw_diag.get('kind') or 'flow').strip().lower()
    if kind not in DIAGRAM_KINDS:
        kind = 'flow'
    title = (raw_diag.get('title') or '').strip()[:80]
    nodes, node_ids = [], set()
    for n in (raw_diag.get('nodes') or [])[:6]:
        if not isinstance(n, dict):
            continue
        nid = (n.get('id') or '').strip()[:24] or 'n{}'.format(len(nodes) + 1)
        label = (n.get('label') or '').strip()[:60]
        detail = (n.get('detail') or '').strip()[:160]
        sids = list(dict.fromkeys(ids_fn(n.get('source_ids'))))
        if not label or not sids or nid in node_ids:
            continue
        node_ids.add(nid)
        nodes.append({'id': nid, 'label': label, 'detail': detail, 'source_ids': sids})
    if len(nodes) < 2:
        return None
    edges = []
    for e in (raw_diag.get('edges') or [])[:10]:
        if not isinstance(e, dict):
            continue
        frm, to = e.get('from'), e.get('to')
        if isinstance(frm, str) and isinstance(to, str) and frm in node_ids and to in node_ids and frm != to:
            edges.append({'from': frm, 'to': to, 'label': (e.get('label') or '').strip()[:40]})
    if not edges and kind in ('flow', 'cause_effect', 'cycle'):
        for i in range(len(nodes) - 1):
            edges.append({'from': nodes[i]['id'], 'to': nodes[i + 1]['id'], 'label': ''})
    return {'title': title or 'How it works', 'kind': kind, 'nodes': nodes, 'edges': edges}


def _sanitise_metrics(raw_met, ids_fn):
    if not isinstance(raw_met, dict):
        return None
    title = (raw_met.get('title') or '').strip()[:80]
    unit = (raw_met.get('unit') or '').strip()[:30]
    items = []
    for it in (raw_met.get('items') or [])[:6]:
        if not isinstance(it, dict):
            continue
        label = (it.get('label') or '').strip()[:60]
        val = it.get('value')
        if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
            continue
        sids = list(dict.fromkeys(ids_fn(it.get('source_ids'))))
        if not label or not sids:
            continue
        disp = (it.get('display') or '').strip()[:40]
        if not disp:
            disp = ('{:g}'.format(val) + (' ' + unit if unit else '')).strip()
        items.append({'label': label, 'value': float(val), 'display': disp, 'source_ids': sids})
    if not items:
        return None
    return {'title': title or 'Key numbers', 'unit': unit, 'items': items}


def sanitise(raw, source_ids, media=None):
    """Validate an LLM Stage A object. Drops anything uncited or citing unknown
    sources/media, renumbers claims c1..cN. Returns None if nothing usable remains."""
    valid = set(source_ids)
    media_by_id = {m['id']: m for m in (media or []) if isinstance(m, dict) and m.get('id') and m.get('url')}
    if not isinstance(raw, dict):
        return None

    def ids(v):
        return [i for i in (v if isinstance(v, list) else []) if isinstance(i, str) and i in valid]

    claims = []
    for c in raw.get('claims') or []:
        if not isinstance(c, dict):
            continue
        text = (c.get('text') or '').strip()
        sids = list(dict.fromkeys(ids(c.get('source_ids'))))
        if not text or not sids:
            continue
        try:
            imp = int(c.get('importance', 2))
        except (TypeError, ValueError):
            imp = 2
        claims.append({'id': 'c{}'.format(len(claims) + 1), 'text': text[:400],
                       'source_ids': sids, 'importance': min(3, max(1, imp))})
        if len(claims) >= MAX_CLAIMS:
            break
    tldr = (raw.get('tldr') or '').strip()
    tldr_ids = list(dict.fromkeys(ids(raw.get('tldr_source_ids'))))
    if not claims:
        return None
    if not tldr or not tldr_ids:
        top = max(claims, key=lambda c: c['importance'])
        tldr, tldr_ids = tldr or top['text'], tldr_ids or top['source_ids']
    intent = (raw.get('intent') or 'general').strip().lower()
    if intent not in INTENTS:
        intent = 'general'
    entity = _sanitise_entity(raw.get('entity'), ids, media_by_id)
    gallery = _sanitise_gallery(raw.get('gallery'), media_by_id,
                                exclude_id=entity['image_id'] if entity else None)
    diagram = _sanitise_diagram(raw.get('diagram'), ids)
    metrics = _sanitise_metrics(raw.get('metrics'), ids)
    return {
        'tldr': tldr[:500], 'tldr_source_ids': tldr_ids, 'claims': claims,
        'key_entities': _str_list(raw.get('key_entities'), 6),
        'comparison_axes': _str_list(raw.get('comparison_axes'), 5),
        'steps': _str_list(raw.get('steps'), 8, maxlen=240),
        'intent': intent,
        'entity': entity,
        'gallery': gallery,
        'diagram': diagram,
        'metrics': metrics,
    }


# ------------------------------------------------------- extractive fallback --

_STOP = set('a an the of to in on for and or is are was were be by with how what why when '
            'which who does do did can could should would i my me you your it its this that '
            'vs versus best from at as about into than'.split())


def _terms(text):
    return {w for w in re.findall(r'[a-z0-9]+', (text or '').lower()) if w not in _STOP and len(w) > 2}


def _sentences(text):
    text = re.sub(r'\s+', ' ', text or '').strip()
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"(])', text) if 40 <= len(s.strip()) <= 320]


def extractive(query, sources, media=None):
    """No-LLM Stage A: rank source sentences by query-term overlap."""
    q = _terms(query)
    scored = []
    for rank, s in enumerate(sources[:MAX_SOURCES]):
        for pos, sent in enumerate(_sentences(s.get('content') or s.get('snippet'))[:25]):
            overlap = len(q & _terms(sent))
            # earlier sources and earlier sentences are usually more on-topic
            score = overlap * 3 - rank * 0.6 - pos * 0.15
            scored.append((score, s['id'], sent))
    scored.sort(key=lambda x: -x[0])
    claims, seen = [], set()
    for score, sid, sent in scored:
        key = sent.lower()[:60]
        if key in seen:
            continue
        seen.add(key)
        claims.append({'id': 'c{}'.format(len(claims) + 1), 'text': sent, 'source_ids': [sid],
                       'importance': 3 if len(claims) < 2 else (2 if len(claims) < 5 else 1)})
        if len(claims) >= 6:
            break
    if not claims:
        return None
    entity = None
    for m in (media or []):
        if m.get('source') == 'wikipedia' and m.get('url') and q & _terms(m.get('title', '')):
            entity = {
                'name': m.get('title', '')[:80],
                'kind': 'concept',
                'subtitle': '',
                'image_id': m['id'],
                'image_url': m['url'],
                'image_caption': m.get('title', '')[:140],
                'image_source': 'wikipedia',
                'image_domain': m.get('domain', ''),
                'facts': [],
            }
            break
    return {'tldr': claims[0]['text'], 'tldr_source_ids': claims[0]['source_ids'], 'claims': claims,
            'key_entities': [s.get('title', '') for s in sources[:4] if s.get('title')],
            'comparison_axes': [], 'steps': [],
            'intent': 'general', 'entity': entity, 'gallery': [], 'diagram': None, 'metrics': None}


# ------------------------------------------------------------------ public --

class StageA:
    """Synthesises and caches Stage A by (normalised query, source urls)."""

    def __init__(self, llm=None, cache_size=64):
        self.llm = llm
        self._cache = OrderedDict()
        self._lock = threading.Lock()
        self.cache_size = cache_size

    def _key(self, query, sources, media=None):
        return (re.sub(r'\s+', ' ', query.lower()).strip(),
                tuple(s.get('url', '') for s in sources),
                tuple(m.get('url', '') for m in (media or [])))

    def run(self, query, sources, media=None):
        key = self._key(query, sources, media)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return dict(self._cache[key], cached=True)
        out = self._synthesise(query, sources, media=media)
        with self._lock:
            self._cache[key] = out
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return dict(out, cached=False)

    def _synthesise(self, query, sources, media=None):
        if not sources:
            return {'tldr': '', 'tldr_source_ids': [], 'claims': [], 'key_entities': [],
                    'comparison_axes': [], 'steps': [], 'intent': 'general', 'entity': None,
                    'gallery': [], 'diagram': None, 'metrics': None,
                    'used_llm': False, 'model': None, 'note': 'no sources found'}
        ids = [s['id'] for s in sources]
        note = ''
        if self.llm is not None and getattr(self.llm, 'key', ''):
            try:
                raw, model = self.llm.complete_json(build_messages(query, sources, media=media),
                                                    max_tokens=4000, timeout=30, temperature=0.1)
                clean = sanitise(raw, ids, media=media)
                if clean:
                    return dict(clean, used_llm=True, model=model, note='')
                note = 'LLM reply had no cited claims; used extractive fallback'
            except Exception as e:
                note = 'LLM unavailable ({}); used extractive fallback'.format(str(e)[:120])
        else:
            note = 'no OpenRouter key; extractive answer'
        ex = extractive(query, sources, media=media) or {
            'tldr': '', 'tldr_source_ids': [], 'claims': [], 'key_entities': [],
            'comparison_axes': [], 'steps': [], 'intent': 'general', 'entity': None,
            'gallery': [], 'diagram': None, 'metrics': None,
        }
        return dict(ex, used_llm=False, model=None, note=note)


def dumps_compact(stage_a):
    return json.dumps(stage_a, ensure_ascii=False, separators=(',', ':'))
