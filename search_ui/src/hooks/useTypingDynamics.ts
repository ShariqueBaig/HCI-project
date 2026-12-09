import { useCallback, useEffect, useRef } from 'react';
import { apiPost } from '../api';

/**
 * Keystroke *timing* -> /api/telemetry/typing about once a second.
 * Never records characters or which key was pressed: only press/release times
 * and a kind, mirroring Aura's TelemetryDaemon error weights
 * (backend/search/typing.py documents the event format).
 *
 * `surface` says where the keys were typed: 'query' feeds Aura's live state
 * fusion, 'answer' is the study task answer box, whose error rate is a study
 * outcome (typing errors per keystroke), not a stress signal.
 */
type Kind = 'n' | 'b' | 'r' | 'rb' | 'c' | 'm';
interface KeyEvent {
  d?: number;
  u?: number;
  k: Kind;
}

const MODIFIERS = new Set(['Control', 'Alt', 'Meta']);
const DELETES = new Set(['Backspace', 'Delete']);
const FLUSH_MS = 1000;

export function useTypingDynamics(
  input: React.RefObject<HTMLInputElement | HTMLTextAreaElement | null>,
  enabled = true,
  surface: 'query' | 'answer' = 'query',
  chars?: () => { typed: number; final: number },
) {
  const pending = useRef<KeyEvent[]>([]);
  // physical key -> {press time, kind}; e.code is used only as a map key, never sent
  const down = useRef(new Map<string, { d: number; k: Kind }>());
  const charsRef = useRef(chars);
  charsRef.current = chars;

  const flush = useCallback(async () => {
    if (!enabled || !pending.current.length) return;
    const events = pending.current.splice(0, pending.current.length);
    const counts = charsRef.current?.() ?? { typed: 0, final: 0 };
    await apiPost('/api/telemetry/typing', {
      events,
      now: performance.now(),
      surface,
      chars_typed: counts.typed,
      chars_final: counts.final,
    }).catch(() => {
      /* the state just goes stale; search still works */
    });
  }, [enabled, surface]);

  useEffect(() => {
    const el = input.current;
    if (!el || !enabled) return;

    const onDown = (e: KeyboardEvent) => {
      const t = performance.now();
      if (MODIFIERS.has(e.key)) return;
      const isDel = DELETES.has(e.key);
      const mod = e.ctrlKey || e.altKey || e.metaKey;
      if (mod && !isDel) return; // shortcut (Ctrl+A, Ctrl+V...) is not typing
      if (e.repeat) {
        pending.current.push({ d: t, k: isDel ? 'rb' : 'r' });
        return;
      }
      down.current.set(e.code, { d: t, k: isDel ? (mod ? 'c' : 'b') : 'n' });
    };

    const onUp = (e: KeyboardEvent) => {
      const t = performance.now();
      if (MODIFIERS.has(e.key)) {
        if (!e.ctrlKey && !e.altKey && !e.metaKey) pending.current.push({ u: t, k: 'm' });
        return;
      }
      const start = down.current.get(e.code);
      if (!start) return;
      down.current.delete(e.code);
      pending.current.push({ d: start.d, u: t, k: start.k });
    };

    const onBlur = () => down.current.clear();

    el.addEventListener('keydown', onDown as EventListener);
    el.addEventListener('keyup', onUp as EventListener);
    el.addEventListener('blur', onBlur);

    const timer = window.setInterval(() => {
      void flush();
    }, FLUSH_MS);

    return () => {
      el.removeEventListener('keydown', onDown as EventListener);
      el.removeEventListener('keyup', onUp as EventListener);
      el.removeEventListener('blur', onBlur);
      window.clearInterval(timer);
    };
  }, [input, enabled, flush]);

  return flush;
}
