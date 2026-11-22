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
    planned_title = title or "douyin-video"
    course_dir = output_dir / _slugify(planned_title)
    raw_video_path = course_dir / "raw_video" / "course.mp4"
    if dry_run:
        print(f"Douyin dry-run: {source}")
        print(f"raw_video_path: {raw_video_path}")
        return None

    playback = resolver.resolve(
        DouyinResolveRequest(source_url=source, headful=headful)
    )
    final_title = title or playback.title or "douyin-video"
    course_dir = output_dir / _slugify(final_title)
    raw_video_path = course_dir / "raw_video" / "course.mp4"
    if skip_existing and raw_video_path.exists():
        fetch = _fetch_result(playback, final_title, raw_video_path, course_dir)
    else:
        downloaded = downloader(playback, raw_video_path)
        fetch = _fetch_result(playback, final_title, downloaded, course_dir)

    result = run_full_course_pipeline(
        FullCoursePipelineRequest(
            source=str(fetch.raw_video_path),
            source_type=FullCourseSourceType.LOCAL_VIDEO,
            title=final_title,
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
    return DouyinPipelineResult(fetch=fetch, obsidian_note_path=result.obsidian_note_path)


def _fetch_result(playback, title: str, path: Path, course_dir: Path) -> DouyinFetchResult:
    downloaded_at = datetime.now(timezone.utc).isoformat()
    manifest_path = course_dir / "manifest.json"
    payload = {
        "original_video_path": str(path),
        "source_url": playback.original_url,
        "normalized_url": playback.normalized_url,
        "douyin_video_id": playback.douyin_video_id,
        "title": title,
        "downloaded_at": downloaded_at,
        "retention_policy": "user_managed",
        "keep_original": True,
    }
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return DouyinFetchResult(
        source_url=playback.original_url,
        normalized_url=playback.normalized_url,
        douyin_video_id=playback.douyin_video_id,
        title=title,
        raw_video_path=path,
        manifest_path=manifest_path,
        downloaded_at=downloaded_at,
    )


def _slugify(value: str) -> str:
    return "-".join(value.strip().split()) or "douyin-video"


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
