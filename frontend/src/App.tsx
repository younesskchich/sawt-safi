import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Header from './components/Header';
import UploadZone from './components/UploadZone';
import ProcessingStatus from './components/ProcessingStatus';
import ResultPlayer from './components/ResultPlayer';
import { AlertIcon, RefreshIcon, WaveIcon } from './components/Icons';
import { makeT, type Lang } from './i18n';
import {
  ApiFailure,
  cancelJob,
  fetchConfig,
  fetchStatus,
  readKeyFromUrl,
  setKey,
  uploadVideo,
} from './api';
import type { AppConfig, JobStatus } from './types';

type Screen = 'pick' | 'processing' | 'result';
type ErrState = { code: string; vars?: Record<string, string | number> } | null;

const LANG_KEY = 'voiceonly.lang';

function initialLang(): Lang {
  const fromUrl = new URL(window.location.href).searchParams.get('lang');
  if (fromUrl === 'ar' || fromUrl === 'en') {
    localStorage.setItem(LANG_KEY, fromUrl);
    return fromUrl;
  }
  const saved = localStorage.getItem(LANG_KEY);
  if (saved === 'ar' || saved === 'en') return saved;
  return navigator.language?.toLowerCase().startsWith('en') ? 'en' : 'ar';
}

export default function App() {
  const [lang, setLang] = useState<Lang>(initialLang);
  const t = useMemo(() => makeT(lang), [lang]);

  const [config, setConfig] = useState<AppConfig | null>(null);
  const [needsKey, setNeedsKey] = useState(false);
  const [keyInput, setKeyInput] = useState('');
  const [keyError, setKeyError] = useState(false);

  const [file, setFile] = useState<File | null>(null);
  const [enhance, setEnhance] = useState(true);
  const [screen, setScreen] = useState<Screen>('pick');
  const [uploadPct, setUploadPct] = useState(0);
  const [jobId, setJobId] = useState<string | null>(null);
  const [status, setStatus] = useState<JobStatus | null>(null);
  const [error, setError] = useState<ErrState>(null);
  const [starting, setStarting] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const pollTimer = useRef<number | null>(null);
  const alive = useRef(true);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    localStorage.setItem(LANG_KEY, lang);
  }, [lang]);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      if (pollTimer.current) window.clearTimeout(pollTimer.current);
    };
  }, []);

  const loadConfig = useCallback(async () => {
    try {
      const cfg = await fetchConfig();
      setConfig(cfg);
      setEnhance(cfg.enhance_default);
      setNeedsKey(false);
    } catch (err) {
      if (err instanceof ApiFailure && err.code === 'unauthorized') {
        setNeedsKey(true);
      } else {
        setError({ code: err instanceof ApiFailure ? err.code : 'network' });
      }
    }
  }, []);

  useEffect(() => {
    readKeyFromUrl();
    void loadConfig();
  }, [loadConfig]);

  const poll = useCallback((id: string) => {
    const tick = async () => {
      try {
        const s = await fetchStatus(id);
        if (!alive.current) return;
        setStatus(s);
        if (s.state === 'done' && s.result) {
          setScreen('result');
          return;
        }
        if (s.state === 'error' || s.state === 'cancelled') {
          setError({ code: s.error?.code ?? 'internal' });
          setScreen('pick');
          setStatus(null);
          return;
        }
        pollTimer.current = window.setTimeout(tick, s.progress > 90 ? 500 : 900);
      } catch (err) {
        if (!alive.current) return;
        if (err instanceof ApiFailure && (err.status === 404 || err.code === 'expired')) {
          setError({ code: 'expired' });
          setScreen('pick');
          return;
        }
        pollTimer.current = window.setTimeout(tick, 1500);
      }
    };
    void tick();
  }, []);

  const start = useCallback(async () => {
    if (!file) return;
    setError(null);
    setStarting(true);
    setUploadPct(0);
    setScreen('processing');
    setStatus(null);
    try {
      const { job_id } = await uploadVideo(
        file,
        { enhance, filename: file.name },
        (pct) => setUploadPct(pct),
      );
      setJobId(job_id);
      setStarting(false);
      poll(job_id);
    } catch (err) {
      setStarting(false);
      setScreen('pick');
      if (err instanceof ApiFailure) {
        if (err.code === 'unauthorized') {
          setNeedsKey(true);
          return;
        }
        setError({
          code: err.code,
          vars: { n: config ? `${Math.round(config.max_upload_bytes / (1024 * 1024))} MB` : '100 MB' },
        });
      } else {
        setError({ code: 'network' });
      }
    }
  }, [file, enhance, poll, config]);

  const cancel = useCallback(async () => {
    if (!jobId) return;
    setCancelling(true);
    await cancelJob(jobId).catch(() => undefined);
    setCancelling(false);
    setError({ code: 'cancelled' });
    setScreen('pick');
    setStatus(null);
    setJobId(null);
  }, [jobId]);

  const reset = useCallback(() => {
    setFile(null);
    setJobId(null);
    setStatus(null);
    setError(null);
    setScreen('pick');
    setUploadPct(0);
  }, []);

  const submitKey = async (e: React.FormEvent) => {
    e.preventDefault();
    const candidate = keyInput.trim();
    if (!candidate) return;
    setKey(candidate);
    setKeyError(false);
    try {
      const cfg = await fetchConfig();
      setConfig(cfg);
      setEnhance(cfg.enhance_default);
      setNeedsKey(false);
      setKeyInput('');
    } catch {
      setKeyError(true);
    }
  };

  const errorText = (code: string, vars?: Record<string, string | number>) => {
    const known = ['no_audio', 'unsupported_format', 'too_large', 'duration_too_long', 'queue_full',
      'separation_failed', 'timeout', 'cancelled', 'unauthorized', 'network', 'expired'];
    return t(known.includes(code) ? `err_${code}` : 'err_internal', vars);
  };

  if (needsKey) {
    return (
      <div className="shell">
        <Header t={t} lang={lang} onLang={setLang} />
        <main>
          <div className="wrap">
            <form className="card card-pad gate fade-in" onSubmit={submitKey}>
              <h1>{t('gateTitle')}</h1>
              <p>{t('gateSub')}</p>
              <input
                className="input"
                type="password"
                value={keyInput}
                onChange={(e) => {
                  setKeyInput(e.target.value);
                  setKeyError(false);
                }}
                placeholder="••••••••"
                autoFocus
                aria-label={t('gateTitle')}
              />
              {keyError && (
                <div style={{ color: 'var(--danger)', fontSize: 13, marginTop: 8 }}>{t('gateWrong')}</div>
              )}
              <div className="actions">
                <button type="submit" className="btn btn-primary btn-block">
                  {t('gateGo')}
                </button>
              </div>
            </form>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="shell">
      <Header t={t} lang={lang} onLang={setLang} />

      <main>
        <div className="wrap">
          {screen === 'pick' && (
            <>
              <section className="hero">
                <span className="badge">
                  <span className="dot" />
                  {t('badge')}
                </span>
                <h1>
                  {t('heroTitleA')} <span className="grad">{t('heroTitleB')}</span>
                </h1>
                <p>{t('heroSub')}</p>
              </section>

              {error && (
                <div className="alert fade-in" role="alert" style={{ marginBottom: 16 }}>
                  <span className="ico">
                    <AlertIcon />
                  </span>
                  <div style={{ flex: 1 }}>
                    <strong>{t('errorTitle')}</strong>
                    {errorText(error.code, error.vars)}
                    {error.code !== 'cancelled' && file && (
                      <div className="actions" style={{ marginTop: 12 }}>
                        <button type="button" className="btn btn-ghost" onClick={start}>
                          <RefreshIcon />
                          {t('retry')}
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )}

              <UploadZone
                t={t}
                file={file}
                onPick={(f) => {
                  setFile(f);
                  setError(null);
                }}
                onError={(code, vars) => setError({ code, vars })}
                enhance={enhance}
                onEnhance={setEnhance}
                onStart={start}
                busy={starting}
                maxBytes={config?.max_upload_bytes ?? 100 * 1024 * 1024}
                acceptedExt={config?.accepted_ext ?? ['mp4', 'mov', 'webm']}
                maxDuration={config?.max_duration_s ?? 180}
              />
            </>
          )}

          {screen === 'processing' && (
            <>
              <section className="hero" style={{ paddingBottom: 18 }}>
                <h1 style={{ fontSize: 'clamp(24px, 5.4vw, 34px)' }}>{t('appName')}</h1>
              </section>
              <ProcessingStatus
                t={t}
                status={status}
                uploadPct={uploadPct}
                cancelling={cancelling}
                showPolish={enhance}
                onCancel={cancel}
              />
            </>
          )}

          {screen === 'result' && jobId && status?.result && (
            <div style={{ paddingTop: 28 }}>
              <ResultPlayer t={t} jobId={jobId} result={status.result} onReset={reset} />
            </div>
          )}
        </div>
      </main>

      <footer className="footer">
        <div className="wrap footer-inner">
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
            <WaveIcon size={14} />
            {t('appName')} <span className="sep">·</span> {t('footPersonal')}
          </span>
          <span>{t('footPrivacy')}</span>
        </div>
      </footer>
    </div>
  );
}
