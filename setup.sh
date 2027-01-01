#!/usr/bin/env bash
set -euo pipefail

echo "=========================================="
echo "  CyberYT Studio — One-Click System Setup"
echo "=========================================="

# 1. System packages (Ubuntu / Debian / Google Colab)
if command -v apt-get >/dev/null 2>&1; then
    SUDO=""
    if [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then
        SUDO="sudo"
    fi
    echo "[1/4] Installing system dependencies (ffmpeg, espeak-ng, fonts-dejavu-core)..."
    $SUDO apt-get update -qq
    $SUDO apt-get install -y -qq ffmpeg espeak-ng fonts-dejavu-core curl
else
    echo "[1/4] Non-apt environment detected. Ensure ffmpeg, espeak-ng, and DejaVu fonts are installed."
fi

# 2. Create required directories
echo "[2/4] Preparing project directories..."
mkdir -p assets/models assets/bgm assets/fonts assets/voice_samples outputs

# 3. Download Kokoro-ONNX v1.0 model weights if missing
echo "[3/4] Checking Kokoro-ONNX v1.0 weights..."
KOKORO_MODEL="assets/models/kokoro-v1.0.onnx"
KOKORO_VOICES="assets/models/voices-v1.0.bin"

if [ ! -f "$KOKORO_MODEL" ]; then
    echo "Downloading kokoro-v1.0.onnx (~310 MB)..."
    curl -L --fail --progress-bar \
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx" \
        -o "$KOKORO_MODEL"
else
    echo "Found existing $KOKORO_MODEL"
fi

if [ ! -f "$KOKORO_VOICES" ]; then
    echo "Downloading voices-v1.0.bin..."
    curl -L --fail --progress-bar \
        "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin" \
        -o "$KOKORO_VOICES"
else
    echo "Found existing $KOKORO_VOICES"
fi

# 4. Create .env from .env.example if missing
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    cp .env.example .env
    echo "Created .env from .env.example (fill in API keys when ready to publish)."
fi

echo "[4/4] Verifying core binaries..."
ffmpeg -version | head -n 1 || true
espeak-ng --version || true

echo ""
echo "Setup complete! Next steps:"
echo "  1. pip install -r requirements.txt"
echo "  2. python3 tests/test_pipeline.py --all"
echo "  3. python3 app.py --share"
