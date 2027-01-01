"""X (Twitter) Free Tier Video Publisher (Chunked Media Upload + v2 Tweet)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import requests

from publishers.base_publisher import BasePublisher

MEDIA_UPLOAD_URL = "https://upload.twitter.com/1.1/media/upload.json"
TWEET_CREATE_URL = "https://api.twitter.com/2/tweets"


class XPublisher(BasePublisher):
    platform_id = "x"
    platform_name = "X (Twitter)"
    setup_hint = "Set X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET in .env."

    def is_configured(self) -> bool:
        keys = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
        return all(bool(os.getenv(k, "").strip()) for k in keys)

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
                "message": "X (Twitter) not configured (missing OAuth 1.0a keys in .env).",
            }

        try:
            from requests_oauthlib import OAuth1

            auth = OAuth1(
                os.getenv("X_API_KEY", "").strip(),
                os.getenv("X_API_SECRET", "").strip(),
                os.getenv("X_ACCESS_TOKEN", "").strip(),
                os.getenv("X_ACCESS_SECRET", "").strip(),
            )
            data = Path(video_path).read_bytes()
            total_bytes = len(data)

            # INIT
            init_r = requests.post(
                MEDIA_UPLOAD_URL,
                auth=auth,
                data={
                    "command": "INIT",
                    "total_bytes": total_bytes,
                    "media_type": "video/mp4",
                    "media_category": "tweet_video",
                },
                timeout=30,
            )
            init_r.raise_for_status()
            media_id = init_r.json()["media_id_string"]

            # APPEND in 4MB chunks
            chunk_size = 4 * 1024 * 1024
            for seg_idx, offset in enumerate(range(0, total_bytes, chunk_size)):
                chunk = data[offset : offset + chunk_size]
                requests.post(
                    MEDIA_UPLOAD_URL,
                    auth=auth,
                    data={"command": "APPEND", "media_id": media_id, "segment_index": seg_idx},
                    files={"media": chunk},
                    timeout=120,
                ).raise_for_status()

            # FINALIZE
            fin_r = requests.post(
                MEDIA_UPLOAD_URL,
                auth=auth,
                data={"command": "FINALIZE", "media_id": media_id},
                timeout=30,
            )
            fin_r.raise_for_status()
            proc = fin_r.json().get("processing_info")
            while proc and proc.get("state") in ("pending", "in_progress"):
                time.sleep(int(proc.get("check_after_secs", 3)))
                st = requests.get(
                    MEDIA_UPLOAD_URL,
                    auth=auth,
                    params={"command": "STATUS", "media_id": media_id},
                    timeout=15,
                ).json()
                proc = st.get("processing_info")

            # POST TWEET
            post_text = metadata.get("x", {}).get("post", "")[:280]
            tweet_r = requests.post(
                TWEET_CREATE_URL,
                auth=auth,
                json={"text": post_text, "media": {"media_ids": [media_id]}},
                timeout=30,
            )
            tweet_r.raise_for_status()
            tweet_id = tweet_r.json().get("data", {}).get("id", "")
            return {
                "status": "success",
                "url": f"https://x.com/i/web/status/{tweet_id}" if tweet_id else "",
                "message": "Published to X (Twitter).",
            }
        except Exception as exc:
            return {"status": "error", "url": "", "message": f"X publish failed: {exc}"}
