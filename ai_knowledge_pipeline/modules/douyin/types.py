"""Typed contracts for single-video Douyin acquisition."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping


@dataclass(frozen=True, slots=True)
class DouyinResolveRequest:
    source_url: str
    timeout_ms: int = 30_000
    headful: bool = False
    browser_profile_dir: Path | None = None


@dataclass(frozen=True, slots=True)
class DouyinNormalizedUrl:
    original_url: str
    normalized_url: str
    vid: str | None = None
    modal_id: str | None = None
    candidate_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class DouyinPlaybackCandidate:
    url: str
    bit_rate: int = 0
    width: int | None = None
    height: int | None = None


@dataclass(frozen=True, slots=True)
class DouyinPlaybackResult:
    original_url: str
    normalized_url: str
    douyin_video_id: str
    playback_url: str
    referer: str
    title: str = ""
    source_title: str = ""
    source_description: str = ""
    author: str = ""
    duration_seconds: float | None = None
    width: int | None = None
    height: int | None = None
    bit_rate: int = 0
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class DouyinFetchResult:
    source_url: str
    normalized_url: str
    douyin_video_id: str
    title: str
    raw_video_path: Path
    manifest_path: Path
    downloaded_at: str
    source_title: str = ""
    source_description: str = ""
    source_platform: str = "douyin"
    retention_policy: str = "user_managed"
    keep_original: bool = True


@dataclass(frozen=True, slots=True)
class DouyinPipelineResult:
    fetch: DouyinFetchResult
    obsidian_note_path: Path | None


__all__ = [
    "DouyinFetchResult",
    "DouyinNormalizedUrl",
    "DouyinPlaybackCandidate",
    "DouyinPlaybackResult",
    "DouyinPipelineResult",
    "DouyinResolveRequest",
]
