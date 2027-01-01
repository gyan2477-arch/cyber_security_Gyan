"""YouTube Data API v3 Publisher (100% Free OAuth2)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from core import PROJECT_ROOT
from publishers.base_publisher import BasePublisher

YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


class YouTubePublisher(BasePublisher):
    platform_id = "youtube"
    platform_name = "YouTube"
    setup_hint = "Place Google Cloud OAuth `client_secrets.json` in project root (YouTube Data API v3)."

    def _secrets_path(self) -> Path:
        raw = os.getenv("YOUTUBE_CLIENT_SECRETS_FILE", "client_secrets.json")
        p = Path(raw)
        return p if p.is_absolute() else PROJECT_ROOT / p

    def _token_path(self) -> Path:
        raw = os.getenv("YOUTUBE_TOKEN_FILE", "token.json")
        p = Path(raw)
        return p if p.is_absolute() else PROJECT_ROOT / p

    def is_configured(self) -> bool:
        return self._secrets_path().is_file() or self._token_path().is_file()

    def _get_service(self):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        token_file = self._token_path()
        secrets_file = self._secrets_path()
        creds = None

        if token_file.is_file():
            creds = Credentials.from_authorized_user_file(str(token_file), YOUTUBE_SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(str(secrets_file), YOUTUBE_SCOPES)
                creds = flow.run_local_server(port=0)
            token_file.write_text(creds.to_json(), encoding="utf-8")

        return build("youtube", "v3", credentials=creds)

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
                "message": "YouTube not configured (missing client_secrets.json).",
            }

        try:
            from googleapiclient.http import MediaFileUpload

            yt_meta = metadata.get("youtube", {})
            privacy_map = {"private": "private", "unlisted": "unlisted", "public": "public"}
            privacy_status = privacy_map.get(privacy.lower().split("/")[0].strip(), "private")

            service = self._get_service()
            body = {
                "snippet": {
                    "title": yt_meta.get("title", "Cybersecurity Breakdown")[:100],
                    "description": yt_meta.get("description", ""),
                    "tags": yt_meta.get("tags", [])[:15],
                    "categoryId": "28",  # Science & Technology
                },
                "status": {
                    "privacyStatus": privacy_status,
                    "selfDeclaredMadeForKids": False,
                },
            }

            media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
            request = service.videos().insert(part="snippet,status", body=body, media_body=media)
            response = None
            while response is None:
                _status, response = request.next_chunk()

            video_id = response.get("id", "")
            if video_id and thumbnail_path and Path(thumbnail_path).is_file():
                try:
                    service.thumbnails().set(
                        videoId=video_id,
                        media_body=MediaFileUpload(thumbnail_path, mimetype="image/jpeg"),
                    ).execute()
                except Exception:
                    pass  # Thumbnail upload requires verified channel; video still succeeds

            return {
                "status": "success",
                "url": f"https://youtu.be/{video_id}" if video_id else "",
                "message": f"Uploaded to YouTube ({privacy_status}).",
            }
        except Exception as exc:
            return {"status": "error", "url": "", "message": f"YouTube upload failed: {exc}"}
