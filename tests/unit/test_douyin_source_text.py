from __future__ import annotations

import json
from pathlib import Path

from ai_knowledge_pipeline.modules.douyin import (
    DouyinPlaybackResult,
    DouyinResolveRequest,
    extract_aweme_source_text,
    inject_douyin_source_markdown,
    parse_aweme_detail,
    resolve_douyin_display_title,
    safe_fs_slug,
)
from ai_knowledge_pipeline.modules.douyin.source_text import SAFE_SLUG_MAX_BYTES
from scripts import run_douyin_pipeline as douyin_runner
from scripts.run_douyin_pipeline import _fetch_result


PLACEHOLDER_VIDEO_ID = "0000000000000000000"
PLACEHOLDER_PLAYBACK = "https://media.invalid/placeholder.mp4"
PLACEHOLDER_SOURCE = f"https://www.douyin.com/video/{PLACEHOLDER_VIDEO_ID}"


def _video_block() -> dict:
    return {
        "duration": 2000,
        "width": 1920,
        "height": 1080,
        "bit_rate": [{"bit_rate": 900, "play_addr": {"url_list": [PLACEHOLDER_PLAYBACK]}}],
    }


def _detail_payload(detail_extra: dict) -> dict:
    detail = {"aweme_id": PLACEHOLDER_VIDEO_ID, "video": _video_block()}
    detail.update(detail_extra)
    return {"aweme_detail": detail}


def _request():
    return DouyinResolveRequest(source_url=PLACEHOLDER_SOURCE)


def _playback(**overrides) -> DouyinPlaybackResult:
    payload = {
        "original_url": PLACEHOLDER_SOURCE,
        "normalized_url": PLACEHOLDER_SOURCE,
        "douyin_video_id": PLACEHOLDER_VIDEO_ID,
        "playback_url": PLACEHOLDER_PLAYBACK,
        "referer": "https://www.douyin.com/",
    }
    payload.update(overrides)
    return DouyinPlaybackResult(**payload)


def test_aweme_desc_extracted_as_source_description() -> None:
    result = parse_aweme_detail(
        _detail_payload({"desc": "第3集：示例发布文案"}),
        _request(),
        normalized_url=PLACEHOLDER_SOURCE,
        candidate_id=PLACEHOLDER_VIDEO_ID,
    )
    assert result.source_description == "第3集：示例发布文案"


def test_source_title_and_description_are_separated() -> None:
    detail = {
        "desc": "完整发布文案第一行\n第二行继续说明",
        "share_info": {"share_title": "独立分享标题"},
        "preview_title": "预览标题不应优先",
    }
    source_title, source_description = extract_aweme_source_text(detail)
    assert source_title == "独立分享标题"
    assert source_description == "完整发布文案第一行\n第二行继续说明"
    assert source_title != source_description


def test_source_description_preserves_newlines_and_special_characters() -> None:
    caption = "第一行 *星号* `#代码`\n第二行 /斜杠\\反斜线\n第三行 <tag> & \"引号\""
    result = parse_aweme_detail(
        _detail_payload({"desc": caption}),
        _request(),
        normalized_url=PLACEHOLDER_SOURCE,
        candidate_id=PLACEHOLDER_VIDEO_ID,
    )
    assert result.source_description == caption
    assert "\n" in result.source_description
    assert result.source_title == "第一行 *星号* `#代码`"


def test_missing_null_and_empty_desc_still_parse() -> None:
    request = _request()
    missing = parse_aweme_detail(
        _detail_payload({}),
        request,
        normalized_url=PLACEHOLDER_SOURCE,
        candidate_id=PLACEHOLDER_VIDEO_ID,
    )
    null_desc = parse_aweme_detail(
        _detail_payload({"desc": None}),
        request,
        normalized_url=PLACEHOLDER_SOURCE,
        candidate_id=PLACEHOLDER_VIDEO_ID,
    )
    empty = parse_aweme_detail(
        _detail_payload({"desc": ""}),
        request,
        normalized_url=PLACEHOLDER_SOURCE,
        candidate_id=PLACEHOLDER_VIDEO_ID,
    )
    assert missing.source_description == ""
    assert null_desc.source_description == ""
    assert empty.source_description == ""
    assert missing.source_title == ""
    assert empty.source_title == ""


def test_resolve_title_uses_source_title_when_user_title_missing() -> None:
    assert (
        resolve_douyin_display_title(None, "来源标题示例", PLACEHOLDER_VIDEO_ID)
        == "来源标题示例"
    )
    assert (
        resolve_douyin_display_title("   ", "来源标题示例", PLACEHOLDER_VIDEO_ID)
        == "来源标题示例"
    )


def test_resolve_title_falls_back_to_video_id_when_source_title_empty() -> None:
    assert resolve_douyin_display_title(None, "", PLACEHOLDER_VIDEO_ID) == (
        f"douyin-{PLACEHOLDER_VIDEO_ID}"
    )
    assert resolve_douyin_display_title("", "   ", PLACEHOLDER_VIDEO_ID) == (
        f"douyin-{PLACEHOLDER_VIDEO_ID}"
    )


def test_user_title_takes_priority_over_source_title() -> None:
    assert (
        resolve_douyin_display_title("用户指定标题", "来源标题示例", PLACEHOLDER_VIDEO_ID)
        == "用户指定标题"
    )


def test_safe_slug_does_not_rewrite_manifest_originals(tmp_path: Path) -> None:
    long_caption = ("第3集：全网最详细具身智能从0到1入门教程/" * 25) + "\n第二行 *特殊*"
    assert len(long_caption.encode("utf-8")) > 1236
    source_title, source_description = extract_aweme_source_text({"desc": long_caption})
    display_title = resolve_douyin_display_title(None, source_title, PLACEHOLDER_VIDEO_ID)
    slug = safe_fs_slug(display_title, fallback=f"douyin-{PLACEHOLDER_VIDEO_ID}")
    assert "/" not in slug
    assert "\\" not in slug
    assert len(slug.encode("utf-8")) <= SAFE_SLUG_MAX_BYTES
    course_dir = tmp_path / slug
    raw_video = course_dir / "raw_video" / "course.mp4"
    raw_video.parent.mkdir(parents=True)
    raw_video.write_bytes(b"mp4")
    playback = _playback(title=source_title, source_title=source_title, source_description=source_description)
    fetch = _fetch_result(playback, display_title, raw_video, course_dir)
    assert raw_video.exists()
    manifest = json.loads(fetch.manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_title"] == source_title
    assert manifest["source_description"] == long_caption
    assert manifest["title"] == display_title
    assert source_title != slug
    assert long_caption != slug


def test_manifest_includes_source_title_and_description(tmp_path: Path) -> None:
    playback = _playback(
        title="独立标题",
        source_title="独立标题",
        source_description="完整发布文案\n含换行",
    )
    path = tmp_path / "raw_video" / "course.mp4"
    path.parent.mkdir()
    path.write_bytes(b"mp4")
    fetch = _fetch_result(playback, "用户标题", path, tmp_path)
    manifest = json.loads(fetch.manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_platform"] == "douyin"
    assert manifest["source_title"] == "独立标题"
    assert manifest["source_description"] == "完整发布文案\n含换行"
    assert manifest["douyin_video_id"] == PLACEHOLDER_VIDEO_ID
    assert manifest["original_video_path"] == str(path)
    assert manifest["retention_policy"] == "user_managed"
    assert manifest["keep_original"] is True
    assert "playback_url" not in manifest
    assert "cookie" not in json.dumps(manifest).lower()
    assert "api_key" not in json.dumps(manifest).lower()


def test_markdown_injects_caption_block_with_original_text() -> None:
    caption = "第一行\n第二行 *星号* /斜杠"
    original = "\n".join(
        (
            "---",
            'title: "slug"',
            "---",
            "",
            "# slug",
            "",
            "## Transcript",
            "",
            "hello",
            "",
        )
    )
    updated = inject_douyin_source_markdown(
        original,
        display_title="完整笔记标题",
        source_title="来源标题",
        source_description=caption,
        douyin_video_id=PLACEHOLDER_VIDEO_ID,
    )
    assert "## 抖音发布文案" in updated
    assert caption in updated
    assert "- 平台：Douyin" in updated
    assert "- 视频标题：来源标题" in updated
    assert f"- 视频 ID：{PLACEHOLDER_VIDEO_ID}" in updated
    assert "## Transcript" in updated
    assert updated.index("## 来源信息") < updated.index("## 抖音发布文案")
    assert updated.index("## 抖音发布文案") < updated.index("## Transcript")
    assert 'title: "完整笔记标题"' in updated
    assert "# 完整笔记标题" in updated
    assert inject_douyin_source_markdown(
        updated,
        display_title="完整笔记标题",
        source_title="来源标题",
        source_description=caption,
        douyin_video_id=PLACEHOLDER_VIDEO_ID,
    ) == updated


def test_non_douyin_markdown_structure_is_unchanged() -> None:
    finance = "\n".join(
        (
            "---",
            'title: "课程A"',
            "---",
            "",
            "# AI整理部分",
            "",
            "## 课程A",
            "",
            "## Transcript",
            "",
            "body",
            "",
        )
    )
    direct = "\n".join(
        (
            "---",
            'title: "课程A"',
            "profile: AI / Tech",
            "---",
            "",
            "# 课程A",
            "",
            "## Transcript",
            "",
            "body",
            "",
        )
    )
    assert "## 来源信息" not in finance
    assert "## 抖音发布文案" not in finance
    assert "## 来源信息" not in direct
    assert "## 抖音发布文案" not in direct
    assert finance.splitlines()[4] == "# AI整理部分"
    assert direct.splitlines()[5] == "# 课程A"
    assert "## Transcript" in finance
    assert "## Transcript" in direct


def test_pipeline_title_fallback_and_markdown_injection(tmp_path, monkeypatch) -> None:
    calls = []
    caption = "来源标题行\n完整发布文案第二行"

    class Resolver:
        def resolve(self, request):
            return _playback(
                original_url=request.source_url,
                title="来源标题行",
                source_title="来源标题行",
                source_description=caption,
            )

    def downloader(playback, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"mp4")
        return destination

    def fake_full_pipeline(request):
        calls.append(request)
        course_dir = tmp_path / "media"
        course_dir.mkdir(exist_ok=True)
        md_path = course_dir / "note.md"
        vault_note = tmp_path / "vault" / "note.md"
        vault_note.parent.mkdir(exist_ok=True)
        body = "\n".join(("# " + request.title, "", "## Transcript", "", "text", ""))
        md_path.write_text(body, encoding="utf-8")
        vault_note.write_text(body, encoding="utf-8")
        return type(
            "Result",
            (),
            {"obsidian_note_path": vault_note, "course_dir": course_dir},
        )()

    monkeypatch.setattr(douyin_runner, "run_full_course_pipeline", fake_full_pipeline)
    result = douyin_runner.run_douyin_pipeline(
        PLACEHOLDER_SOURCE,
        vault=tmp_path / "vault",
        title=None,
        output_dir=tmp_path / "douyin",
        resolver=Resolver(),
        downloader=downloader,
    )
    assert result.fetch.title == "来源标题行"
    manifest = json.loads(result.fetch.manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_title"] == "来源标题行"
    assert manifest["source_description"] == caption
    vault_text = result.obsidian_note_path.read_text(encoding="utf-8")
    media_text = (tmp_path / "media" / "note.md").read_text(encoding="utf-8")
    for text in (vault_text, media_text):
        assert "## 来源信息" in text
        assert "## 抖音发布文案" in text
        assert caption in text
        assert text.count("## 来源信息") == 1
    assert calls[0].source_type.value == "local-video"


def test_pipeline_uses_user_title_and_id_fallback(tmp_path, monkeypatch) -> None:
    seen = []

    class EmptyResolver:
        def resolve(self, request):
            return _playback(title="", source_title="", source_description="")

    class TitledResolver:
        def resolve(self, request):
            return _playback(
                title="来源标题",
                source_title="来源标题",
                source_description="文案",
            )

    def downloader(playback, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"mp4")
        return destination

    def fake_full_pipeline(request):
        seen.append(request.title)
        note = tmp_path / "vault" / f"{request.title}.md"
        note.parent.mkdir(exist_ok=True)
        note.write_text(f"# {request.title}\n\n## Transcript\n\nbody\n", encoding="utf-8")
        return type("Result", (), {"obsidian_note_path": note, "course_dir": tmp_path})()

    monkeypatch.setattr(douyin_runner, "run_full_course_pipeline", fake_full_pipeline)
    empty = douyin_runner.run_douyin_pipeline(
        PLACEHOLDER_SOURCE,
        vault=tmp_path / "vault",
        title=None,
        output_dir=tmp_path / "douyin-empty",
        resolver=EmptyResolver(),
        downloader=downloader,
    )
    assert empty.fetch.title == f"douyin-{PLACEHOLDER_VIDEO_ID}"
    user = douyin_runner.run_douyin_pipeline(
        PLACEHOLDER_SOURCE,
        vault=tmp_path / "vault",
        title="用户指定标题",
        output_dir=tmp_path / "douyin-user",
        resolver=TitledResolver(),
        downloader=downloader,
    )
    assert user.fetch.title == "用户指定标题"
    assert seen[0] == f"douyin-{PLACEHOLDER_VIDEO_ID}"
    assert seen[1] == "用户指定标题"
