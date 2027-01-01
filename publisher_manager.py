"""
Multi-Platform Publisher Manager:
- Orchestrates user-selected platforms strictly AFTER Human Confirmation Gate
- Gracefully skips unconfigured platforms without crashing other uploads
"""

from __future__ import annotations

from typing import Any, Dict, List

from dotenv import load_dotenv

from publishers.base_publisher import BasePublisher
from publishers.custom_webhook_publisher import CustomWebhookPublisher
from publishers.instagram_publisher import InstagramPublisher
from publishers.linkedin_publisher import LinkedInPublisher
from publishers.x_publisher import XPublisher
from publishers.youtube_publisher import YouTubePublisher


class PublisherManager:
    """Registry and orchestrator for all modular platform publishers."""

    def __init__(self) -> None:
        load_dotenv(override=False)
        self.publishers: Dict[str, BasePublisher] = {
            "youtube": YouTubePublisher(),
            "instagram": InstagramPublisher(),
            "linkedin": LinkedInPublisher(),
            "x": XPublisher(),
            "custom_webhook": CustomWebhookPublisher(),
        }

    def get_status_rows(self) -> List[List[str]]:
        """Return safe read-only API configuration status rows (zero exposed secrets)."""
        rows: List[List[str]] = []
        for pub in self.publishers.values():
            ready = pub.is_configured()
            rows.append(
                [
                    pub.platform_name,
                    "Ready" if ready else "Needs API Key in .env",
                    pub.setup_hint,
                ]
            )
        return rows

    def get_platform_choices(self) -> List[tuple[str, str]]:
        """Return Gradio checkbox (label, value) pairs with Ready/Needs Key badges."""
        choices: List[tuple[str, str]] = []
        for pid, pub in self.publishers.items():
            badge = "Ready" if pub.is_configured() else "Needs API Key in .env"
            choices.append((f"{pub.platform_name} [{badge}]", pid))
        return choices

    def publish_selected(
        self,
        selected_platforms: List[str],
        video_path: str,
        thumbnail_path: str,
        metadata: dict[str, Any],
        privacy: str = "private",
    ) -> List[dict[str, Any]]:
        """Publish to each selected platform independently and return per-platform results."""
        results: List[dict[str, Any]] = []
        for pid in selected_platforms:
            pub = self.publishers.get(pid)
            if not pub:
                results.append(
                    {
                        "platform": pid,
                        "status": "error",
                        "url": "",
                        "message": f"Unknown platform plugin: {pid}",
                    }
                )
                continue

            if not pub.is_configured():
                results.append(
                    {
                        "platform": pub.platform_name,
                        "status": "skipped",
                        "url": "",
                        "message": f"Skipped — not configured. {pub.setup_hint}",
                    }
                )
                continue

            res = pub.publish(video_path, thumbnail_path, metadata, privacy=privacy)
            results.append(
                {
                    "platform": pub.platform_name,
                    "status": res.get("status", "error"),
                    "url": res.get("url", ""),
                    "message": res.get("message", ""),
                }
            )
        return results
