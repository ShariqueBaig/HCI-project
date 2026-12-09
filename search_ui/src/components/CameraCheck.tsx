import { Camera, Check, Loader2 } from 'lucide-react';
import { useCallback, useEffect, useState } from 'react';
import { apiGet, apiPost } from '../api';

interface CameraCalib {
  active: boolean;
  status: 'idle' | 'running' | 'done' | 'insufficient' | 'no_camera';
  samples: number;
  needed: number;
  progress: number;
  message: string;
  calibrated: boolean;
}

/**
 * Camera check: capture a neutral-face baseline with live coaching.
 *
 * Only numeric face features are used; no image is stored or uploaded. The
 * whole step is skippable — face telemetry simply stays off if the camera is.
 */
export function CameraCheck({ onRefresh }: { onRefresh?: () => void }) {
  const [st, setSt] = useState<CameraCalib | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setSt(await apiGet<CameraCalib>('/api/app/calibration/camera'));
    } catch {
      setSt(null);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!st?.active) return;
    const t = window.setInterval(async () => {
      try {
        setSt(await apiPost<CameraCalib>('/api/app/calibration/camera/sample', {}));
      } catch {
        /* camera switched off */
      }
    }, 1200);
    return () => window.clearInterval(t);
  }, [st?.active]);

  const act = async (path: 'start' | 'finish') => {
    setBusy(true);
    try {
      setSt(await apiPost<CameraCalib>(`/api/app/calibration/camera/${path}`, {}));
      onRefresh?.();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border p-3.5" style={{ borderColor: 'var(--aura-border)', background: 'var(--aura-surface-elev)' }}>
      <p className="mb-1 flex items-center gap-2 text-sm font-medium">
        <Camera size={14} style={{ color: 'var(--aura-calm)' }} aria-hidden />
        Camera check <span className="text-[11px] font-normal" style={{ color: 'var(--aura-muted)' }}>(optional)</span>
        {st?.calibrated && (
          <span className="flex items-center gap-1 text-[11px] font-normal" style={{ color: 'var(--aura-calm)' }}>
            <Check size={11} aria-hidden /> baseline saved
          </span>
        )}
      </p>
      <p className="mb-2 text-xs" style={{ color: 'var(--aura-muted)' }}>
        {st?.active
          ? st.message
          : st?.calibrated
          ? 'Neutral face baseline saved. Re-check any time; no images are stored.'
          : 'Switch the camera on, then capture a neutral baseline so Aura reads you (not the room).'}
      </p>
      {st?.active && (
        <div className="mb-2 h-1.5 w-full overflow-hidden rounded-full" style={{ background: 'var(--aura-track)' }}>
          <div className="h-full rounded-full" style={{ width: `${(st.progress ?? 0) * 100}%`, background: 'var(--aura-calm)' }} />
        </div>
      )}
      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={busy || st?.active}
          onClick={() => void act('start')}
          className="aura-target rounded-lg border px-3 py-1.5 text-xs disabled:opacity-50"
          style={{ borderColor: 'var(--aura-border-interactive)' }}
        >
          {st?.calibrated ? 'Re-check camera' : 'Start camera check'}
        </button>
        <button
          type="button"
          disabled={busy || !st?.active}
          onClick={() => void act('finish')}
          className="aura-target rounded-lg border px-3 py-1.5 text-xs disabled:opacity-50"
          style={{ borderColor: 'var(--aura-border-interactive)' }}
        >
          Finish
        </button>
        {busy && <Loader2 size={14} className="aura-spin" aria-hidden />}
        {st?.status === 'insufficient' && (
          <span className="text-xs" style={{ color: 'var(--aura-mild)' }}>Few clear face samples — try again.</span>
        )}
      </div>
    </div>
  );
}
