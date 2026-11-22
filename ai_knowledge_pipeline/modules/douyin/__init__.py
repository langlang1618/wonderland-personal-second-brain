"""Single-video Douyin acquisition boundaries."""

from .errors import DouyinError, DouyinErrorCode
from .downloader import download_playback
from .normalizer import normalize_douyin_url
from .playwright_resolver import PlaywrightDouyinResolver, parse_aweme_detail
from .types import (
    DouyinFetchResult,
    DouyinNormalizedUrl,
    DouyinPlaybackCandidate,
    DouyinPlaybackResult,
    DouyinPipelineResult,
    DouyinResolveRequest,
)

__all__ = [
    "DouyinError",
    "DouyinErrorCode",
    "DouyinFetchResult",
    "DouyinNormalizedUrl",
    "DouyinPlaybackCandidate",
    "DouyinPlaybackResult",
    "DouyinPipelineResult",
    "DouyinResolveRequest",
    "PlaywrightDouyinResolver",
    "download_playback",
    "normalize_douyin_url",
    "parse_aweme_detail",
]
