# Douyin Single-Video Pipeline

This v1 entrypoint handles one Douyin video at a time:

```text
Douyin URL
-> Playwright aweme detail response
-> highest bit_rate play_addr
-> MP4 with Douyin Referer
-> existing local-video pipeline
-> faster-whisper
-> Markdown
-> Obsidian
```

## Install

Playwright is optional and is not installed by the default project dependencies:

```bash
venv/bin/pip install -e '.[browser]'
venv/bin/playwright install chromium
```

The runner does not read system Chrome cookies. A persistent Playwright profile may be added later; login, verification, or risk-control pages currently fail with a bounded error rather than being bypassed.

## Run

```bash
PYTHONPATH=. venv/bin/python scripts/run_douyin_pipeline.py \
  --source 'https://www.douyin.com/video/7710212681499708698' \
  --vault '/Users/<user>/Documents/<vault>' \
  --title 'Douyin video test' \
  --profile ai \
  --model-size small \
  --language zh
```

`--headful` is opt-in. `--dry-run` prints the planned raw-video path without launching Playwright or downloading media.

## Raw-video retention

The original download is kept under:

```text
data/douyin/<safe-title>/raw_video/course.mp4
```

The manifest records `retention_policy: user_managed` and `keep_original: true`. Existing cleanup removes only generated `raw_audio` and `chunks`; it never removes this raw video. Users may move or delete it manually. If it is deleted, the runner does not restore it automatically.

## Scope

The v1 runner does not implement account enumeration, ranking, candidate preview, batch download, frame analysis, adaptation storyboards, external AI providers, or Wonderland Web UI integration.
