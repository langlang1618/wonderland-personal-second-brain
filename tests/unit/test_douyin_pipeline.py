from pathlib import Path

import playwright.sync_api as playwright_sync_api

from ai_knowledge_pipeline.modules.douyin import (
    DouyinError,
    DouyinErrorCode,
    DouyinPlaybackResult,
    DouyinResolveRequest,
    PlaywrightDouyinResolver,
    normalize_douyin_url,
    parse_aweme_detail,
)
from scripts.run_douyin_pipeline import _fetch_result
from scripts import run_douyin_pipeline as douyin_runner


DETAIL_URL = "https://www.douyin.com/aweme/v1/web/aweme/detail/?aweme_id=mock"


def test_normalize_user_url_prefers_modal_id_before_vid() -> None:
    result = normalize_douyin_url(
        "https://www.douyin.com/user/u?modal_id=222&vid=111"
    )
    assert result.candidate_ids == ("222", "111")
    assert result.normalized_url.endswith("/video/222")
    assert result.modal_id == "222"
    assert result.vid == "111"


def test_normalize_user_url_uses_vid_when_only_vid_present() -> None:
    result = normalize_douyin_url("https://www.douyin.com/user/u?vid=111")
    assert result.candidate_ids == ("111",)
    assert result.normalized_url.endswith("/video/111")
    assert result.vid == "111"
    assert result.modal_id is None


def test_normalize_user_url_uses_modal_id_when_only_modal_id_present() -> None:
    result = normalize_douyin_url("https://www.douyin.com/user/u?modal_id=222")
    assert result.candidate_ids == ("222",)
    assert result.normalized_url.endswith("/video/222")
    assert result.modal_id == "222"
    assert result.vid is None


def test_normalize_video_path() -> None:
    result = normalize_douyin_url("https://www.douyin.com/video/7710212681499708698")
    assert result.candidate_ids == ("7710212681499708698",)
    assert result.normalized_url.endswith("/video/7710212681499708698")


def test_normalize_video_path_keeps_path_id_when_query_conflicts() -> None:
    result = normalize_douyin_url(
        "https://www.douyin.com/video/333?modal_id=222&vid=111"
    )
    assert result.candidate_ids == ("333",)
    assert result.normalized_url.endswith("/video/333")
    assert result.modal_id == "222"
    assert result.vid == "111"


def test_normalize_short_link_without_network() -> None:
    result = normalize_douyin_url("https://v.douyin.com/abc123/")
    assert result.normalized_url == "https://v.douyin.com/abc123/"
    assert result.candidate_ids == ()


def test_parse_aweme_detail_selects_highest_bit_rate() -> None:
    request = type("Request", (), {"source_url": "https://www.douyin.com/video/1"})()
    payload = {
        "aweme_detail": {
            "aweme_id": "1",
            "desc": "Demo",
            "author": {"nickname": "Author"},
            "video": {
                "duration": 2000,
                "width": 1920,
                "height": 1080,
                "bit_rate": [
                    {"bit_rate": 100, "play_addr": {"url_list": ["low.mp4"]}},
                    {"bit_rate": 900, "play_addr": {"url_list": ["high.mp4"]}},
                ],
            },
        }
    }
    result = parse_aweme_detail(payload, request, normalized_url=request.source_url, candidate_id="1")
    assert result.playback_url == "high.mp4"
    assert result.bit_rate == 900
    assert result.author == "Author"


def test_parse_aweme_detail_requires_playback_url() -> None:
    request = type("Request", (), {"source_url": "https://www.douyin.com/video/1"})()
    payload = {"aweme_detail": {"aweme_id": "1", "video": {}}}
    try:
        parse_aweme_detail(payload, request, normalized_url=request.source_url, candidate_id="1")
    except Exception as exc:
        assert exc.code.value == "PLAYBACK_URL_NOT_FOUND"
    else:
        raise AssertionError("expected playback error")


def test_manifest_records_user_managed_raw_video(tmp_path: Path) -> None:
    playback = DouyinPlaybackResult(
        original_url="https://www.douyin.com/video/1",
        normalized_url="https://www.douyin.com/video/1",
        douyin_video_id="1",
        playback_url="https://media.invalid/video.mp4",
        referer="https://www.douyin.com/",
        title="Demo",
    )
    path = tmp_path / "raw_video" / "course.mp4"
    path.parent.mkdir()
    path.write_bytes(b"mp4")
    result = _fetch_result(playback, "Demo", path, tmp_path)
    assert result.raw_video_path == path
    manifest = result.manifest_path.read_text(encoding="utf-8")
    assert '"retention_policy": "user_managed"' in manifest
    assert '"keep_original": true' in manifest


def test_douyin_pipeline_hands_local_video_to_existing_runner(tmp_path, monkeypatch) -> None:
    calls = []

    class Resolver:
        def resolve(self, request):
            return DouyinPlaybackResult(
                original_url=request.source_url,
                normalized_url="https://www.douyin.com/video/1",
                douyin_video_id="1",
                playback_url="https://media.invalid/video.mp4",
                referer="https://www.douyin.com/",
                title="Demo",
            )

    def downloader(playback, destination):
        destination.parent.mkdir(parents=True)
        destination.write_bytes(b"mp4")
        return destination

    def fake_full_pipeline(request):
        calls.append(request)
        return type("Result", (), {"obsidian_note_path": tmp_path / "vault" / "Demo.md"})()

    monkeypatch.setattr(douyin_runner, "run_full_course_pipeline", fake_full_pipeline)
    result = douyin_runner.run_douyin_pipeline(
        "https://www.douyin.com/video/1",
        vault=tmp_path / "vault",
        output_dir=tmp_path / "douyin",
        resolver=Resolver(),
        downloader=downloader,
    )

    assert result.fetch.raw_video_path.exists()
    assert result.fetch.raw_video_path.parent.name == "raw_video"
    assert result.obsidian_note_path == tmp_path / "vault" / "Demo.md"
    assert calls[0].source_type.value == "local-video"
    assert calls[0].source == str(result.fetch.raw_video_path)
    assert calls[0].cleanup == "raw,chunks"


def _aweme_payload(aweme_id: str, playback_url: str = "ok.mp4") -> dict:
    return {
        "aweme_detail": {
            "aweme_id": aweme_id,
            "desc": f"Video {aweme_id}",
            "author": {"nickname": "Author"},
            "video": {
                "duration": 2000,
                "width": 1920,
                "height": 1080,
                "bit_rate": [
                    {"bit_rate": 900, "play_addr": {"url_list": [playback_url]}},
                ],
            },
        }
    }


class FakeResponse:
    def __init__(self, url: str, payload, json_error: bool = False):
        self.url = url
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("invalid json")
        return self._payload


class FakePage:
    def __init__(self, behaviors: dict, recorder: dict):
        self._behaviors = behaviors
        self._recorder = recorder
        self.listeners: list[tuple[str, object]] = []
        self.goto_calls: list[str] = []
        self.closed = False

    def on(self, event, callback) -> None:
        self.listeners.append((event, callback))

    def remove_listener(self, event, callback) -> None:
        self.listeners = [item for item in self.listeners if item != (event, callback)]

    def goto(self, url, **kwargs) -> None:
        if self.closed:
            raise RuntimeError("Target page, context or browser has been closed")
        self.goto_calls.append(url)
        self._recorder["gotos"].append(url)
        previous_closed = all(page.closed for page in self._recorder["pages"] if page is not self)
        self._recorder["closed_before_goto"].append(previous_closed)
        behavior = self._behavior_for(url)
        kind = behavior.get("kind", "ok")
        if kind == "page_fail":
            raise RuntimeError(behavior.get("message", "Navigation timeout"))
        if kind == "login":
            raise RuntimeError(behavior.get("message", "Login required"))
        if kind == "risk":
            raise RuntimeError(behavior.get("message", "触发风控"))
        if kind == "no_detail":
            return
        payload = behavior.get("payload")
        response = FakeResponse(behavior.get("response_url", DETAIL_URL), payload)
        for event, callback in list(self.listeners):
            if event == "response":
                callback(response)

    def wait_for_timeout(self, ms) -> None:
        self._recorder.setdefault("waits", []).append(ms)

    def close(self) -> None:
        self.closed = True
        self.listeners.clear()

    def _behavior_for(self, url: str) -> dict:
        video_id = url.rstrip("/").rsplit("/", 1)[-1].split("?", 1)[0]
        if video_id in self._behaviors:
            return self._behaviors[video_id]
        return self._behaviors.get("*", {"kind": "no_detail"})


class FakeContext:
    def __init__(self, recorder: dict, behaviors: dict):
        self._recorder = recorder
        self._behaviors = behaviors
        self.closed = False

    def new_page(self):
        page = FakePage(self._behaviors, self._recorder)
        self._recorder["pages"].append(page)
        return page

    def close(self) -> None:
        self.closed = True
        self._recorder["context_closed"] = True
        for page in self._recorder["pages"]:
            if not page.closed:
                page.close()


class FakeBrowser:
    def __init__(self, context: FakeContext, recorder: dict):
        self._context = context
        self._recorder = recorder
        self.closed = False

    def new_context(self):
        return self._context

    def close(self) -> None:
        self.closed = True
        self._recorder["browser_closed"] = True


class FakePlaywright:
    def __init__(self, context: FakeContext, recorder: dict):
        self._context = context
        self._recorder = recorder
        self.chromium = self

    def launch(self, **kwargs):
        return FakeBrowser(self._context, self._recorder)

    def launch_persistent_context(self, *args, **kwargs):
        return self._context

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _install_fake_playwright(monkeypatch, behaviors: dict) -> dict:
    recorder = {
        "gotos": [],
        "pages": [],
        "closed_before_goto": [],
        "context_closed": False,
        "browser_closed": False,
    }
    context = FakeContext(recorder, behaviors)

    def sync_playwright():
        return FakePlaywright(context, recorder)

    monkeypatch.setattr(playwright_sync_api, "sync_playwright", sync_playwright)
    return recorder


def _user_request() -> DouyinResolveRequest:
    return DouyinResolveRequest(
        source_url="https://www.douyin.com/user/u?modal_id=222&vid=111"
    )


def test_resolver_falls_back_when_first_aweme_id_mismatches(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "ok", "payload": _aweme_payload("111")},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    result = PlaywrightDouyinResolver().resolve(_user_request())
    assert result.douyin_video_id == "111"
    assert recorder["gotos"] == [
        "https://www.douyin.com/video/222",
        "https://www.douyin.com/video/111",
    ]
    assert recorder["closed_before_goto"][1] is True
    assert all(page.closed for page in recorder["pages"])
    assert recorder["context_closed"] is True


def test_resolver_falls_back_when_first_candidate_has_no_detail(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "no_detail"},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    result = PlaywrightDouyinResolver().resolve(_user_request())
    assert result.douyin_video_id == "111"
    assert recorder["gotos"] == [
        "https://www.douyin.com/video/222",
        "https://www.douyin.com/video/111",
    ]


def test_resolver_falls_back_when_first_page_fails(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "page_fail", "message": "Navigation timeout"},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    result = PlaywrightDouyinResolver().resolve(_user_request())
    assert result.douyin_video_id == "111"
    assert recorder["gotos"] == [
        "https://www.douyin.com/video/222",
        "https://www.douyin.com/video/111",
    ]


def test_resolver_falls_back_when_first_aweme_detail_empty(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "ok", "payload": {"aweme_detail": None}},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    result = PlaywrightDouyinResolver().resolve(_user_request())
    assert result.douyin_video_id == "111"
    assert recorder["gotos"][-1] == "https://www.douyin.com/video/111"


def test_resolver_falls_back_when_first_has_no_playback_url(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "ok", "payload": {"aweme_detail": {"aweme_id": "222", "video": {}}}},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    result = PlaywrightDouyinResolver().resolve(_user_request())
    assert result.douyin_video_id == "111"
    assert recorder["gotos"] == [
        "https://www.douyin.com/video/222",
        "https://www.douyin.com/video/111",
    ]


def test_all_candidates_fail_with_structured_error_and_skip_downstream(tmp_path, monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {
                "kind": "page_fail",
                "message": "timeout https://www.douyin.com/aweme/v1/play/?sign=secret123",
            },
            "111": {"kind": "no_detail"},
        },
    )
    download_calls = []
    pipeline_calls = []

    def downloader(*args, **kwargs):
        download_calls.append((args, kwargs))
        raise AssertionError("downloader must not run")

    def fake_full_pipeline(*args, **kwargs):
        pipeline_calls.append((args, kwargs))
        raise AssertionError("Whisper/Obsidian pipeline must not run")

    monkeypatch.setattr(douyin_runner, "run_full_course_pipeline", fake_full_pipeline)
    try:
        douyin_runner.run_douyin_pipeline(
            "https://www.douyin.com/user/u?modal_id=222&vid=111",
            vault=tmp_path / "vault",
            output_dir=tmp_path / "douyin",
            resolver=PlaywrightDouyinResolver(),
            downloader=downloader,
        )
    except DouyinError as exc:
        assert "All Douyin video candidates failed" in exc.message
        assert exc.candidate_failures
        codes = {item["candidate_id"]: item["code"] for item in exc.candidate_failures}
        assert codes["222"] == DouyinErrorCode.PAGE_LOAD_FAILED
        assert codes["111"] == DouyinErrorCode.DETAIL_RESPONSE_NOT_FOUND
        assert "secret123" not in exc.message
        assert "https://" not in exc.message
        for item in exc.candidate_failures:
            assert "secret123" not in item["reason"]
            assert "https://" not in item["reason"]
    else:
        raise AssertionError("expected structured candidate failure")

    assert download_calls == []
    assert pipeline_calls == []
    assert recorder["gotos"] == [
        "https://www.douyin.com/video/222",
        "https://www.douyin.com/video/111",
    ]
    assert recorder["context_closed"] is True


def test_video_path_url_opens_only_once_despite_conflicting_query(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "333": {"kind": "ok", "payload": _aweme_payload("333")},
            "222": {"kind": "ok", "payload": _aweme_payload("222")},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    result = PlaywrightDouyinResolver().resolve(
        DouyinResolveRequest(
            source_url="https://www.douyin.com/video/333?modal_id=222&vid=111"
        )
    )
    assert result.douyin_video_id == "333"
    assert recorder["gotos"] == ["https://www.douyin.com/video/333"]
    assert len(recorder["pages"]) == 1


def test_user_url_opens_modal_id_then_vid(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "no_detail"},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    PlaywrightDouyinResolver().resolve(_user_request())
    assert recorder["gotos"] == [
        "https://www.douyin.com/video/222",
        "https://www.douyin.com/video/111",
    ]


def test_login_challenge_stops_without_fallback(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "login", "message": "Login required"},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    try:
        PlaywrightDouyinResolver().resolve(_user_request())
    except DouyinError as exc:
        assert exc.code == DouyinErrorCode.LOGIN_REQUIRED
        assert exc.candidate_failures == ()
    else:
        raise AssertionError("expected login stop")
    assert recorder["gotos"] == ["https://www.douyin.com/video/222"]
    assert recorder["context_closed"] is True


def test_risk_control_stops_without_fallback(monkeypatch) -> None:
    recorder = _install_fake_playwright(
        monkeypatch,
        {
            "222": {"kind": "risk", "message": "触发风控"},
            "111": {"kind": "ok", "payload": _aweme_payload("111")},
        },
    )
    try:
        PlaywrightDouyinResolver().resolve(_user_request())
    except DouyinError as exc:
        assert exc.code == DouyinErrorCode.LOGIN_REQUIRED
        assert exc.candidate_failures == ()
    else:
        raise AssertionError("expected risk-control stop")
    assert recorder["gotos"] == ["https://www.douyin.com/video/222"]
