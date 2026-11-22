"""Replaceable boundaries for Douyin browser resolution and downloading."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .types import DouyinPlaybackResult, DouyinResolveRequest


class DouyinPlaybackResolver(Protocol):
    def resolve(self, request: DouyinResolveRequest) -> DouyinPlaybackResult: ...


class DouyinMediaDownloader(Protocol):
    def download(self, playback: DouyinPlaybackResult, destination: Path) -> Path: ...


__all__ = ["DouyinMediaDownloader", "DouyinPlaybackResolver"]
