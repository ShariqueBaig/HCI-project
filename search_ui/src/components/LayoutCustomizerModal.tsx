import {
  Check,
  ChevronLeft,
  ChevronRight,
  Loader2,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Undo2,
  Wand2,
  X,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { apiPost } from '../api';
import { VIEW_MODES } from '../modes';
import { getLayoutTokenStyle, PALETTE_SWATCH } from '../palettes';
import type {
  AlternativesResponse,
  CustomizeLayoutResponse,
  LayoutAlternative,
  LayoutPreference,
  LayoutPreferenceSaveResponse,
  PaletteId,
  Policy,
  SearchResponse,
  Spec,
  ThemeId,
  ViewPolicyName,
} from '../types';
import { GenUIRenderer } from './genui/GenUIRenderer';

const STYLE_CHIPS = [
  { id: 'palette_emerald', label: 'Calm Emerald', swatch: '#10b981' },
  { id: 'palette_amber', label: 'Warm Amber', swatch: '#f59e0b' },
  { id: 'palette_violet', label: 'Deep Violet', swatch: '#8b5cf6' },
  { id: 'palette_rose', label: 'Soft Rose', swatch: '#f43f5e' },
  { id: 'palette_mono', label: 'Monochrome', swatch: '#71717a' },
  { id: 'font_serif', label: 'Editorial serif' },
  { id: 'flat_minimal', label: 'Minimal flat cards' },
] as const;

const STRUCTURE_CHIPS = [
  { id: 'too_much_text', label: 'Too much text' },
  { id: 'want_more_detail', label: 'Want more detail' },
  { id: 'single_column', label: 'Single column' },
  { id: 'sources_on_side', label: 'Sources on the side' },
  { id: 'larger_text', label: 'Larger text' },
  { id: 'hide_extra_prompts', label: 'Hide extra prompts' },
  { id: 'more_visuals', label: 'More visuals & diagrams' },
  { id: 'minimal_visuals', label: 'Fewer visuals' },
] as const;

interface TweakedEntry {
  preference: LayoutPreference;
  policy: Policy;
  spec: Spec;
}

export function LayoutCustomizerModal({
  open,
  data,
  stateName,
  theme,
  hasSavedPreference,
  onClose,
  onApplied,
}: {
  open: boolean;
  data: SearchResponse;
  stateName: ViewPolicyName;
  theme: ThemeId;
  hasSavedPreference: boolean;
  onClose: () => void;
  onApplied: (policy: Policy, spec: Spec, preferences: Record<string, LayoutPreference>) => void;
}) {
  const [alternatives, setAlternatives] = useState<LayoutAlternative[]>([]);
  const [activeIdx, setActiveIdx] = useState(0);
  const [tweaksById, setTweaksById] = useState<Record<string, TweakedEntry>>({});
  const [tweakOpen, setTweakOpen] = useState(false);
  const [loadingAlts, setLoadingAlts] = useState(false);
  const [selectedIssues, setSelectedIssues] = useState<string[]>([]);
  const [feedback, setFeedback] = useState('');
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setErr(null);
    setActiveIdx(0);
    setTweaksById({});
    setTweakOpen(false);
    setSelectedIssues([]);
    setFeedback('');
    setLoadingAlts(true);
    apiPost<AlternativesResponse>(`/api/search/${data.search_id}/alternatives`, { policy: stateName })
      .then((r) => setAlternatives(r.alternatives || []))
      .catch((e) => setErr((e as Error).message || 'Could not load layout alternatives.'))
      .finally(() => setLoadingAlts(false));
  }, [open, data.search_id, stateName]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
      if (alternatives.length > 1 && document.activeElement?.tagName !== 'INPUT') {
        if (e.key === 'ArrowRight') setActiveIdx((i) => (i + 1) % alternatives.length);
        if (e.key === 'ArrowLeft') setActiveIdx((i) => (i - 1 + alternatives.length) % alternatives.length);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose, alternatives.length]);

  if (!open) return null;

  const modeLabel = VIEW_MODES[stateName]?.name ?? stateName;
  const baseAlt = alternatives[activeIdx] ?? null;
  const tweaked = baseAlt ? tweaksById[baseAlt.id] : undefined;
  const activePref = tweaked?.preference ?? baseAlt?.preference ?? null;
  const activePolicy = tweaked?.policy ?? baseAlt?.policy ?? null;
  const activeSpec = tweaked?.spec ?? baseAlt?.spec ?? null;

  const toggleIssue = (id: string) => {
    setSelectedIssues((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const confirmAndSave = async (
    preference: LayoutPreference,
    action: 'preset' | 'custom',
  ) => {
    setSaving(true);
    setErr(null);
    try {
      const r = await apiPost<LayoutPreferenceSaveResponse>('/api/layout-preferences', {
        state: stateName,
        preference,
        search_id: data.search_id,
        action,
      });
      if (r.policy && r.spec) {
        onApplied(r.policy, r.spec, r.preferences);
      }
      onClose();
    } catch (e) {
      setErr((e as Error).message || 'Could not save layout preference.');
    } finally {
      setSaving(false);
    }
  };

  const handleTweak = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!baseAlt || !activePref) return;
    if (!selectedIssues.length && !feedback.trim()) {
      setErr('Pick a style/layout chip or describe what you want tweaked.');
      return;
    }
    setGenerating(true);
    setErr(null);
    try {
      const r = await apiPost<CustomizeLayoutResponse>(`/api/search/${data.search_id}/customize`, {
        state: stateName,
        issues: selectedIssues,
        feedback: feedback.trim(),
        base_preference: activePref,
      });
      setTweaksById((prev) => ({
        ...prev,
        [baseAlt.id]: { preference: r.preference, policy: r.policy, spec: r.spec },
      }));
      setSelectedIssues([]);
      setFeedback('');
      setTweakOpen(false);
    } catch (e2) {
      setErr((e2 as Error).message || 'Could not tweak this layout.');
    } finally {
      setGenerating(false);
    }
  };

  const handleReset = async () => {
    setSaving(true);
    setErr(null);
    try {
      const r = await apiPost<LayoutPreferenceSaveResponse>('/api/layout-preferences/reset', {
        state: stateName,
        search_id: data.search_id,
      });
      if (r.policy && r.spec) {
        onApplied(r.policy, r.spec, r.preferences);
      }
      onClose();
    } catch (e) {
      setErr((e as Error).message || 'Could not reset layout.');
    } finally {
      setSaving(false);
    }
  };

  return createPortal(
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Customize layout"
      className="fixed inset-0 z-50 flex flex-col bg-black/75 sm:p-3"
      onClick={onClose}
    >
      <div
        className="flex h-full w-full flex-col overflow-hidden border shadow-2xl sm:rounded-2xl"
        style={{
          borderColor: 'var(--aura-border)',
          background: 'var(--aura-bg)',
          color: 'var(--aura-text)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top bar: title + full-width alternative tabs */}
        <header
          className="border-b px-4 py-3 sm:px-6"
          style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}
        >
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <SlidersHorizontal size={17} style={{ color: 'var(--aura-calm)' }} aria-hidden />
              <div>
                <h2 className="text-base font-semibold">Layout Studio · {modeLabel}</h2>
                <p className="text-xs" style={{ color: 'var(--aura-muted)' }}>
                  Browse each layout at full width, or click <strong>Tweak this layout</strong> to ask for different colors, fonts, columns, or widgets.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close layout studio"
              className="aura-target rounded-lg p-1.5 hover:bg-[var(--aura-surface-elev)]"
              style={{ color: 'var(--aura-muted)' }}
            >
              <X size={18} aria-hidden />
            </button>
          </div>

          {!loadingAlts && alternatives.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                type="button"
                aria-label="Previous layout"
                onClick={() => setActiveIdx((i) => (i - 1 + alternatives.length) % alternatives.length)}
                className="aura-target rounded-lg border p-1.5 hover:border-[var(--aura-calm)]"
                style={{ borderColor: 'var(--aura-border-interactive)', background: 'var(--aura-surface-elev)' }}
              >
                <ChevronLeft size={15} aria-hidden />
              </button>

              <div className="flex flex-1 flex-wrap gap-2">
                {alternatives.map((alt, idx) => {
                  const selected = idx === activeIdx;
                  const entry = tweaksById[alt.id];
                  const pal = (entry?.preference.palette ?? alt.preference.palette ?? 'default') as PaletteId;
                  const topo = entry?.spec.topology ?? alt.spec.topology;
                  return (
                    <button
                      key={alt.id}
                      type="button"
                      onClick={() => setActiveIdx(idx)}
                      aria-pressed={selected}
                      className="flex min-w-[11rem] flex-1 items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left text-xs transition-all"
                      style={{
                        borderColor: selected ? 'var(--aura-calm)' : 'var(--aura-border-interactive)',
                        background: selected ? 'var(--aura-accent-soft)' : 'var(--aura-surface-elev)',
                      }}
                    >
                      <span className="flex items-center gap-2 font-semibold">
                        <span
                          className="h-3 w-3 shrink-0 rounded-full border border-white/30"
                          style={{ background: PALETTE_SWATCH[pal] }}
                          aria-hidden
                        />
                        {entry?.preference.label || alt.label}
                      </span>
                      <span className="flex items-center gap-1.5">
                        {entry && (
                          <span
                            className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
                            style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
                          >
                            Tweaked
                          </span>
                        )}
                        <span className="rounded border px-1.5 py-0.5 text-[10px] capitalize" style={{ borderColor: 'var(--aura-border)', color: 'var(--aura-muted)' }}>
                          {topo}
                        </span>
                      </span>
                    </button>
                  );
                })}
              </div>

              <button
                type="button"
                aria-label="Next layout"
                onClick={() => setActiveIdx((i) => (i + 1) % alternatives.length)}
                className="aura-target rounded-lg border p-1.5 hover:border-[var(--aura-calm)]"
                style={{ borderColor: 'var(--aura-border-interactive)', background: 'var(--aura-surface-elev)' }}
              >
                <ChevronRight size={15} aria-hidden />
              </button>
            </div>
          )}
        </header>

        {/* Active layout action bar + optional inline Tweak prompt */}
        {baseAlt && activePref && activePolicy && activeSpec && (
          <div
            className="border-b px-4 py-3 sm:px-6"
            style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface-elev)' }}
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-semibold">{activePref.label || baseAlt.label}</span>
                  {baseAlt.badges.map((b) => (
                    <span
                      key={b}
                      className="rounded-full border px-2 py-0.5 text-[11px]"
                      style={{ borderColor: 'var(--aura-border)', color: 'var(--aura-muted)', background: 'var(--aura-surface)' }}
                    >
                      {b}
                    </span>
                  ))}
                  {tweaked && (
                    <button
                      type="button"
                      onClick={() =>
                        setTweaksById((prev) => {
                          const next = { ...prev };
                          delete next[baseAlt.id];
                          return next;
                        })
                      }
                      className="inline-flex items-center gap-1 text-xs underline underline-offset-2 hover:opacity-80"
                      style={{ color: 'var(--aura-muted)' }}
                    >
                      <Undo2 size={12} aria-hidden /> Revert tweak
                    </button>
                  )}
                </div>
                <p className="mt-0.5 text-xs" style={{ color: 'var(--aura-muted)' }}>
                  {tweaked?.preference.custom_note
                    ? `Tweaked: “${tweaked.preference.custom_note}”`
                    : baseAlt.description}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setTweakOpen((v) => !v)}
                  aria-expanded={tweakOpen}
                  className="aura-target inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold hover:border-[var(--aura-calm)]"
                  style={{
                    borderColor: tweakOpen ? 'var(--aura-calm)' : 'var(--aura-border-interactive)',
                    background: tweakOpen ? 'var(--aura-accent-soft)' : 'var(--aura-surface)',
                    color: 'var(--aura-text)',
                  }}
                >
                  <Wand2 size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden />
                  {tweakOpen ? 'Hide tweak prompt' : 'Tweak this layout'}
                </button>
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => confirmAndSave(activePref, tweaked ? 'custom' : 'preset')}
                  className="aura-target inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold transition-opacity hover:opacity-90 disabled:opacity-50"
                  style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
                >
                  <Check size={14} aria-hidden /> Use this layout
                </button>
              </div>
            </div>

            {tweakOpen && (
              <form
                onSubmit={handleTweak}
                className="aura-fade-up mt-3 space-y-3 rounded-xl border p-3.5"
                style={{ borderColor: 'var(--aura-calm)', background: 'var(--aura-surface)' }}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider" style={{ color: 'var(--aura-muted)' }}>
                    Colors &amp; Style:
                  </span>
                  {STYLE_CHIPS.map((ch) => {
                    const active = selectedIssues.includes(ch.id);
                    return (
                      <button
                        key={ch.id}
                        type="button"
                        onClick={() => toggleIssue(ch.id)}
                        aria-pressed={active}
                        className="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-colors"
                        style={{
                          borderColor: active ? 'var(--aura-calm)' : 'var(--aura-border-interactive)',
                          background: active ? 'var(--aura-accent-soft)' : 'var(--aura-surface-elev)',
                          color: active ? 'var(--aura-calm)' : 'var(--aura-text)',
                        }}
                      >
                        {'swatch' in ch && (
                          <span className="h-2.5 w-2.5 rounded-full" style={{ background: ch.swatch }} aria-hidden />
                        )}
                        {ch.label}
                      </button>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="mr-1 text-[11px] font-semibold uppercase tracking-wider" style={{ color: 'var(--aura-muted)' }}>
                    Layout &amp; Density:
                  </span>
                  {STRUCTURE_CHIPS.map((ch) => {
                    const active = selectedIssues.includes(ch.id);
                    return (
                      <button
                        key={ch.id}
                        type="button"
                        onClick={() => toggleIssue(ch.id)}
                        aria-pressed={active}
                        className="rounded-full border px-2.5 py-1 text-xs font-medium transition-colors"
                        style={{
                          borderColor: active ? 'var(--aura-calm)' : 'var(--aura-border-interactive)',
                          background: active ? 'var(--aura-accent-soft)' : 'var(--aura-surface-elev)',
                          color: active ? 'var(--aura-calm)' : 'var(--aura-text)',
                        }}
                      >
                        {ch.label}
                      </button>
                    );
                  })}
                </div>

                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                    maxLength={240}
                    placeholder={`Tweak ${activePref.label || baseAlt.label}: e.g., “Make it warm amber with serif font, shorter answer, and keep photos…”`}
                    className="flex-1 rounded-xl border px-3.5 py-2 text-sm focus:outline-none"
                    style={{
                      borderColor: 'var(--aura-border-interactive)',
                      background: 'var(--aura-bg)',
                      color: 'var(--aura-text)',
                    }}
                  />
                  <button
                    type="submit"
                    disabled={generating || saving}
                    className="aura-target inline-flex items-center justify-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold disabled:opacity-50"
                    style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
                  >
                    {generating ? (
                      <>
                        <Loader2 size={14} className="aura-spin" aria-hidden /> Applying…
                      </>
                    ) : (
                      <>
                        <Sparkles size={14} aria-hidden /> Apply tweak
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}

            {err && (
              <p role="alert" className="mt-2 text-xs" style={{ color: 'var(--aura-elev)' }}>
                {err}
              </p>
            )}
          </div>
        )}

        {/* Full-window live preview stage */}
        <div
          className="flex-1 overflow-y-auto transition-colors duration-200"
          style={
            activeSpec
              ? {
                  ...getLayoutTokenStyle(activeSpec.tokens, theme),
                  background: 'var(--aura-bg)',
                  color: 'var(--aura-text)',
                }
              : undefined
          }
        >
          {loadingAlts ? (
            <div className="flex h-full items-center justify-center gap-2 text-sm" style={{ color: 'var(--aura-muted)' }}>
              <Loader2 size={18} className="aura-spin" aria-hidden /> Preparing full-window layout previews…
            </div>
          ) : activeSpec ? (
            <div className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-8">
              <GenUIRenderer data={data} spec={activeSpec} theme={theme} onQuery={() => {}} />
            </div>
          ) : null}
        </div>

        {/* Footer */}
        <footer
          className="flex flex-wrap items-center justify-between gap-2 border-t px-4 py-2.5 sm:px-6"
          style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}
        >
          <div className="flex items-center gap-3">
            {hasSavedPreference && (
              <button
                type="button"
                disabled={saving}
                onClick={handleReset}
                className="aura-target inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium hover:border-[var(--aura-calm)] disabled:opacity-50"
                style={{ borderColor: 'var(--aura-border-interactive)', color: 'var(--aura-muted)' }}
              >
                <RotateCcw size={13} aria-hidden /> Reset {modeLabel} to default
              </button>
            )}
            <span className="hidden text-[11px] sm:inline" style={{ color: 'var(--aura-subtle)' }}>
              Tip: Use ← / → to switch layouts · Esc to close
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="aura-target rounded-lg border px-4 py-1.5 text-xs font-medium"
            style={{ borderColor: 'var(--aura-border-interactive)' }}
          >
            Close
          </button>
        </footer>
      </div>
    </div>,
    document.body,
  );
}
