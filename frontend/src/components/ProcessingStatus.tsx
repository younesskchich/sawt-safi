import type { T } from '../i18n';
import type { JobStatus, StageKey } from '../types';
import { formatBytes } from './UploadZone';

const ORDER: StageKey[] = ['extract', 'separate', 'polish', 'remux', 'finalize'];

function clock(s: number): string {
  const total = Math.max(0, Math.round(s));
  const m = Math.floor(total / 60);
  const r = total % 60;
  return m > 0 ? `${m}:${String(r).padStart(2, '0')}` : `${r}s`;
}

interface Props {
  t: T;
  status: JobStatus | null;
  uploadPct: number;
  cancelling: boolean;
  showPolish: boolean;
  onCancel: () => void;
}

export default function ProcessingStatus({
  t,
  status,
  uploadPct,
  cancelling,
  showPolish,
  onCancel,
}: Props) {
  const uploading = !status;
  const progress = uploading ? Math.min(30, Math.round(uploadPct * 0.3)) : status.progress;
  const activeStage: StageKey | null = status?.stage ?? (uploading ? 'extract' : null);
  const done = new Set(status?.stages_done ?? []);
  const steps = ORDER.filter((s) => s !== 'polish' || showPolish || done.has('polish'));

  return (
    <section className="card card-pad fade-in" aria-live="polite" aria-busy="true">
      <div className="stage-head">
        <div>
          <div className="stage-title">{uploading ? t('uploading') : t('processingTitle')}</div>
          <div style={{ fontSize: 13, color: 'var(--ink-muted)', marginTop: 2 }}>
            {activeStage ? t(`step_${activeStage}`) : t('queued')}
          </div>
        </div>
        <div className="stage-pct">{progress}%</div>
      </div>

      <div className="bar" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
        <div className="bar-fill" style={{ width: `${Math.max(2, progress)}%` }} />
      </div>

      <ul className="steps">
        {steps.map((s) => {
          const state = done.has(s) ? 'done' : s === activeStage ? 'active' : 'pending';
          return (
            <li key={s} className="step" data-state={state}>
              <span className="step-mark">{state === 'done' ? '✓' : ''}</span>
              <span>{t(`step_${s}`)}</span>
            </li>
          );
        })}
      </ul>

      <div className="meta-line">
        {status && status.upload_name && (
          <span>
            {t('sizeLabel')}: {formatBytes(status.upload_size)}
          </span>
        )}
        {status && status.state !== 'queued' && (
          <span>
            {t('elapsed')}: {clock(status.elapsed_s)}
          </span>
        )}
        {status?.eta_s != null && status.eta_s > 0 && (
          <span>
            {t('eta')}: ~{clock(status.eta_s)}
          </span>
        )}
        {status && status.queue_position > 0 && (
          <span>
            {t('queued')} · {status.queue_position}
          </span>
        )}
      </div>

      <div className="actions">
        <button type="button" className="btn btn-ghost btn-block" onClick={onCancel} disabled={cancelling}>
          {cancelling ? t('cancelling') : t('cancel')}
        </button>
      </div>
    </section>
  );
}
