"""
Caption Engine (Faster-Whisper -> Styled .ass Subtitles):
- Word-level timestamps grouped into 3 words per line
- Uppercase, bold yellow text with black outline
- Safe-zone MarginV=380 for 9:16 vertical Shorts/Reels
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from core import load_config
from core.memory_utils import flush_gpu


def _format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centis = int(round((seconds - int(seconds)) * 100))
    if centis >= 100:
        secs += 1
        centis = 0
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"


def _write_ass_file(
    events: List[Tuple[float, float, str]],
    output_ass_path: Path,
    video_format: str,
    cfg: dict,
) -> str:
    cap_cfg = cfg["captions"]
    fmt_cfg = cfg["visuals"]["formats"].get(video_format, cfg["visuals"]["formats"]["9:16"])
    play_x = int(fmt_cfg["out_width"])
    play_y = int(fmt_cfg["out_height"])
    is_vertical = video_format == "9:16"
    font_size = int(cap_cfg["font_size_vertical"] if is_vertical else cap_cfg["font_size_horizontal"])
    margin_v = int(cap_cfg["margin_v_vertical"] if is_vertical else cap_cfg["margin_v_horizontal"])
    font_name = cap_cfg.get("font_name", "DejaVu Sans")
    primary_color = cap_cfg.get("primary_color", "&H0000FFFF")
    outline_color = cap_cfg.get("outline_color", "&H00000000")

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {play_x}
PlayResY: {play_y}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary_color},&H00FFFFFF,{outline_color},&H64000000,-1,0,0,0,100,100,0,0,1,4,2,2,40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    for start, end, text in events:
        clean_text = text.replace("\n", " ").replace("{", "").replace("}", "").strip().upper()
        if not clean_text:
            continue
        lines.append(
            f"Dialogue: 0,{_format_ass_time(start)},{_format_ass_time(end)},Default,,0,0,0,,{clean_text}\n"
        )

    output_ass_path.parent.mkdir(parents=True, exist_ok=True)
    output_ass_path.write_text("".join(lines), encoding="utf-8")
    return str(output_ass_path)


def generate_captions(
    audio_path: str | Path,
    output_ass_path: str | Path,
    video_format: str = "9:16",
    fallback_text: str = "",
    audio_duration: float = 5.0,
    config: dict | None = None,
    dry_run: bool = False,
) -> str:
    """Transcribe voiceover with Faster-Whisper and write styled .ass subtitles."""
    cfg = config or load_config()
    words_per_line = int(cfg["captions"].get("words_per_line", 3))
    out_path = Path(output_ass_path)

    if dry_run:
        words = (fallback_text or "CYBERSECURITY DEFENSIVE AWARENESS TEST VIDEO").split()
        chunks = [" ".join(words[i : i + words_per_line]) for i in range(0, len(words), words_per_line)]
        step = max(0.3, audio_duration / max(1, len(chunks)))
        events = [(i * step, min(audio_duration, (i + 1) * step), chunk) for i, chunk in enumerate(chunks)]
        return _write_ass_file(events, out_path, video_format, cfg)

    import torch
    from faster_whisper import WhisperModel

    device = "cuda" if torch.cuda.is_available() else "cpu"
    compute_type = "float16" if device == "cuda" else "int8"
    model_name = cfg["captions"].get("whisper_model", "small")

    model = WhisperModel(model_name, device=device, compute_type=compute_type)
    events: List[Tuple[float, float, str]] = []
    try:
        segments, _info = model.transcribe(str(audio_path), word_timestamps=True)
        word_buffer: List[Tuple[float, float, str]] = []
        for seg in segments:
            if not seg.words:
                events.append((seg.start, seg.end, seg.text.strip()))
                continue
            for w in seg.words:
                word_buffer.append((w.start, w.end, w.word.strip()))
                if len(word_buffer) >= words_per_line:
                    events.append(
                        (
                            word_buffer[0][0],
                            word_buffer[-1][1],
                            " ".join(item[2] for item in word_buffer),
                        )
                    )
                    word_buffer = []
        if word_buffer:
            events.append(
                (
                    word_buffer[0][0],
                    word_buffer[-1][1],
                    " ".join(item[2] for item in word_buffer),
                )
            )
    finally:
        del model
        flush_gpu()

    return _write_ass_file(events, out_path, video_format, cfg)
