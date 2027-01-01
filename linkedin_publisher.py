"""LinkedIn Video Publisher (Free LinkedIn Videos & Posts API)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests

from publishers.base_publisher import BasePublisher

LINKEDIN_API = "https://api.linkedin.com/rest"
LINKEDIN_VERSION = "202411"


class LinkedInPublisher(BasePublisher):
    platform_id = "linkedin"
    platform_name = "LinkedIn"
    setup_hint = "Set LINKEDIN_ACCESS_TOKEN and LINKEDIN_AUTHOR_URN in .env."

    def is_configured(self) -> bool:
        return bool(
            os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip()
            and os.getenv("LINKEDIN_AUTHOR_URN", "").strip()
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
                "message": "LinkedIn not configured (set LINKEDIN_ACCESS_TOKEN & LINKEDIN_AUTHOR_URN).",
            }

        token = os.getenv("LINKEDIN_ACCESS_TOKEN", "").strip()
        author_urn = os.getenv("LINKEDIN_AUTHOR_URN", "").strip()
        headers = {
            "Authorization": f"Bearer {token}",
            "LinkedIn-Version": LINKEDIN_VERSION,
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json",
        }
        file_bytes = Path(video_path).read_bytes()
        file_size = len(file_bytes)

        try:
            # Step 1: Initialize video upload
            init_payload = {
                "initializeUploadRequest": {
                    "owner": author_urn,
                    "fileSizeBytes": file_size,
                    "uploadCaptions": False,
                    "uploadThumbnail": False,
                }
            }
            init_resp = requests.post(
                f"{LINKEDIN_API}/videos?action=initializeUpload",
                headers=headers,
                json=init_payload,
                timeout=30,
            )
            init_resp.raise_for_status()
            val = init_resp.json()["value"]
            video_urn = val["video"]
            upload_instructions = val["uploadInstructions"]
            upload_token = val.get("uploadToken", "")

            # Step 2: PUT binary parts
            etags = []
            for part in upload_instructions:
                start = part["firstByte"]
                end = part["lastByte"] + 1
                put_resp = requests.put(
                    part["uploadUrl"],
                    data=file_bytes[start:end],
                    headers={"Content-Type": "application/octet-stream"},
                    timeout=120,
                )
                put_resp.raise_for_status()
                etags.append(put_resp.headers.get("ETag", "").strip('"'))

            # Step 2b: Finalize upload
            requests.post(
                f"{LINKEDIN_API}/videos?action=finalizeUpload",
                headers=headers,
                json={
                    "finalizeUploadRequest": {
                        "video": video_urn,
                        "uploadToken": upload_token,
                        "uploadedPartIds": etags,
                    }
                },
                timeout=30,
            ).raise_for_status()

            # Step 3: Create LinkedIn post
            visibility = "PUBLIC" if privacy.lower() == "public" else "CONNECTIONS"
            post_text = metadata.get("linkedin", {}).get("post", "")
            title = metadata.get("youtube", {}).get("title", "Cybersecurity Update")
            post_payload = {
                "author": author_urn,
                "commentary": post_text,
                "visibility": visibility,
                "distribution": {
                    "feedDistribution": "MAIN_FEED",
                    "targetEntities": [],
                    "thirdPartyDistributionChannels": [],
                },
                "content": {"media": {"title": title[:100], "id": video_urn}},
                "lifecycleState": "PUBLISHED",
            }
            post_resp = requests.post(
                f"{LINKEDIN_API}/posts",
                headers=headers,
                json=post_payload,
                timeout=30,
            )
            post_resp.raise_for_status()
            post_id = post_resp.headers.get("x-restli-id", "")
            return {
                "status": "success",
                "url": f"https://www.linkedin.com/feed/update/{post_id}/" if post_id else "",
                "message": f"Published to LinkedIn ({visibility}).",
            }
        except Exception as exc:
            return {"status": "error", "url": "", "message": f"LinkedIn publish failed: {exc}"}
