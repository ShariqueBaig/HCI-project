import { ArrowUpRight, CornerDownRight, Loader2, MessageSquarePlus } from 'lucide-react';
import { useState } from 'react';
import { apiPost } from '../api';
import type { SearchResponse } from '../types';

export function FollowUpBar({
  data,
  threadTrail = [],
  onFollowUpQuery,
  onJumpThread,
}: {
  data: SearchResponse;
  threadTrail?: string[];
  onFollowUpQuery: (resolvedQuery: string) => void;
  onJumpThread?: (query: string) => void;
}) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);

  const subject =
    data.stageA.entity?.name ||
    data.stageA.key_entities?.[0] ||
    data.query;

  const suggestions: string[] = [];
  if (data.stageA.entity?.kind === 'person') {
    suggestions.push(`What is ${subject} best known for?`);
    suggestions.push(`Recent work by ${subject}`);
  } else if (data.stageA.comparison_axes?.length) {
    suggestions.push(`Which is better for ${data.stageA.comparison_axes[0]}?`);
    if (data.stageA.comparison_axes[1]) {
      suggestions.push(`Compare ${data.stageA.comparison_axes[1]} in detail`);
    }
  } else {
    suggestions.push(`Explain ${subject} in simpler terms`);
    suggestions.push(`Key examples of ${subject}`);
  }

  const submit = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    setBusy(true);
    try {
      const r = await apiPost<{ resolved_query: string; subject: string }>(
        `/api/search/${data.search_id}/followup`,
        { question: q },
      );
      setText('');
      onFollowUpQuery(r.resolved_query || q);
    } catch {
      setText('');
      onFollowUpQuery(`${subject} ${q}`.trim());
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      aria-label="Ask a follow-up"
      className="rounded-2xl border p-4"
      style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}
    >
      {threadTrail.length > 1 && (
        <nav aria-label="Search thread" className="mb-3 flex flex-wrap items-center gap-1.5 text-xs">
          <CornerDownRight size={13} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          <span className="font-medium" style={{ color: 'var(--aura-muted)' }}>Thread:</span>
          {threadTrail.map((q, idx) => (
            <span key={`${q}-${idx}`} className="flex items-center gap-1.5">
              {idx > 0 && <span style={{ color: 'var(--aura-subtle)' }}>›</span>}
              {idx === threadTrail.length - 1 ? (
                <span className="font-semibold" style={{ color: 'var(--aura-text)' }}>{q}</span>
              ) : (
                <button
                  type="button"
                  onClick={() => onJumpThread?.(q)}
                  className="underline underline-offset-2 hover:opacity-80"
                  style={{ color: 'var(--aura-calm)' }}
                >
                  {q}
                </button>
              )}
            </span>
          ))}
        </nav>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(text);
        }}
        className="flex flex-col gap-2 sm:flex-row"
      >
        <div
          className="flex flex-1 items-center gap-2 rounded-xl border px-3.5 py-2"
          style={{ borderColor: 'var(--aura-border-interactive)', background: 'var(--aura-bg)' }}
        >
          <MessageSquarePlus size={15} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          <input
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={240}
            placeholder={`Ask a follow-up about ${subject}…`}
            className="flex-1 bg-transparent text-sm focus:outline-none"
            style={{ color: 'var(--aura-text)' }}
          />
        </div>
        <button
          type="submit"
          disabled={!text.trim() || busy}
          className="aura-target inline-flex items-center justify-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold disabled:opacity-50"
          style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
        >
          {busy ? <Loader2 size={14} className="aura-spin" aria-hidden /> : <ArrowUpRight size={14} aria-hidden />}
          Ask follow-up
        </button>
      </form>

      {suggestions.length > 0 && (
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {suggestions.slice(0, 3).map((s) => (
            <button
              key={s}
              type="button"
              disabled={busy}
              onClick={() => void submit(s)}
              className="rounded-full border px-2.5 py-1 text-xs transition-colors hover:border-[var(--aura-calm)]"
              style={{
                borderColor: 'var(--aura-border)',
                background: 'var(--aura-surface-elev)',
                color: 'var(--aura-muted)',
              }}
            >
              {s}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
