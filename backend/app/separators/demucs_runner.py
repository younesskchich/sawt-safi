"""Run the real `demucs.separate` CLI with a WAV writer that does not need torchcodec.

torchaudio 2.9+ routes ``torchaudio.save`` through torchcodec, which needs shared
FFmpeg libraries. Containers that ship a static ffmpeg (ours does) do not have them,
so Demucs crashes at the very last step, after the separation already worked. This
shim swaps in a scipy WAV writer and then hands over to Demucs' own CLI, so the
progress bars, the --two-stems handling and the model code stay exactly as upstream.
"""

from __future__ import annotations

import sys
from pathlib import Path


def _install_wav_writer() -> None:
    import numpy as np
    import scipy.io.wavfile as wavfile
    import torch

    import demucs.audio as demucs_audio

    def save_audio(
        wav: torch.Tensor,
        path,
        samplerate: int,
        bitrate: int = 320,
        clip: str = "rescale",
        bits_per_sample: int = 16,
        as_float: bool = False,
        preset: int = 2,
    ) -> None:
        target = Path(path)
        if target.suffix.lower() not in {".wav", ".flac"}:
            raise ValueError(f"this build only writes wav/flac, got {target.suffix}")
        wav = demucs_audio.prevent_clip(wav, mode=clip)
        data = wav.detach().cpu().numpy()
        if data.ndim == 1:
            data = data[None, :]
        data = np.clip(data, -1.0, 1.0).T  # (frames, channels)
        if as_float:
            wavfile.write(str(target), int(samplerate), data.astype(np.float32))
        else:
            wavfile.write(str(target), int(samplerate), (data * 32767.0).astype(np.int16))

    demucs_audio.save_audio = save_audio
    import demucs.separate as demucs_separate

    demucs_separate.save_audio = save_audio


def main() -> None:
    _install_wav_writer()
    from demucs.separate import main as demucs_main

    demucs_main()


if __name__ == "__main__":
    sys.exit(main())
