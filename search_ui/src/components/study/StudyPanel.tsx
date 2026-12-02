import { ClipboardList, Clock, Flag, Play } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { apiGet, apiPost } from '../../api';
import type { StudyStatus, StudyTask } from '../../types';
import { SusSurvey, TaskSurvey } from './Surveys';

const DEV = new URLSearchParams(window.location.search).get('dev') === '1';

function playSoftChime() {
  try {
    const ctx = new AudioContext();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.value = 528;
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.65);
  } catch {
    /* ignore audio restrictions */
  }
}

export function StudyPanel({ recording, onTaskStart }: { recording: boolean; onTaskStart: () => void }) {
  const [st, setSt] = useState<StudyStatus | null>(null);
  const [ended, setEnded] = useState<StudyTask & { duration_s: number } | null>(null);
  const [sus, setSus] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  const timedOutRef = useRef<string | null>(null);

  const refresh = useCallback(() => {
    apiGet<StudyStatus>('/api/study').then(setSt).catch(() => setSt(null));
  }, []);
  useEffect(refresh, [refresh, recording]);
  useEffect(() => {
    if (!st?.task) return;
    const t = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(t);
  }, [st?.task]);

  const t = st?.task ?? null;
  const elapsed = t ? Math.max(0, Math.floor(now / 1000 - t.started)) : 0;
  const limit = t?.time_limit_s ?? null;
  const remaining = limit !== null ? Math.max(0, limit - elapsed) : null;

  useEffect(() => {
    if (!t || limit === null || remaining === null) return;
    if (remaining === 0 && timedOutRef.current !== `${t.id}:${t.started}`) {
      timedOutRef.current = `${t.id}:${t.started}`;
      playSoftChime();
      void apiPost('/api/study/task/timeout', {}).catch(() => undefined);
    }
  }, [t, limit, remaining]);

  if (!st || (!recording && !DEV) || !st.tasks.length) return null;

  const start = async (id: string) => {
    setBusy(true);
    try {
      await apiPost('/api/study/task/start', { task_id: id });
      timedOutRef.current = null;
      refresh();
      onTaskStart();
    } finally {
      setBusy(false);
    }
  };
  const finish = async () => {
    setBusy(true);
    try {
      const r = await apiPost<{ task: StudyTask & { duration_s: number } }>('/api/study/task/end', {});
      setEnded(r.task);
      refresh();
    } finally {
      setBusy(false);
    }
  };
  const submit = async (kind: 'task' | 'sus', answers: Record<string, unknown>, answerText = '', taskId = '') => {
    setBusy(true);
    try {
      const r = await apiPost<{ recorded: boolean; scores: Record<string, number> }>('/api/study/survey', {
        kind, task_id: taskId, answers, answer_text: answerText,
      });
      setNote(r.recorded ? 'Response saved.' : 'Not saved: recording is off.');
      setEnded(null);
      setSus(false);
    } finally {
      setBusy(false);
    }
  };

  const displaySec = remaining !== null ? remaining : elapsed;
  const urgent = remaining !== null && remaining <= 30;

  return (
    <section
      aria-label="Study task"
      className="rounded-xl border px-4 py-3 text-sm"
      style={{ borderColor: urgent ? 'var(--aura-elev)' : 'var(--aura-border)', background: 'var(--aura-surface)' }}
    >
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-medium">
          <ClipboardList size={15} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          <span>Study Tasks</span>
          {st.pressure === 'pressure' && (
            <span className="rounded-full px-2 py-0.5 text-[11px] font-medium" style={{ background: 'var(--aura-accent-soft)', color: 'var(--aura-mild)' }}>
              2-min timed
            </span>
          )}
        </h2>
        {!t && (
          <button
            type="button"
            onClick={() => setSus(true)}
            className="aura-target rounded-lg border text-xs hover:border-[var(--aura-calm)]"
            style={{ borderColor: 'var(--aura-border-interactive)' }}
          >
            Usability questionnaire (SUS)
          </button>
        )}
      </div>

      {t ? (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-3">
            <p className="min-w-0 flex-1">
              <span className="font-medium">Task:</span> {t.task}
            </p>
            <span
              className="flex items-center gap-1 tabular-nums text-xs font-semibold"
              style={{ color: urgent ? 'var(--aura-elev)' : 'var(--aura-muted)' }}
              aria-label={remaining !== null ? 'Time remaining' : 'Time on task'}
            >
              <Clock size={12} aria-hidden />
              {remaining !== null && remaining === 0
                ? 'Time up — please finish'
                : `${String(Math.floor(displaySec / 60)).padStart(2, '0')}:${String(displaySec % 60).padStart(2, '0')}`}
            </span>
            <button
              type="button"
              disabled={busy}
              onClick={finish}
              className="aura-target flex items-center gap-1.5 rounded-lg px-4 text-sm font-medium disabled:opacity-50"
              style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
            >
              <Flag size={14} aria-hidden /> I&apos;m done
            </button>
          </div>
          {limit !== null && (
            <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ background: 'var(--aura-track)' }}>
              <div
                className="h-full transition-all duration-300"
                style={{
                  width: `${Math.max(0, Math.min(100, ((remaining ?? 0) / limit) * 100))}%`,
                  background: urgent ? 'var(--aura-elev)' : 'var(--aura-calm)',
                }}
              />
            </div>
          )}
        </div>
      ) : (
        <ul className="space-y-2">
          {st.tasks.map((f) => (
            <li key={f.id} className="flex items-center gap-3">
              <span className="min-w-0 flex-1">{f.task}</span>
              <button
                type="button"
                disabled={busy}
                onClick={() => start(f.id)}
                className="aura-target flex items-center gap-1.5 rounded-lg border text-xs hover:border-[var(--aura-calm)] disabled:opacity-50"
                style={{ borderColor: 'var(--aura-border-interactive)' }}
              >
                <Play size={12} aria-hidden /> Start
              </button>
            </li>
          ))}
        </ul>
      )}
      {note && <p role="status" className="mt-2 text-xs" style={{ color: 'var(--aura-muted)' }}>{note}</p>}

      {ended && (
        <TaskSurvey
          task={ended.task}
          busy={busy}
          onCancel={() => setEnded(null)}
          onSubmit={(answers, text) => submit('task', answers, text, ended.id)}
        />
      )}
      {sus && (
        <SusSurvey
          items={st.sus_items}
          busy={busy}
          onClose={() => setSus(false)}
          onSubmit={(items) => submit('sus', { sus_items: items })}
        />
      )}
    </section>
  );
}
