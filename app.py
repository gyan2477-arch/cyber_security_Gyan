"""
CyberYT Studio — Gradio Web UI (Main Entry Point + Human Confirmation Gate)
Strictly enforces Human-in-the-Loop (HITL): NEVER auto-publishes during generation.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import time
from pathlib import Path
from typing import Any

import gradio as gr
from dotenv import load_dotenv

from core import PROJECT_ROOT, load_config
from core.caption_engine import generate_captions
from core.llm_engine import LLMEngine, apply_policy_guard
from core.memory_utils import get_device_info
from core.tts_engine import generate_voice
from core.video_editor import assemble_video, create_export_zip
from core.visual_engine import generate_scenes_and_thumbnail
from publishers.publisher_manager import PublisherManager

load_dotenv(override=False)
CONFIG = load_config()
PUBLISHER_MANAGER = PublisherManager()


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return f"{slug[:40] or 'cyber_video'}_{int(time.time())}"


def run_generation_pipeline(
    topic: str,
    video_format: str,
    voice_mode: str,
    custom_wav_file: str | None,
    language: str,
    dry_run: bool = False,
    progress=gr.Progress(track_tqdm=False),
):
    """Run Steps 1-5 (LLM -> TTS -> SDXL -> Whisper -> FFmpeg). NEVER calls publishers."""
    if not topic or not topic.strip():
        raise gr.Error("Please enter a cybersecurity topic first.")

    fmt_code = "9:16" if "9:16" in video_format else "16:9"
    mode_map = {
        "Male (Kokoro-ONNX)": "male",
        "Female (Kokoro-ONNX)": "female",
        "Custom Voice Clone (F5-TTS)": "custom_clone",
    }
    mode_key = mode_map.get(voice_mode, "male")

    if mode_key == "custom_clone" and not custom_wav_file:
        raise gr.Error("Upload a 5–15 second .wav voice sample to use Custom Voice Clone.")

    run_dir = PROJECT_ROOT / "outputs" / _slugify(topic)
    run_dir.mkdir(parents=True, exist_ok=True)

    # 1. LLM Engine (Script + Viral Hook Critic + Multi-Platform Copy + Policy Guard)
    progress(0.15, desc="1/5 Generating script, Hook Critic & multi-platform copy...")
    llm = LLMEngine(CONFIG)
    metadata = llm.generate_content_bundle(
        topic=topic.strip(),
        video_format=fmt_code,
        language=language,
        dry_run=dry_run,
    )

    # 2. Voiceover Engine (Male / Female / Custom Clone)
    progress(0.35, desc="2/5 Synthesizing voiceover...")
    voice_path, duration = generate_voice(
        text=metadata["script"],
        mode=mode_key,
        output_path=run_dir / "voiceover.wav",
        language=language,
        custom_sample_path=custom_wav_file,
        config=CONFIG,
        dry_run=dry_run,
    )

    # 3. Visual Engine (5 SDXL scenes + Auto-Thumbnail)
    progress(0.58, desc="3/5 Generating dark cybersecurity visuals & thumbnail...")
    scenes, thumb_path = generate_scenes_and_thumbnail(
        scenes=metadata.get("scenes", [])[:5],
        thumbnail_title=metadata.get("thumbnail_title", topic),
        output_dir=run_dir / "scenes",
        video_format=fmt_code,
        config=CONFIG,
        dry_run=dry_run,
    )

    # 4. Caption Engine (Faster-Whisper -> styled .ass)
    progress(0.75, desc="4/5 Creating word-synced captions...")
    ass_path = generate_captions(
        audio_path=voice_path,
        output_ass_path=run_dir / "captions.ass",
        video_format=fmt_code,
        fallback_text=metadata["script"],
        audio_duration=duration,
        config=CONFIG,
        dry_run=dry_run,
    )

    # 5. FFmpeg Video Assembly (Ken Burns + BGM ducking + Captions)
    progress(0.90, desc="5/5 Rendering final MP4 with Ken Burns zoom & BGM ducking...")
    final_video = assemble_video(
        scene_paths=scenes,
        voiceover_path=voice_path,
        captions_ass_path=ass_path,
        output_video_path=run_dir / "final_video.mp4",
        audio_duration=duration,
        video_format=fmt_code,
        config=CONFIG,
    )

    (run_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    progress(1.0, desc="Ready for review in Tab 2!")

    yt = metadata.get("youtube", {})
    ig = metadata.get("instagram", {})
    li = metadata.get("linkedin", {})
    x_meta = metadata.get("x", {})

    state = {
        "run_dir": str(run_dir),
        "video_path": final_video,
        "thumbnail_path": thumb_path,
        "metadata": metadata,
    }
    status_msg = (
        f"Rendered `{Path(final_video).name}` ({duration:.1f}s) | "
        f"Hook Critic Score: {metadata.get('hook_score', 8)}/10. "
        "Open **Tab 2: Review & Publish Gate** to inspect and approve."
    )
    return (
        state,
        status_msg,
        final_video,
        thumb_path,
        yt.get("title", ""),
        yt.get("description", ""),
        ", ".join(yt.get("tags", [])),
        yt.get("pinned_comment", ""),
        ig.get("caption", ""),
        li.get("post", ""),
        x_meta.get("post", ""),
        None,
        "Awaiting your explicit confirmation. Nothing has been published.",
    )


def _merge_edited_metadata(
    state: dict[str, Any],
    yt_title: str,
    yt_desc: str,
    yt_tags: str,
    yt_comment: str,
    ig_caption: str,
    li_post: str,
    x_post: str,
) -> dict[str, Any]:
    meta = dict(state.get("metadata", {}))
    meta["youtube"] = {
        "title": yt_title,
        "description": yt_desc,
        "tags": [t.strip() for t in yt_tags.split(",") if t.strip()],
        "pinned_comment": yt_comment,
    }
    meta["instagram"] = {"caption": ig_caption}
    meta["linkedin"] = {"post": li_post}
    meta["x"] = {"post": x_post}
    return apply_policy_guard(meta, CONFIG["project"]["policy_disclaimer"])


def confirm_and_publish(
    state: dict[str, Any] | None,
    selected_platforms: list[str],
    privacy: str,
    yt_title: str,
    yt_desc: str,
    yt_tags: str,
    yt_comment: str,
    ig_caption: str,
    li_post: str,
    x_post: str,
):
    """Explicit Human Confirmation Gate: publishes ONLY to selected platforms on click."""
    if not state or not state.get("video_path"):
        return "No rendered video found. Generate a video in Tab 1 first."
    if not selected_platforms:
        return "Select at least one target platform checkbox before publishing."

    updated_meta = _merge_edited_metadata(
        state, yt_title, yt_desc, yt_tags, yt_comment, ig_caption, li_post, x_post
    )
    results = PUBLISHER_MANAGER.publish_selected(
        selected_platforms=selected_platforms,
        video_path=state["video_path"],
        thumbnail_path=state["thumbnail_path"],
        metadata=updated_meta,
        privacy=privacy,
    )
    lines = ["| Platform | Status | URL / Details |", "| :--- | :--- | :--- |"]
    for r in results:
        detail = r["url"] or r["message"]
        lines.append(f"| {r['platform']} | **{r['status'].upper()}** | {detail} |")
    return "\n".join(lines)


def export_all_in_one_zip(
    state: dict[str, Any] | None,
    yt_title: str,
    yt_desc: str,
    yt_tags: str,
    yt_comment: str,
    ig_caption: str,
    li_post: str,
    x_post: str,
):
    if not state or not state.get("video_path"):
        raise gr.Error("Generate a video first before exporting the ZIP bundle.")
    updated_meta = _merge_edited_metadata(
        state, yt_title, yt_desc, yt_tags, yt_comment, ig_caption, li_post, x_post
    )
    zip_path = Path(state["run_dir"]) / "cyberyt_all_in_one_package.zip"
    create_export_zip(state["video_path"], state["thumbnail_path"], updated_meta, zip_path)
    return str(zip_path), f"Export package ready: `{zip_path.name}`"


def discard_current_run(state: dict[str, Any] | None):
    if state and state.get("run_dir"):
        shutil.rmtree(state["run_dir"], ignore_errors=True)
    return (
        None,
        None,
        None,
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        None,
        "Discarded previous render. Go to Tab 1 to regenerate.",
    )


def build_ui() -> gr.Blocks:
    dev = get_device_info()
    with gr.Blocks(title="CyberYT Studio", theme=gr.themes.Soft()) as demo:
        gr.Markdown(
            f"# CyberYT Studio — 100% Free Faceless Cybersecurity Video Automation\n"
            f"**Runtime:** `{dev['name']}` ({dev['vram_gb']} GB VRAM) | "
            f"**Safety:** Human-in-the-Loop Publishing Enabled (Zero Auto-Upload)"
        )
        run_state = gr.State(value=None)

        with gr.Tabs():
            # TAB 1 — CREATE VIDEO
            with gr.Tab("1. Create Video"):
                topic_in = gr.Textbox(
                    label="Cybersecurity Topic",
                    placeholder="e.g., How QR Code Phishing (Quishing) Steals Banking Sessions",
                )
                with gr.Row():
                    format_in = gr.Radio(
                        choices=["9:16 Shorts/Reels", "16:9 YouTube/LinkedIn"],
                        value="9:16 Shorts/Reels",
                        label="Video Format",
                    )
                    lang_in = gr.Radio(
                        choices=["English", "Hindi"],
                        value="English",
                        label="Narration Language",
                    )
                with gr.Row():
                    voice_in = gr.Radio(
                        choices=[
                            "Male (Kokoro-ONNX)",
                            "Female (Kokoro-ONNX)",
                            "Custom Voice Clone (F5-TTS)",
                        ],
                        value="Male (Kokoro-ONNX)",
                        label="Voice Mode",
                    )
                    custom_wav_in = gr.Audio(
                        label="Custom Voice Reference (5–15s .wav)",
                        type="filepath",
                        visible=False,
                    )
                dry_run_in = gr.Checkbox(
                    label="Fast Dry-Run Mode (skip heavy AI model downloads for testing)",
                    value=False,
                )
                gen_btn = gr.Button("Generate Video & Preview", variant="primary")
                gen_status = gr.Markdown("Ready.")

                voice_in.change(
                    fn=lambda v: gr.update(visible=(v == "Custom Voice Clone (F5-TTS)")),
                    inputs=[voice_in],
                    outputs=[custom_wav_in],
                )

            # TAB 2 — REVIEW & MULTI-PLATFORM CONFIRMATION GATE
            with gr.Tab("2. Review & Publish Gate"):
                with gr.Row():
                    video_preview = gr.Video(label="Rendered Video Preview")
                    thumb_preview = gr.Image(label="Auto-Generated Thumbnail", type="filepath")

                gr.Markdown("### Platform-Specific Editable Captions & Metadata")
                with gr.Tabs():
                    with gr.Tab("YouTube"):
                        yt_title = gr.Textbox(label="YouTube SEO Title")
                        yt_desc = gr.Textbox(label="YouTube Description", lines=5)
                        yt_tags = gr.Textbox(label="Tags (comma-separated)")
                        yt_comment = gr.Textbox(label="Pinned Comment")
                    with gr.Tab("Instagram / FB Reels"):
                        ig_caption = gr.Textbox(label="Reels Caption & Hashtags", lines=6)
                    with gr.Tab("LinkedIn"):
                        li_post = gr.Textbox(label="LinkedIn Thought-Leadership Post", lines=7)
                    with gr.Tab("X (Twitter)"):
                        x_post = gr.Textbox(label="X Post (<= 280 chars)", lines=3)

                gr.Markdown("### Human Confirmation Gate")
                with gr.Row():
                    platform_checks = gr.CheckboxGroup(
                        choices=PUBLISHER_MANAGER.get_platform_choices(),
                        label="Select Target Platforms",
                    )
                    privacy_in = gr.Dropdown(
                        choices=["Private / Draft", "Unlisted", "Public"],
                        value="Private / Draft",
                        label="Visibility / Privacy",
                    )

                with gr.Row():
                    pub_btn = gr.Button("Confirm & Publish to Selected Platforms", variant="primary")
                    zip_btn = gr.Button("Download All-in-One ZIP")
                    discard_btn = gr.Button("Discard & Regenerate", variant="stop")

                zip_file_out = gr.File(label="All-in-One Export Package")
                pub_status = gr.Markdown("Awaiting video generation.")

            # TAB 3 — PLATFORM API SETUP STATUS
            with gr.Tab("3. Platform API Setup Status"):
                gr.Markdown(
                    "Read-only credential status (loaded from `.env` and `client_secrets.json`). "
                    "Secrets are never displayed in the UI."
                )
                status_table = gr.Dataframe(
                    headers=["Platform", "Status", "How to Configure"],
                    value=PUBLISHER_MANAGER.get_status_rows(),
                    interactive=False,
                )
                refresh_btn = gr.Button("Refresh API Status")
                refresh_btn.click(
                    fn=lambda: PUBLISHER_MANAGER.get_status_rows(),
                    outputs=[status_table],
                )

        gen_btn.click(
            fn=run_generation_pipeline,
            inputs=[topic_in, format_in, voice_in, custom_wav_in, lang_in, dry_run_in],
            outputs=[
                run_state,
                gen_status,
                video_preview,
                thumb_preview,
                yt_title,
                yt_desc,
                yt_tags,
                yt_comment,
                ig_caption,
                li_post,
                x_post,
                zip_file_out,
                pub_status,
            ],
        )

        pub_btn.click(
            fn=confirm_and_publish,
            inputs=[
                run_state,
                platform_checks,
                privacy_in,
                yt_title,
                yt_desc,
                yt_tags,
                yt_comment,
                ig_caption,
                li_post,
                x_post,
            ],
            outputs=[pub_status],
        )

        zip_btn.click(
            fn=export_all_in_one_zip,
            inputs=[
                run_state,
                yt_title,
                yt_desc,
                yt_tags,
                yt_comment,
                ig_caption,
                li_post,
                x_post,
            ],
            outputs=[zip_file_out, pub_status],
        )

        discard_btn.click(
            fn=discard_current_run,
            inputs=[run_state],
            outputs=[
                run_state,
                video_preview,
                thumb_preview,
                yt_title,
                yt_desc,
                yt_tags,
                yt_comment,
                ig_caption,
                li_post,
                x_post,
                zip_file_out,
                pub_status,
            ],
        )

    return demo


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Launch CyberYT Studio Gradio UI")
    parser.add_argument("--share", action="store_true", help="Create public Gradio link (for Colab)")
    parser.add_argument("--host", default="0.0.0.0", help="Server host")
    parser.add_argument("--port", type=int, default=7860, help="Server port")
    args = parser.parse_args()

    app = build_ui()
    app.launch(server_name=args.host, server_port=args.port, share=args.share)
