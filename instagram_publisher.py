"""Instagram Reels Publisher (Free Meta Graph API for Business/Creator accounts)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import requests

from publishers.base_publisher import BasePublisher

GRAPH_API_BASE = "https://graph.facebook.com/v21.0"


class InstagramPublisher(BasePublisher):
    platform_id = "instagram"
    platform_name = "Instagram Reels"
    setup_hint = "Set IG_ACCESS_TOKEN, IG_USER_ID, and IG_PUBLIC_VIDEO_BASE_URL in .env."

    def is_configured(self) -> bool:
        return bool(
            os.getenv("IG_ACCESS_TOKEN", "").strip()
            and os.getenv("IG_USER_ID", "").strip()
            and os.getenv("IG_PUBLIC_VIDEO_BASE_URL", "").strip()
        )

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
                "message": "Instagram not configured (set IG_ACCESS_TOKEN, IG_USER_ID, IG_PUBLIC_VIDEO_BASE_URL).",
            }

        token = os.getenv("IG_ACCESS_TOKEN", "").strip()
        user_id = os.getenv("IG_USER_ID", "").strip()
        base_url = os.getenv("IG_PUBLIC_VIDEO_BASE_URL", "").rstrip("/")
        video_url = f"{base_url}/{Path(video_path).name}"
        caption = metadata.get("instagram", {}).get("caption", "")

        try:
            # Step 1: Create Reels container
            create_resp = requests.post(
                f"{GRAPH_API_BASE}/{user_id}/media",
                data={
                    "media_type": "REELS",
                    "video_url": video_url,
                    "caption": caption,
                    "share_to_feed": "true",
                    "access_token": token,
                },
                timeout=30,
            )
            create_resp.raise_for_status()
            creation_id = create_resp.json().get("id")
            if not creation_id:
                return {"status": "error", "url": "", "message": f"Container failed: {create_resp.text}"}

            # Step 2: Poll container status
            for _ in range(12):
                status_resp = requests.get(
                    f"{GRAPH_API_BASE}/{creation_id}",
                    params={"fields": "status_code", "access_token": token},
                    timeout=15,
                )
                code = status_resp.json().get("status_code", "")
                if code == "FINISHED":
                    break
                if code == "ERROR":
                    return {"status": "error", "url": "", "message": "Meta Graph video processing failed."}
                time.sleep(5)

            # Step 3: Publish container
            pub_resp = requests.post(
                f"{GRAPH_API_BASE}/{user_id}/media_publish",
                data={"creation_id": creation_id, "access_token": token},
                timeout=30,
            )
            pub_resp.raise_for_status()
            media_id = pub_resp.json().get("id", "")
            return {
                "status": "success",
                "url": f"https://www.instagram.com/reel/{media_id}/" if media_id else "",
                "message": "Published to Instagram Reels.",
            }
        except Exception as exc:
            return {"status": "error", "url": "", "message": f"Instagram publish failed: {exc}"}
