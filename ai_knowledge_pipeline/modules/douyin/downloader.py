"""Direct MP4 downloader for a resolved Douyin playback URL."""

from __future__ import annotations

import subprocess
from pathlib import Path
from urllib.request import Request, urlopen

from .errors import DouyinError, DouyinErrorCode
from .types import DouyinPlaybackResult


def download_playback(
    playback: DouyinPlaybackResult,
    destination: Path,
    *,
    timeout_seconds: float = 60.0,
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        request = Request(
            playback.playback_url,
            headers={"Referer": playback.referer, "User-Agent": "Mozilla/5.0"},
        )
        with urlopen(request, timeout=timeout_seconds) as response, destination.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
    except Exception as exc:
        raise DouyinError(
            DouyinErrorCode.PLAYBACK_DOWNLOAD_FAILED,
            f"Douyin playback download failed: {exc}",
            retryable=True,
        ) from exc
    _validate_media(destination)
    return destination


def _validate_media(path: Path) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise DouyinError(DouyinErrorCode.INVALID_MEDIA_FILE, "Downloaded MP4 is empty.")
    try:
        result = subprocess.run(
            ("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)),
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise DouyinError(DouyinErrorCode.INVALID_MEDIA_FILE, f"ffprobe failed: {exc}") from exc
    if result.returncode != 0:
        raise DouyinError(
            DouyinErrorCode.INVALID_MEDIA_FILE,
            f"Downloaded MP4 cannot be read: {result.stderr[-300:]}",
        )


__all__ = ["download_playback"]
