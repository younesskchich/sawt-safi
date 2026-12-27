export type StageKey = 'extract' | 'separate' | 'polish' | 'remux' | 'finalize';

export type JobState = 'queued' | 'processing' | 'done' | 'error' | 'cancelled';

export interface ApiError {
  code: string;
  message: string;
}

export interface JobResult {
  download_url: string;
  original_url: string;
  clean_url: string;
  filename: string;
  size_bytes: number;
  duration_s: number;
  video_mode: 'copy' | 'transcode';
  video_codec: string;
  width: number;
  height: number;
  fps: number;
  audio_bitrate: string;
  separator: string;
  model: string;
  enhanced: boolean;
  processing_ms: number;
  rms_reduction_db?: number;
}

export interface JobStatus {
  job_id: string;
  state: JobState;
  progress: number;
  stage: StageKey | null;
  stages_done: StageKey[];
  elapsed_s: number;
  eta_s: number | null;
  queue_position: number;
  upload_name: string;
  upload_size: number;
  error: ApiError | null;
  result: JobResult | null;
}

export interface AppConfig {
  max_upload_bytes: number;
  max_duration_s: number;
  accepted_mime: string[];
  accepted_ext: string[];
  ttl_seconds: number;
  separator: string;
  model: string;
  auth_required: boolean;
  enhance_default: boolean;
  queue_depth: number;
  workers: number;
}
