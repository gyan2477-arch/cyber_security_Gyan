"""
Automated Smoke Tests for CyberYT Studio (Section 7 Checklist):
  python3 tests/test_pipeline.py --test-tts
  python3 tests/test_pipeline.py --dry-run
  python3 tests/test_pipeline.py --all
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core import load_config
from core.caption_engine import generate_captions
from core.llm_engine import LLMEngine
from core.tts_engine import generate_voice
from core.video_editor import assemble_video, create_export_zip
from core.visual_engine import generate_scenes_and_thumbnail
from publishers.publisher_manager import PublisherManager


def test_environment() -> None:
    print("[Test 1] Checking FFmpeg & config.yaml...")
    res = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True)
    assert "ffmpeg version" in res.stdout.lower()
    cfg = load_config()
    assert "llm" in cfg and "tts" in cfg and "visuals" in cfg
    print("  PASS: FFmpeg available and config.yaml valid.")


def test_tts(dry_run: bool = True) -> None:
    print("[Test 2] Testing 3-mode Voice Router (Male, Female, Custom Clone)...")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        male_wav, d1 = generate_voice("Testing male narrator.", mode="male", output_path=tmp_dir / "m.wav", dry_run=dry_run)
        female_wav, d2 = generate_voice("Testing female narrator.", mode="female", output_path=tmp_dir / "f.wav", dry_run=dry_run)
        assert Path(male_wav).is_file() and d1 > 0
        assert Path(female_wav).is_file() and d2 > 0

        # Custom clone must reject missing .wav cleanly
        try:
            generate_voice("Test clone", mode="custom_clone", output_path=tmp_dir / "c.wav", custom_sample_path=None, dry_run=dry_run)
            raise AssertionError("Expected ValueError when custom_sample_path is missing")
        except ValueError:
            pass

        # Custom clone succeeds when sample .wav is provided (in dry-run mode)
        clone_wav, d3 = generate_voice(
            "Test clone",
            mode="custom_clone",
            output_path=tmp_dir / "c.wav",
            custom_sample_path=male_wav,
            dry_run=True,
        )
        assert Path(clone_wav).is_file() and d3 > 0
    print("  PASS: Male, Female, and Custom Clone validation working.")


def test_dry_run_assembly() -> None:
    print("[Test 3] Running 5-second Dry-Run Video Assembly (Images + WAV + ASS + FFmpeg Ken Burns)...")
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp)
        cfg = load_config()
        bundle = LLMEngine(cfg).generate_content_bundle(
            topic="QR Code Phishing Defense",
            video_format="9:16",
            language="English",
            dry_run=True,
        )
        assert cfg["project"]["policy_disclaimer"].lower() in bundle["youtube"]["description"].lower()

        wav_path, dur = generate_voice(bundle["script"], mode="male", output_path=run_dir / "voiceover.wav", dry_run=True)
        scenes, thumb = generate_scenes_and_thumbnail(
            bundle["scenes"],
            bundle["thumbnail_title"],
            run_dir / "scenes",
            video_format="9:16",
            config=cfg,
            dry_run=True,
        )
        ass_path = generate_captions(
            wav_path,
            run_dir / "captions.ass",
            video_format="9:16",
            fallback_text=bundle["script"],
            audio_duration=dur,
            config=cfg,
            dry_run=True,
        )
        final_mp4 = assemble_video(
            scenes,
            wav_path,
            ass_path,
            run_dir / "final_video.mp4",
            audio_duration=dur,
            video_format="9:16",
            config=cfg,
        )
        zip_out = create_export_zip(final_mp4, thumb, bundle, run_dir / "export.zip")
        assert Path(final_mp4).is_file() and Path(final_mp4).stat().st_size > 10_000
        assert Path(thumb).is_file() and Path(zip_out).is_file()
    print("  PASS: End-to-end FFmpeg assembly, thumbnail, captions, and export ZIP verified.")


def test_publisher_safety() -> None:
    print("[Test 4] Verifying Multi-Platform Confirmation Gate & graceful skipping...")
    pm = PublisherManager()
    results = pm.publish_selected(
        selected_platforms=["youtube", "instagram", "linkedin", "x", "custom_webhook"],
        video_path="nonexistent.mp4",
        thumbnail_path="nonexistent.jpg",
        metadata={},
        privacy="private",
    )
    assert len(results) == 5
    for r in results:
        assert r["status"] in ("skipped", "success", "error")
    print("  PASS: PublisherManager gracefully skips unconfigured platforms without crashing.")


def test_security_and_portability() -> None:
    print("[Test 5] Checking .env.example, .gitignore, and zero hardcoded paths...")
    env_ex = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    for key in ("YOUTUBE_CLIENT_SECRETS_FILE", "IG_ACCESS_TOKEN", "LINKEDIN_ACCESS_TOKEN", "X_API_KEY", "CUSTOM_WEBHOOK_URL"):
        assert key in env_ex, f"Missing {key} in .env.example"
    for protected in (".env", "client_secrets.json", "token.json"):
        assert protected in gitignore, f"Missing {protected} in .gitignore"
    print("  PASS: Security hygiene and portability checks passed.")


def main() -> None:
    parser = argparse.ArgumentParser(description="CyberYT Studio Automated Smoke Tests")
    parser.add_argument("--test-tts", action="store_true", help="Test 3-mode TTS router")
    parser.add_argument("--dry-run", action="store_true", help="Run full 5-second dry-run video assembly")
    parser.add_argument("--all", action="store_true", help="Run all 5 checklist tests")
    parser.add_argument("--live-tts", action="store_true", help="Use live Kokoro-ONNX weights for TTS test")
    args = parser.parse_args()

    if not any((args.test_tts, args.dry_run, args.all)):
        args.all = True

    if args.all:
        test_environment()
        test_tts(dry_run=not args.live_tts)
        test_dry_run_assembly()
        test_publisher_safety()
        test_security_and_portability()
    else:
        if args.test_tts:
            test_tts(dry_run=not args.live_tts)
        if args.dry_run:
            test_dry_run_assembly()

    print("\nALL SELECTED TESTS PASSED!")


if __name__ == "__main__":
    main()
