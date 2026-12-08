import { CheckCircle2, Info, RotateCcw, SlidersHorizontal, Sparkles } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { apiPost } from '../api';
import { VIEW_MODES } from '../modes';
import type { LayoutPreference, SearchResponse, Spec, ViewPolicyName } from '../types';

export function WhyLayoutPopover({
  data,
  spec,
  stateName,
  savedPref,
  canCustomize,
  onCustomize,
  onReset,
}: {
  data: SearchResponse;
  spec: Spec;
  stateName: ViewPolicyName;
  savedPref?: LayoutPreference;
  canCustomize: boolean;
  onCustomize: () => void;
  onReset: () => void;
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const modeLabel = VIEW_MODES[stateName]?.name ?? stateName;
  const isCustomized = Boolean(
    savedPref &&
      (savedPref.topology ||
        savedPref.density ||
        savedPref.palette ||
        savedPref.custom_note ||
        savedPref.preset_id ||
        savedPref.preferred_widgets?.length ||
        savedPref.hidden_widgets?.length),
  );
  const removed = spec.report?.ungrounded_before_fix ?? 0;
  const truthOk = spec.report?.truth_invariant !== false;

  const toggle = () => {
    const next = !open;
    setOpen(next);
    if (next) {
      void apiPost('/api/search/event', {
        kind: 'why_layout_open',
        search_id: data.search_id,
        target: stateName,
      }).catch(() => undefined);
    }
  };

  return (
    <div className="relative" ref={wrapRef}>
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        className="aura-target inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium hover:border-[var(--aura-calm)]"
        style={{
          borderColor: open ? 'var(--aura-calm)' : 'var(--aura-border-interactive)',
          background: open ? 'var(--aura-accent-soft)' : 'var(--aura-surface)',
          color: 'var(--aura-text)',
        }}
      >
        <Info size={13} style={{ color: 'var(--aura-calm)' }} aria-hidden />
        Why this layout?
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Why this layout was chosen"
          className="aura-scale-in origin-top-right absolute right-0 z-30 mt-2 w-[min(360px,calc(100vw-24px))] rounded-2xl border p-4 text-xs shadow-2xl"
          style={{
            borderColor: 'var(--aura-border-interactive)',
            background: 'var(--aura-surface)',
            color: 'var(--aura-text)',
          }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-1.5 font-semibold" style={{ color: 'var(--aura-calm)' }}>
              <Sparkles size={13} aria-hidden />
              {modeLabel}
            </span>
            <span
              className="rounded-full border px-2 py-0.5 text-[10px] font-semibold"
              style={{
                borderColor: 'var(--aura-border)',
                background: 'var(--aura-surface-elev)',
                color: 'var(--aura-muted)',
              }}
            >
              {isCustomized ? `Custom · ${savedPref?.label || 'User'}` : 'Literature default'}
            </span>
          </div>

          <p className="mt-2 leading-relaxed" style={{ color: 'var(--aura-text)' }}>
            {spec.rationale || `Adapted for ${modeLabel} (${spec.topology} layout).`}
          </p>

          <div
            className="mt-3 flex flex-wrap items-center gap-1.5 rounded-xl border p-2.5"
            style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface-elev)' }}
          >
            <CheckCircle2 size={13} style={{ color: 'var(--aura-calm)' }} aria-hidden />
            <span className="font-medium">
              {data.sources.length} sources · {spec.claims_shown?.length ?? data.stageA.claims.length} claims shown
            </span>
            <span style={{ color: 'var(--aura-muted)' }}>
              · {removed} unsupported removed · {truthOk ? 'Truth-invariant ✓' : 'Checked'}
            </span>
          </div>

          <div className="mt-3">
            <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider" style={{ color: 'var(--aura-muted)' }}>
              Active widgets ({spec.topology})
            </p>
            <div className="flex flex-wrap gap-1">
              {spec.components.map((c) => (
                <span
                  key={c.id}
                  className="rounded border px-1.5 py-0.5 text-[10px]"
                  style={{ borderColor: 'var(--aura-border)', color: 'var(--aura-muted)' }}
                >
                  {c.type}
                </span>
              ))}
            </div>
          </div>

          {canCustomize && (
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t pt-2.5" style={{ borderColor: 'var(--aura-border)' }}>
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  onCustomize();
                }}
                className="inline-flex items-center gap-1 font-semibold hover:underline"
                style={{ color: 'var(--aura-calm)' }}
              >
                <SlidersHorizontal size={12} aria-hidden /> Customize layout
              </button>
              {isCustomized && (
                <button
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    onReset();
                  }}
                  className="inline-flex items-center gap-1 hover:underline"
                  style={{ color: 'var(--aura-muted)' }}
                >
                  <RotateCcw size={12} aria-hidden /> Reset to default
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
