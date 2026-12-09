import { ArrowLeft, ArrowRight, Lock, Plus, RotateCw, Search, X } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { apiPost } from '../api';
import type { SearchResponse, SourceItem, ThemeId } from '../types';

/**
 * C1 · Prompt-only "classic" results page.
 *
 * Deliberately looks and behaves like an ordinary browser SERP: chrome bar with
 * back / forward / reload, an address bar you can type a new search into, a tab
 * strip, a ranked list of blue-link results with URL breadcrumbs and snippets,
 * and an inline "cached page" panel when a result is opened. No layout
 * adaptation and no Aura widgets: the control arm must stay the control arm.
 */
export function SearchResultsClassic({
  data,
  onQuery,
  theme,
}: {
  data: SearchResponse;
  onQuery: (q: string) => void;
  theme: ThemeId;
}) {
  const [entries, setEntries] = useState<{ key: string; query: string; data: SearchResponse }[]>([]);
  const [idx, setIdx] = useState(0);
  const [address, setAddress] = useState(data.query);
  const [openSource, setOpenSource] = useState<SourceItem | null>(null);
  const [flash, setFlash] = useState(false);
  const addressRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setEntries((prev) => {
      if (prev[idx]?.key === data.search_id) return prev;
      const next = prev.slice(0, idx + 1);
      next.push({ key: data.search_id, query: data.query, data });
      return next;
    });
    setAddress(data.query);
    setOpenSource(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.search_id]);

  const shown = entries[idx]?.data ?? data;

  const go = (target: number) => {
    if (target < 0 || target >= entries.length) return;
    setIdx(target);
    setAddress(entries[target].query);
    setOpenSource(null);
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = address.trim();
    if (!q) return;
    if (q === shown.query) {
      setFlash(true);
      window.setTimeout(() => setFlash(false), 600);
      return;
    }
    onQuery(q);
  };

  const openResult = (s: SourceItem) => {
    setOpenSource(s);
    void apiPost('/api/search/event', {
      kind: 'source_open',
      search_id: shown.search_id,
      target: s.id,
    }).catch(() => undefined);
  };

  const results = useMemo(() => {
    const claims = shown.stageA.claims ?? [];
    return shown.sources.map((s) => ({
      source: s,
      claims: claims.filter((c) => (c.source_ids ?? []).includes(s.id)).slice(0, 2),
      host: hostOf(s.url),
      path: pathOf(s.url),
    }));
  }, [shown]);

  // 'contrast' is a black-and-white dark theme, not a light one: treating it as
  // light painted a white address bar under near-white text.
  const light = theme === 'light' || theme === 'sepia';

  return (
    <section aria-label="Search results" className="aura-fade-up flex flex-col gap-3">
      {/* ---------------------------------------------------------- chrome -- */}
      <div
        className="rounded-xl border px-2.5 pb-2 pt-1.5"
        style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}
      >
        <div className="mb-1.5 flex items-center gap-1">
          <span
            className="rounded-t-md px-2.5 py-1 text-[11px] font-medium"
            style={{ background: 'var(--aura-surface-elev)', color: 'var(--aura-text)' }}
          >
            {shown.query.length > 34 ? `${shown.query.slice(0, 34)}…` : shown.query}
          </span>
          <button
            type="button"
            className="rounded-md px-1.5 py-1 text-xs"
            style={{ color: 'var(--aura-muted)' }}
            aria-label="New tab (run another search)"
            title="New tab"
            onClick={() => addressRef.current?.focus()}
          >
            <Plus size={13} aria-hidden />
          </button>
          {entries.length > 1 && (
            <button
              type="button"
              onClick={() => go(idx - 1)}
              className="ml-auto rounded-md px-1.5 py-1 text-[11px]"
              style={{ color: 'var(--aura-muted)' }}
              title="Close this tab"
            >
              <X size={12} aria-hidden />
            </button>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => go(idx - 1)}
            disabled={idx <= 0}
            aria-label="Back"
            className="rounded-full p-1.5 disabled:opacity-30"
            style={{ color: 'var(--aura-text)' }}
          >
            <ArrowLeft size={15} aria-hidden />
          </button>
          <button
            type="button"
            onClick={() => go(idx + 1)}
            disabled={idx >= entries.length - 1}
            aria-label="Forward"
            className="rounded-full p-1.5 disabled:opacity-30"
            style={{ color: 'var(--aura-text)' }}
          >
            <ArrowRight size={15} aria-hidden />
          </button>
          <button
            type="button"
            onClick={() => onQuery(shown.query)}
            aria-label="Reload"
            className="rounded-full p-1.5"
            style={{ color: 'var(--aura-text)' }}
          >
            <RotateCw size={14} aria-hidden />
          </button>

          <form onSubmit={submit} className="flex flex-1 items-center gap-2">
            <div
              className="flex flex-1 items-center gap-2 rounded-full border px-3"
              style={{
                borderColor: flash ? 'var(--aura-calm)' : 'var(--aura-border-interactive)',
                background: light ? '#ffffff' : 'var(--aura-bg)',
              }}
            >
              <Search size={14} style={{ color: 'var(--aura-muted)' }} aria-hidden />
              <input
                ref={addressRef}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                aria-label="Address bar"
                spellCheck={false}
                className="h-8 flex-1 bg-transparent text-sm outline-none"
                style={{ color: 'var(--aura-text)', caretColor: 'var(--aura-calm)' }}
                placeholder="Search or type a URL"
              />
              <Lock size={11} style={{ color: 'var(--aura-subtle)' }} aria-hidden />
            </div>
          </form>
        </div>
      </div>

      {/* --------------------------------------------------------- results -- */}
      <div className="px-1">
        <p className="mb-3 text-xs" style={{ color: 'var(--aura-muted)' }}>
          About {results.length} results · {shown.provider === 'fixture' ? 'study sources' : shown.provider}
        </p>

        <ol className="flex flex-col gap-5">
          {results.map(({ source, claims, host, path }) => (
            <li key={source.id} className="group">
              <div className="flex items-start gap-3">
                <span
                  className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold uppercase"
                  style={{ background: 'var(--aura-surface-elev)', color: 'var(--aura-muted)' }}
                  aria-hidden
                >
                  {host.slice(0, 1)}
                </span>
                <div className="min-w-0">
                  <button
                    type="button"
                    onClick={() => openResult(source)}
                    className="block truncate text-left text-[1.05rem] leading-snug hover:underline"
                    style={{ color: light ? '#1a0dab' : 'var(--aura-calm)' }}
                  >
                    {source.title}
                  </button>
                  <div className="truncate text-[11px]" style={{ color: light ? '#0b7a30' : 'var(--aura-muted)' }}>
                    {host}
                    <span style={{ color: 'var(--aura-subtle)' }}>{path}</span>
                  </div>
                  <p className="mt-1 text-sm" style={{ color: 'var(--aura-text)' }}>
                    {source.snippet}
                  </p>
                  {claims.length > 0 && (
                    <ul className="mt-1 list-disc pl-4 text-xs" style={{ color: 'var(--aura-muted)' }}>
                      {claims.map((c) => (
                        <li key={c.id}>{c.text}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ol>

        {results.length === 0 && (
          <p className="text-sm" style={{ color: 'var(--aura-muted)' }}>
            No results found for “{shown.query}”. Try different words.
          </p>
        )}

        {openSource && (
          <div
            className="mt-5 rounded-xl border p-4"
            style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface)' }}
          >
            <div className="mb-1 flex items-start justify-between gap-3">
              <div>
                <p className="text-sm font-semibold">{openSource.title}</p>
                <p className="text-[11px]" style={{ color: 'var(--aura-muted)' }}>
                  {openSource.url}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setOpenSource(null)}
                aria-label="Close cached page"
                className="rounded-md p-1"
                style={{ color: 'var(--aura-muted)' }}
              >
                <X size={14} aria-hidden />
              </button>
            </div>
            <p className="mt-2 text-sm">{openSource.snippet}</p>
            <a
              href={openSource.url}
              target="_blank"
              rel="noreferrer noopener"
              className="mt-2 inline-block text-xs underline"
              style={{ color: 'var(--aura-calm)' }}
            >
              Open original page
            </a>
          </div>
        )}

        <p className="mt-6 text-[11px]" style={{ color: 'var(--aura-subtle)' }}>
          {(shown.timings_ms.total / 1000).toFixed(1)} s
        </p>
      </div>
    </section>
  );
}

function hostOf(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url.slice(0, 40);
  }
}

function pathOf(url: string) {
  try {
    const u = new URL(url);
    return u.pathname === '/' ? '' : ` › ${u.pathname.replace(/^\//, '').replace(/\/$/, '')}`;
  } catch {
    return '';
  }
}
