"""
Video Editor Engine (FFmpeg):
- Alternating Ken Burns zoompan (Zoom-In on even scenes, Zoom-Out on odd scenes)
- Smart BGM auto-ducking (voiceover 100%, optional dark synthwave BGM 12%)
- Burns styled .ass subtitles directly into final_video.mp4
- Builds All-in-One ZIP package (MP4 + thumbnail + all platform captions)
"""

from __future__ import annotations

import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any, List

from core import PROJECT_ROOT, load_config


def _escape_ffmpeg_path(path: Path) -> str:
    """Escape path for FFmpeg libass filter syntax."""
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def assemble_video(
    scene_paths: List[str | Path],
    voiceover_path: str | Path,
    captions_ass_path: str | Path,
    output_video_path: str | Path,
    audio_duration: float,
    video_format: str = "9:16",
    bgm_path: str | Path | None = None,
    config: dict | None = None,
) -> str:
    """Render final MP4 with alternating Ken Burns zoom, BGM ducking, and burned-in captions."""
    cfg = config or load_config()
    vid_cfg = cfg["video"]
    fmt_cfg = cfg["visuals"]["formats"].get(video_format, cfg["visuals"]["formats"]["9:16"])

    out_w = int(fmt_cfg["out_width"])
    out_h = int(fmt_cfg["out_height"])
    fps = int(vid_cfg.get("fps", 25))
    bgm_vol = float(vid_cfg.get("bgm_volume", 0.12))

    out_file = Path(output_video_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    clips_dir = out_file.parent / "_clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    sec_per_img = max(1.0, audio_duration / max(1, len(scene_paths)))
    frames_per_clip = max(fps, int(round(sec_per_img * fps)))

    clip_files: List[Path] = []
    for idx, img_path in enumerate(scene_paths):
        clip_out = clips_dir / f"clip_{idx + 1}.mp4"
        if idx % 2 == 0:
            # Smooth Zoom-In (1.0 -> 1.12)
            zoom_expr = f"min(zoom+0.0012,1.12)"
        else:
            # Smooth Zoom-Out (1.12 -> 1.0)
            zoom_expr = f"if(eq(on,1),1.12,max(zoom-0.0012,1.0))"

        vf = (
            f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},"
            f"zoompan=z='{zoom_expr}':d={frames_per_clip}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={out_w}x{out_h}:fps={fps},"
            f"format=yuv420p"
        )
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-i", str(img_path),
            "-vf", vf,
            "-t", f"{sec_per_img:.3f}",
            "-c:v", vid_cfg.get("codec", "libx264"),
            "-preset", "fast",
            "-pix_fmt", "yuv420p",
            str(clip_out),
        ]
        subprocess.run(cmd, check=True)
        clip_files.append(clip_out)

    # Concatenate clips
    concat_list = clips_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{c.resolve().as_posix()}'" for c in clip_files) + "\n",
        encoding="utf-8",
    )
    raw_video = clips_dir / "visual_track.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c", "copy", str(raw_video),
        ],
        check=True,
    )

    # Resolve optional BGM
    resolved_bgm: Path | None = None
    if bgm_path and Path(bgm_path).is_file():
        resolved_bgm = Path(bgm_path)
    else:
        default_bgm = PROJECT_ROOT / vid_cfg.get("bgm_default_path", "assets/bgm/dark_cyber.mp3")
        if default_bgm.is_file():
            resolved_bgm = default_bgm

    ass_escaped = _escape_ffmpeg_path(Path(captions_ass_path))
    vf_subs = f"ass='{ass_escaped}'"

    if resolved_bgm:
        cmd_final = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(raw_video),
            "-i", str(voiceover_path),
            "-stream_loop", "-1", "-i", str(resolved_bgm),
            "-filter_complex",
            f"[1:a]volume=1.0[voice];[2:a]volume={bgm_vol}[bgm];"
            f"[voice][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-vf", vf_subs,
            "-c:v", vid_cfg.get("codec", "libx264"),
            "-crf", str(vid_cfg.get("crf", 20)),
            "-preset", "medium",
            "-c:a", vid_cfg.get("audio_codec", "aac"),
            "-b:a", "192k",
            "-shortest",
            str(out_file),
        ]
    else:
        cmd_final = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(raw_video),
            "-i", str(voiceover_path),
            "-map", "0:v", "-map", "1:a",
            "-vf", vf_subs,
            "-c:v", vid_cfg.get("codec", "libx264"),
            "-crf", str(vid_cfg.get("crf", 20)),
            "-preset", "medium",
            "-c:a", vid_cfg.get("audio_codec", "aac"),
            "-b:a", "192k",
            "-shortest",
            str(out_file),
        ]

    subprocess.run(cmd_final, check=True)
    return str(out_file)


def create_export_zip(
    video_path: str | Path,
    thumbnail_path: str | Path,
    metadata: dict[str, Any],
    output_zip_path: str | Path,
) -> str:
    """Bundle MP4, thumbnail, metadata.json, and copy-paste captions into one ZIP."""
    zip_out = Path(output_zip_path)
    zip_out.parent.mkdir(parents=True, exist_ok=True)

    captions_txt = [
        "=== YOUTUBE ===",
        f"Title: {metadata.get('youtube', {}).get('title', '')}",
        f"Description:\n{metadata.get('youtube', {}).get('description', '')}",
        f"Tags: {', '.join(metadata.get('youtube', {}).get('tags', []))}",
        f"Pinned Comment: {metadata.get('youtube', {}).get('pinned_comment', '')}",
        "",
        "=== INSTAGRAM / FACEBOOK REELS ===",
        metadata.get("instagram", {}).get("caption", ""),
        "",
        "=== LINKEDIN ===",
        metadata.get("linkedin", {}).get("post", ""),
        "",
        "=== X (TWITTER) ===",
        metadata.get("x", {}).get("post", ""),
        "",
    ]

    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if Path(video_path).is_file():
            zf.write(video_path, arcname="final_video.mp4")
        if Path(thumbnail_path).is_file():
            zf.write(thumbnail_path, arcname="thumbnail.jpg")
        zf.writestr("metadata.json", json.dumps(metadata, indent=2, ensure_ascii=False))
        zf.writestr("platform_captions.txt", "\n".join(captions_txt))

    return str(zip_out)
