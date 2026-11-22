"""Structured errors for Douyin acquisition."""

from __future__ import annotations

from enum import StrEnum


class DouyinErrorCode(StrEnum):
    INVALID_DOUYIN_URL = "INVALID_DOUYIN_URL"
    VIDEO_ID_NOT_FOUND = "VIDEO_ID_NOT_FOUND"
    BROWSER_LAUNCH_FAILED = "BROWSER_LAUNCH_FAILED"
    PAGE_LOAD_FAILED = "PAGE_LOAD_FAILED"
    LOGIN_REQUIRED = "LOGIN_REQUIRED"
    DETAIL_RESPONSE_NOT_FOUND = "DETAIL_RESPONSE_NOT_FOUND"
    AWEME_DETAIL_MISSING = "AWEME_DETAIL_MISSING"
    PLAYBACK_URL_NOT_FOUND = "PLAYBACK_URL_NOT_FOUND"
    PLAYBACK_DOWNLOAD_FAILED = "PLAYBACK_DOWNLOAD_FAILED"
    INVALID_MEDIA_FILE = "INVALID_MEDIA_FILE"
    PIPELINE_FAILED = "PIPELINE_FAILED"


class DouyinError(RuntimeError):
    def __init__(
        self,
        code: DouyinErrorCode,
        message: str,
        *,
        retryable: bool = False,
        candidate_failures: tuple[dict[str, str], ...] = (),
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.candidate_failures = candidate_failures


__all__ = ["DouyinError", "DouyinErrorCode"]
