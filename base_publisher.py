"""Abstract base class for all CyberYT Studio social media publishers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BasePublisher(ABC):
    """Plugin interface for publishing rendered videos to any social platform."""

    platform_id: str = ""
    platform_name: str = ""
    setup_hint: str = ""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if required credentials/env vars are present."""

    @abstractmethod
    def publish(
        self,
        video_path: str,
        thumbnail_path: str,
        metadata: dict[str, Any],
        privacy: str = "private",
    ) -> dict[str, Any]:
        """
        Publish video to the platform.
        Must return: {"status": "success" | "skipped" | "error", "url": str, "message": str}
        """
