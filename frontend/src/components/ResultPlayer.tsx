import { useState } from 'react';
import type { T } from '../i18n';
import type { JobResult } from '../types';
import { downloadUrl, mediaUrl } from '../api';
import { CheckIcon, DownloadIcon, RefreshIcon } from './Icons';
import { formatBytes } from './UploadZone';

interface Props {
  t: T;
  jobId: string;
  result: JobResult;
  onReset: () => void;
}

function clock(s: number): string {
  const m = Math.floor(s / 60);
  const r = Math.round(s % 60);
  return m > 0 ? `${m}:${String(r).padStart(2, '0')}` : `${r}s`;
}

export default function ResultPlayer({ t, jobId, result, onReset }: Props) {
  const [pane, setPane] = useState<'clean' | 'original'>('clean');

  const panes: Array<{ key: 'original' | 'clean'; url: string; label: string; pill: string }> = [
    { key: 'original', url: mediaUrl(jobId, 'original'), label: t('before'), pill: t('originalPill') },
    { key: 'clean', url: mediaUrl(jobId, 'clean'), label: t('after'), pill: t('cleanPill') },
  ];

  return (
    <section className="card card-pad fade-in" aria-labelledby="result-title">
      <div className="result-head">
        <span className="check" aria-hidden="true">
          <CheckIcon />
        </span>
        <div>
          <h2 id="result-title">{t('doneTitle')}</h2>
          <div className="sub">{t('doneSub')}</div>
        </div>
      </div>

      <div className="seg" role="tablist">
        {panes.map((p) => (
          <button
            key={p.key}
            type="button"
            role="tab"
            aria-selected={pane === p.key}
            onClick={() => setPane(p.key)}
          >
            {p.label} · {p.pill}
          </button>
        ))}
      </div>

      <div className="players">
        {panes.map((p) => (
          <div
            key={p.key}
            className={`pane${p.key === 'clean' ? ' is-clean' : ''}`}
            data-active={pane === p.key}
          >
            <div className="pane-label">
              <span>{p.label}</span>
              <span className="pill">{p.pill}</span>
            </div>
            <video
              src={p.url}
              controls
              playsInline
              preload="metadata"
              controlsList="nodownload"
            />
          </div>
        ))}
      </div>

      <dl className="stats">
        <div className="stat">
          <dt>{t('statDuration')}</dt>
          <dd>{clock(result.duration_s)}</dd>
        </div>
        <div className="stat">
          <dt>{t('statVideo')}</dt>
          <dd>
            {result.width}×{result.height} · {result.fps}fps
            <br />
            <span style={{ color: 'var(--accent-bright)', fontSize: 11.5 }}>
              {result.video_mode === 'copy' ? t('statVideoCopy') : t('statVideoTranscode')}
            </span>
          </dd>
        </div>
        <div className="stat">
          <dt>{t('statAudio')}</dt>
          <dd>
            AAC {result.audio_bitrate}
            {result.enhanced ? ' · +clarity' : ''}
          </dd>
        </div>
        <div className="stat">
          <dt>{t('statTotal')}</dt>
          <dd>
            {clock(result.processing_ms / 1000)} · {formatBytes(result.size_bytes)}
          </dd>
        </div>
      </dl>

      <div className="actions">
        <a className="btn btn-primary btn-block" href={downloadUrl(jobId)} download={result.filename}>
          <DownloadIcon />
          {t('download')}
        </a>
        <button type="button" className="btn btn-ghost" onClick={onReset}>
          <RefreshIcon />
          {t('again')}
        </button>
      </div>
    </section>
  );
}
