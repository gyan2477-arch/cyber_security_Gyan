"""
Visual Engine (SDXL FP16 + Pillow Auto-Thumbnail Generator):
- Generates 5 dark cybersecurity scenes in 9:16 (768x1344) or 16:9 (1344x768)
- Creates high-contrast thumbnail.jpg from Scene 1 + bold title overlay
- Flushes GPU VRAM immediately after generation
"""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

from core import PROJECT_ROOT, load_config
from core.memory_utils import flush_gpu


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        PROJECT_ROOT / "assets" / "fonts" / "Montserrat-Bold.ttf",
        PROJECT_ROOT / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for font_path in candidates:
        if font_path.is_file():
            try:
                return ImageFont.truetype(str(font_path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def create_thumbnail(scene_image_path: str | Path, title_text: str, output_path: str | Path) -> str:
    """Overlay bold high-contrast headline text onto Scene 1 to create thumbnail.jpg."""
    img = Image.open(scene_image_path).convert("RGBA")
    w, h = img.size

    # Dark gradient scrim at bottom half for crisp readability
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw_ov = ImageDraw.Draw(overlay)
    band_top = int(h * 0.58)
    for y in range(band_top, h):
        alpha = int(210 * ((y - band_top) / max(1, h - band_top)))
        draw_ov.line([(0, y), (w, y)], fill=(5, 10, 20, alpha))
    img = Image.alpha_composite(img, overlay)

    draw = ImageDraw.Draw(img)
    font_size = max(36, int(w * 0.085))
    font = _load_bold_font(font_size)
    wrapped = textwrap.wrap(title_text.strip().upper() or "CYBER ALERT", width=15)[:3]

    total_h = len(wrapped) * int(font_size * 1.2)
    y_cursor = h - total_h - int(h * 0.08)

    for line in wrapped:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        x = (w - text_w) // 2
        # Thick black stroke + neon yellow fill
        draw.text(
            (x, y_cursor),
            line,
            font=font,
            fill=(255, 230, 0, 255),
            stroke_width=max(3, font_size // 14),
            stroke_fill=(0, 0, 0, 255),
        )
        y_cursor += int(font_size * 1.2)

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(str(out_path), quality=92)
    return str(out_path)


def _generate_dummy_scenes(scenes: List[str], width: int, height: int, out_dir: Path) -> List[str]:
    """Generate clean dark-cyber placeholder frames for offline dry-run tests."""
    out_dir.mkdir(parents=True, exist_ok=True)
    palettes = [
        ((10, 18, 35), (0, 210, 255)),
        ((20, 10, 32), (255, 50, 95)),
        ((8, 26, 28), (0, 255, 170)),
        ((18, 16, 36), (120, 140, 255)),
        ((14, 12, 22), (255, 180, 0)),
    ]
    paths: List[str] = []
    for idx, _prompt in enumerate(scenes):
        bg, accent = palettes[idx % len(palettes)]
        img = Image.new("RGB", (width, height), bg)
        draw = ImageDraw.Draw(img)
        # Subtle cyber grid lines
        step = max(48, width // 12)
        for x in range(0, width, step):
            draw.line([(x, 0), (x, height)], fill=(accent[0] // 5, accent[1] // 5, accent[2] // 5), width=1)
        for y in range(0, height, step):
            draw.line([(0, y), (width, y)], fill=(accent[0] // 5, accent[1] // 5, accent[2] // 5), width=1)
        # Accent frame
        pad = 36
        draw.rectangle([pad, pad, width - pad, height - pad], outline=accent, width=4)
        scene_path = out_dir / f"scene_{idx + 1}.png"
        img.save(str(scene_path))
        paths.append(str(scene_path))
    return paths


def generate_scenes_and_thumbnail(
    scenes: List[str],
    thumbnail_title: str,
    output_dir: str | Path,
    video_format: str = "9:16",
    config: dict | None = None,
    dry_run: bool = False,
) -> Tuple[List[str], str]:
    """Generate scene images with SDXL FP16 and produce thumbnail.jpg."""
    cfg = config or load_config()
    vis_cfg = cfg["visuals"]
    fmt = vis_cfg["formats"].get(video_format, vis_cfg["formats"]["9:16"])
    width, height = int(fmt["width"]), int(fmt["height"])
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if dry_run:
        scene_paths = _generate_dummy_scenes(scenes, width, height, out_dir)
        thumb_path = create_thumbnail(scene_paths[0], thumbnail_title, out_dir / "thumbnail.jpg")
        return scene_paths, thumb_path

    import torch
    from diffusers import StableDiffusionXLPipeline

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    variant = "fp16" if device == "cuda" else None

    pipe = StableDiffusionXLPipeline.from_pretrained(
        vis_cfg["model_id"],
        torch_dtype=dtype,
        variant=variant,
        use_safetensors=True,
    )
    if device == "cuda":
        pipe.enable_model_cpu_offload()
        pipe.enable_vae_slicing()
    else:
        pipe = pipe.to("cpu")

    style_suffix = vis_cfg["style_suffix"].strip()
    neg_prompt = vis_cfg["negative_prompt"].strip()
    steps = int(vis_cfg.get("num_inference_steps", 25))
    guidance = float(vis_cfg.get("guidance_scale", 7.5))

    scene_paths: List[str] = []
    try:
        for idx, scene_prompt in enumerate(scenes):
            full_prompt = f"{scene_prompt}, {style_suffix}"
            image = pipe(
                prompt=full_prompt,
                negative_prompt=neg_prompt,
                width=width,
                height=height,
                num_inference_steps=steps,
                guidance_scale=guidance,
            ).images[0]
            scene_file = out_dir / f"scene_{idx + 1}.png"
            image.save(str(scene_file))
            scene_paths.append(str(scene_file))
    finally:
        del pipe
        flush_gpu()

    thumb_path = create_thumbnail(scene_paths[0], thumbnail_title, out_dir / "thumbnail.jpg")
    return scene_paths, thumb_path
