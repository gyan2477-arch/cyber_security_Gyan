# CyberYT Studio — 100% Free Faceless Cybersecurity Video Automation

A portable, open-source **Faceless Video Generator & Multi-Platform Publisher** built with zero paid APIs and a strict **Human-in-the-Loop (HITL) Confirmation Gate**.

---

## Option A: Run on Google Colab Free T4 GPU (Recommended)

Because `Qwen2.5-3B` + `SDXL FP16` + `Faster-Whisper` run fast on a free NVIDIA T4 GPU (15 GB VRAM), Google Colab is the fastest $0 option:

1. Open [Google Colab](https://colab.research.google.com/) and upload `colab_launcher.ipynb`.
2. Go to **Runtime → Change runtime type → T4 GPU**.
3. Upload `cyber-yt-studio.zip` into the Colab Files panel and run **Cell 1**, (optional) **Cell 2**, and **Cell 3**.
4. Click the printed `https://xxxx.gradio.live` public link.

---

## Option B: Install on Microsoft Azure Ubuntu VM

Connect to your Azure VM via SSH and run:

```bash
unzip cyber-yt-studio.zip
cd cyber-yt-studio
bash setup.sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 tests/test_pipeline.py --all
python3 app.py --share
```

> **Hardware Note:** If your Azure VM is CPU-only (no NVIDIA GPU), `Qwen2.5-3B` and `SDXL` will be slow on CPU. Use `--share` on Google Colab Free T4 GPU for full AI rendering, or use your Azure VM for lightweight testing (`Fast Dry-Run Mode`), voiceovers (`kokoro-onnx` runs ultra-fast on CPU), and multi-platform publishing.

---

## Platform API Setup (Optional — 100% Free Tiers)

Copy `.env.example` to `.env` and add keys only for platforms you want to publish to:
- **YouTube:** Place `client_secrets.json` (YouTube Data API v3 OAuth Desktop Client) in the project root.
- **Instagram Reels:** Set `IG_ACCESS_TOKEN`, `IG_USER_ID`, `IG_PUBLIC_VIDEO_BASE_URL`.
- **LinkedIn:** Set `LINKEDIN_ACCESS_TOKEN`, `LINKEDIN_AUTHOR_URN`.
- **X (Twitter):** Set `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, `X_ACCESS_SECRET`.
- **Custom Webhook (Telegram / n8n / Discord):** Set `CUSTOM_WEBHOOK_URL`.

Unconfigured platforms are safely skipped, and you can always click **Download All-in-One ZIP** for instant manual posting.
