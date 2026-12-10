import {
  AlertTriangle,
  Camera,
  Check,
  ChevronRight,
  ClipboardList,
  Loader2,
  Lock,
  Play,
  RefreshCw,
  Square,
  Trash2,
} from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { apiGet, apiPost } from '../../api';
import type { AppStatus, BlockReport, StudyBlock, StudyPlan, StudySessionRow, StudyTask } from '../../types';
import { SusSurvey } from './Surveys';

const CODE_KEY = 'aura.participant_code';

/**
 * One-click Study 1 run console.
 *
 * Enter the participant code once and the pre-registered schedule (row, form,
 * block conditions, task ids, SUS points) comes from the server's
 * ``backend/study_design.py``: start the next block, run its single task, answer
 * the SUS at the arm boundary, end the block and see the participant's report
 * card. Manual condition switching stays in Lab → Advanced for Study 0.
 */
export function StudyRunConsole({
  app,
  recording,
  onRefresh,
  onTaskStart,
}: {
  app: AppStatus | null;
  recording: boolean;
  onRefresh: () => void;
  onTaskStart: () => void;
}) {
  const [code, setCode] = useState(() => localStorage.getItem(CODE_KEY) ?? '');
  const [plan, setPlan] = useState<StudyPlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState<StudyBlock | null>(null);
  const [report, setReport] = useState<BlockReport | null>(null);
  const [stress, setStress] = useState(5);
  const [mood, setMood] = useState(5);
  const [susOpen, setSusOpen] = useState(false);
  const [susPendingEnd, setSusPendingEnd] = useState(false);
  const [verdict, setVerdict] = useState<'yes' | 'partly' | 'no' | ''>('');
  const [felt, setFelt] = useState('');
  const [feedbackNote, setFeedbackNote] = useState('');
  const [feedbackSaved, setFeedbackSaved] = useState(false);

  const [sessions, setSessions] = useState<StudySessionRow[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<StudySessionRow | null>(null);
  const [deleteWord, setDeleteWord] = useState('');
  const [camLive, setCamLive] = useState<{ available: boolean; active: boolean; error?: string | null } | null>(null);
  const [camToggleBusy, setCamToggleBusy] = useState(false);

  const loadCamStatus = useCallback(async () => {
    try {
      const r = await apiGet<{ available: boolean; active: boolean; error?: string | null }>('/api/camera');
      setCamLive(r);
    } catch {
      setCamLive(null);
    }
  }, []);
  useEffect(() => {
    void loadCamStatus();
  }, [loadCamStatus, recording]);

  const turnCameraOn = async () => {
    setCamToggleBusy(true);
    try {
      const r = await apiPost<{ available: boolean; active: boolean; error?: string | null }>('/api/camera', { enabled: true });
      setCamLive(r);
      onRefresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setCamToggleBusy(false);
    }
  };

  const loadPlan = useCallback(async (c: string) => {
    if (!c.trim()) {
      setPlan(null);
      return;
    }
    try {
      const p = await apiGet<StudyPlan>(`/api/study/plan?code=${encodeURIComponent(c.trim())}`);
      setPlan(p);
      setError(null);
      if (p.next && !active && recording) {
        setActive(p.next);
      }
    } catch (e) {
      setPlan(null);
      setError((e as Error).message);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, recording]);

  useEffect(() => {
    if (!code && app?.consent.participant_code) {
      setCode(app.consent.participant_code.toUpperCase());
    }
  }, [code, app?.consent.participant_code]);

  useEffect(() => {
    localStorage.setItem(CODE_KEY, code);
    const t = window.setTimeout(() => void loadPlan(code), 250);
    return () => window.clearTimeout(t);
  }, [code, loadPlan]);

  const loadSessions = useCallback(async () => {
    try {
      const r = await apiGet<{ sessions: StudySessionRow[] }>('/api/app/study/sessions');
      setSessions(r.sessions);
    } catch {
      setSessions([]);
    }
  }, []);
  useEffect(() => {
    void loadSessions();
  }, [loadSessions, recording]);

  const start = async (block: StudyBlock) => {
    setBusy(true);
    setError(null);
    setReport(null);
    setFeedbackSaved(false);
    setVerdict('');
    try {
      const r = await apiPost<{ plan: StudyPlan; block: StudyBlock }>('/api/study/block/start', {
        code: code.trim(),
        block_id: block.block_id,
      });
      setPlan(r.plan);
      setActive(r.block);
      // Auto-start the assigned task so the user lands directly on Search with the task running
      await apiPost<StudyTask>('/api/study/task/start', { task_id: r.block.task_id });
      onTaskStart();
      onRefresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const startTask = async (block: StudyBlock) => {
    setBusy(true);
    setError(null);
    try {
      await apiPost<StudyTask>('/api/study/task/start', { task_id: block.task_id });
      onTaskStart();
      onRefresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const end = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await apiPost<{ state: string; report: BlockReport }>('/api/study/block/end', {
        code: code.trim(),
        block_id: active?.block_id ?? plan?.next?.block_id ?? '',
        perceived_stress: stress,
        mood,
        skip_ratings: false,
      });
      setReport(r.report);
      setActive(null);
      setSusPendingEnd(false);
      await loadPlan(code);
      await loadSessions();
      onRefresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const requestEnd = () => {
    if (active?.sus) {
      setSusPendingEnd(true);
      setSusOpen(true);
      return;
    }
    void end();
  };

  const submitSus = async (items: number[]) => {
    setBusy(true);
    try {
      const r = await apiPost<{ recorded: boolean }>('/api/study/survey', {
        kind: 'sus', answers: { sus_items: items },
      });
      if (!r.recorded) throw new Error('SUS response was not saved because recording is off.');
      setSusOpen(false);
      onRefresh();
      if (susPendingEnd) await end();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const submitFeedback = async () => {
    setBusy(true);
    try {
      await apiPost('/api/study/feedback', {
        verdict,
        guess_state: report?.states ? Object.keys(report.states)[0] ?? '' : '',
        felt_state: felt,
        note: feedbackNote,
      });
      setFeedbackSaved(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const deleteSession = async () => {
    if (!deleteTarget) return;
    setBusy(true);
    try {
      await apiPost('/api/app/study/session/delete', {
        session_id: deleteTarget.session_id,
        confirm: true,
      });
      setDeleteTarget(null);
      setDeleteWord('');
      await loadSessions();
      onRefresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const cam = app?.calibration.camera;
  const [camBusy, setCamBusy] = useState(false);
  const pollCamera = useCallback(async () => {
    if (!cam?.active) return;
    try {
      await apiPost('/api/app/calibration/camera/sample', {});
      onRefresh();
    } catch {
      /* camera off */
    }
  }, [cam?.active, onRefresh]);
  useEffect(() => {
    if (!cam?.active) return;
    const t = window.setInterval(() => void pollCamera(), 1000);
    return () => window.clearInterval(t);
  }, [cam?.active, pollCamera]);

  const cameraAction = async (path: 'start' | 'finish') => {
    setCamBusy(true);
    try {
      await apiPost(`/api/app/calibration/camera/${path}`, {});
      onRefresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setCamBusy(false);
    }
  };

  const done = new Set(plan?.done_block_ids ?? []);

  return (
    <div className="flex flex-col gap-5">
      <section
        aria-label="Study run console"
        className="rounded-xl border p-4"
        style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}
      >
        <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
          <label className="text-sm">
            <span className="mb-1 block font-medium">Participant code</span>
            <input
              value={code}
              onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="P01"
              maxLength={4}
              className="w-28 rounded-lg border bg-transparent px-3 py-2 text-sm tabular-nums"
              style={{ borderColor: 'var(--aura-border-interactive)' }}
            />
          </label>
          <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--aura-muted)' }}>
            {camLive && (
              camLive.active ? (
                <span className="flex items-center gap-1 rounded-full px-2.5 py-1" style={{ background: 'var(--aura-accent-soft)', color: 'var(--aura-calm)' }}>
                  <Camera size={11} aria-hidden /> Camera ON
                </span>
              ) : (
                <button
                  type="button"
                  disabled={camToggleBusy || !camLive.available}
                  onClick={() => void turnCameraOn()}
                  className="aura-target flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium disabled:opacity-50"
                  style={{ borderColor: 'var(--aura-mild)', color: 'var(--aura-mild)' }}
                  title={camLive.error ?? 'Enable webcam affect telemetry before starting block'}
                >
                  <Camera size={12} aria-hidden /> {camToggleBusy ? 'Starting…' : 'Camera OFF · Turn ON'}
                </button>
              )
            )}
            <button
              type="button"
              onClick={() => void loadPlan(code)}
              className="aura-target flex items-center gap-1.5 rounded-lg border px-3 py-2"
              style={{ borderColor: 'var(--aura-border-interactive)' }}
            >
              <RefreshCw size={13} aria-hidden /> Refresh
            </button>
            {recording ? (
              <span className="flex items-center gap-1 rounded-full px-2.5 py-1" style={{ background: 'var(--aura-accent-soft)', color: 'var(--aura-calm)' }}>
                <Check size={11} aria-hidden /> Recording
              </span>
            ) : (
              <span className="rounded-full px-2.5 py-1" style={{ background: 'var(--aura-surface-elev)' }}>
                Idle
              </span>
            )}
          </div>
        </div>

        {plan && (
          <p className="mb-3 text-xs" style={{ color: 'var(--aura-muted)' }}>
            {plan.code} · cycle {plan.cycle} · {plan.order_row} · Form {plan.form}
            {plan.done_block_ids.length > 0 && ` · ${plan.done_block_ids.join(', ')} done`}
            {' · '}Guided flow: click <strong>Start</strong> below (auto-sets condition, timer &amp; task).
          </p>
        )}
        {plan?.consent_issue && (
          <p role="alert" className="mb-3 flex items-center gap-2 rounded-lg border px-3 py-2 text-xs"
             style={{ borderColor: 'var(--aura-mild)', color: 'var(--aura-mild)' }}>
            <AlertTriangle size={13} aria-hidden /> {plan.consent_issue}
          </p>
        )}
        {error && (
          <p role="alert" className="mb-3 rounded-lg border px-3 py-2 text-xs"
             style={{ borderColor: 'var(--aura-elev)', color: 'var(--aura-elev)' }}>
            {error}
          </p>
        )}

        {plan && (
          <ol className="divide-y" style={{ borderColor: 'var(--aura-border)' }}>
            {plan.blocks.map((b) => {
              const isDone = done.has(b.block_id);
              const isCurrent = plan.next?.block_id === b.block_id;
              const isActive = active?.block_id === b.block_id;
              return (
                <li key={b.block_id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
                  <span className="w-9 tabular-nums font-semibold">{b.block_id}</span>
                  <span className="min-w-0 flex-1">
                    {b.condition_label}
                    <span className="ml-2 text-[11px]" style={{ color: 'var(--aura-subtle)' }}>
                      {b.pressure_label} · slot #{b.task_slot} · {b.task_id}
                    </span>
                  </span>
                  {b.sus && (
                    <span className="rounded-full px-2 py-0.5 text-[10px]" style={{ background: 'var(--aura-surface-elev)', color: 'var(--aura-muted)' }}>
                      SUS
                    </span>
                  )}
                  {isDone ? (
                    <span className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--aura-calm)' }}>
                      <Check size={12} aria-hidden /> done
                    </span>
                  ) : isActive ? (
                    <span className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--aura-calm)' }}>
                      <Play size={12} aria-hidden /> running
                    </span>
                  ) : isCurrent ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void start(b)}
                      className="aura-target flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50"
                      style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
                    >
                      <Play size={12} aria-hidden /> Start {b.block_id}
                    </button>
                  ) : (
                    <span className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--aura-subtle)' }}>
                      <Lock size={11} aria-hidden /> locked
                    </span>
                  )}
                </li>
              );
            })}
          </ol>
        )}

        {active && (
          <div className="mt-4 rounded-lg border p-3" style={{ borderColor: 'var(--aura-border)' }}>
            <p className="mb-2 flex items-center gap-2 text-sm font-medium">
              <ClipboardList size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden />
              {active.block_id} · {active.condition_label} · {active.pressure_label}
            </p>
            <p className="mb-3 text-sm">{active.task_id.replace(/-/g, ' ')}</p>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void startTask(active)}
                className="aura-target flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs"
                style={{ borderColor: 'var(--aura-border-interactive)' }}
              >
                <Play size={12} aria-hidden /> Start task
              </button>
              <label className="flex items-center gap-1 text-xs" style={{ color: 'var(--aura-muted)' }}>
                Stress
                <select
                  value={stress}
                  onChange={(e) => setStress(Number(e.target.value))}
                  className="rounded-md border bg-transparent px-1 py-1"
                  style={{ borderColor: 'var(--aura-border-interactive)' }}
                >
                  {Array.from({ length: 11 }, (_, i) => (
                    <option key={i} value={i}>{i}</option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-1 text-xs" style={{ color: 'var(--aura-muted)' }}>
                Mood
                <select
                  value={mood}
                  onChange={(e) => setMood(Number(e.target.value))}
                  className="rounded-md border bg-transparent px-1 py-1"
                  style={{ borderColor: 'var(--aura-border-interactive)' }}
                >
                  {Array.from({ length: 11 }, (_, i) => (
                    <option key={i} value={i}>{i}</option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                disabled={busy}
                onClick={requestEnd}
                className="aura-target ml-auto flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50"
                style={{ border: '1px solid var(--aura-elev)', color: 'var(--aura-elev)' }}
              >
                <Square size={12} aria-hidden />
                {active.sus ? 'End block (SUS first)' : 'End block & continue'}
              </button>
            </div>
          </div>
        )}
      </section>

      {report?.available && (
        <section aria-label="Report card"
                 className="rounded-xl border p-4"
                 style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}>
          <h3 className="mb-2 text-sm font-semibold">What Aura noticed this block</h3>
          <ul className="mb-3 space-y-1 text-sm" style={{ color: 'var(--aura-text)' }}>
            {(report.cues ?? []).map((c) => (
              <li key={c} className="flex items-start gap-2">
                <ChevronRight size={13} className="mt-1 shrink-0" style={{ color: 'var(--aura-calm)' }} aria-hidden />
                {c}
              </li>
            ))}
          </ul>
          <div className="mb-3 grid gap-2 text-xs sm:grid-cols-3" style={{ color: 'var(--aura-muted)' }}>
            <span>Block: {report.duration_s}s · {report.searches} searches</span>
            <span>Mean stress: {report.mean_stress ?? '–'}/100</span>
            <span>
              Camera: {Math.round((report.camera?.coverage ?? 0) * 100)}% face ({report.camera?.samples ?? 0} samples)
            </span>
            {report.agreement?.stress_vs_arousal !== undefined && (
              <span>Stress ↔ your arousal: {report.agreement.stress_vs_arousal}% agreement</span>
            )}
            {report.agreement?.face_valence_vs_sam !== undefined && (
              <span>Face ↔ your mood: {report.agreement.face_valence_vs_sam}% agreement</span>
            )}
            {report.self_report?.sam_valence != null && (
              <span>You reported mood {report.self_report.sam_valence}/9</span>
            )}
            {report.typing && report.typing.keys > 0 && (
              <span>Typing: {report.typing.chars_per_min} chars/min · {(100 * report.typing.error_rate).toFixed(1)}% corrections</span>
            )}
          </div>
          <div className="rounded-lg border p-3" style={{ borderColor: 'var(--aura-border)' }}>
            <p className="mb-2 text-sm font-medium">Did Aura read you right?</p>
            <div className="flex flex-wrap items-center gap-2">
              {(['yes', 'partly', 'no'] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  onClick={() => setVerdict(v)}
                  aria-pressed={verdict === v}
                  className="aura-target rounded-lg border px-3 py-1.5 text-xs capitalize"
                  style={{
                    borderColor: verdict === v ? 'var(--aura-calm)' : 'var(--aura-border-interactive)',
                    background: verdict === v ? 'var(--aura-accent-soft)' : 'transparent',
                  }}
                >
                  {v}
                </button>
              ))}
              <input
                value={felt}
                onChange={(e) => setFelt(e.target.value)}
                placeholder="How did you actually feel? (optional)"
                maxLength={40}
                className="min-w-40 flex-1 rounded-lg border bg-transparent px-2 py-1.5 text-xs"
                style={{ borderColor: 'var(--aura-border-interactive)' }}
              />
              <input
                value={feedbackNote}
                onChange={(e) => setFeedbackNote(e.target.value)}
                placeholder="Anything Aura got wrong? (optional)"
                maxLength={200}
                className="min-w-48 flex-1 rounded-lg border bg-transparent px-2 py-1.5 text-xs"
                style={{ borderColor: 'var(--aura-border-interactive)' }}
              />
              <button
                type="button"
                disabled={!verdict || busy || feedbackSaved}
                onClick={() => void submitFeedback()}
                className="aura-target rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50"
                style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
              >
                {feedbackSaved ? 'Saved' : 'Send feedback'}
              </button>
            </div>
          </div>
        </section>
      )}

      <section aria-label="Camera check"
               className="rounded-xl border p-4"
               style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}>
        <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
          <Camera size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden /> Camera check
          {cam?.calibrated && (
            <span className="flex items-center gap-1 text-[11px] font-normal" style={{ color: 'var(--aura-calm)' }}>
              <Check size={11} aria-hidden /> baseline saved
            </span>
          )}
        </h3>
        <p className="mb-2 text-xs" style={{ color: 'var(--aura-muted)' }}>
          {cam?.active
            ? cam.message
            : cam?.calibrated
            ? 'Camera baseline saved. You can re-check at any time.'
            : 'Switch the camera on, then capture a neutral face baseline (no images are stored).'}
        </p>
        {cam?.active && (
          <div className="mb-2 h-1.5 w-full overflow-hidden rounded-full" style={{ background: 'var(--aura-track)' }}>
            <div className="h-full rounded-full" style={{ width: `${cam.progress * 100}%`, background: 'var(--aura-calm)' }} />
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={camBusy || cam?.active}
            onClick={() => void cameraAction('start')}
            className="aura-target rounded-lg border px-3 py-1.5 text-xs disabled:opacity-50"
            style={{ borderColor: 'var(--aura-border-interactive)' }}
          >
            Start camera check
          </button>
          <button
            type="button"
            disabled={camBusy || !cam?.active}
            onClick={() => void cameraAction('finish')}
            className="aura-target rounded-lg border px-3 py-1.5 text-xs disabled:opacity-50"
            style={{ borderColor: 'var(--aura-border-interactive)' }}
          >
            Finish
          </button>
          {camBusy && <Loader2 size={14} className="aura-spin" aria-hidden />}
        </div>
      </section>

      <section aria-label="Stored sessions"
               className="rounded-xl border p-4"
               style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}>
        <div className="mb-2 flex items-center justify-between">
          <h3 className="text-sm font-semibold">Sessions on this computer</h3>
          <button
            type="button"
            onClick={() => void loadSessions()}
            className="text-xs underline"
            style={{ color: 'var(--aura-muted)' }}
          >
            Refresh
          </button>
        </div>
        {sessions.length === 0 ? (
          <p className="text-xs" style={{ color: 'var(--aura-muted)' }}>No sessions yet.</p>
        ) : (
          <ul className="divide-y" style={{ borderColor: 'var(--aura-border)' }}>
            {sessions.slice(0, 12).map((s) => (
              <li key={s.session_id} className="flex flex-wrap items-center gap-2 py-2 text-xs">
                <span className="font-mono">{s.session_id}</span>
                <span style={{ color: 'var(--aura-muted)' }}>
                  {[s.block_id, s.condition, s.pressure, s.finalized ? 'finalized' : 'incomplete']
                    .filter(Boolean)
                    .join(' · ')}
                </span>
                <span className="ml-auto tabular-nums" style={{ color: 'var(--aura-subtle)' }}>{s.size_kb} KB</span>
                <button
                  type="button"
                  onClick={() => { setDeleteTarget(s); setDeleteWord(''); }}
                  className="aura-target flex items-center gap-1 rounded-md border px-2 py-1"
                  style={{ borderColor: 'var(--aura-elev)', color: 'var(--aura-elev)' }}
                >
                  <Trash2 size={11} aria-hidden /> Delete
                </button>
              </li>
            ))}
          </ul>
        )}
        {deleteTarget && (
          <div className="mt-3 rounded-lg border p-3" style={{ borderColor: 'var(--aura-elev)' }}>
            <p className="mb-2 text-xs">
              Delete <span className="font-mono">{deleteTarget.session_id}</span>? This removes the local file and its
              database document, and records the deletion in the audit log.
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={deleteWord}
                onChange={(e) => setDeleteWord(e.target.value)}
                placeholder="Type DELETE to confirm"
                className="rounded-lg border bg-transparent px-2 py-1.5 text-xs"
                style={{ borderColor: 'var(--aura-border-interactive)' }}
              />
              <button
                type="button"
                disabled={deleteWord !== 'DELETE' || busy}
                onClick={() => void deleteSession()}
                className="aura-target rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-40"
                style={{ background: 'var(--aura-elev)', color: 'var(--aura-bg)' }}
              >
                Delete permanently
              </button>
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="rounded-lg border px-3 py-1.5 text-xs"
                style={{ borderColor: 'var(--aura-border-interactive)' }}
              >
                Cancel
              </button>
            </div>
          </div>
        )}
      </section>

      {susOpen && (
        <SusSurvey
          items={SUS_ITEMS}
          busy={busy}
          onClose={() => { setSusOpen(false); setSusPendingEnd(false); }}
          onSubmit={(items) => void submitSus(items)}
        />
      )}
    </div>
  );
}

// Mirror of backend.study_metrics.SUS_ITEMS so the console can ask for the SUS
// even before /api/study has been fetched.
const SUS_ITEMS = [
  'I think that I would like to use this search often.',
  'I found the search unnecessarily complex.',
  'I thought the search was easy to use.',
  'I think that I would need the support of a technical person to use this search.',
  'I found the various parts of this search well integrated.',
  'I thought there was too much inconsistency in this search.',
  'I would imagine that most people would learn to use this search very quickly.',
  'I found the search very cumbersome to use.',
  'I felt very confident using the search.',
  'I needed to learn a lot of things before I could get going with this search.',
];
