"""Generic Custom Webhook Publisher (n8n, Make, Telegram Bot, Discord, TikTok relay)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import requests

from publishers.base_publisher import BasePublisher


class CustomWebhookPublisher(BasePublisher):
    platform_id = "custom_webhook"
    platform_name = "Custom Webhook"
    setup_hint = "Set CUSTOM_WEBHOOK_URL (and optional CUSTOM_WEBHOOK_AUTH_HEADER) in .env."

    def is_configured(self) -> bool:
        return bool(os.getenv("CUSTOM_WEBHOOK_URL", "").strip())

    def publish(
        self,
        video_path: str,
        thumbnail_path: str,
        metadata: dict[str, Any],
        privacy: str = "private",
    ) -> dict[str, Any]:
        if not self.is_configured():
            return {
                "status": "skipped",
                "url": "",
                "message": "Custom Webhook not configured (set CUSTOM_WEBHOOK_URL in .env).",
            }

        url = os.getenv("CUSTOM_WEBHOOK_URL", "").strip()
        auth_header = os.getenv("CUSTOM_WEBHOOK_AUTH_HEADER", "").strip()
        headers = {"Authorization": auth_header} if auth_header else {}

        try:
            with open(video_path, "rb") as vf:
                files = {"video": (Path(video_path).name, vf, "video/mp4")}
                data = {
                    "privacy": privacy,
                    "metadata": json.dumps(metadata, ensure_ascii=False),
                }
                resp = requests.post(url, headers=headers, data=data, files=files, timeout=120)
                resp.raise_for_status()
            return {
                "status": "success",
                "url": url,
                "message": f"Delivered payload to webhook (HTTP {resp.status_code}).",
            }
        except Exception as exc:
            return {"status": "error", "url": "", "message": f"Webhook delivery failed: {exc}"}
