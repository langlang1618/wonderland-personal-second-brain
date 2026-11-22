import asyncio
import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient

import app as wonderland


def test_wonderland_home_renders_product_page() -> None:
    client = TestClient(wonderland.app)

    response = client.get("/")

    assert response.status_code == 200
    assert "Wonderland" in response.text
    assert "Local AI Second Brain" in response.text
    assert "Create a knowledge note" in response.text
    assert "Turn courses, videos, audio and links into Obsidian knowledge notes." in response.text
    assert 'id="title"' in response.text
    assert "Give your note a clear title" in response.text
    assert "Knowledge Profile" in response.text
    assert '<option value="finance" selected>Finance</option>' in response.text
    assert "Metaphysics / Ziwei Bazi" in response.text
    assert "AI / Tech" in response.text
    assert "General" in response.text
    assert "Show Logs" in response.text
    assert "Recent Jobs" in response.text
    assert 'id="recent-jobs-list"' in response.text
    assert "Start Pipeline" not in response.text
    assert "Pipeline Status" not in response.text


def test_wonderland_create_job_uses_existing_full_runner_command(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")

    def fake_create_background_task(coro):
        coro.close()
        return None

    monkeypatch.setattr(wonderland, "_create_background_task", fake_create_background_task)
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={"source": "https://example.com/course.m3u8", "title": "课程A"},
    )

    assert response.status_code == 200
    payload = response.json()
    job = wonderland.JOBS[payload["job_id"]]
    assert job.status == "queued"
    assert job.profile_id == "finance"
    assert job.profile_display_name == "Finance"
    assert job.output_folder == "AI Knowledge Pipeline/finance"
    assert job.log_path == tmp_path / "jobs" / f"{job.job_id}.log"
    command = wonderland._build_command(job.source, job.title)
    assert command[1:] == [
        "scripts/run_full_course_pipeline.py",
        "--source",
        "https://example.com/course.m3u8",
        "--source-type",
        "auto",
        "--profile",
        "finance",
        "--tags",
        "finance,course,whisper-small,wonderland",
        "--model-size",
        "small",
        "--language",
        "zh",
        "--chunk-minutes",
        "30",
        "--cleanup",
        "raw,chunks",
        "--skip-existing",
        "--title",
        "课程A",
    ]


def test_wonderland_create_job_uses_selected_metaphysics_profile(
    monkeypatch,
    tmp_path,
) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")

    def fake_create_background_task(coro):
        coro.close()
        return None

    monkeypatch.setattr(wonderland, "_create_background_task", fake_create_background_task)
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={
            "source": "/tmp/course.ts",
            "title": "紫微课程",
            "profile_id": "metaphysics",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    job = wonderland.JOBS[payload["job_id"]]
    assert job.profile_id == "metaphysics"
    assert job.profile_display_name == "Metaphysics / Ziwei Bazi"
    assert job.prompt_profile == "ai"
    assert job.output_folder == "AI Knowledge Pipeline/metaphysics"
    command = wonderland._build_command(
        job.source,
        job.title,
        wonderland.PROFILE_REGISTRY.get(job.profile_id),
    )
    assert "--profile" in command
    assert command[command.index("--profile") + 1] == "ai"
    assert command[command.index("--tags") + 1] == (
        "metaphysics,ziwei,bazi,course,wonderland"
    )
    history = json.loads((tmp_path / "jobs" / "history.json").read_text(encoding="utf-8"))
    assert history[0]["profile_id"] == "metaphysics"
    assert history[0]["profile_display_name"] == "Metaphysics / Ziwei Bazi"
    assert history[0]["output_folder"] == "AI Knowledge Pipeline/metaphysics"


def test_wonderland_create_job_rejects_unknown_profile(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={"source": "/tmp/course.mp4", "title": "课程A", "profile_id": "unknown"},
    )

    assert response.status_code == 400
    assert "Unknown knowledge profile 'unknown'" in response.json()["detail"]


def test_wonderland_create_job_writes_history_json(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")

    def fake_create_background_task(coro):
        coro.close()
        return None

    monkeypatch.setattr(wonderland, "_create_background_task", fake_create_background_task)
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={"source": "/tmp/course.mp4", "title": "课程A"},
    )

    assert response.status_code == 200
    history_path = tmp_path / "jobs" / "history.json"
    history = json.loads(history_path.read_text(encoding="utf-8"))
    assert history[0]["job_id"] == response.json()["job_id"]
    assert history[0]["status"] == "queued"
    assert history[0]["source"] == "/tmp/course.mp4"
    assert history[0]["title"] == "课程A"
    assert history[0]["profile_id"] == "finance"
    assert history[0]["profile_display_name"] == "Finance"
    assert history[0]["output_folder"] == "AI Knowledge Pipeline/finance"
    assert history[0]["log_path"].endswith(".log")
    assert "pid" in history[0]


def test_wonderland_list_jobs_returns_history(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    log_path = tmp_path / "jobs" / "job-1.log"
    record = wonderland.JobRecord(
        job_id="job-1",
        source="/tmp/course.mp4",
        title="课程A",
        status="running",
        log_path=log_path,
        pid=123,
    )
    wonderland._persist_job(record)
    client = TestClient(wonderland.app)

    response = client.get("/api/jobs")

    assert response.status_code == 200
    assert response.json()[0]["job_id"] == "job-1"
    assert response.json()[0]["status"] == "running"
    assert response.json()[0]["pid"] == 123
    assert response.json()[0]["profile_display_name"] == "Finance"
    assert response.json()[0]["output_folder"] == "AI Knowledge Pipeline/finance"


def test_wonderland_running_job_can_be_restored_from_history(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    log_path = tmp_path / "jobs" / "job-1.log"
    log_path.parent.mkdir(parents=True)
    log_path.write_text("Creating\n", encoding="utf-8")
    wonderland._persist_job(
        wonderland.JobRecord(
            job_id="job-1",
            source="/tmp/course.mp4",
            title="课程A",
            status="running",
            log_path=log_path,
            pid=456,
        )
    )
    client = TestClient(wonderland.app)

    response = client.get("/api/jobs/job-1")
    log_response = client.get("/api/jobs/job-1/log")

    assert response.status_code == 200
    assert response.json()["status"] == "running"
    assert response.json()["pid"] == 456
    assert "Creating" in log_response.text


def test_wonderland_cancel_job_terminates_process_and_persists_cancelled(
    monkeypatch,
    tmp_path,
) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    log_path = tmp_path / "jobs" / "job-1.log"
    log_path.parent.mkdir(parents=True)

    class FakeProcess:
        pid = 789
        returncode = None

        def __init__(self) -> None:
            self.terminated = False
            self.killed = False

        def terminate(self) -> None:
            self.terminated = True
            self.returncode = -15

        def kill(self) -> None:
            self.killed = True
            self.returncode = -9

        async def wait(self) -> int:
            return self.returncode or 0

    process = FakeProcess()
    record = wonderland.JobRecord(
        job_id="job-1",
        source="/tmp/course.mp4",
        title="课程A",
        status="running",
        log_path=log_path,
        pid=process.pid,
        process=process,
    )
    wonderland.JOBS["job-1"] = record
    wonderland._persist_job(record)
    client = TestClient(wonderland.app)

    response = client.post("/api/jobs/job-1/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert process.terminated is True
    assert process.killed is False
    assert "Cancelled by user" in log_path.read_text(encoding="utf-8")
    history = json.loads((tmp_path / "jobs" / "history.json").read_text(encoding="utf-8"))
    assert history[0]["status"] == "cancelled"


def test_wonderland_create_job_rejects_empty_source() -> None:
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={"source": "   ", "title": "课程A"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Please enter a source link or local file path."


def test_wonderland_create_job_rejects_empty_title() -> None:
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={"source": "https://example.com/course.m3u8", "title": "   "},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Please enter a note title."


def test_wonderland_job_status_and_log_endpoints(tmp_path) -> None:
    wonderland.JOBS.clear()
    log_path = tmp_path / "job.log"
    log_path.write_text("Completed\nobsidian_note_path: /vault/course.md\n", encoding="utf-8")
    record = wonderland.JobRecord(
        job_id="job-1",
        source="/tmp/course.mp4",
        title="课程A",
        status="success",
        log_path=log_path,
        obsidian_note_path="/vault/course.md",
    )
    wonderland.JOBS["job-1"] = record
    client = TestClient(wonderland.app)

    status_response = client.get("/api/jobs/job-1")
    log_response = client.get("/api/jobs/job-1/log")

    assert status_response.status_code == 200
    assert status_response.json()["obsidian_note_path"] == "/vault/course.md"
    assert log_response.status_code == 200
    assert "Completed" in log_response.text


def test_wonderland_extracts_obsidian_note_path_from_output() -> None:
    text = "\n".join(
        [
            "Full course pipeline completed:",
            "obsidian_note_path: /Users/langlang/Vault/Course.md",
            "cleanup: raw,chunks",
        ]
    )

    assert wonderland._extract_obsidian_note_path(text) == "/Users/langlang/Vault/Course.md"


def test_wonderland_home_includes_source_type_selector() -> None:
    client = TestClient(wonderland.app)

    response = client.get("/")

    assert response.status_code == 200
    assert 'id="source-type"' in response.text
    assert '<option value="auto" selected>Auto</option>' in response.text
    assert '<option value="douyin">Douyin</option>' in response.text
    assert '<option value="standard">YouTube / m3u8 / Local</option>' in response.text
    assert 'id="source"' in response.text
    assert '<option value="finance" selected>Finance</option>' in response.text
    app_js = Path("static/app.js").read_text(encoding="utf-8")
    assert "source_type: sourceType" in app_js
    assert 'document.querySelector("#source-type")' in app_js


def _silence_background(monkeypatch) -> None:
    def fake_create_background_task(coro):
        coro.close()
        return None

    monkeypatch.setattr(wonderland, "_create_background_task", fake_create_background_task)


def test_wonderland_default_and_auto_use_unchanged_full_command(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    _silence_background(monkeypatch)
    client = TestClient(wonderland.app)

    omitted = client.post(
        "/api/jobs",
        json={"source": "https://example.com/course.m3u8", "title": "课程A"},
    )
    explicit = client.post(
        "/api/jobs",
        json={
            "source": "https://example.com/course.m3u8",
            "title": "课程A",
            "source_type": "auto",
        },
    )
    assert omitted.status_code == 200
    assert explicit.status_code == 200
    omitted_job = wonderland.JOBS[omitted.json()["job_id"]]
    explicit_job = wonderland.JOBS[explicit.json()["job_id"]]
    assert omitted_job.source_type == "auto"
    assert explicit_job.source_type == "auto"
    expected = wonderland._build_command("https://example.com/course.m3u8", "课程A")
    assert expected[1:] == [
        "scripts/run_full_course_pipeline.py",
        "--source",
        "https://example.com/course.m3u8",
        "--source-type",
        "auto",
        "--profile",
        "finance",
        "--tags",
        "finance,course,whisper-small,wonderland",
        "--model-size",
        "small",
        "--language",
        "zh",
        "--chunk-minutes",
        "30",
        "--cleanup",
        "raw,chunks",
        "--skip-existing",
        "--title",
        "课程A",
    ]
    assert wonderland._build_command(omitted_job.source, omitted_job.title) == expected
    assert (
        wonderland._build_command(
            explicit_job.source,
            explicit_job.title,
            source_type="auto",
        )
        == expected
    )


def test_wonderland_standard_source_type_uses_full_runner_command(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    _silence_background(monkeypatch)
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={
            "source": "/tmp/course.mp4",
            "title": "本地课",
            "source_type": "standard",
        },
    )
    assert response.status_code == 200
    job = wonderland.JOBS[response.json()["job_id"]]
    assert job.source_type == "standard"
    command = wonderland._build_command(job.source, job.title, source_type=job.source_type)
    assert command[1] == "scripts/run_full_course_pipeline.py"
    assert "scripts/run_douyin_pipeline.py" not in command
    assert command[1:] == wonderland._build_command(job.source, job.title)[1:]


def test_wonderland_douyin_source_type_uses_douyin_defaults(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    vault = tmp_path / "vault"
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(vault))
    _silence_background(monkeypatch)
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={
            "source": "https://www.douyin.com/video/123",
            "title": "抖音测试",
            "source_type": "douyin",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    job = wonderland.JOBS[payload["job_id"]]
    assert job.source_type == "douyin"
    assert job.profile_id == "ai"
    assert payload["source_type"] == "douyin"
    command = wonderland._build_command(
        job.source,
        job.title,
        wonderland.PROFILE_REGISTRY.get(job.profile_id),
        source_type=job.source_type,
    )
    assert command[1:] == [
        "scripts/run_douyin_pipeline.py",
        "--source",
        "https://www.douyin.com/video/123",
        "--vault",
        str(vault),
        "--profile",
        "ai",
        "--model-size",
        "small",
        "--language",
        "zh",
        "--chunk-minutes",
        "30",
        "--title",
        "抖音测试",
    ]
    assert "scripts/run_full_course_pipeline.py" not in command
    assert "--cleanup" not in command
    assert "--skip-existing" not in command
    assert "--headful" not in command
    assert "--tags" not in command
    history = json.loads((tmp_path / "jobs" / "history.json").read_text(encoding="utf-8"))
    assert history[0]["source_type"] == "douyin"


def test_wonderland_rejects_invalid_source_type_without_creating_job(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    created = []

    def fake_create_background_task(coro):
        created.append(True)
        coro.close()
        return None

    monkeypatch.setattr(wonderland, "_create_background_task", fake_create_background_task)
    client = TestClient(wonderland.app)

    response = client.post(
        "/api/jobs",
        json={
            "source": "https://example.com/course.m3u8",
            "title": "课程A",
            "source_type": "tiktok",
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Unsupported source type."
    assert wonderland.JOBS == {}
    assert created == []
    history_path = tmp_path / "jobs" / "history.json"
    assert not history_path.exists()


def test_wonderland_history_records_source_type_and_compat_old_records(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeyland_jobs = tmp_path / "jobs"
    monkeypatch.setattr(wonderland, "JOBS_DIR", monkeyland_jobs)
    monkeyland_jobs.mkdir(parents=True)
    history_path = monkeyland_jobs / "history.json"
    history_path.write_text(
        json.dumps(
            [
                {
                    "job_id": "old-job",
                    "source": "/tmp/course.mp4",
                    "title": "旧任务",
                    "status": "success",
                    "log_path": str(monkeyland_jobs / "old-job.log"),
                    "created_at": "2026-01-01T00:00:00+00:00",
                    "updated_at": "2026-01-01T00:00:00+00:00",
                    "returncode": 0,
                    "obsidian_note_path": None,
                    "error": None,
                    "pid": None,
                    "profile_id": "finance",
                    "profile_display_name": "Finance",
                    "prompt_profile": "finance",
                    "output_folder": "AI Knowledge Pipeline/finance",
                }
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    client = TestClient(wonderland.app)
    response = client.get("/api/jobs")
    assert response.status_code == 200
    jobs = response.json()
    assert jobs[0]["job_id"] == "old-job"
    assert jobs[0]["source_type"] == "auto"


def test_wonderland_home_cache_busts_app_js() -> None:
    digest = hashlib.sha256(Path("static/app.js").read_bytes()).hexdigest()[:12]
    expected = f'src="/static/app.js?v={digest}"'
    response = TestClient(wonderland.app).get("/")
    assert expected in response.text
    assert response.text.count("/static/app.js") == 1
    app_js = Path("static/app.js").read_text(encoding="utf-8")
    assert 'document.querySelector("#source-type")' in app_js
    assert "source_type: sourceType" in app_js
    submit = app_js[app_js.find('addEventListener("submit"'):]
    assert 'document.querySelector("#source-type")' in submit


def test_wonderland_run_job_subprocess_uses_douyin_script(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    vault = tmp_path / "vault"
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(vault))
    captured = {}

    class FakeStdout:
        def __init__(self) -> None:
            self.sent = False

        async def readline(self):
            if self.sent:
                return b""
            self.sent = True
            return b"obsidian_note_path: /tmp/note.md\n"

    class FakeProc:
        def __init__(self) -> None:
            self.pid = 4321
            self.stdout = FakeStdout()
            self.returncode = 0

        async def wait(self) -> int:
            return 0

    async def fake_exec(*command, **kwargs):
        captured["command"] = list(command)
        return FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    record = wonderland.JobRecord(
        job_id="job-dy",
        source="https://www.douyin.com/video/123",
        title="抖音测试",
        source_type="douyin",
        log_path=tmp_path / "jobs" / "job-dy.log",
        profile_id="ai",
        profile_display_name="AI / Tech",
        prompt_profile="ai",
        output_folder="AI Knowledge Pipeline/ai",
    )
    asyncio.run(wonderland._run_job(record))
    command = captured["command"]
    assert command[1] == "scripts/run_douyin_pipeline.py"
    assert "scripts/run_full_course_pipeline.py" not in command
    assert "--source-type" not in command
    assert command[command.index("--profile") + 1] == "ai"
    assert command[command.index("--model-size") + 1] == "small"
    assert command[command.index("--language") + 1] == "zh"
    assert command[command.index("--vault") + 1] == str(vault)
    log_text = record.log_path.read_text(encoding="utf-8")
    assert "[INFO] received source_type: douyin" in log_text
    assert "[INFO] script: scripts/run_douyin_pipeline.py" in log_text
    assert record.source_type == "douyin"


def test_wonderland_run_job_subprocess_uses_full_script_for_auto(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    captured = {}

    class FakeStdout:
        def __init__(self) -> None:
            self.sent = False

        async def readline(self):
            if self.sent:
                return b""
            self.sent = True
            return b"obsidian_note_path: /tmp/note.md\n"

    class FakeProc:
        def __init__(self) -> None:
            self.pid = 4322
            self.stdout = FakeStdout()
            self.returncode = 0

        async def wait(self) -> int:
            return 0

    async def fake_exec(*command, **kwargs):
        captured["command"] = list(command)
        return FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    record = wonderland.JobRecord(
        job_id="job-auto",
        source="https://example.com/course.m3u8",
        title="课程A",
        source_type="auto",
        log_path=tmp_path / "jobs" / "job-auto.log",
        profile_id="finance",
        profile_display_name="Finance",
        prompt_profile="finance",
        output_folder="AI Knowledge Pipeline/finance",
    )
    asyncio.run(wonderland._run_job(record))
    command = captured["command"]
    assert command[1] == "scripts/run_full_course_pipeline.py"
    assert "scripts/run_douyin_pipeline.py" not in command
    assert command[command.index("--source-type") + 1] == "auto"
    log_text = record.log_path.read_text(encoding="utf-8")
    assert "[INFO] received source_type: auto" in log_text
    assert "[INFO] script: scripts/run_full_course_pipeline.py" in log_text

def test_wonderland_douyin_allows_empty_title(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    vault = tmp_path / "vault"
    vault.mkdir()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setenv("OBSIDIAN_VAULT_PATH", str(vault))
    _silence_background(monkeypatch)
    client = TestClient(wonderland.app)

    omitted = client.post(
        "/api/jobs",
        json={
            "source": "https://www.douyin.com/video/123",
            "source_type": "douyin",
        },
    )
    blank = client.post(
        "/api/jobs",
        json={
            "source": "https://www.douyin.com/video/456",
            "title": "",
            "source_type": "douyin",
        },
    )
    assert omitted.status_code == 200
    assert blank.status_code == 200
    omitted_job = wonderland.JOBS[omitted.json()["job_id"]]
    blank_job = wonderland.JOBS[blank.json()["job_id"]]
    omitted_command = wonderland._build_command(
        omitted_job.source,
        omitted_job.title,
        wonderland.PROFILE_REGISTRY.get(omitted_job.profile_id),
        source_type=omitted_job.source_type,
    )
    blank_command = wonderland._build_command(
        blank_job.source,
        blank_job.title,
        wonderland.PROFILE_REGISTRY.get(blank_job.profile_id),
        source_type=blank_job.source_type,
    )
    assert omitted_command[1] == "scripts/run_douyin_pipeline.py"
    assert blank_command[1] == "scripts/run_douyin_pipeline.py"
    assert "scripts/run_full_course_pipeline.py" not in omitted_command
    assert "--title" not in omitted_command
    assert "--title" not in blank_command


def test_wonderland_auto_and_standard_still_require_title(monkeypatch, tmp_path) -> None:
    wonderland.JOBS.clear()
    monkeypatch.setattr(wonderland, "JOBS_DIR", tmp_path / "jobs")
    _silence_background(monkeypatch)
    client = TestClient(wonderland.app)

    auto_blank = client.post(
        "/api/jobs",
        json={"source": "https://example.com/course.m3u8", "title": "", "source_type": "auto"},
    )
    auto_missing = client.post(
        "/api/jobs",
        json={"source": "https://example.com/course.m3u8", "source_type": "auto"},
    )
    standard_blank = client.post(
        "/api/jobs",
        json={"source": "https://example.com/course.m3u8", "title": "   ", "source_type": "standard"},
    )
    assert auto_blank.status_code == 400
    assert auto_missing.status_code == 400
    assert standard_blank.status_code == 400
    assert auto_blank.json()["detail"] == "Please enter a note title."
    assert auto_missing.json()["detail"] == "Please enter a note title."
    assert standard_blank.json()["detail"] == "Please enter a note title."
    assert wonderland.JOBS == {}
