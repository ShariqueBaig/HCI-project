"""Local FastAPI server for Aura UI (unified shell + Search + Companion API).

Security model: binds to 127.0.0.1 only, and every /api and /ws request must
carry the random per-launch token (header ``X-Aura-Token`` or query ``t``).
Default port: 8765 (automatically falls back to the next free port if busy).
"""
import argparse
import asyncio
import json
import os
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.paths import resource_dirs
from backend.search.live_state import LiveStateStore, SimulatedLiveState

HOST = '127.0.0.1'
DEFAULT_PORT = int(os.environ.get('AURA_SEARCH_PORT', '8765'))
WS_PUSH_S = 0.5

_PLACEHOLDER = """<!doctype html><meta charset="utf-8"><title>Aura Search</title>
<body style="font-family:system-ui;background:#0c0b12;color:#eeecf3;padding:32px">
<h2>Aura Search</h2><p>The UI has not been built yet. Run
<code>npm install</code> and <code>npm run build</code> in <code>search_ui/</code>.</p>
</body>"""


def find_ui_dist():
    for folder in resource_dirs():
        path = os.path.join(folder, 'search_ui', 'dist')
        if os.path.isfile(os.path.join(path, 'index.html')):
            return path
    return None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=300)


class TypingReport(BaseModel):
    events: list = Field(default_factory=list, max_length=400)
    now: float
    surface: str = Field(default='query', pattern='^(query|answer)$')
    chars_typed: int = Field(default=0, ge=0, le=100000)
    chars_final: int = Field(default=0, ge=0, le=100000)


class BehaviourEvent(BaseModel):
    type: str = Field(pattern='^(rage_click|hesitation|backtrack|scroll_thrash|hover_abandon)$')


class SearchInteractionEvent(BaseModel):
    kind: str = Field(pattern='^(source_open|followup|clarifier|facet|followup_bar|why_layout_open|save_takeaway)$')
    search_id: Optional[str] = Field(default=None, max_length=40)
    target: Optional[str] = Field(default=None, max_length=200)


class FollowUpResolveRequest(BaseModel):
    question: str = Field(min_length=1, max_length=240)


class ExportRequest(BaseModel):
    include_incomplete: bool = False


MAX_SEARCHES = 50


class RerenderRequest(BaseModel):
    policy: str = Field(pattern='^(neutral|focused|overwhelmed|fatigued|energized|disoriented)$')
    ignore_preference: bool = False


class LayoutPreferenceSave(BaseModel):
    state: str = Field(pattern='^(neutral|focused|overwhelmed|fatigued|energized|disoriented)$')
    preference: dict = Field(default_factory=dict)
    search_id: Optional[str] = Field(default=None, max_length=40)
    action: str = Field(default='confirm', pattern='^(confirm|preset|custom)$')


class LayoutPreferenceReset(BaseModel):
    state: Optional[str] = Field(default=None, pattern='^(neutral|focused|overwhelmed|fatigued|energized|disoriented)$')
    search_id: Optional[str] = Field(default=None, max_length=40)


class AlternativesRequest(BaseModel):
    policy: Optional[str] = Field(default=None, pattern='^(neutral|focused|overwhelmed|fatigued|energized|disoriented)$')


class CustomizeLayoutRequest(BaseModel):
    state: str = Field(pattern='^(neutral|focused|overwhelmed|fatigued|energized|disoriented)$')
    issues: list = Field(default_factory=list, max_length=12)
    feedback: str = Field(default='', max_length=300)
    base_preference: Optional[dict] = None


class ViewChoice(BaseModel):
    policy: str = Field(pattern='^(neutral|focused|overwhelmed|fatigued|energized|disoriented)$')


class ProposalAction(BaseModel):
    proposal_id: str = Field(default='', max_length=40)
    action: str = Field(pattern='^(accept|dismiss|undo)$')


class MoodSimulation(BaseModel):
    state: Optional[str] = Field(default=None, pattern='^(focused|overwhelmed|fatigued|energized|disoriented)$')
    duration_s: float = Field(default=45.0, ge=5, le=300)


class CameraToggle(BaseModel):
    enabled: bool


class TaskStart(BaseModel):
    task_id: str = Field(min_length=1, max_length=60)


class SurveyBody(BaseModel):
    kind: str = Field(pattern='^(task|sus|feedback)$')
    task_id: str = Field(default='', max_length=60)
    answers: dict = Field(default_factory=dict)
    answer_text: str = Field(default='', max_length=500)


class BlockStart(BaseModel):
    code: str = Field(min_length=1, max_length=16)
    block_id: str = Field(default='', max_length=8)


class BlockEnd(BaseModel):
    code: str = Field(default='', max_length=16)
    block_id: str = Field(default='', max_length=8)
    perceived_stress: Optional[int] = Field(default=None, ge=0, le=10)
    mood: Optional[int] = Field(default=None, ge=0, le=10)
    note: str = Field(default='', max_length=500)
    skip_ratings: bool = False


class StudyFeedback(BaseModel):
    verdict: str = Field(default='', pattern='^(yes|partly|no|)$')
    guess_state: str = Field(default='', max_length=40)
    felt_state: str = Field(default='', max_length=40)
    accuracy_rating: Optional[float] = Field(default=None, ge=0, le=100)
    note: str = Field(default='', max_length=500)
    task_id: str = Field(default='', max_length=60)


class SessionDelete(BaseModel):
    session_id: str = Field(min_length=1, max_length=80)
    confirm: bool = False


class ComfortUpdate(BaseModel):
    auto_bright: Optional[bool] = None
    focus_mode: Optional[bool] = None
    auto_music: Optional[bool] = None
    theme: Optional[str] = Field(default=None, pattern='^(dark|slate|light|sepia|contrast)$')
    auto_adapt: Optional[bool] = None
    view_mode_override: Optional[str] = Field(default=None, max_length=32)
    onboarding_complete: Optional[bool] = None


class AudioAction(BaseModel):
    action: str = Field(pattern='^(connect|disconnect|play_pause|next|prev)$')


class NudgeAction(BaseModel):
    action: str = Field(pattern='^(dismiss|snooze|breathe|chat)$')
    snooze_minutes: int = Field(default=30, ge=1, le=240)


class ChatSend(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class JournalNote(BaseModel):
    note: str = Field(default='', max_length=2000)
    reflection: str = Field(default='', max_length=2000)


class ConsentGrant(BaseModel):
    participant_code: str = Field(min_length=1, max_length=64)
    store_queries: bool = True


class ConsentWithdraw(BaseModel):
    confirm: bool = False


class CalibrationStart(BaseModel):
    duration_s: float = Field(default=30.0, ge=5.0, le=60.0)


class CalibrationSample(BaseModel):
    keys_per_second: float = 0.0
    error_rate: float = 0.0
    mean_dwell: float = 0.0
    mean_flight: float = 0.0
    std_flight: float = 0.0
    flight_count: int = 0


class RecordingFinalize(BaseModel):
    perceived_stress: Optional[int] = Field(default=None, ge=0, le=10)
    mood: Optional[int] = Field(default=None, ge=0, le=10)
    note: str = Field(default='', max_length=2000)
    reflection: str = Field(default='', max_length=2000)
    skip_ratings: bool = False


class DemoAction(BaseModel):
    action: str = Field(pattern='^(script|manual|stop|notify)$')
    level: Optional[float] = None


class BreathingState(BaseModel):
    active: bool


UNCERTAIN_ERROR_RATE = 0.2


def create_app(store, token, ui_dist=None, chain=None, stage_a=None, hub=None, composer=None,
               research=None, controller=None):
    app = FastAPI(title='Aura v2', docs_url=None, redoc_url=None, openapi_url=None)
    if controller is None:
        from backend.daemon_controller import AuraController
        controller = AuraController(standalone=True, persist=False, live_state=store)
    app.state.controller = controller
    if research is None:
        from backend.search.research_bridge import ResearchBridge
        research = ResearchBridge(lambda: controller._collector)
    app.state.research = research
    last_task = {}
    if hub is None:
        from backend.search.hub import StateHub
        hub = StateHub(store)
    app.state.hub = hub
    if controller is not None:
        controller._hub = hub
    hub.anticipator.listener = research.record_anticipation
    hub.camera_listener = research.record_camera_sample
    if chain is None:
        from backend.search.providers import ProviderChain
        chain = ProviderChain(use_fixtures=False)
    if stage_a is None:
        from backend.llm_controller import LLMController
        from backend.search.synthesis import StageA
        stage_a = StageA(LLMController())
    if composer is None:
        from backend.search.composer import Composer
        composer = Composer(getattr(stage_a, 'llm', None))
    searches = OrderedDict()

    from backend.search.composer import state_summary_from
    from backend.search.policy import get_policy
    from backend.search.preferences import (
        apply_preference,
        pick_contrasting_presets,
        synthesize_preference,
    )
    from backend.search.validator import referenced_claims

    def _is_study_isolated(condition=None):
        cond = condition or (controller.settings.get('study_condition') if controller else None)
        return cond in ('control', 'yoked')

    def _with_user_preference(policy, condition=None):
        if not controller or _is_study_isolated(condition):
            return policy
        pref = controller.get_layout_preferences().get(policy['name'])
        return apply_preference(policy, pref) if pref else policy

    def _compose(rec, policy, state_summary):
        cache = rec['_specs']
        key = policy.get('cache_key', policy['name'])
        if key not in cache:
            pinned_model = None
            temperature = 0.2
            if controller and research.recording:
                pm = (controller.settings.get('study_pin_model') or '').strip()
                if pm:
                    pinned_model = pm
                    temperature = 0.0
            spec = composer.compose(rec['query'], rec['stageA'], rec['_sources_full'], policy,
                                    state_summary, trail=rec['_trail'], history=rec['_history'],
                                    pinned_model=pinned_model, temperature=temperature)
            spec['claims_shown'] = sorted(referenced_claims(spec))
            cache[key] = spec
        return cache[key]

    def _with_clarifier(policy):
        p = dict(policy, proactive=dict(policy['proactive'], clarifiers=True),
                 cache_key=policy['name'] + '+clarify')
        if 'ClarifierChips' not in p['allowed_widgets']:
            p['allowed_widgets'] = list(p['allowed_widgets']) + ['ClarifierChips']
        return p

    def _get(search_id):
        rec = searches.get(search_id)
        if rec is None:
            raise HTTPException(status_code=404, detail='unknown or expired search')
        return rec

    def _public(rec, **extra):
        out = {k: v for k, v in rec.items() if not k.startswith('_')}
        out.update(extra)
        return out

    def _check(tok):
        if not tok or not secrets.compare_digest(str(tok), token):
            raise HTTPException(status_code=401, detail='bad or missing token')

    def _resolve_initial_policy(snap):
        """Honor Control A, active mood simulation, manual view override / auto_adapt=False, else fused policy."""
        adaptive = bool((snap or {}).get('adaptive', False))
        if not adaptive:
            return get_policy('neutral'), False
        cond = (store.get() or {}).get('condition')
        if (snap or {}).get('simulation'):
            pol = (snap or {}).get('policy') or get_policy('neutral')
            return _with_user_preference(pol, cond), True
        if controller:
            auto_adapt = bool(controller.settings.get('auto_adapt', True))
            override = (controller.settings.get('view_mode_override') or '').strip()
            if override:
                return _with_user_preference(get_policy(override), cond), True
            if not auto_adapt:
                return _with_user_preference(get_policy('neutral'), cond), True
        pol = (snap or {}).get('policy') or get_policy('neutral')
        return _with_user_preference(pol, cond), True

    @app.middleware('http')
    async def require_token(request: Request, call_next):
        if request.url.path.startswith('/api/'):
            tok = request.headers.get('x-aura-token') or request.query_params.get('t')
            if not tok or not secrets.compare_digest(str(tok), token):
                return JSONResponse({'detail': 'bad or missing token'}, status_code=401)
        return await call_next(request)

    def _payload():
        live = store.get()
        cur = hub.current() if live is not None else None
        return {
            'live': live,
            'state': cur,
            'app': controller.app_status() if controller else None,
            'server_ts': time.time(),
        }

    @app.get('/api/health')
    def health():
        return {'ok': True, 'has_state': store.get() is not None}

    @app.get('/api/state')
    def state():
        p = _payload()
        if p['live'] is None:
            raise HTTPException(status_code=503, detail='no state yet')
        return p

    @app.get('/api/search/status')
    def search_status():
        return {'providers': chain.status(),
                'llm': bool(getattr(getattr(stage_a, 'llm', None), 'key', ''))}

    @app.get('/api/fixtures')
    def fixtures():
        return {'fixtures': chain.fixtures.list()}

    def _prepare_search_record(query, res, a, live, snap, t0, t1, t2):
        sources = [s.to_dict() for s in res.sources]
        reformulation = hub.behaviour.add_query(query)
        policy, adaptive = _resolve_initial_policy(snap)
        rec = {
            'search_id': uuid.uuid4().hex[:12],
            'query': query,
            'created_at': time.time(),
            'condition': (live or {}).get('condition'),
            'state_at_query': {k: (live or {}).get(k) for k in ('score', 'tier', 'label')},
            'reformulation': reformulation,
            'fused_at_query': (snap or {}).get('fused'),
            'adaptive': adaptive,
            'policy': policy,
            'provider': res.provider,
            'provider_note': res.note,
            'sources': [{k: v for k, v in s.items() if k != 'content'} for s in sources],
            'stageA': a,
        }
        typing_now = (snap or {}).get('typing') or {}
        rec['query_uncertain'] = bool(
            rec['adaptive'] and typing_now.get('fresh')
            and (typing_now.get('features') or {}).get('error_rate', 0) >= UNCERTAIN_ERROR_RATE)
        if rec['query_uncertain']:
            policy = _with_clarifier(policy)
        rec['policy'] = policy
        rec.update(_sources_full=sources, _specs={},
                   _trail=(snap or {}).get('query_trail') or [query],
                   _history=hub.text.lines())
        return rec

    def _finalize_search_record(rec, snap, t0, t1, t2):
        quiet = bool(((snap or {}).get('fused') or {}).get('quiet'))
        summary = state_summary_from((snap or {}).get('fused')) if rec['adaptive'] else None
        spec = _compose(rec, rec['policy'], summary)
        t3 = time.perf_counter()
        rec['timings_ms'] = {
            'retrieval': round((t1 - t0) * 1000),
            'stageA': round((t2 - t1) * 1000),
            'stageB': round((t3 - t2) * 1000),
            'total': round((t3 - t0) * 1000),
        }
        searches[rec['search_id']] = rec
        while len(searches) > MAX_SEARCHES:
            searches.popitem(last=False)
        hub.on_search(rec['search_id'], rec['query'], rec['policy']['name'],
                      [c['type'] for c in spec['components']],
                      ((snap or {}).get('fused') or {}).get('committed_state'), rec['reformulation'])
        if rec.get('condition') == 'yoked':
            hub.advance_yoked()
        research.record_search(rec, spec, snap)
        return _public(rec, spec=spec, quiet=quiet, task_id=research.active_task_id())

    def _run_stage_a(query, res, sources):
        if getattr(res, 'stageA', None):
            return dict(res.stageA, cached=True, frozen=True)
        media = [m.to_dict() for m in (getattr(res, 'media', None) or [])]
        return stage_a.run(query, sources, media=media)

    @app.post('/api/search')
    def search(body: SearchRequest):
        query = ' '.join(body.query.split())
        if not query:
            raise HTTPException(status_code=422, detail='empty query')
        live = store.get()
        snap = hub.current() if live is not None else None
        t0 = time.perf_counter()
        try:
            res = chain.search(query, task_id=research.active_task_id())
        except Exception as e:
            raise HTTPException(status_code=502, detail='search failed: {}'.format(str(e)[:200]))
        t1 = time.perf_counter()
        sources = [s.to_dict() for s in res.sources]
        a = _run_stage_a(query, res, sources)
        t2 = time.perf_counter()
        rec = _prepare_search_record(query, res, a, live, snap, t0, t1, t2)
        return _finalize_search_record(rec, snap, t0, t1, t2)

    @app.post('/api/search/stream')
    async def search_stream(body: SearchRequest):
        """Progressive SSE search: streams stage updates + immediate Stage A TL;DR before Stage B."""
        query = ' '.join(body.query.split())
        if not query:
            raise HTTPException(status_code=422, detail='empty query')

        async def gen():
            def emit(obj):
                return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"

            live = store.get()
            snap = hub.current() if live is not None else None
            t0 = time.perf_counter()
            yield emit({'event': 'stage', 'stage': 'retrieving', 'message': 'Searching sources…'})
            try:
                res = await asyncio.to_thread(chain.search, query, task_id=research.active_task_id())
            except Exception as e:
                yield emit({'event': 'error', 'detail': 'search failed: {}'.format(str(e)[:200])})
                return
            t1 = time.perf_counter()
            sources = [s.to_dict() for s in res.sources]
            yield emit({'event': 'stage', 'stage': 'synthesizing',
                        'message': 'Extracting cited facts…',
                        'source_count': len(sources), 'provider': res.provider})
            a = await asyncio.to_thread(_run_stage_a, query, res, sources)
            t2 = time.perf_counter()
            rec = _prepare_search_record(query, res, a, live, snap, t0, t1, t2)
            yield emit({
                'event': 'stageA',
                'search_id': rec['search_id'],
                'query': query,
                'provider': res.provider,
                'provider_note': res.note,
                'sources': rec['sources'],
                'stageA': a,
                'policy': rec['policy'],
                'adaptive': rec['adaptive'],
                'timings_ms': {'retrieval': round((t1 - t0) * 1000), 'stageA': round((t2 - t1) * 1000)},
            })
            yield emit({'event': 'stage', 'stage': 'composing', 'message': 'Tailoring layout…'})
            result = await asyncio.to_thread(_finalize_search_record, rec, snap, t0, t1, t2)
            yield emit({'event': 'done', 'result': result})

        return StreamingResponse(gen(), media_type='text/event-stream',
                                 headers={'Cache-Control': 'no-cache'})

    @app.post('/api/search/{search_id}/rerender')
    def rerender(search_id: str, body: RerenderRequest):
        rec = _get(search_id)
        t0 = time.perf_counter()
        policy = get_policy(body.policy)
        if not body.ignore_preference:
            policy = _with_user_preference(policy, rec.get('condition'))
        summary = None if body.policy == 'neutral' else {
            'state': body.policy, 'confidence': None, 'why': ['layout selected by user']}
        live_fused = (hub.current() or {}).get('fused') if store.get() else None
        if live_fused and live_fused.get('committed_state') == body.policy:
            summary = state_summary_from(live_fused)
        spec = _compose(rec, policy, summary)
        hub.anticipator.user_choice(search_id, body.policy)
        hub.text.add_event(search_id, 'chose {} view'.format(body.policy))
        research.record_event('standard_view' if body.policy == 'neutral' else 'adapted_view',
                              search_id, target=body.policy)
        return {'search_id': search_id, 'policy': policy, 'spec': spec,
                'ms': round((time.perf_counter() - t0) * 1000)}

    @app.get('/api/layout-preferences')
    def get_layout_preferences():
        return {'preferences': controller.get_layout_preferences() if controller else {}}

    @app.post('/api/layout-preferences')
    def save_layout_preference(body: LayoutPreferenceSave):
        if _is_study_isolated():
            raise HTTPException(status_code=403, detail='Layout customization is disabled during Control/Yoked study blocks.')
        pref_in = dict(body.preference or {}, confirmed=True, updated_at=time.time())
        prefs = controller.set_layout_preference(body.state, pref_in) if controller else {body.state: pref_in}
        research.record_event('layout_pref_' + body.action, body.search_id, target=body.state)
        out = {'ok': True, 'preferences': prefs}
        if body.search_id and body.search_id in searches:
            rec = searches[body.search_id]
            policy = apply_preference(get_policy(body.state), prefs[body.state])
            summary = None if body.state == 'neutral' else {'state': body.state, 'confidence': None,
                                                            'why': ['layout confirmed by user']}
            out['policy'] = policy
            out['spec'] = _compose(rec, policy, summary)
        return out

    @app.post('/api/layout-preferences/reset')
    def reset_layout_preference(body: LayoutPreferenceReset):
        prefs = controller.reset_layout_preference(body.state) if controller else {}
        research.record_event('layout_pref_reset', body.search_id, target=body.state)
        out = {'ok': True, 'preferences': prefs}
        if body.search_id and body.search_id in searches and body.state:
            rec = searches[body.search_id]
            policy = get_policy(body.state)
            summary = None if body.state == 'neutral' else {'state': body.state, 'confidence': None,
                                                            'why': ['layout reset to default']}
            out['policy'] = policy
            out['spec'] = _compose(rec, policy, summary)
        return out

    @app.post('/api/search/{search_id}/alternatives')
    def layout_alternatives(search_id: str, body: Optional[AlternativesRequest] = None):
        rec = _get(search_id)
        state_name = (body.policy if body and body.policy else None) or (rec.get('policy') or {}).get('name') or 'focused'
        cur_policy = _with_user_preference(get_policy(state_name), rec.get('condition'))
        presets = pick_contrasting_presets(cur_policy, count=3)
        alts = []
        for preset in presets:
            alt_pol = apply_preference(get_policy(state_name), preset['preference'])
            spec = composer.compose(
                rec['query'], rec['stageA'], rec['_sources_full'], alt_pol,
                None if state_name == 'neutral' else {'state': state_name, 'confidence': None, 'why': ['preview']},
                trail=rec['_trail'], use_llm=False,
            )
            spec['claims_shown'] = sorted(referenced_claims(spec))
            alts.append({
                'id': preset['id'],
                'label': preset['label'],
                'description': preset['description'],
                'badges': preset['badges'],
                'preference': preset['preference'],
                'policy': alt_pol,
                'spec': spec,
            })
        return {'search_id': search_id, 'state': state_name, 'alternatives': alts}

    @app.post('/api/search/{search_id}/customize')
    def customize_layout(search_id: str, body: CustomizeLayoutRequest):
        rec = _get(search_id)
        if _is_study_isolated(rec.get('condition')):
            raise HTTPException(status_code=403, detail='Layout customization is disabled during Control/Yoked study blocks.')
        base = get_policy(body.state)
        pref = synthesize_preference(base, issues=body.issues, feedback=body.feedback,
                                     llm=getattr(stage_a, 'llm', None),
                                     base_preference=body.base_preference)
        custom_pol = apply_preference(base, pref)
        summary = None if body.state == 'neutral' else {
            'state': body.state, 'confidence': None,
            'why': ['user requested custom layout: ' + (body.feedback or ', '.join(body.issues))[:100]],
        }
        spec = composer.compose(
            rec['query'], rec['stageA'], rec['_sources_full'], custom_pol,
            summary, trail=rec['_trail'], history=rec['_history'], use_llm=True,
        )
        spec['claims_shown'] = sorted(referenced_claims(spec))
        research.record_event('layout_customize', search_id, target=body.state)
        return {'search_id': search_id, 'state': body.state, 'preference': pref,
                'policy': custom_pol, 'spec': spec}

    @app.post('/api/search/{search_id}/followup')
    def resolve_followup(search_id: str, body: FollowUpResolveRequest):
        import re as _re
        rec = _get(search_id)
        q_raw = ' '.join(body.question.split()).strip()
        if not q_raw:
            raise HTTPException(status_code=422, detail='empty follow-up')
        sa = rec.get('stageA') or {}
        ent = sa.get('entity') or {}
        ents = sa.get('key_entities') or []
        subject = (ent.get('name') or (ents[0] if ents else '') or '').strip()
        resolved = q_raw
        needs_context = (
            bool(subject)
            and subject.lower() not in q_raw.lower()
            and (
                bool(_re.search(r'\b(he|she|they|it|him|her|them|his|their|its|this|that|these|those)\b', q_raw, _re.I))
                or len(q_raw.split()) < 8
            )
        )
        if needs_context:
            llm = getattr(stage_a, 'llm', None)
            rewritten = ''
            if llm is not None and getattr(llm, 'key', ''):
                try:
                    raw_res, _ = llm.complete_json(
                        [
                            {'role': 'system',
                             'content': 'Rewrite a follow-up search question into a standalone web search query (<=14 words) '
                                        'by replacing pronouns with the subject. Return ONLY JSON: {"query": "..."}.'},
                            {'role': 'user',
                             'content': json.dumps({
                                 'previous_query': rec.get('query', ''),
                                 'subject': subject,
                                 'followup': q_raw,
                             }, ensure_ascii=False)},
                        ],
                        max_tokens=80, timeout=8, temperature=0.0,
                    )
                    if isinstance(raw_res, dict) and isinstance(raw_res.get('query'), str):
                        rewritten = ' '.join(raw_res['query'].split()).strip()[:200]
                except Exception:
                    rewritten = ''
            if rewritten:
                resolved = rewritten
            else:
                cleaned = _re.sub(r'^(?:what about|tell me more about|and|what|how about)\s+', '', q_raw, flags=_re.I).strip()
                resolved = '{} {}'.format(subject, cleaned or q_raw).strip()[:200]
        research.record_event('followup_bar', search_id, target=resolved[:120])
        return {'resolved_query': resolved, 'subject': subject or rec.get('query', '')}

    @app.post('/api/search/{search_id}/view')
    def view_choice(search_id: str, body: ViewChoice):
        _get(search_id)
        hub.anticipator.user_choice(search_id, body.policy)
        research.record_event('standard_view' if body.policy == 'neutral' else 'adapted_view',
                              search_id, target=body.policy)
        return {'ok': True}

    @app.post('/api/search/{search_id}/proposal')
    def proposal(search_id: str, body: ProposalAction):
        rec = _get(search_id)
        try:
            target = hub.anticipator.respond(body.proposal_id, body.action)
        except KeyError as e:
            raise HTTPException(status_code=409, detail=str(e).strip("'"))
        hub.text.add_event(search_id, '{} offer'.format(body.action))
        hub.tick()
        if target is None:
            return {'search_id': search_id, 'action': body.action, 'policy': None, 'spec': None}
        policy = get_policy(target)
        fused = (hub.current() or {}).get('fused')
        summary = None if target == 'neutral' else (
            state_summary_from(fused) if fused and fused.get('committed_state') == target
            else {'state': target, 'confidence': None, 'why': ['offered by Aura and accepted']})
        spec = _compose(rec, policy, summary)
        return {'search_id': search_id, 'action': body.action, 'policy': policy, 'spec': spec}

    @app.post('/api/simulate')
    def simulate(body: MoodSimulation):
        if controller and controller.blinded:
            raise HTTPException(status_code=403, detail='Simulation is locked during a blinded study recording.')
        st = hub.simulate(body.state, body.duration_s)
        if controller:
            if body.state == 'overwhelmed':
                controller._sim_ticks = 30
            elif body.state is None:
                controller._sim_ticks = 0
        research.record_event('mood_sim_start' if body.state else 'mood_sim_stop', None,
                              target=body.state)
        return {'simulation': st}

    @app.get('/api/camera')
    def camera_status():
        from backend.vision.sensor import vision_available
        if hub.camera is None:
            ok, why = vision_available()
            return {'available': ok, 'active': False, 'loading': False, 'error': None if ok else why,
                    'latest': None}
        return hub.camera.status()

    @app.get('/api/camera/explain')
    def camera_explain():
        if hub.camera is None or not hub.camera.active:
            return {'active': False, 'detail': None, 'used_by_fusion': False}
        from backend.search.state_fusion import CAMERA_FRESH_S
        lat = hub.camera.latest() or {}
        used = bool(lat.get('face')) and time.time() - lat.get('ts', 0) <= CAMERA_FRESH_S and not (hub.current() or {}).get('simulation')
        return {'active': True, 'detail': hub.camera.explain(), 'used_by_fusion': used}

    @app.post('/api/camera')
    def camera_toggle(body: CameraToggle):
        from backend.vision.sensor import CameraSensor
        if hub.camera is None:
            hub.camera = CameraSensor()
        st = hub.camera.start() if body.enabled else hub.camera.stop()
        research.record_event('camera_on' if st['active'] else 'camera_off')
        return st

    @app.get('/api/study')
    def study_status():
        from backend.study_metrics import SUS_ITEMS
        st = research.status()
        type_rank = {'explain': 0, 'compare': 1, 'how-to': 2}
        all_tasks = sorted(
            [f for f in chain.fixtures.list() if f.get('task')],
            key=lambda f: (f.get('task_set') or 'ZZ', type_rank.get(f.get('type') or '', 9), f.get('id') or ''),
        )
        tasks = list(all_tasks)
        if controller:
            ts = (controller.settings.get('study_task_set') or '').strip()
            if ts:
                tokens = [tok.strip() for tok in ts.split(',') if tok.strip()]
                filtered = []
                seen = set()
                for tok in tokens:
                    tok_low = tok.lower()
                    tok_up = tok.upper()
                    for f in all_tasks:
                        fid = f.get('id') or ''
                        if fid in seen:
                            continue
                        if fid.lower() == tok_low or (f.get('task_set') or '').upper() == tok_up:
                            filtered.append(f)
                            seen.add(fid)
                if filtered:
                    tasks = filtered
            from backend.study_design import PRESSURE_TIME_LIMIT_S
            st['pressure'] = controller.settings.get('study_pressure', 'calm')
            st['block_id'] = controller.settings.get('study_block_id', '')
            st['task_set'] = ts
            st['time_limit_s'] = PRESSURE_TIME_LIMIT_S if st['pressure'] == 'pressure' else None
        else:
            st['pressure'] = 'calm'
            st['block_id'] = ''
            st['task_set'] = ''
            st['time_limit_s'] = None
        st['tasks'] = tasks
        st['sus_items'] = list(SUS_ITEMS)
        st['yoked'] = hub.yoked_status()
        return st

    @app.post('/api/study/task/start')
    def task_start(body: TaskStart):
        fx = chain.fixtures.by_id(body.task_id)
        if not fx or not fx.get('task'):
            raise HTTPException(status_code=404, detail='unknown study task')
        from backend.study_design import PRESSURE_TIME_LIMIT_S
        pressure = controller.settings.get('study_pressure', 'calm') if controller else 'calm'
        block_id = controller.settings.get('study_block_id', '') if controller else ''
        task_set = (controller.settings.get('study_task_set', '') if controller else '') or fx.get('task_set', '')
        limit = PRESSURE_TIME_LIMIT_S if pressure == 'pressure' else None
        return research.start_task(fx['id'], fx['task'], pressure=pressure,
                                   block_id=block_id, task_set=task_set, time_limit_s=limit)

    @app.post('/api/study/task/timeout')
    def task_timeout():
        return {'ok': research.mark_timeout()}

    @app.post('/api/app/study/yoked')
    def app_study_yoked(body: dict):
        if controller and controller.blinded:
            raise HTTPException(status_code=403, detail='Yoked schedule is locked during blinded recording.')
        if 'policies' in body and isinstance(body['policies'], list):
            return hub.set_yoked_schedule(body['policies'], source=body.get('source', 'custom'))
        from backend import research as research_mod
        sessions = sorted(
            research_mod.list_sessions(),
            key=lambda p: (os.path.basename(p), os.path.getmtime(p)),
        )
        # Extract policies from latest intervention session if requested
        for p in reversed(sessions):
            d = research_mod._read_session_full(p)
            if (d.get('header') or {}).get('condition') == 'intervention' and d.get('search'):
                pols = [s.get('policy') for s in d['search'] if s.get('policy')]
                if pols:
                    res = hub.set_yoked_schedule(pols, source=os.path.basename(p))
                    hub.tick()
                    return res
        raise HTTPException(status_code=404, detail='No prior intervention session with searches found.')

    @app.post('/api/study/task/end')
    def task_end():
        t = research.end_task()
        if not t:
            raise HTTPException(status_code=409, detail='no task is running')
        hub.anticipator.clear_view('task ended')
        last_task.clear()
        last_task.update(t)
        return {'task': t}

    @app.post('/api/study/survey')
    def survey(body: SurveyBody):
        stats = dict(last_task) if (body.kind == 'task' and last_task.get('id') == body.task_id) else None
        try:
            scores = research.record_survey(body.kind, body.answers, body.task_id or None,
                                            body.answer_text, stats)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        return {'ok': True, 'scores': scores, 'recorded': research.recording}

    # ------------------------------------------- Study 1 block protocol --
    STUDY_PIN_MODEL = 'openai/gpt-4.1-nano'

    def _completed_blocks(code):
        from backend import research as rm
        from backend import study_design as sd
        try:
            pseudo = rm.pseudonym(code)
        except Exception:
            return []
        done = set()
        for path in rm.sessions_for(pseudo):
            try:
                full = rm._read_session_full(path)
            except Exception:
                continue
            hdr = full.get('header') or {}
            block_id = str(hdr.get('block_id') or '').strip().upper()
            if not block_id or not full.get('summary'):
                continue
            try:
                block = sd.block_for(code, block_id)
            except ValueError:
                continue
            task_ended = any(
                task.get('event') == 'end' and task.get('task_id') == block['task_id']
                for task in full.get('task') or []
            )
            has_task_survey = any(
                survey.get('kind') == 'task' and survey.get('task_id') == block['task_id']
                for survey in full.get('survey') or []
            )
            if task_ended and has_task_survey:
                done.add(block_id)
        return sorted(done)

    def _consent_issue(code):
        from backend import research as rm
        st = rm.consent_status()
        if not st.get('granted'):
            return 'Consent is not on file yet - open Setup and give consent first.'
        if st.get('pseudonym') and st.get('pseudonym') != rm.pseudonym(code):
            return 'Consent on file belongs to a different participant code.'
        return None

    def _yoked_history(code):
        from backend import research as rm
        paths = sorted(rm.list_sessions(), key=os.path.getmtime, reverse=True)

        def policies(path):
            d = rm._read_session_full(path)
            if (d.get('header') or {}).get('condition') != 'intervention':
                return None
            p = [s.get('policy') for s in (d.get('search') or []) if s.get('policy')]
            return p or None

        pseudo = rm.pseudonym(code)
        for path in paths:
            if os.path.basename(os.path.dirname(path)) != pseudo:
                continue
            p = policies(path)
            if p:
                return {'policies': p, 'source': os.path.basename(path), 'own': True}
        for path in paths:
            p = policies(path)
            if p:
                return {'policies': p, 'source': os.path.basename(path), 'own': False}
        return None

    @app.get('/api/study/plan')
    def study_plan(code: str = ''):
        from backend import study_design as sd
        if not (code or '').strip():
            raise HTTPException(status_code=422, detail='participant code is required')
        try:
            plan = sd.plan_for(code)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        done = _completed_blocks(plan['code'])
        plan['done_block_ids'] = done
        plan['next'] = sd.next_block(plan, done)
        plan['consent_issue'] = _consent_issue(plan['code'])
        return plan

    @app.post('/api/study/block/start')
    def study_block_start(body: BlockStart):
        from backend import study_design as sd
        try:
            plan = sd.plan_for(body.code)
            block = sd.block_for(body.code, body.block_id or 'B1')
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        if controller is None:
            raise HTTPException(status_code=409, detail='no controller available')
        if getattr(controller, '_collector', None) is not None:
            raise HTTPException(status_code=409, detail='A recording is already running - end the current block first.')
        issue = _consent_issue(plan['code'])
        if issue:
            raise HTTPException(status_code=409, detail=issue)
        done = _completed_blocks(plan['code'])
        waiting = [b for b in plan['blocks']
                   if b['index'] < block['index'] and b['block_id'] not in done]
        if waiting:
            raise HTTPException(status_code=409, detail='Start {} before {}.'.format(
                waiting[0]['block_id'], block['block_id']))
        yoked = None
        if block['yoked']:
            yoked = _yoked_history(plan['code'])
            if not yoked:
                raise HTTPException(status_code=409,
                                    detail='No C2 (state-aware) trace found to replay. Run one C2 block first.')
            hub.set_yoked_schedule(yoked['policies'], source=yoked['source'])
            hub.reset_yoked()
        keep = ('study_condition', 'ambient_enabled', 'study_pressure', 'study_block_id',
                'study_task_set', 'study_order_row', 'study_pin_model')
        before = {k: controller.settings.get(k) for k in keep}
        try:
            controller.settings['participant_code'] = plan['code']
            controller.update_engine_settings({
                'study_condition': block['condition'],
                'ambient_enabled': False,
                'study_pressure': block['pressure'],
                'study_block_id': block['block_id'],
                'study_task_set': block['task_id'],
                'study_order_row': plan['order_row'],
                'study_pin_model': STUDY_PIN_MODEL,
            })
            recording = controller.start_recording()
        except PermissionError as e:
            for k, v in before.items():
                controller.settings[k] = v
            raise HTTPException(status_code=409, detail=str(e))
        hub.anticipator.clear_view('new block')
        hub.tick()
        return {'plan': plan, 'block': block, 'recording': recording, 'yoked': yoked}

    @app.post('/api/study/block/end')
    def study_block_end(body: BlockEnd):
        from backend import study_design as sd
        block = None
        if (body.code or '').strip() and (body.block_id or '').strip():
            try:
                block = sd.block_for(body.code, body.block_id)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e))
        status = research.status()
        if block and block['task_id'] not in (status.get('completed_task_ids') or []):
            raise HTTPException(
                status_code=409,
                detail='Finish the assigned task, click “I’m done”, and submit its post-task survey before ending this block.',
            )
        if block and block['sus'] and not status.get('sus_done'):
            raise HTTPException(status_code=409,
                                detail='This block closes an interface arm - submit the SUS questionnaire first.')
        if research.active_task_id():
            research.end_task()
        hub.anticipator.clear_view('block ended')
        report = research.block_report()
        if controller is None:
            return {'block': block, 'state': 'idle', 'report': report}
        if body.skip_ratings or (body.perceived_stress is not None and body.mood is not None):
            status = controller.finalize_recording(perceived_stress=body.perceived_stress,
                                                   mood=body.mood, note=body.note,
                                                   skip_ratings=body.skip_ratings)
            state = 'finalized'
        else:
            status = controller.stop_recording()
            state = 'pending_finalize'
        return {'block': block, 'state': state, 'recording': status, 'report': report}

    @app.get('/api/study/block/report')
    def study_block_report():
        return research.block_report()

    @app.post('/api/study/feedback')
    def study_feedback(body: StudyFeedback):
        answers = {'guess_state': body.guess_state, 'felt_state': body.felt_state,
                   'verdict': body.verdict}
        if body.accuracy_rating is not None:
            answers['accuracy_rating'] = body.accuracy_rating
        scores = research.record_survey('feedback', answers, body.task_id or None, body.note)
        return {'ok': True, 'scores': scores, 'recorded': research.recording}

    @app.get('/api/app/study/sessions')
    def app_study_sessions(code: str = ''):
        from backend import research as rm
        rows = rm.sessions_index()
        if (code or '').strip():
            pseudo = rm.pseudonym(code)
            rows = [r for r in rows if r.get('pseudonym') == pseudo]
        for r in rows:
            r.pop('path', None)
        return {'sessions': rows, 'deletions': rm.deletion_log(50), 'count': len(rows)}

    @app.post('/api/app/study/session/delete')
    def app_study_session_delete(body: SessionDelete):
        from backend import research as rm
        if not body.confirm:
            raise HTTPException(status_code=400,
                                detail='Explicit confirmation is required to delete a session.')
        if controller is not None and getattr(controller, '_collector', None) is not None:
            raise HTTPException(status_code=409, detail='Stop the recording before deleting sessions.')
        entry = rm.delete_session(body.session_id, reason='facilitator delete')
        if not entry:
            raise HTTPException(status_code=404, detail='session not found')
        cloud = None
        sync = getattr(controller, 'sync', None) if controller is not None else None
        if sync is not None and sync.enabled:
            cloud = sync.delete_session_doc(entry['pseudonym'], entry['session_id'])
        return {'deleted': entry['session_id'], 'cloud': cloud}

    # ------------------------------------------------ camera calibration --
    @app.get('/api/app/calibration/camera')
    def app_cam_calib_get():
        return controller.camera_calibration_status()

    @app.post('/api/app/calibration/camera/start')
    def app_cam_calib_start():
        return controller.start_camera_calibration()

    @app.post('/api/app/calibration/camera/sample')
    def app_cam_calib_sample(body: dict):
        sample = body.get('sample') if isinstance(body, dict) else None
        if not sample:
            if hub.camera is None or not hub.camera.active:
                return {'active': False, 'status': 'no_camera', 'samples': 0,
                        'message': 'Switch the camera on first.', 'calibrated': False}
            sample = hub.camera.latest() or {}
        return controller.ingest_camera_calibration(sample)

    @app.post('/api/app/calibration/camera/finish')
    def app_cam_calib_finish():
        return controller.finish_camera_calibration()

    @app.get('/api/anticipation/log')
    def anticipation_log():
        return {'log': hub.anticipator.recent_log(200)}

    @app.post('/api/search/{search_id}/compare')
    def compare(search_id: str):
        from concurrent.futures import ThreadPoolExecutor
        rec = _get(search_id)
        names = ('neutral', 'focused', 'overwhelmed', 'fatigued', 'energized', 'disoriented')

        def one(name):
            summary = None if name == 'neutral' else {'state': name, 'confidence': None,
                                                      'why': ['comparison view']}
            return name, _compose(rec, get_policy(name), summary)
        with ThreadPoolExecutor(len(names)) as ex:
            specs = dict(ex.map(one, names))
        claim_sets = {n: set(s['claims_shown']) for n, s in specs.items()}
        stage_a_ids = {c['id'] for c in rec['stageA']['claims']}
        return {'search_id': search_id, 'query': rec['query'],
                'specs': {n: dict(s, policy_label=get_policy(n)['label']) for n, s in specs.items()},
                'all_within_stage_a': all(c <= stage_a_ids for c in claim_sets.values())}

    @app.post('/api/telemetry/typing')
    def telemetry_typing(body: TypingReport):
        if body.surface == 'answer':
            presses = [e for e in body.events if isinstance(e, dict) and e.get('k') in ('n', 'b', 'r', 'rb', 'c')]
            counts = {k: sum(1 for e in presses if e.get('k') == k) for k in ('n', 'b', 'r', 'rb', 'c')}
            snap = research.record_answer_typing({
                'keys': len(presses),
                'backspaces': counts['b'],
                'repeat_backspaces': counts['rb'] + counts['r'],
                'word_deletes': counts['c'],
                'chars_typed': body.chars_typed,
                'chars_final': body.chars_final,
            })
            return {'surface': 'answer', 'typing': snap}
        snap = hub.typing.ingest(body.events, body.now)
        return {'score': snap['score'], 'fresh': snap['fresh']}

    @app.post('/api/behavior')
    def behaviour_event(body: BehaviourEvent):
        hub.behaviour.add_event(body.type)
        view = hub.anticipator.snapshot()['view']
        research.record_event(body.type, (view or {}).get('search_id'))
        return {'ok': True}

    @app.post('/api/search/event')
    def search_interaction_event(body: SearchInteractionEvent):
        view = hub.anticipator.snapshot()['view']
        sid = body.search_id or (view or {}).get('search_id')
        research.record_event(body.kind, sid, target=body.target)
        return {'ok': True, 'recorded': research.recording}

    # ------------------------------------------------- unified companion API --

    @app.get('/api/app/status')
    def app_status():
        return controller.app_status()

    @app.post('/api/app/comfort')
    def app_comfort(body: ComfortUpdate):
        return controller.set_comfort(**body.model_dump())

    @app.post('/api/app/audio')
    def app_audio(body: AudioAction):
        try:
            return controller.audio_action(body.action)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

    @app.post('/api/app/nudge')
    def app_nudge(body: NudgeAction):
        return controller.nudge_action(body.action, body.snooze_minutes)

    @app.post('/api/app/breathing')
    def app_breathing(body: BreathingState):
        controller.set_breathing_active(body.active)
        return {'ok': True}

    @app.post('/api/app/focus/clear-digest')
    def app_clear_digest():
        controller.clear_focus_digest()
        return {'ok': True}

    @app.get('/api/app/chat')
    def app_chat_get():
        return controller.chat_history()

    @app.post('/api/app/chat/send')
    def app_chat_send(body: ChatSend):
        return controller.chat_send(body.text)

    @app.post('/api/app/chat/reset')
    def app_chat_reset():
        return controller.chat_reset()

    @app.get('/api/app/journal')
    def app_journal_get():
        return controller.journal_list()

    @app.post('/api/app/journal/reflect')
    def app_journal_reflect(body: JournalNote):
        return controller.journal_reflect(body.note)

    @app.post('/api/app/journal/note')
    def app_journal_note(body: JournalNote):
        return controller.save_journal_note(body.note, body.reflection)

    @app.get('/api/app/consent')
    def app_consent_get():
        return controller.consent_info()

    @app.post('/api/app/consent/grant')
    def app_consent_grant(body: ConsentGrant):
        try:
            return controller.grant_consent(body.participant_code, body.store_queries)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

    @app.post('/api/app/consent/withdraw')
    def app_consent_withdraw(body: ConsentWithdraw):
        try:
            if body.confirm is True:
                research.abandon_task()
                last_task.clear()
            return controller.withdraw_consent(confirm=body.confirm)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    @app.post('/api/app/calibration/start')
    def app_calib_start(body: CalibrationStart):
        return controller.start_calibration(body.duration_s)

    @app.post('/api/app/calibration/cancel')
    def app_calib_cancel():
        return controller.cancel_calibration()

    @app.post('/api/app/calibration/sample')
    def app_calib_sample(body: CalibrationSample):
        return controller.ingest_calibration_sample(body.model_dump())

    @app.post('/api/app/recording/start')
    def app_rec_start():
        try:
            return controller.start_recording()
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))

    @app.post('/api/app/recording/stop')
    def app_rec_stop():
        return controller.stop_recording()

    @app.post('/api/app/recording/resume')
    def app_rec_resume():
        return controller.resume_recording()

    @app.post('/api/app/recording/finalize')
    def app_rec_finalize(body: RecordingFinalize):
        if research.active_task_id() is not None:
            research.abandon_task()
        hub.anticipator.clear_view('recording finalized')
        last_task.clear()
        return controller.finalize_recording(**body.model_dump())

    @app.get('/api/app/study/audit')
    def app_study_audit():
        from backend import research as research_mod
        rep = research_mod.audit()
        return {
            'sessions': rep['sessions'],
            'finalized': rep['finalized'],
            'incomplete': rep['incomplete'],
            'incomplete_sessions': rep['incomplete_sessions'],
            'participants': rep['participants'],
            'by_pseudonym': rep['by_pseudonym'],
            'chain_ok': rep['chain_ok'],
            'bad_count': len(rep.get('bad') or []),
            'consent': rep['consent'],
            'retention_days': rep['retention_days'],
            'data_root': rep['data_root'],
        }

    @app.get('/api/app/study/pseudonym')
    def app_study_pseudonym(code: str = ''):
        from backend import research as research_mod
        clean = (code or '').strip()
        if not clean:
            raise HTTPException(status_code=422, detail='participant code is required')
        p = research_mod.pseudonym(clean)
        rep = research_mod.audit()
        counts = rep['by_pseudonym'].get(p, {'total': 0, 'finalized': 0, 'incomplete': 0})
        return {'code': clean.upper(), 'pseudonym': p, 'sessions': counts}

    @app.post('/api/app/study/export')
    def app_study_export(body: Optional[ExportRequest] = None):
        from backend import paths as paths_mod
        from backend import research as research_mod
        ts = time.strftime('%Y%m%d_%H%M%S')
        dest = os.path.join(paths_mod.base_dir(), 'exports', ts)
        inc = bool(body.include_incomplete) if body else False
        res = research_mod.export_dataset(dest, include_incomplete=inc)
        res['export_dir'] = dest
        return res

    @app.get('/api/app/study/export.zip')
    def app_study_export_zip(include_incomplete: bool = False):
        import io
        import tempfile
        import zipfile
        from backend import research as research_mod
        buf = io.BytesIO()
        ts = time.strftime('%Y%m%d_%H%M%S')
        with tempfile.TemporaryDirectory() as tmp:
            res = research_mod.export_dataset(tmp, include_incomplete=include_incomplete)
            with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
                for fn in sorted(os.listdir(tmp)):
                    if fn.endswith('.csv') or fn == 'export_manifest.json':
                        zf.write(os.path.join(tmp, fn), arcname=fn)
        return Response(
            content=buf.getvalue(),
            media_type='application/zip',
            headers={
                'Content-Disposition': f'attachment; filename="aura_study_export_{ts}.zip"',
                'X-Aura-Export-Sessions': str(res['sessions']),
                'X-Aura-Export-Skipped': str(res['skipped']),
                'X-Aura-Export-Ticks': str(res['ticks']),
                'X-Aura-Export-Searches': str(res['searches_rows']),
                'X-Aura-Export-Tasks': str(res['tasks_rows']),
                'X-Aura-Export-Surveys': str(res['surveys_rows']),
            },
        )

    @app.get('/api/app/settings')
    def app_settings_get():
        return controller.engine_settings()

    @app.post('/api/app/settings')
    def app_settings_set(body: dict):
        try:
            res = controller.update_engine_settings(body)
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        if 'study_condition' in body:
            hub.tick()
        return res

    @app.post('/api/app/lab/lock')
    def app_lab_lock():
        return controller.lock_lab()

    @app.post('/api/app/lab/unlock')
    def app_lab_unlock():
        return controller.unlock_lab()

    @app.post('/api/app/demo')
    def app_demo(body: DemoAction):
        try:
            return controller.demo_action(body.action, body.level)
        except PermissionError as e:
            raise HTTPException(status_code=403, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

    @app.websocket('/ws/state')
    async def ws_state(ws: WebSocket):
        try:
            _check(ws.query_params.get('t'))
        except HTTPException:
            await ws.close(code=4401)
            return
        await ws.accept()
        last = -1
        try:
            while True:
                v = (store.version, hub.version)
                if v != last:
                    last = v
                    await ws.send_text(json.dumps(_payload()))
                await asyncio.sleep(WS_PUSH_S)
        except (WebSocketDisconnect, RuntimeError):
            return

    if ui_dist:
        assets = os.path.join(ui_dist, 'assets')
        if os.path.isdir(assets):
            app.mount('/assets', StaticFiles(directory=assets), name='assets')

        @app.get('/')
        def index():
            return FileResponse(os.path.join(ui_dist, 'index.html'))
    else:
        @app.get('/')
        def index_placeholder():
            return HTMLResponse(_PLACEHOLDER)

    return app


class SearchServer:
    """Runs uvicorn in a daemon thread; stop() asks it to exit cleanly."""

    def __init__(self, store, port=DEFAULT_PORT, token=None, ui_dist=None, get_collector=None, controller=None, auto_camera=False):
        self.store = store
        if get_collector is None and controller is not None:
            get_collector = lambda: controller._collector
        self.get_collector = get_collector
        self.controller = controller
        self.auto_camera = bool(auto_camera)
        self.port = port
        self.token = token or secrets.token_urlsafe(24)
        self.ui_dist = ui_dist if ui_dist is not None else find_ui_dist()
        self._server = None
        self._thread = None
        self.error = None

    @property
    def url(self):
        return 'http://{}:{}/?t={}'.format(HOST, self.port, self.token)

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive() and self._server and self._server.started)

    @staticmethod
    def _port_free(port):
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, port))
                return True
            except OSError:
                return False

    def start(self):
        import uvicorn
        for p in range(self.port, self.port + 10):
            if p != 8080 and self._port_free(p):
                if p != self.port:
                    print('[Aura v2] port {} busy; using {}'.format(self.port, p))
                self.port = p
                break
        from backend.search.research_bridge import ResearchBridge
        app = create_app(self.store, self.token, self.ui_dist,
                         research=ResearchBridge(self.get_collector),
                         controller=self.controller)
        self.hub = app.state.hub.start()
        if self.auto_camera:
            def _boot_camera():
                try:
                    from backend.vision.sensor import CameraSensor, vision_available
                    ok, _ = vision_available()
                    if ok and self.hub.camera is None:
                        self.hub.camera = CameraSensor()
                    if self.hub.camera is not None and not self.hub.camera.active:
                        self.hub.camera.start()
                except Exception as e:
                    print('[Aura v2] auto camera skipped:', e)
            threading.Thread(target=_boot_camera, name='aura-auto-camera', daemon=True).start()
        if self.controller is not None:
            self.controller.search_server = self
        config = uvicorn.Config(app, host=HOST, port=self.port, log_level='warning',
                                access_log=False, lifespan='off')
        self._server = uvicorn.Server(config)

        def _run():
            try:
                self._server.run()
            except BaseException as e:
                self.error = str(e)
        self._thread = threading.Thread(target=_run, name='aura-v2-server', daemon=True)
        self._thread.start()
        return self

    def wait_started(self, timeout=5.0):
        end = time.time() + timeout
        while time.time() < end:
            if self._server and self._server.started:
                return True
            if self._thread and not self._thread.is_alive():
                return False
            time.sleep(0.05)
        return False

    def stop(self, timeout=3.0):
        if getattr(self, 'hub', None):
            self.hub.stop()
            if self.hub.camera is not None:
                self.hub.camera.stop()
        if self._server:
            self._server.should_exit = True
        if self._thread:
            self._thread.join(timeout)


def main():
    ap = argparse.ArgumentParser(description='Aura v2 standalone dev server')
    ap.add_argument('--standalone', action='store_true',
                    help='run headless simulated state without pynput/OS hooks')
    ap.add_argument('--port', type=int, default=DEFAULT_PORT)
    ap.add_argument('--token', default=None, help='fixed token (dev only)')
    ap.add_argument('--open', action='store_true', help='open the unified window')
    args = ap.parse_args()
    if not args.standalone:
        ap.error('only --standalone is supported from this module; use python run.py for the full desktop daemon')
    from backend.daemon_controller import AuraController
    store = LiveStateStore()
    ctrl = AuraController(standalone=True, persist=True, live_state=store, lab_unlocked=True).start()
    sim = SimulatedLiveState(store)
    sim.start()
    srv = SearchServer(store, port=args.port, token=args.token, controller=ctrl).start()
    if not srv.wait_started():
        raise SystemExit('server failed to start: {}'.format(srv.error))
    print('[Aura v2] standalone dev server:', srv.url)
    if args.open:
        from backend.search.window import open_search_window
        open_search_window(srv.url)
    try:
        while srv._thread.is_alive():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        sim.stop()
        ctrl.stop()
        srv.stop()


if __name__ == '__main__':
    main()
