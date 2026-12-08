import { Check, Sparkles, ThumbsDown, ThumbsUp, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { VIEW_MODES } from '../modes';
import type { ViewPolicyName } from '../types';

export function LayoutFeedbackPopup({
  searchId,
  stateName,
  visible,
  busy = false,
  onConfirm,
  onAdjust,
  onDismiss,
}: {
  searchId: string;
  stateName: ViewPolicyName;
  visible: boolean;
  busy?: boolean;
  onConfirm: () => Promise<void>;
  onAdjust: () => void;
  onDismiss: () => void;
}) {
  const [ready, setReady] = useState(false);
  const [savedToast, setSavedToast] = useState(false);

  useEffect(() => {
    setSavedToast(false);
    setReady(false);
    if (!visible) return;
    const t = window.setTimeout(() => setReady(true), 1100);
    return () => window.clearTimeout(t);
  }, [searchId, visible]);

  if (savedToast) {
    return createPortal(
      <div
        role="status"
        className="aura-slide-in-up fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-xl border px-4 py-2.5 text-sm shadow-2xl"
        style={{
          borderColor: 'var(--aura-calm)',
          background: 'var(--aura-surface)',
          color: 'var(--aura-text)',
        }}
      >
        <Check size={15} style={{ color: 'var(--aura-calm)' }} aria-hidden />
        <span>Saved for this mode — tweak anytime.</span>
      </div>,
      document.body,
    );
  }

  if (!visible || !ready) return null;

  const modeLabel = VIEW_MODES[stateName]?.name ?? stateName;

  const handleConfirm = async () => {
    await onConfirm();
    setSavedToast(true);
    window.setTimeout(() => setSavedToast(false), 2400);
  };

  return createPortal(
    <aside
      aria-label="Layout feedback"
      className="aura-slide-in-up fixed bottom-5 right-5 z-40 w-[min(340px,calc(100vw-24px))] rounded-2xl border p-4 text-sm shadow-2xl"
      style={{
        borderColor: 'var(--aura-border-interactive)',
        background: 'var(--aura-surface)',
        color: 'var(--aura-text)',
      }}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles size={15} style={{ color: 'var(--aura-calm)' }} aria-hidden />
          <p className="font-medium leading-snug">How does this layout feel?</p>
        </div>
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss layout feedback"
          className="rounded-lg p-1 hover:bg-[var(--aura-surface-elev)]"
          style={{ color: 'var(--aura-muted)' }}
        >
          <X size={14} aria-hidden />
        </button>
      </div>
      <p className="mt-1 text-xs" style={{ color: 'var(--aura-muted)' }}>
        Currently using <span className="font-medium">{modeLabel}</span>. Your choice will stick for this mode.
      </p>

      <div className="mt-3 flex items-center gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={handleConfirm}
          className="aura-target flex flex-1 items-center justify-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition-opacity hover:opacity-90 disabled:opacity-50"
          style={{ background: 'var(--aura-calm)', color: 'var(--aura-bg)' }}
        >
          <ThumbsUp size={13} aria-hidden /> Looks good
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={onAdjust}
          className="aura-target flex flex-1 items-center justify-center gap-1.5 rounded-xl border px-3 py-2 text-xs font-medium hover:border-[var(--aura-calm)] disabled:opacity-50"
          style={{
            borderColor: 'var(--aura-border-interactive)',
            background: 'var(--aura-surface-elev)',
            color: 'var(--aura-text)',
          }}
        >
          <ThumbsDown size={13} aria-hidden /> Adjust layout
        </button>
      </div>
    </aside>,
    document.body,
  );
}
