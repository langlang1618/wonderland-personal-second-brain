"""Run one Douyin video through local transcription and Obsidian output."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from ai_knowledge_pipeline.modules.douyin import (
    DouyinError,
    DouyinFetchResult,
    DouyinPipelineResult,
    DouyinResolveRequest,
    PlaywrightDouyinResolver,
    download_playback,
)
from ai_knowledge_pipeline.modules.douyin.source_text import (
    SOURCE_PLATFORM,
    display_title_is_path_safe,
    inject_douyin_source_markdown,
    resolve_douyin_display_title,
    safe_fs_slug,
)
from ai_knowledge_pipeline.modules.cleaning import KnowledgeProfileName
from ai_knowledge_pipeline.modules.transcription import FasterWhisperModelSize
from scripts.run_full_course_pipeline import (
    FullCoursePipelineError,
    FullCoursePipelineRequest,
    FullCourseSourceType,
    run_full_course_pipeline,
)


def run_douyin_pipeline(
    source: str,
    *,
    vault: Path,
    title: str | None = None,
    output_dir: Path = Path("data/douyin"),
    profile: KnowledgeProfileName = KnowledgeProfileName.AI,
    model_size: FasterWhisperModelSize = FasterWhisperModelSize.SMALL,
    language: str = "zh",
    chunk_minutes: int = 30,
    skip_existing: bool = False,
    dry_run: bool = False,
    headful: bool = False,
    resolver=None,
    downloader=download_playback,
) -> DouyinPipelineResult | None:
    resolver = resolver or PlaywrightDouyinResolver()
    planned_slug = safe_fs_slug(title) if title and title.strip() else "douyin-video"
    course_dir = output_dir / planned_slug
    raw_video_path = course_dir / "raw_video" / "course.mp4"
    if dry_run:
        print(f"Douyin dry-run: {source}")
        print(f"raw_video_path: {raw_video_path}")
        return None

    playback = resolver.resolve(
        DouyinResolveRequest(source_url=source, headful=headful)
    )
    source_title = playback.source_title or playback.title or ""
    source_description = playback.source_description
    final_title = resolve_douyin_display_title(
        title,
        source_title,
        playback.douyin_video_id,
    )
    course_dir = output_dir / safe_fs_slug(final_title, fallback=f"douyin-{playback.douyin_video_id or 'video'}")
    raw_video_path = course_dir / "raw_video" / "course.mp4"
    if skip_existing and raw_video_path.exists():
        fetch = _fetch_result(playback, final_title, raw_video_path, course_dir)
    else:
        downloaded = downloader(playback, raw_video_path)
        fetch = _fetch_result(playback, final_title, downloaded, course_dir)

    pipeline_title = final_title if display_title_is_path_safe(final_title) else safe_fs_slug(final_title)
    result = run_full_course_pipeline(
        FullCoursePipelineRequest(
            source=str(fetch.raw_video_path),
            source_type=FullCourseSourceType.LOCAL_VIDEO,
            title=pipeline_title,
            vault_path=vault,
            output_dir=Path("data/media_ingestion"),
            profile=profile,
            model_size=model_size,
            language=language,
            chunk_minutes=chunk_minutes,
            skip_existing=skip_existing,
            cleanup="raw,chunks",
        )
    )
    note_path = _apply_douyin_note_metadata(
        result,
        display_title=final_title,
        source_title=source_title,
        source_description=source_description,
        douyin_video_id=playback.douyin_video_id,
    )
    print(f"note_title: {final_title}")
    return DouyinPipelineResult(fetch=fetch, obsidian_note_path=note_path)


def _fetch_result(playback, title: str, path: Path, course_dir: Path) -> DouyinFetchResult:
    downloaded_at = datetime.now(timezone.utc).isoformat()
    manifest_path = course_dir / "manifest.json"
    source_title = getattr(playback, "source_title", "") or getattr(playback, "title", "") or ""
    source_description = getattr(playback, "source_description", "") or ""
    payload = {
        "source_platform": SOURCE_PLATFORM,
        "source_title": source_title,
        "source_description": source_description,
        "douyin_video_id": playback.douyin_video_id,
        "original_video_path": str(path),
        "source_url": playback.original_url,
        "normalized_url": playback.normalized_url,
        "title": title,
        "downloaded_at": downloaded_at,
        "retention_policy": "user_managed",
        "keep_original": True,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return DouyinFetchResult(
        source_url=playback.original_url,
        normalized_url=playback.normalized_url,
        douyin_video_id=playback.douyin_video_id,
        title=title,
        raw_video_path=path,
        manifest_path=manifest_path,
        downloaded_at=downloaded_at,
        source_title=source_title,
        source_description=source_description,
        source_platform=SOURCE_PLATFORM,
    )


def _apply_douyin_note_metadata(result, *, display_title, source_title, source_description, douyin_video_id):
    note_path = getattr(result, "obsidian_note_path", None)
    candidates = []
    if note_path is not None:
        candidates.append(Path(note_path))
    course_dir = getattr(result, "course_dir", None)
    if course_dir is not None:
        candidates.extend(sorted(Path(course_dir).glob("*.md")))
        candidates.extend(sorted(Path(course_dir).rglob("*.md")))
    seen: set[Path] = set()
    for path in candidates:
        resolved = path if path.is_absolute() else path
        if resolved in seen or not resolved.exists() or resolved.suffix.lower() != ".md":
            continue
        seen.add(resolved)
        original = resolved.read_text(encoding="utf-8")
        updated = inject_douyin_source_markdown(
            original,
            display_title=display_title,
            source_title=source_title,
            source_description=source_description,
            douyin_video_id=douyin_video_id,
        )
        if updated != original:
            resolved.write_text(updated, encoding="utf-8")
    return note_path


def _slugify(value: str) -> str:
    return safe_fs_slug(value)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one Douyin video through local transcription and Obsidian.")
    parser.add_argument("--source", required=True)
    parser.add_argument("--vault", required=True)
    parser.add_argument("--title")
    parser.add_argument("--output-dir", default="data/douyin")
    parser.add_argument("--profile", choices=tuple(p.value for p in KnowledgeProfileName), default="ai")
    parser.add_argument("--model-size", choices=tuple(m.value for m in FasterWhisperModelSize), default="small")
    parser.add_argument("--language", default="zh")
    parser.add_argument("--chunk-minutes", type=int, default=30)
    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--headful", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = run_douyin_pipeline(
            args.source,
            vault=Path(args.vault),
            title=args.title,
            output_dir=Path(args.output_dir),
            profile=KnowledgeProfileName(args.profile),
            model_size=FasterWhisperModelSize(args.model_size),
            language=args.language,
            chunk_minutes=args.chunk_minutes,
            skip_existing=args.skip_existing,
            dry_run=args.dry_run,
            headful=args.headful,
        )
    except (DouyinError, FullCoursePipelineError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    if result is not None and result.obsidian_note_path is not None:
        print(f"obsidian_note_path: {result.obsidian_note_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
