import { useEffect, useRef, useState } from 'react';
import type { T } from '../i18n';
import { CloseIcon, SparkIcon, UploadIcon } from './Icons';

export function formatBytes(bytes: number): string {
  if (!bytes) return '0';
  const mb = bytes / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(mb >= 10 ? 0 : 1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function formatDuration(s: number): string {
  if (!Number.isFinite(s) || s <= 0) return '—';
  const m = Math.floor(s / 60);
  const rest = Math.round(s % 60);
  return m > 0 ? `${m}:${String(rest).padStart(2, '0')}` : `${rest}s`;
}

interface Props {
  t: T;
  file: File | null;
  onPick: (f: File | null) => void;
  onError: (code: string, vars?: Record<string, string | number>) => void;
  enhance: boolean;
  onEnhance: (v: boolean) => void;
  onStart: () => void;
  busy: boolean;
  maxBytes: number;
  acceptedExt: string[];
  maxDuration: number;
}

export default function UploadZone({
  t,
  file,
  onPick,
  onError,
  enhance,
  onEnhance,
  onStart,
  busy,
  maxBytes,
  acceptedExt,
  maxDuration,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const dragDepth = useRef(0);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [duration, setDuration] = useState<number>(0);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      setDuration(0);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function accept(candidate: File | undefined | null) {
    if (!candidate) return;
    const ext = candidate.name.split('.').pop()?.toLowerCase() ?? '';
    const typeOk =
      acceptedExt.includes(ext) ||
      ['video/mp4', 'video/quicktime', 'video/webm'].includes(candidate.type);
    if (!typeOk) {
      onError('unsupported_format');
      return;
    }
    if (candidate.size > maxBytes) {
      onError('too_large', { n: formatBytes(maxBytes) });
      return;
    }
    onPick(candidate);
  }

  return (
    <section className="card upload fade-in" aria-labelledby="upload-title">
      <input
        ref={inputRef}
        type="file"
        accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.webm"
        className="sr-only"
        onChange={(e) => {
          accept(e.target.files?.[0]);
          e.target.value = '';
        }}
      />

      {!file ? (
        <button
          type="button"
          id="upload-title"
          className={`dropzone${dragging ? ' is-drag' : ''}`}
          onClick={() => inputRef.current?.click()}
          onDragEnter={(e) => {
            e.preventDefault();
            dragDepth.current += 1;
            setDragging(true);
          }}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={(e) => {
            e.preventDefault();
            dragDepth.current -= 1;
            if (dragDepth.current <= 0) {
              dragDepth.current = 0;
              setDragging(false);
            }
          }}
          onDrop={(e) => {
            e.preventDefault();
            dragDepth.current = 0;
            setDragging(false);
            accept(e.dataTransfer.files?.[0]);
          }}
        >
          <span className="dz-icon">
            <UploadIcon />
          </span>
          <span className="dz-title">{dragging ? t('dropNow') : t('uploadTitle')}</span>
          <span className="dz-hint">{t('uploadHint')}</span>
          <span className="dz-formats">
            <span className="chip">{t('fmtTypes')}</span>
            <span className="chip">{t('fmtVertical')}</span>
            <span className="chip">{t('fmtMax', { n: formatBytes(maxBytes) })}</span>
          </span>
        </button>
      ) : (
        <div>
          <div className="filecard">
            <div className="thumb">
              {previewUrl && (
                <video
                  src={previewUrl}
                  muted
                  playsInline
                  preload="metadata"
                  onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
                />
              )}
            </div>
            <div className="filemeta">
              <div className="filename" title={file.name}>
                {file.name}
              </div>
              <div className="filesub">
                <span>{formatBytes(file.size)}</span>
                {duration > 0 && <span>{formatDuration(duration)}</span>}
                {duration > 0 && duration > maxDuration && (
                  <span style={{ color: 'var(--danger)' }}>
                    {t('err_duration_too_long', { n: `${Math.round(maxDuration / 60)} min` })}
                  </span>
                )}
              </div>
            </div>
            <button
              type="button"
              className="btn btn-ghost"
              style={{ minHeight: 38, padding: '0 12px', fontSize: 13 }}
              onClick={() => onPick(null)}
              aria-label={t('remove')}
              disabled={busy}
            >
              <CloseIcon />
            </button>
          </div>

          <div className="toggle-row">
            <div className="toggle-copy">
              <div className="toggle-title">
                <SparkIcon />
                {t('enhanceTitle')}
                <span className="tag">{t('enhanceTag')}</span>
              </div>
              <div className="toggle-hint">{t('enhanceHint')}</div>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={enhance}
              aria-label={t('enhanceTitle')}
              className="switch"
              onClick={() => onEnhance(!enhance)}
            />
          </div>

          <div className="actions">
            <button type="button" className="btn btn-primary btn-block" onClick={onStart} disabled={busy}>
              {busy ? t('starting') : t('start')}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => inputRef.current?.click()}
              disabled={busy}
            >
              {t('change')}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
