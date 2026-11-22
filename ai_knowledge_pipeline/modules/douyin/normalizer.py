"""Pure URL normalization for single-video Douyin links."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from .errors import DouyinError, DouyinErrorCode
from .types import DouyinNormalizedUrl


def normalize_douyin_url(source_url: str) -> DouyinNormalizedUrl:
    raw = source_url.strip()
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in {
        "douyin.com",
        "www.douyin.com",
        "v.douyin.com",
    }:
        raise DouyinError(DouyinErrorCode.INVALID_DOUYIN_URL, "Unsupported Douyin URL.")

    query = parse_qs(parsed.query)
    vid = _first(query, "vid")
    modal_id = _first(query, "modal_id")
    path_id = _path_video_id(parsed.path)
    # /video/<id> uses only the path id, even if the query carries other ids.
    # User-page URLs prefer modal_id and fall back to vid.
    if path_id:
        ordered = (path_id,)
    else:
        ordered = (modal_id, vid)
    candidates = tuple(dict.fromkeys(value for value in ordered if value))
    if not candidates and host != "v.douyin.com":
        raise DouyinError(
            DouyinErrorCode.VIDEO_ID_NOT_FOUND,
            "Douyin URL does not contain vid, modal_id, or a video path id.",
        )
    normalized = (
        f"https://www.douyin.com/video/{candidates[0]}"
        if candidates
        else raw
    )
    return DouyinNormalizedUrl(raw, normalized, vid, modal_id, candidates)


def _first(query: dict[str, list[str]], key: str) -> str | None:
    value = query.get(key, [None])[0]
    return value if value and value.isdigit() else None


def _path_video_id(path: str) -> str | None:
    parts = [part for part in path.split("/") if part]
    if len(parts) >= 2 and parts[-2] == "video" and parts[-1].isdigit():
        return parts[-1]
    return None


__all__ = ["normalize_douyin_url"]
