"""GPU VRAM and System RAM cleanup utilities for Google Colab Free T4 (15GB VRAM)."""

import gc


def flush_gpu() -> None:
    """Force garbage collection and release PyTorch CUDA cache if available."""
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
    except ImportError:
        pass


def get_device_info() -> dict:
    """Return runtime compute device summary."""
    try:
        import torch

        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            return {
                "device": "cuda",
                "name": props.name,
                "vram_gb": round(props.total_memory / (1024**3), 2),
            }
    except ImportError:
        pass
    return {"device": "cpu", "name": "CPU", "vram_gb": 0.0}
