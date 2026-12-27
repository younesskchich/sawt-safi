import type { AppConfig, JobStatus } from './types';

const BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ?? '';
const KEY_STORAGE = 'voiceonly.key';

/** The shared passphrase, if this instance is gated. Read from ?k= once, then kept locally. */
export function readKeyFromUrl(): void {
  const url = new URL(window.location.href);
  const k = url.searchParams.get('k');
  if (k) {
    localStorage.setItem(KEY_STORAGE, k);
    url.searchParams.delete('k');
    window.history.replaceState({}, '', url.toString());
  }
}

export function getKey(): string | null {
  return localStorage.getItem(KEY_STORAGE);
}

export function setKey(k: string): void {
  localStorage.setItem(KEY_STORAGE, k);
}

export function clearKey(): void {
  localStorage.removeItem(KEY_STORAGE);
}

function headers(): Record<string, string> {
  const k = getKey();
  return k ? { 'X-VoiceOnly-Key': k } : {};
}

/** Media elements and download links cannot send headers, so the key rides in the query too. */
export function withKey(url: string): string {
  const k = getKey();
  if (!k) return url;
  return `${url}${url.includes('?') ? '&' : '?'}k=${encodeURIComponent(k)}`;
}

export class ApiFailure extends Error {
  code: string;
  status: number;
  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function parseError(res: Response): Promise<ApiFailure> {
  let code = 'internal';
  let message = res.statusText;
  try {
    const body = await res.json();
    if (body?.error?.code) code = body.error.code;
    if (body?.error?.message) message = body.error.message;
    if (body?.detail) message = typeof body.detail === 'string' ? body.detail : message;
  } catch {
    /* non-JSON error body */
  }
  if (res.status === 401) code = 'unauthorized';
  return new ApiFailure(code, message, res.status);
}

export async function fetchConfig(): Promise<AppConfig> {
  const res = await fetch(`${BASE}/api/config`, { headers: headers() });
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as AppConfig;
}

export async function fetchStatus(jobId: string): Promise<JobStatus> {
  const res = await fetch(`${BASE}/api/status/${jobId}`, { headers: headers() });
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as JobStatus;
}

export async function cancelJob(jobId: string): Promise<void> {
  await fetch(`${BASE}/api/job/${jobId}`, { method: 'DELETE', headers: headers() });
}

/**
 * Streams the file to POST /api/process with XHR so upload progress is real.
 * The body is the raw file with metadata in the query string, which avoids the
 * multipart parser buffering anything and keeps large uploads memory-flat.
 */
export function uploadVideo(
  file: File,
  opts: { enhance: boolean; filename: string },
  onProgress: (pct: number) => void,
): Promise<{ job_id: string }> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const qs = new URLSearchParams({
      filename: opts.filename,
      enhance: opts.enhance ? '1' : '0',
    });
    xhr.open('POST', `${BASE}/api/process?${qs.toString()}`, true);
    xhr.setRequestHeader('Content-Type', file.type || 'application/octet-stream');
    xhr.setRequestHeader('X-Upload-Name', encodeURIComponent(opts.filename));
    const k = getKey();
    if (k) xhr.setRequestHeader('X-VoiceOnly-Key', k);

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch {
          reject(new ApiFailure('internal', 'bad response', xhr.status));
        }
        return;
      }
      let code = 'internal';
      let message = xhr.statusText;
      try {
        const body = JSON.parse(xhr.responseText);
        code = body?.error?.code ?? code;
        message = body?.error?.message ?? message;
      } catch {
        /* ignore */
      }
      if (xhr.status === 401) code = 'unauthorized';
      if (xhr.status === 413) code = 'too_large';
      reject(new ApiFailure(code, message, xhr.status));
    };
    xhr.onerror = () => reject(new ApiFailure('network', 'network error', 0));
    xhr.onabort = () => reject(new ApiFailure('cancelled', 'aborted', 0));
    xhr.send(file);
  });
}

export function mediaUrl(jobId: string, kind: 'original' | 'clean'): string {
  return withKey(`${BASE}/api/media/${jobId}/${kind}`);
}

export function downloadUrl(jobId: string): string {
  return withKey(`${BASE}/api/download/${jobId}`);
}
