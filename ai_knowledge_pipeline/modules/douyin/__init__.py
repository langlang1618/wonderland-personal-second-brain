"""Single-video Douyin acquisition boundaries."""

from .errors import DouyinError, DouyinErrorCode
from .downloader import download_playback
from .normalizer import normalize_douyin_url
from .playwright_resolver import PlaywrightDouyinResolver, parse_aweme_detail
from .source_text import (
    extract_aweme_source_text,
    inject_douyin_source_markdown,
    resolve_douyin_display_title,
    safe_fs_slug,
)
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
    "extract_aweme_source_text",
    "inject_douyin_source_markdown",
    "normalize_douyin_url",
    "parse_aweme_detail",
    "resolve_douyin_display_title",
    "safe_fs_slug",
]
