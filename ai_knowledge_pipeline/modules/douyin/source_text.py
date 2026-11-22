"""Extract Douyin source title and caption, and apply safe filesystem names."""

from __future__ import annotations

import re
from typing import Any

SOURCE_PLATFORM = "douyin"
SAFE_SLUG_MAX_BYTES = 80
_SOURCE_SECTION_HEADING = "## 来源信息"
_CAPTION_SECTION_HEADING = "## 抖音发布文案"
_INDEPENDENT_TITLE_KEYS = ("preview_title", "item_title")


def extract_aweme_source_text(detail: dict[str, Any] | None) -> tuple[str, str]:
    """Return (source_title, source_description) from an aweme_detail object.

    source_description is the raw ``desc`` value with no strip, cleanup, or
    truncation. Missing or null desc becomes an empty string.

    source_title prefers an optional independent API title when present
    (``share_info.share_title``, ``preview_title``, or ``item_title``) if the
    value is a non-empty string. Those keys are not assumed to always exist.
    Otherwise source_title is derived as the first line of desc (not including
    the newline). This derivation never mutates source_description.
    """

    if not isinstance(detail, dict):
        return "", ""
    raw_desc = detail.get("desc")
    source_description = raw_desc if isinstance(raw_desc, str) else ""
    source_title = _independent_source_title(detail)
    if not source_title.strip():
        source_title = _source_title_from_description(source_description)
    return source_title, source_description


def resolve_douyin_display_title(
    user_title: str | None,
    source_title: str,
    douyin_video_id: str,
) -> str:
    """User title, then source_title, then douyin-{id}. Does not truncate."""

    if isinstance(user_title, str) and user_title.strip():
        return user_title.strip()
    if isinstance(source_title, str) and source_title.strip():
        return source_title
    video_id = douyin_video_id.strip() if isinstance(douyin_video_id, str) else ""
    return f"douyin-{video_id or 'video'}"


def safe_fs_slug(
    value: str,
    *,
    fallback: str = "douyin-video",
    max_bytes: int = SAFE_SLUG_MAX_BYTES,
) -> str:
    """Return a single path segment safe for macOS NAME_MAX constraints."""

    text = value if isinstance(value, str) else ""
    chars: list[str] = []
    for char in text:
        code = ord(char)
        if char in "/\\:" or code < 32 or code == 127:
            chars.append("-")
        elif char.isspace():
            chars.append("-")
        else:
            chars.append(char)
    slug = re.sub(r"-{2,}", "-", "".join(chars)).strip(".-")
    if slug in {"", ".", ".."}:
        slug = fallback
    slug = _truncate_utf8(slug, max_bytes).rstrip(".-")
    if slug in {"", ".", ".."}:
        slug = _truncate_utf8(fallback, max_bytes).rstrip(".-") or "douyin-video"
    return slug


def display_title_is_path_safe(display_title: str, *, max_bytes: int = SAFE_SLUG_MAX_BYTES) -> bool:
    """Whether the display title can be passed through unchanged as a path component."""

    if not isinstance(display_title, str) or not display_title.strip():
        return False
    if any(char in display_title for char in "/\\:") or any(ord(char) < 32 for char in display_title):
        return False
    return len(display_title.encode("utf-8")) <= max_bytes


def inject_douyin_source_markdown(
    markdown: str,
    *,
    display_title: str,
    source_title: str,
    source_description: str,
    douyin_video_id: str,
) -> str:
    """Update title fields and inject source sections without duplicating them."""

    text = markdown if isinstance(markdown, str) else ""
    text = _replace_frontmatter_title(text, display_title)
    text = _replace_primary_heading(text, display_title)
    if _SOURCE_SECTION_HEADING in text:
        return text
    block = _source_markdown_block(
        source_title=source_title,
        source_description=source_description,
        douyin_video_id=douyin_video_id,
    )
    marker = "## Transcript"
    index = text.find(marker)
    if index != -1:
        return text[:index] + block + "\n" + text[index:]
    return text.rstrip() + "\n\n" + block


def _independent_source_title(detail: dict[str, Any]) -> str:
    share = detail.get("share_info")
    candidates: list[Any] = []
    if isinstance(share, dict):
        candidates.append(share.get("share_title"))
    for key in _INDEPENDENT_TITLE_KEYS:
        candidates.append(detail.get(key))
    for value in candidates:
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _source_title_from_description(source_description: str) -> str:
    if not source_description:
        return ""
    first_line = source_description.split("\n", 1)[0]
    return first_line if first_line.strip() else ""


def _truncate_utf8(value: str, max_bytes: int) -> str:
    encoded = value.encode("utf-8")
    if len(encoded) <= max_bytes:
        return value
    clipped = encoded[:max_bytes]
    while clipped:
        try:
            return clipped.decode("utf-8")
        except UnicodeDecodeError:
            clipped = clipped[:-1]
    return ""


def _replace_frontmatter_title(markdown: str, display_title: str) -> str:
    if not markdown.startswith("---"):
        return markdown
    end = markdown.find("\n---", 3)
    if end == -1:
        return markdown
    header = markdown[3:end]
    replaced, count = re.subn(
        r"(?m)^title:\s*.*$",
        f"title: {_quote_yaml(display_title)}",
        header,
        count=1,
    )
    if count == 0:
        return markdown
    return "---" + replaced + markdown[end:]


def _replace_primary_heading(markdown: str, display_title: str) -> str:
    """Replace Direct Transcript H1, or the first ## heading after '# AI整理部分'."""

    direct = re.sub(
        r"(?m)^# (?!AI整理部分).+$",
        f"# {display_title}",
        markdown,
        count=1,
    )
    if direct != markdown:
        return direct
    return re.sub(
        r"(?m)^# AI整理部分\n\n## .+$",
        f"# AI整理部分\n\n## {display_title}",
        markdown,
        count=1,
    )


def _source_markdown_block(
    *,
    source_title: str,
    source_description: str,
    douyin_video_id: str,
) -> str:
    lines = [
        _SOURCE_SECTION_HEADING,
        "",
        "- 平台：Douyin",
        f"- 视频标题：{source_title}",
        f"- 视频 ID：{douyin_video_id}",
        "",
    ]
    if source_description:
        lines.extend((_CAPTION_SECTION_HEADING, "", source_description, ""))
    return "\n".join(lines)


def _quote_yaml(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


__all__ = [
    "SAFE_SLUG_MAX_BYTES",
    "SOURCE_PLATFORM",
    "display_title_is_path_safe",
    "extract_aweme_source_text",
    "inject_douyin_source_markdown",
    "resolve_douyin_display_title",
    "safe_fs_slug",
]
