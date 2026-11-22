"""Playwright resolver for the Douyin aweme detail response."""

from __future__ import annotations

import re
from typing import Any

from .errors import DouyinError, DouyinErrorCode
from .normalizer import normalize_douyin_url
from .source_text import extract_aweme_source_text
from .types import DouyinPlaybackResult, DouyinResolveRequest


DETAIL_PATH = "/aweme/v1/web/aweme/detail/"
REFERER = "https://www.douyin.com/"
_CHALLENGE_TOKENS = ("login", "captcha", "checkpoint", "verify", "verification", "风控", "验证码")


def parse_aweme_detail(
    payload: dict[str, Any],
    request: DouyinResolveRequest,
    *,
    normalized_url: str,
    candidate_id: str | None,
) -> DouyinPlaybackResult:
    detail = payload.get("aweme_detail")
    if not isinstance(detail, dict):
        raise DouyinError(DouyinErrorCode.AWEME_DETAIL_MISSING, "aweme_detail is missing.")
    aweme_id = str(detail.get("aweme_id") or "")
    if candidate_id and aweme_id and aweme_id != candidate_id:
        raise DouyinError(
            DouyinErrorCode.AWEME_DETAIL_MISSING,
            f"aweme_id mismatch: expected {candidate_id}, got {aweme_id}.",
        )
    video = detail.get("video")
    if not isinstance(video, dict):
        raise DouyinError(DouyinErrorCode.PLAYBACK_URL_NOT_FOUND, "Video detail is missing.")
    candidates: list[tuple[int, dict[str, Any]]] = []
    for item in video.get("bit_rate") or ():
        if not isinstance(item, dict):
            continue
        urls = (item.get("play_addr") or {}).get("url_list") or []
        if urls and isinstance(urls[0], str):
            candidates.append((int(item.get("bit_rate") or 0), item))
    if not candidates:
        play_addr = video.get("play_addr") or {}
        urls = play_addr.get("url_list") or []
        if urls and isinstance(urls[0], str):
            candidates.append((0, play_addr))
    if not candidates:
        raise DouyinError(DouyinErrorCode.PLAYBACK_URL_NOT_FOUND, "No play_addr was found.")
    bit_rate, selected = max(candidates, key=lambda item: item[0])
    play_addr = selected.get("play_addr", selected)
    url = (play_addr.get("url_list") or [None])[0]
    if not isinstance(url, str) or not url:
        raise DouyinError(DouyinErrorCode.PLAYBACK_URL_NOT_FOUND, "Selected play_addr is empty.")
    author = detail.get("author") or {}
    source_title, source_description = extract_aweme_source_text(detail)
    return DouyinPlaybackResult(
        original_url=request.source_url,
        normalized_url=normalized_url,
        douyin_video_id=aweme_id or candidate_id or "unknown",
        playback_url=url,
        referer=REFERER,
        title=source_title,
        source_title=source_title,
        source_description=source_description,
        author=str(author.get("nickname") or ""),
        duration_seconds=(float(video["duration"]) / 1000 if video.get("duration") else None),
        width=_int_or_none(video.get("width")),
        height=_int_or_none(video.get("height")),
        bit_rate=bit_rate,
        metadata={"aweme_id": aweme_id or candidate_id},
    )


class PlaywrightDouyinResolver:
    """Resolve one video using a bounded, optionally persistent browser context."""

    def resolve(self, request: DouyinResolveRequest) -> DouyinPlaybackResult:
        normalized = normalize_douyin_url(request.source_url)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise DouyinError(
                DouyinErrorCode.BROWSER_LAUNCH_FAILED,
                "Playwright is not installed. Install the browser optional extra.",
            ) from exc

        failures: list[dict[str, str]] = []
        try:
            with sync_playwright() as playwright:
                context, browser = _open_context(playwright, request)
                try:
                    for candidate_id, page_url in _candidate_page_urls(normalized):
                        try:
                            return _resolve_one_candidate(
                                context,
                                request,
                                candidate_id=candidate_id,
                                page_url=page_url,
                            )
                        except DouyinError as exc:
                            if _is_challenge_error(exc.message, exc.code):
                                raise
                            failures.append(_candidate_failure(candidate_id, exc))
                    raise _all_candidates_failed(failures)
                finally:
                    _close_quietly(context)
                    if browser is not None:
                        _close_quietly(browser)
        except DouyinError:
            raise
        except Exception as exc:
            message = _sanitize_error_text(str(exc))
            code = (
                DouyinErrorCode.LOGIN_REQUIRED
                if _is_challenge_error(message)
                else DouyinErrorCode.PAGE_LOAD_FAILED
            )
            raise DouyinError(code, f"Douyin page load failed: {message}", retryable=True) from exc


def _open_context(playwright, request: DouyinResolveRequest):
    context_args = {"headless": not request.headful}
    if request.browser_profile_dir:
        context = playwright.chromium.launch_persistent_context(
            str(request.browser_profile_dir), **context_args
        )
        return context, None
    browser = playwright.chromium.launch(headless=not request.headful)
    return browser.new_context(), browser


def _candidate_page_urls(normalized) -> list[tuple[str | None, str]]:
    if normalized.candidate_ids:
        return [
            (candidate_id, f"https://www.douyin.com/video/{candidate_id}")
            for candidate_id in normalized.candidate_ids
        ]
    return [(None, normalized.normalized_url)]


def _resolve_one_candidate(
    context,
    request: DouyinResolveRequest,
    *,
    candidate_id: str | None,
    page_url: str,
) -> DouyinPlaybackResult:
    page = context.new_page()
    captured: list[dict[str, Any]] = []

    def on_response(response) -> None:
        url = getattr(response, "url", "") or ""
        if DETAIL_PATH not in url:
            return
        try:
            payload = response.json()
        except Exception:
            return
        if isinstance(payload, dict):
            captured.append(payload)

    try:
        page.on("response", on_response)
        try:
            page.goto(page_url, wait_until="domcontentloaded", timeout=request.timeout_ms)
            page.wait_for_timeout(min(request.timeout_ms, 5_000))
        except DouyinError:
            raise
        except Exception as exc:
            message = _sanitize_error_text(str(exc))
            code = (
                DouyinErrorCode.LOGIN_REQUIRED
                if _is_challenge_error(message)
                else DouyinErrorCode.PAGE_LOAD_FAILED
            )
            raise DouyinError(code, f"Douyin page load failed: {message}", retryable=True) from exc
        if not captured:
            raise DouyinError(
                DouyinErrorCode.DETAIL_RESPONSE_NOT_FOUND,
                "Douyin aweme detail response was not observed before timeout.",
                retryable=True,
            )
        last_error: DouyinError | None = None
        for payload in captured:
            try:
                return parse_aweme_detail(
                    payload,
                    request,
                    normalized_url=page_url,
                    candidate_id=candidate_id,
                )
            except DouyinError as exc:
                last_error = exc
        raise last_error or DouyinError(
            DouyinErrorCode.PLAYBACK_URL_NOT_FOUND,
            "No valid playback found.",
        )
    finally:
        _detach_and_close_page(page, on_response)


def _detach_and_close_page(page, handler) -> None:
    try:
        if hasattr(page, "remove_listener"):
            page.remove_listener("response", handler)
    except Exception:
        pass
    _close_quietly(page)


def _close_quietly(target) -> None:
    close = getattr(target, "close", None)
    if close is None:
        return
    try:
        close()
    except Exception:
        pass


def _is_challenge_error(message: str, code: DouyinErrorCode | None = None) -> bool:
    if code == DouyinErrorCode.LOGIN_REQUIRED:
        return True
    lowered = message.lower()
    for token in _CHALLENGE_TOKENS:
        if token.isascii():
            if token in lowered:
                return True
        elif token in message:
            return True
    return False


def _sanitize_error_text(text: str) -> str:
    return re.sub(r"https?://\S+", "[REDACTED_URL]", text)


def _candidate_failure(candidate_id: str | None, exc: DouyinError) -> dict[str, str]:
    return {
        "candidate_id": candidate_id or "unknown",
        "code": str(exc.code),
        "reason": _sanitize_error_text(exc.message),
    }


def _all_candidates_failed(failures: list[dict[str, str]]) -> DouyinError:
    if not failures:
        return DouyinError(
            DouyinErrorCode.PLAYBACK_URL_NOT_FOUND,
            "All Douyin video candidates failed.",
        )
    details = "; ".join(f"{item['candidate_id']}: {item['reason']}" for item in failures)
    try:
        code = DouyinErrorCode(failures[-1]["code"])
    except ValueError:
        code = DouyinErrorCode.PLAYBACK_URL_NOT_FOUND
    retryable = any(
        item["code"] in {DouyinErrorCode.PAGE_LOAD_FAILED, DouyinErrorCode.DETAIL_RESPONSE_NOT_FOUND}
        for item in failures
    )
    return DouyinError(
        code,
        f"All Douyin video candidates failed. {details}",
        retryable=retryable,
        candidate_failures=tuple(failures),
    )


def _int_or_none(value: object) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


__all__ = ["DETAIL_PATH", "PlaywrightDouyinResolver", "parse_aweme_detail"]
