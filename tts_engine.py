"""
3-Mode Voiceover Engine (`tts_engine.py`):
- mode="male"         -> Kokoro-ONNX (am_adam / hm_psi)
- mode="female"       -> Kokoro-ONNX (af_sarah / hf_alpha)
- mode="custom_clone" -> F5-TTS (lazy-loaded zero-shot voice cloning from 5-15s .wav)
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Tuple

from core import PROJECT_ROOT, load_config
from core.memory_utils import flush_gpu


def _wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return round(frames / float(rate), 3) if rate else 0.0


def _generate_dummy_wav(output_path: Path, duration_sec: float = 5.0, sample_rate: int = 24000) -> float:
    """Create a clean silent/soft-tone WAV for offline dry-run pipeline tests."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    num_samples = int(duration_sec * sample_rate)
    with wave.open(str(output_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            val = int(1200 * math.sin(2.0 * math.pi * 220.0 * (i / sample_rate)))
            frames += struct.pack("<h", val)
        wf.writeframes(bytes(frames))
    return _wav_duration(output_path)


def generate_voice(
    text: str,
    mode: str = "male",
    output_path: str | Path = "outputs/voiceover.wav",
    language: str = "English",
    custom_sample_path: str | Path | None = None,
    config: dict | None = None,
    dry_run: bool = False,
) -> Tuple[str, float]:
    """
    Generate narration audio and return (wav_path, duration_seconds).
    """
    cfg = config or load_config()
    tts_cfg = cfg["tts"]
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    normalized_mode = mode.strip().lower().replace(" ", "_")

    if normalized_mode == "custom_clone":
        if not custom_sample_path or not Path(custom_sample_path).is_file():
            raise ValueError(
                "Custom Voice Clone requires a 5–15 second reference .wav file. "
                "Please upload a .wav sample or switch to Male/Female preset."
            )
        if dry_run:
            dur = _generate_dummy_wav(out_file, duration_sec=5.0)
            return str(out_file), dur
        return _run_f5_tts_clone(text, Path(custom_sample_path), out_file)

    if dry_run:
        dur = _generate_dummy_wav(out_file, duration_sec=5.0)
        return str(out_file), dur

    lang_key = "hi" if language.lower().startswith("hi") else "en"
    voice_table = tts_cfg["voices"][lang_key]
    voice_name = voice_table["female"] if normalized_mode == "female" else voice_table["male"]
    lang_code = voice_table["lang_code"]
    speed = float(tts_cfg.get("default_speed", 1.05))

    model_path = PROJECT_ROOT / tts_cfg["model_path"]
    voices_path = PROJECT_ROOT / tts_cfg["voices_path"]
    if not model_path.is_file() or not voices_path.is_file():
        raise FileNotFoundError(
            f"Kokoro-ONNX weights not found at {model_path} and {voices_path}. "
            "Run `bash setup.sh` first to download them."
        )

    import soundfile as sf
    from kokoro_onnx import Kokoro

    kokoro = Kokoro(str(model_path), str(voices_path))
    samples, sample_rate = kokoro.create(text, voice=voice_name, speed=speed, lang=lang_code)
    sf.write(str(out_file), samples, sample_rate)
    duration = round(len(samples) / float(sample_rate), 3)
    del kokoro
    flush_gpu()
    return str(out_file), duration


def _run_f5_tts_clone(text: str, ref_wav: Path, output_path: Path) -> Tuple[str, float]:
    """
    Lazy-loaded F5-TTS zero-shot voice cloning plugin.
    Install on demand: `pip install f5-tts`
    """
    try:
        from f5_tts.api import F5TTS
    except ImportError as exc:
        raise RuntimeError(
            "F5-TTS is not installed yet. Install the optional voice cloning plugin with:\n"
            "    pip install f5-tts\n"
            "Or switch Voice Mode to Male / Female (Kokoro-ONNX)."
        ) from exc

    tts = F5TTS()
    try:
        tts.infer(
            ref_file=str(ref_wav),
            ref_text="",
            gen_text=text,
            file_wave=str(output_path),
        )
    finally:
        del tts
        flush_gpu()

    return str(output_path), _wav_duration(output_path)
