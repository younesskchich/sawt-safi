"""Optional hosted separation: Replicate or the Hugging Face Inference API.

Selected with SEPARATOR=replicate or SEPARATOR=huggingface. Untested without a
token (see README); the local paths do not depend on it.
"""

from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from ..config import settings
from .base import Separator, SeparationError


def _request(url: str, data: bytes | None = None, headers: dict | None = None, method: str = "POST") -> bytes:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=300) as resp:
        return resp.read()


class ReplicateSeparator(Separator):
    name = "replicate"
    model = "replicate:demucs"
    requires_network = True

    def available(self) -> bool:
        return bool(settings.replicate_token and settings.replicate_version)

    def separate(
        self,
        audio_in: Path,
        out_dir: Path,
        progress: Callable[[float], None],
        cancel: threading.Event,
    ) -> Path:
        if not self.available():
            raise SeparationError("Replicate is not configured (REPLICATE_API_TOKEN / REPLICATE_MODEL_VERSION)")

        payload = base64.b64encode(audio_in.read_bytes()).decode("ascii")
        body = json.dumps(
            {
                "version": settings.replicate_version,
                "input": {"audio": f"data:audio/wav;base64,{payload}", "two_stems": "vocals"},
            }
        ).encode()
        headers = {
            "Authorization": f"Token {settings.replicate_token}",
            "Content-Type": "application/json",
        }
        try:
            created = json.loads(_request("https://api.replicate.com/v1/predictions", body, headers))
        except urllib.error.HTTPError as exc:
            raise SeparationError(f"replicate rejected the request: {exc.code} {exc.read()[:200]!r}") from exc

        url = created.get("urls", {}).get("get")
        if not url:
            raise SeparationError("replicate returned no polling url")
        progress(20.0)

        deadline = time.time() + settings.job_timeout_s
        while time.time() < deadline:
            if cancel.is_set():
                raise SeparationError("cancelled", code="cancelled")
            time.sleep(2)
            state = json.loads(_request(url, headers={"Authorization": headers["Authorization"]}, method="GET"))
            status = state.get("status")
            if status == "succeeded":
                out = state.get("output")
                if isinstance(out, list):
                    out = out[0] if out else None
                if not out:
                    raise SeparationError("replicate returned no output")
                data = _request(out, method="GET")
                dst = out_dir / "vocals.wav"
                out_dir.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(data)
                progress(100.0)
                return dst
            if status in {"failed", "canceled"}:
                raise SeparationError(f"replicate job {status}: {state.get('error')}")
            progress(min(90.0, 20.0 + 5.0))
        raise SeparationError("replicate timed out", code="timeout")


class HfInferenceSeparator(Separator):
    name = "huggingface"
    model = "hf-inference:demucs"
    requires_network = True

    def available(self) -> bool:
        return bool(settings.hf_token)

    def separate(
        self,
        audio_in: Path,
        out_dir: Path,
        progress: Callable[[float], None],
        cancel: threading.Event,
    ) -> Path:
        if not self.available():
            raise SeparationError("Hugging Face inference is not configured (HF_TOKEN)")
        progress(25.0)
        headers = {
            "Authorization": f"Bearer {settings.hf_token}",
            "Content-Type": "audio/wav",
            "Accept": "audio/wav",
        }
        try:
            data = _request(settings.hf_separation_url, audio_in.read_bytes(), headers)
        except urllib.error.HTTPError as exc:
            raise SeparationError(f"hf inference failed: {exc.code} {exc.read()[:200]!r}") from exc
        out_dir.mkdir(parents=True, exist_ok=True)
        dst = out_dir / "vocals.wav"
        dst.write_bytes(data)
        progress(100.0)
        return dst
