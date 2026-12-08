import {
  BarChart3,
  Building2,
  ChevronLeft,
  ChevronRight,
  GitBranch,
  Globe,
  MapPin,
  Package,
  RefreshCw,
  Sparkles,
  User,
  X,
} from 'lucide-react';
import { useContext, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import type { DiagramEdge, DiagramNode, EntityFact, GalleryItem, MetricItem } from '../../types';
import { Cites, Ctx, Heading } from './widgets';

const useGen = () => useContext(Ctx)!;
const cardStyle = { borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' };
const mutedStyle = { color: 'var(--aura-muted)' };

const KIND_META: Record<string, { label: string; Icon: React.ComponentType<{ size?: number | string; className?: string }> }> = {
  person: { label: 'Person', Icon: User },
  place: { label: 'Place', Icon: MapPin },
  organization: { label: 'Organization', Icon: Building2 },
  object: { label: 'Subject', Icon: Package },
  concept: { label: 'Overview', Icon: Globe },
};

/* ---------------------------------------------------------------------------
 * 1. EntityCard — Face / Photo + Quick Facts (adapts to side/main & state)
 * -------------------------------------------------------------------------*/
export function EntityCard({
  name,
  kind = 'concept',
  subtitle = '',
  image_url,
  image_caption = '',
  image_source = '',
  image_domain = '',
  facts = [],
  gallery = [],
  variant = 'standard',
  region = 'main',
}: {
  name: string;
  kind?: string;
  subtitle?: string;
  image_url?: string | null;
  image_caption?: string;
  image_source?: string;
  image_domain?: string;
  facts?: EntityFact[];
  gallery?: GalleryItem[];
  variant?: 'compact' | 'standard' | 'rich';
  region?: 'main' | 'side';
}) {
  const g = useGen();
  const [imgFailed, setImgFailed] = useState(false);
  const [failedGallery, setFailedGallery] = useState<Record<string, boolean>>({});
  const [lightbox, setLightbox] = useState<GalleryItem | null>(null);

  const showImg = Boolean(image_url) && !imgFailed;
  const meta = KIND_META[kind] ?? KIND_META.concept;
  const KindIcon = meta.Icon;
  const isSide = region === 'side';
  const isCompact = variant === 'compact';
  const isRich = variant === 'rich';

  const visibleGallery = useMemo(
    () => (gallery || []).filter((it) => it.url && !failedGallery[it.image_id]),
    [gallery, failedGallery],
  );

  const initials = useMemo(() => {
    const parts = (name || '').trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return '?';
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
  }, [name]);
  const showMonogram = !showImg && kind === 'person';

  return (
    <section
      aria-label={`${name} overview`}
      className={`rounded-xl border transition-colors ${isCompact ? 'p-4' : 'p-4 sm:p-5'}`}
      style={{
        ...cardStyle,
        borderColor: isRich ? 'var(--aura-calm)' : 'var(--aura-border)',
      }}
    >
      <div className={isSide ? 'flex flex-col gap-3.5' : 'flex flex-col gap-4 sm:flex-row sm:items-start'}>
        {showImg ? (
          <div
            className={`shrink-0 overflow-hidden rounded-xl border ${
              isSide
                ? 'aspect-[4/3] w-full'
                : isCompact
                ? 'h-24 w-24 sm:h-28 sm:w-28'
                : 'h-32 w-32 sm:h-36 sm:w-36'
            }`}
            style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface-elev)' }}
          >
            <img
              src={image_url!}
              alt={image_caption || name}
              loading="lazy"
              referrerPolicy="no-referrer"
              onError={() => setImgFailed(true)}
              className={`h-full w-full object-cover ${kind === 'person' ? 'object-top' : 'object-center'}`}
            />
          </div>
        ) : showMonogram ? (
          <div
            aria-hidden
            className={`flex shrink-0 items-center justify-center rounded-xl border font-bold tracking-wider ${
              isSide
                ? 'h-24 w-full text-2xl'
                : isCompact
                ? 'h-20 w-20 text-xl sm:h-24 sm:w-24'
                : 'h-24 w-24 text-2xl sm:h-28 sm:w-28'
            }`}
            style={{
              borderColor: 'var(--aura-calm)',
              background: 'var(--aura-accent-soft)',
              color: 'var(--aura-calm)',
            }}
          >
            {initials}
          </div>
        ) : null}

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider"
              style={{
                borderColor: 'var(--aura-calm)',
                background: 'var(--aura-accent-soft)',
                color: 'var(--aura-calm)',
              }}
            >
              <KindIcon size={11} aria-hidden />
              {meta.label}
            </span>
            {showImg && (image_domain || image_source) && (
              <span className="text-[11px]" style={{ color: 'var(--aura-subtle)' }}>
                Image · {image_domain || image_source}
              </span>
            )}
          </div>

          <h3 className="mt-1.5 text-lg font-semibold leading-snug" style={{ color: 'var(--aura-text)' }}>
            {name}
          </h3>
          {subtitle && (
            <p className="aura-readable mt-0.5 text-sm" style={mutedStyle}>
              {subtitle}
            </p>
          )}

          {facts.length > 0 && (
            <dl className="mt-3 space-y-1.5 border-t pt-2.5 text-sm" style={{ borderColor: 'var(--aura-border)' }}>
              {facts.map((f, idx) => (
                <div key={`${f.label}-${idx}`} className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
                  <dt className="text-xs font-semibold uppercase tracking-wide" style={mutedStyle}>
                    {f.label}
                  </dt>
                  <dd className="text-right font-medium" style={{ color: 'var(--aura-text)' }}>
                    {isRich ? (
                      <button
                        type="button"
                        onClick={() => g.onQuery(`${name} ${f.label} ${f.value}`.trim())}
                        className="underline decoration-dotted underline-offset-4 hover:text-[var(--aura-calm)]"
                        title={`Search more about ${name}: ${f.label}`}
                      >
                        {f.value}
                      </button>
                    ) : (
                      f.value
                    )}
                    <Cites sourceIds={f.source_ids} />
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </div>

      {!isCompact && visibleGallery.length > 0 && (
        <div className="mt-4 border-t pt-3" style={{ borderColor: 'var(--aura-border)' }}>
          <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider" style={mutedStyle}>
            Visual references
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {visibleGallery.map((item) => (
              <button
                key={item.image_id}
                type="button"
                onClick={() => setLightbox(item)}
                className="group overflow-hidden rounded-lg border text-left transition-colors hover:border-[var(--aura-calm)]"
                style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface-elev)' }}
              >
                <div className="aspect-[16/10] w-full overflow-hidden">
                  <img
                    src={item.url}
                    alt={item.caption || name}
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    onError={() => setFailedGallery((prev) => ({ ...prev, [item.image_id]: true }))}
                    className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-105"
                  />
                </div>
                {item.caption && (
                  <span className="line-clamp-1 block px-2 py-1 text-[11px]" style={mutedStyle}>
                    {item.caption}
                  </span>
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {lightbox &&
        createPortal(
          <div
            role="dialog"
            aria-modal="true"
            aria-label={lightbox.caption || name}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
            onClick={() => setLightbox(null)}
          >
            <div
              className="relative max-w-xl overflow-hidden rounded-2xl border p-3 shadow-2xl"
              style={cardStyle}
              onClick={(e) => e.stopPropagation()}
            >
              <button
                type="button"
                onClick={() => setLightbox(null)}
                aria-label="Close image preview"
                className="aura-target absolute right-3 top-3 rounded-full border p-1.5"
                style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}
              >
                <X size={16} aria-hidden />
              </button>
              <img
                src={lightbox.url}
                alt={lightbox.caption || name}
                referrerPolicy="no-referrer"
                className="max-h-[70vh] w-full rounded-xl object-contain"
              />
              {(lightbox.caption || lightbox.domain) && (
                <p className="mt-2 px-1 text-xs" style={mutedStyle}>
                  {lightbox.caption} {lightbox.domain ? `· ${lightbox.domain}` : ''}
                </p>
              )}
            </div>
          </div>,
          document.body,
        )}
    </section>
  );
}

/* ---------------------------------------------------------------------------
 * 2. VisualDiagram — Grounded Process / Cycle / Cause-Effect / Hierarchy
 * -------------------------------------------------------------------------*/
export function VisualDiagram({
  title = 'How it works',
  kind = 'flow',
  nodes = [],
  edges = [],
  mode = 'analytical',
}: {
  title?: string;
  kind?: 'flow' | 'cycle' | 'cause_effect' | 'hierarchy';
  nodes?: DiagramNode[];
  edges?: DiagramEdge[];
  mode?: 'minimal' | 'stepped' | 'analytical' | 'interactive';
}) {
  const g = useGen();
  const [activeIdx, setActiveIdx] = useState(0);
  const [showAll, setShowAll] = useState(false);

  if (!nodes.length) return null;

  const edgeLookup = new Map<string, DiagramEdge>();
  for (const e of edges) {
    edgeLookup.set(`${e.from}->${e.to}`, e);
  }
  const edgeLabelAfter = (idx: number) => {
    const cur = nodes[idx];
    const nxt = nodes[idx + 1];
    if (!cur || !nxt) return '';
    return edgeLookup.get(`${cur.id}->${nxt.id}`)?.label || '';
  };

  const isStepped = mode === 'stepped' && !showAll;
  const isInteractive = mode === 'interactive';
  const isMinimal = mode === 'minimal';
  const selected = nodes[Math.min(activeIdx, nodes.length - 1)];

  return (
    <section aria-label={title} className="rounded-xl border p-4 sm:p-5" style={cardStyle}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {kind === 'cycle' ? (
            <RefreshCw size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          ) : (
            <GitBranch size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          )}
          <Heading>{title}</Heading>
        </div>
        <div className="flex items-center gap-2">
          <span
            className="rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize"
            style={{ borderColor: 'var(--aura-border)', color: 'var(--aura-muted)' }}
          >
            {kind.replace('_', ' ')}
          </span>
          {mode === 'stepped' && (
            <button
              type="button"
              onClick={() => setShowAll((v) => !v)}
              className="rounded-lg border px-2.5 py-1 text-xs font-medium hover:border-[var(--aura-calm)]"
              style={{ borderColor: 'var(--aura-border-interactive)', color: 'var(--aura-calm)' }}
            >
              {showAll ? 'Step view' : 'Show all'}
            </button>
          )}
        </div>
      </div>

      {isStepped ? (
        <div className="flex flex-col gap-3">
          <div className="flex items-center justify-between text-xs" style={mutedStyle}>
            <span>
              Step {activeIdx + 1} of {nodes.length}
            </span>
            <div className="flex gap-1.5">
              {nodes.map((n, i) => (
                <button
                  key={n.id}
                  type="button"
                  aria-label={`Go to step ${i + 1}: ${n.label}`}
                  onClick={() => setActiveIdx(i)}
                  className="h-2.5 w-6 rounded-full transition-colors"
                  style={{
                    background: i === activeIdx ? 'var(--aura-calm)' : 'var(--aura-track)',
                  }}
                />
              ))}
            </div>
          </div>

          <div
            className="rounded-xl border p-4"
            style={{ borderColor: 'var(--aura-calm)', background: 'var(--aura-accent-soft)' }}
          >
            <div className="text-base font-semibold" style={{ color: 'var(--aura-text)' }}>
              {activeIdx + 1}. {selected.label}
              <Cites sourceIds={selected.source_ids} />
            </div>
            {selected.detail && (
              <p className="aura-readable mt-1.5 text-sm" style={mutedStyle}>
                {selected.detail}
              </p>
            )}
          </div>

          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              disabled={activeIdx === 0}
              onClick={() => setActiveIdx((i) => Math.max(0, i - 1))}
              className="aura-target inline-flex items-center gap-1 rounded-lg border px-3 py-1.5 text-sm disabled:opacity-40"
              style={{ borderColor: 'var(--aura-border-interactive)', background: 'var(--aura-surface-elev)' }}
            >
              <ChevronLeft size={15} aria-hidden /> Previous
            </button>
            <button
              type="button"
              disabled={activeIdx >= nodes.length - 1}
              onClick={() => setActiveIdx((i) => Math.min(nodes.length - 1, i + 1))}
              className="aura-target inline-flex items-center gap-1 rounded-lg border px-3 py-1.5 text-sm disabled:opacity-40"
              style={{ borderColor: 'var(--aura-calm)', background: 'var(--aura-accent-soft)' }}
            >
              Next <ChevronRight size={15} aria-hidden />
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          {nodes.length <= 4 && (
            <div
              className="hidden items-stretch md:grid"
              style={{
                gridTemplateColumns: nodes.map((_, i) => (i < nodes.length - 1 ? 'minmax(0,1fr) auto' : 'minmax(0,1fr)')).join(' '),
              }}
            >
              {nodes.flatMap((node, i) => {
                const isSelected = isInteractive && i === activeIdx;
                const edgeLbl = edgeLabelAfter(i);
                const cardEl = (
                  <button
                    key={node.id}
                    type="button"
                    disabled={!isInteractive}
                    onClick={() => isInteractive && setActiveIdx(i)}
                    className={`flex h-full flex-col justify-between rounded-xl border p-3.5 text-left transition-all ${
                      isInteractive ? 'cursor-pointer hover:border-[var(--aura-calm)]' : 'cursor-default'
                    }`}
                    style={{
                      borderColor: isSelected ? 'var(--aura-calm)' : 'var(--aura-border)',
                      background: isSelected ? 'var(--aura-accent-soft)' : 'var(--aura-surface-elev)',
                    }}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span
                          className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold tabular-nums"
                          style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
                        >
                          {i + 1}
                        </span>
                        <span className="text-sm font-semibold leading-snug" style={{ color: 'var(--aura-text)' }}>
                          {node.label}
                        </span>
                      </div>
                      {!isMinimal && node.detail && (
                        <p className="mt-2 text-xs leading-relaxed" style={mutedStyle}>
                          {node.detail}
                        </p>
                      )}
                    </div>
                    {!isMinimal && node.source_ids.length > 0 && (
                      <div className="mt-2.5 flex justify-end border-t pt-2" style={{ borderColor: 'var(--aura-border)' }}>
                        <Cites sourceIds={node.source_ids} />
                      </div>
                    )}
                  </button>
                );

                if (i >= nodes.length - 1) return [cardEl];
                return [
                  cardEl,
                  <div key={`${node.id}-arrow`} className="flex flex-col items-center justify-center px-1.5" aria-hidden>
                    {edgeLbl && (
                      <span
                        className="mb-1 rounded-full border px-2 py-0.5 text-[10px] font-medium whitespace-nowrap"
                        style={{
                          borderColor: 'var(--aura-border)',
                          background: 'var(--aura-accent-soft)',
                          color: 'var(--aura-calm)',
                        }}
                      >
                        {edgeLbl}
                      </span>
                    )}
                    <svg width="28" height="14" viewBox="0 0 28 14" className="shrink-0">
                      <line x1="2" y1="7" x2="22" y2="7" stroke="var(--aura-calm)" strokeWidth="2" strokeLinecap="round" />
                      <polyline points="18,3 23,7 18,11" fill="none" stroke="var(--aura-calm)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </div>,
                ];
              })}
            </div>
          )}

          {/* Vertical connected flowchart for >= 5 nodes or mobile */}
          <div className={`flex flex-col gap-0 ${nodes.length <= 4 ? 'md:hidden' : ''}`}>
            {nodes.map((node, i) => {
              const isSelected = isInteractive && i === activeIdx;
              const edgeLbl = edgeLabelAfter(i);
              return (
                <div key={node.id} className="flex flex-col items-stretch">
                  <button
                    type="button"
                    disabled={!isInteractive}
                    onClick={() => isInteractive && setActiveIdx(i)}
                    className={`flex flex-col justify-between rounded-xl border p-3.5 text-left transition-all ${
                      isInteractive ? 'cursor-pointer hover:border-[var(--aura-calm)]' : 'cursor-default'
                    }`}
                    style={{
                      borderColor: isSelected ? 'var(--aura-calm)' : 'var(--aura-border)',
                      background: isSelected ? 'var(--aura-accent-soft)' : 'var(--aura-surface-elev)',
                    }}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-2.5">
                        <span
                          className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold tabular-nums"
                          style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
                        >
                          {i + 1}
                        </span>
                        <span className="text-sm font-semibold leading-snug" style={{ color: 'var(--aura-text)' }}>
                          {node.label}
                        </span>
                      </div>
                      {!isMinimal && node.source_ids.length > 0 && <Cites sourceIds={node.source_ids} />}
                    </div>
                    {!isMinimal && node.detail && (
                      <p className="mt-1.5 pl-7 text-xs leading-relaxed" style={mutedStyle}>
                        {node.detail}
                      </p>
                    )}
                  </button>

                  {i < nodes.length - 1 && (
                    <div className="flex items-center justify-center gap-2 py-1" aria-hidden>
                      <svg width="14" height="22" viewBox="0 0 14 22" className="shrink-0">
                        <line x1="7" y1="1" x2="7" y2="17" stroke="var(--aura-calm)" strokeWidth="2" strokeLinecap="round" />
                        <polyline points="3,14 7,19 11,14" fill="none" stroke="var(--aura-calm)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                      </svg>
                      {edgeLbl && (
                        <span
                          className="rounded-full border px-2 py-0.5 text-[10px] font-medium"
                          style={{
                            borderColor: 'var(--aura-border)',
                            background: 'var(--aura-accent-soft)',
                            color: 'var(--aura-calm)',
                          }}
                        >
                          {edgeLbl}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {kind === 'cycle' && nodes.length >= 2 && (
            <div
              className="mt-1 flex items-center justify-center gap-2 rounded-lg border border-dashed px-3 py-1.5 text-xs font-medium"
              style={{ borderColor: 'var(--aura-calm)', background: 'var(--aura-accent-soft)', color: 'var(--aura-calm)' }}
            >
              <RefreshCw size={12} aria-hidden />
              <span>Repeats from “{nodes[nodes.length - 1].label}” back to “{nodes[0].label}”</span>
            </div>
          )}

          {isInteractive && selected && (
            <div
              className="mt-2 flex flex-wrap items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-sm"
              style={{ borderColor: 'var(--aura-calm)', background: 'var(--aura-accent-soft)' }}
            >
              <div className="min-w-0 flex-1">
                <span className="font-semibold" style={{ color: 'var(--aura-text)' }}>
                  {selected.label}:{' '}
                </span>
                <span style={mutedStyle}>{selected.detail || 'Click Explore to dig deeper into this step.'}</span>
                <Cites sourceIds={selected.source_ids} />
              </div>
              <button
                type="button"
                onClick={() => g.onQuery(`${title} ${selected.label}`.trim())}
                className="aura-target inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs font-semibold hover:brightness-110"
                style={{
                  borderColor: 'var(--aura-calm)',
                  background: 'var(--aura-surface)',
                  color: 'var(--aura-calm)',
                }}
              >
                <Sparkles size={12} aria-hidden /> Explore this
              </button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

/* ---------------------------------------------------------------------------
 * 3. MetricVisual — Grounded Hero Stat / Cards / Proportional SVG Bars
 * -------------------------------------------------------------------------*/
export function MetricVisual({
  title = 'Key numbers',
  unit = '',
  items = [],
  mode = 'bars',
}: {
  title?: string;
  unit?: string;
  items?: MetricItem[];
  mode?: 'hero' | 'cards' | 'bars' | 'interactive_bars';
}) {
  const [sortOrder, setSortOrder] = useState<'default' | 'desc' | 'asc'>('default');
  const [selectedIdx, setSelectedIdx] = useState<number>(0);

  const sortedItems = useMemo(() => {
    const arr = [...items];
    if (sortOrder === 'desc') arr.sort((a, b) => b.value - a.value);
    else if (sortOrder === 'asc') arr.sort((a, b) => a.value - b.value);
    return arr;
  }, [items, sortOrder]);

  if (!items.length) return null;

  const maxVal = Math.max(...items.map((i) => Math.abs(i.value)), 1e-6);

  if (mode === 'hero') {
    const top = items[0];
    return (
      <section
        aria-label={title}
        className="rounded-xl border p-5"
        style={{ borderColor: 'var(--aura-calm)', background: 'var(--aura-accent-soft)' }}
      >
        <div className="flex items-center gap-2">
          <BarChart3 size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          <Heading>{title}</Heading>
        </div>
        <div className="mt-1 flex flex-wrap items-baseline gap-2.5">
          <span className="text-3xl font-bold tabular-nums" style={{ color: 'var(--aura-text)' }}>
            {top.display}
          </span>
          {unit && !top.display.toLowerCase().includes(unit.toLowerCase()) && (
            <span className="text-sm font-medium" style={mutedStyle}>
              {unit}
            </span>
          )}
        </div>
        <p className="mt-1 text-sm font-medium" style={mutedStyle}>
          {top.label}
          <Cites sourceIds={top.source_ids} />
        </p>
      </section>
    );
  }

  if (mode === 'cards') {
    return (
      <section aria-label={title}>
        <Heading>{title}</Heading>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {items.map((it, idx) => (
            <div key={`${it.label}-${idx}`} className="rounded-xl border p-4" style={cardStyle}>
              <div className="text-2xl font-bold tabular-nums" style={{ color: 'var(--aura-calm)' }}>
                {it.display}
              </div>
              <div className="mt-1 text-sm font-medium" style={{ color: 'var(--aura-text)' }}>
                {it.label}
                <Cites sourceIds={it.source_ids} />
              </div>
            </div>
          ))}
        </div>
      </section>
    );
  }

  const isInteractive = mode === 'interactive_bars';
  const baseline = sortedItems[Math.min(selectedIdx, sortedItems.length - 1)];

  return (
    <section aria-label={title} className="rounded-xl border p-4 sm:p-5" style={cardStyle}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <BarChart3 size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          <Heading>
            {title}
            {unit ? ` (${unit})` : ''}
          </Heading>
        </div>
        {isInteractive && items.length > 1 && (
          <div className="flex items-center gap-1 text-xs">
            {(['default', 'desc', 'asc'] as const).map((ord) => (
              <button
                key={ord}
                type="button"
                onClick={() => setSortOrder(ord)}
                className="rounded-md border px-2 py-0.5 capitalize transition-colors"
                style={{
                  borderColor: sortOrder === ord ? 'var(--aura-calm)' : 'var(--aura-border)',
                  background: sortOrder === ord ? 'var(--aura-accent-soft)' : 'var(--aura-surface-elev)',
                  color: sortOrder === ord ? 'var(--aura-calm)' : 'var(--aura-muted)',
                }}
              >
                {ord === 'desc' ? 'Highest' : ord === 'asc' ? 'Lowest' : 'Order'}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="space-y-3">
        {sortedItems.map((it, idx) => {
          const pct = Math.max(4, Math.min(100, (Math.abs(it.value) / maxVal) * 100));
          const isPicked = isInteractive && idx === selectedIdx;
          const ratio =
            isInteractive && baseline && baseline.value > 0 && idx !== selectedIdx
              ? (it.value / baseline.value).toFixed(2)
              : null;
          return (
            <div
              key={`${it.label}-${idx}`}
              onClick={() => isInteractive && setSelectedIdx(idx)}
              className={isInteractive ? 'cursor-pointer rounded-lg p-1.5 transition-colors hover:bg-[var(--aura-surface-elev)]' : ''}
            >
              <div className="mb-1 flex items-baseline justify-between gap-2 text-sm">
                <span className="font-medium" style={{ color: 'var(--aura-text)' }}>
                  {it.label}
                  <Cites sourceIds={it.source_ids} />
                </span>
                <span className="shrink-0 font-semibold tabular-nums" style={{ color: 'var(--aura-calm)' }}>
                  {it.display}
                  {ratio && (
                    <span className="ml-1.5 text-[11px] font-normal" style={mutedStyle}>
                      ({ratio}×)
                    </span>
                  )}
                </span>
              </div>
              <svg
                viewBox="0 0 100 8"
                preserveAspectRatio="none"
                className="h-2.5 w-full overflow-hidden rounded-full"
                role="img"
                aria-label={`${it.label}: ${it.display}`}
              >
                <rect x="0" y="0" width="100" height="8" rx="4" fill="var(--aura-track)" />
                <rect
                  x="0"
                  y="0"
                  width={pct}
                  height="8"
                  rx="4"
                  fill="var(--aura-calm)"
                  opacity={isPicked ? 1 : 0.85}
                />
              </svg>
            </div>
          );
        })}
      </div>
    </section>
  );
}
