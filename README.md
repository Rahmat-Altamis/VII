# Video Integrity Intelligence (VII)

VII checks whether videos say things that are true. Give it a video file
or a public video URL. It watches the video, pulls out factual claims,
searches the live web for evidence with cited sources, and gives every
claim a verdict: supported, contradicted, mixed, insufficient, or
unverifiable. It also transcribes speech, screens for AI generated
frames, and flags mass produced spam formats.

VII never outputs a single real/fake score. Every finding shows its
evidence.

## Install (clean machine)

VII is Linux oriented. Linux is the supported platform; all commands
below assume it. Other systems may work but are on their own.

Prerequisites: Python 3.14, plus system ffmpeg and ffprobe from your
package manager, for example `dnf install ffmpeg` or
`apt install ffmpeg`.

Every library ships inside the repo under `wheelhouse/` (about
170 MB), so install needs no package index and never surprises you
with new versions. Clone is bigger, installs are predictable. Windows
wheels are included as an unsupported convenience.

```text
git clone https://github.com/Rahmat-Altamis/VII.git
cd VII
python3 -m venv .venv
source .venv/bin/activate
pip install --no-index --find-links=wheelhouse -e ".[app,mcp]"
```

No network at all after the clone: the flags above forbid index
access. Two exceptions. The desktop UI extra stays online only
(`pip install -e ".[desktop]"`), because one PySide6 wheel alone tops
the GitHub single file limit. And the wheelhouse targets CPython
3.14; other Python versions fall back to the plain online install
(`pip install -e ".[app,mcp]"`). Regenerate the bundle with
`scripts/build_wheelhouse.sh` after any dependency change.

With the venv activated, every command below shortens to plain `vii`.
Without activation, prefix with `.venv/bin/`.

Then start the app and add your key inside it. No hidden files needed:

```text
.venv/bin/vii tui
```

```text
/key set
```

Paste your Meta API key when asked. VII stores it in your OS keyring
(or a permission 0600 fallback file when no keyring exists) and never
shows it again. Verify with `/status` inside the TUI.

Developers can still use a `.env` file (`cp .env.example .env`, then
set `MODEL_API_KEY`) or run `.venv/bin/vii credentials set`. The test
suite (`.venv/bin/python -m pytest tests/ -q`, 261 tests, mocked
providers) spends no credits. Desktop UI users add the desktop extra
at install time.

Everything provider backed runs on one provider: the Meta Model API
(video understanding on Muse Spark, visual perception on SAM, speech
to text on Muse Voice, plus evidence search through the Meta built in
web search tool). No Exa, no Tavily, no extra search key. One Meta key
unlocks every online feature.

## video example

example video, implementing fake and real info in a video:
[example video](https://drive.google.com/file/d/1no7FS-QZ9sD_320NfPA0TnDlZ2QZg5Lh/view?usp=sharing)

## Use it: terminal UI (recommended)

```text
.venv/bin/vii tui
```

Step by step the first time:

1. Media folder. The TUI asks where your videos live and suggests
   `~/Downloads`. Press Enter to accept, or type another path such as
   `~/Videos`, then Enter. Change it later with `/folder` (prints the
   current one) or `/folder ~/Videos` (switches, then relists).
2. List. Type `list videos` (or `list`, `show`, `browse`). Every video
   file in the folder appears with a number. That numbered list is
   what the pick commands below refer to.
3. Check. Type `check number 3`, or `check the hoax video` (fuzzy name
   match), or just `3`. The TUI confirms the file, asks permission
   before spending provider credits on a live check, then runs.
4. Read. A fast local screen appears in about a second (file facts,
   forensics, originality). The deep analysis streams live stage
   progress after that, then prints one verdict block per claim: what
   the video says, evidence found, reality check, key sources, and
   why this verdict.
5. Follow up. The report stays in memory. Ask `details` for every
   claim, `details 2` for one claim, or questions like `contradicted`
   and `sources`. Run `/check` or pick another video for a new check.

Handy extras: `/mode demo` runs a free synthetic check to learn the
ropes (labeled, spends nothing), `/mode live` switches back.
`/ai on` adds AI frame screening to the next check. `/output json`
prints machine readable reports. `/status` shows key source plus
readiness. `/key set` stores the key, `/key test` verifies it live.
`/help` lists everything, `/quit` exits. Anything unclear, just ask
the TUI in words, it answers and suggests the command.

## Use it: one shot CLI

```text
.venv/bin/vii check <video> --quick
.venv/bin/vii check <video>
.venv/bin/vii check <video> --json > result.json
```

Exit codes: 0 success, 2 bad input, 3 key missing, 4 provider failure.

## Use it: LOTA screen (local, offline)

A bit-plane AI-generation screen adapted from
[LOTA](https://github.com/hongsong-wang/LOTA) (Wang et al., ICCV
2025), extended to video. No provider key, no network:

```text
pip install -e ".[lota]"
python scripts/download_lota_weights.py
.venv/bin/vii lota <image-or-video>
.venv/bin/vii lota <video> --json > lota.json
```

`vii check --quick` runs it automatically when torch and weights are
present. One honest caveat: recompression erases LOTA's low-bit
signal, so lossy inputs are flagged `degraded` and their REAL votes
downgraded to `inconclusive`; details, setup, and the paper citation
live in docs/LOTA.md.

## Credentials

Two secret kinds exist. Keep them apart:

1. `MODEL_API_KEY` is the provider credential (Meta Model API). Used
   only for provider backed analysis.
2. `VII_API_KEYS` and `VII_CONSUMER_KEYS` authenticate callers of the
   VII API server. They never call the provider.

Lookup order, first match wins: environment or `.env` value, then OS
keyring, then its permission 0600 fallback file. Manage it safely:

```text
.venv/bin/vii credentials set
.venv/bin/vii credentials status
.venv/bin/vii credentials remove
.venv/bin/vii credentials test
```

Status and diagnostics never display secret values.

## Use it: Python library

```python
from vii import VII, VideoChecker

client = VII(api_key="YOUR_KEY_HERE")
fast = client.quick_look("video.mp4")
report = client.analyze("video.mp4")

checker = VideoChecker(api_key="YOUR_KEY_HERE")
cached = checker.check("video.mp4")
print(checker.follow_up(cached, "contradicted"))
```

Caller supplied keys never touch VII environment files. Repeated
checks of the same file reuse a SHA 256 hash cache instead of rebilling.

## Use it: agent tools (MCP server)

For Claude Code, OpenClaw, and other agents:

```text
.venv/bin/vii-mcp
```

Register once in Claude Code. Run this from your VII folder, no
editing needed, it finds the path itself:

```text
claude mcp add vii "$(pwd)/.venv/bin/vii-mcp"
```

Prefer config files? The same command above writes the entry for you,
so manual JSON editing is never required. Verify with
`claude mcp list`, then restart Claude Code if it was already running.

Available tools: `vii_quick_look`, `vii_check`, `vii_follow_up`,
`vii_key_status`. Agents pass their own Meta key per call through the
`api_key` argument, so agent setups never need VII environment files.

## Use it: API server

```text
./scripts/run_api.sh
```

Serves FastAPI on 127.0.0.1:8765 with interactive docs at /docs.
Contract details live in docs/API.md.

## Use it: Docker

```text
docker build -t vii .
docker run --rm -v $PWD/data:/app/data -v $PWD/clips:/clips:ro vii \
  lota /clips/shot.mp4
docker run --rm -v $PWD/data:/app/data -v $PWD/clips:/clips:ro vii \
  check /clips/shot.mp4 --quick
```

The image holds the full app plus the CPU-only LOTA screen
(`.[app,mcp,lota]`, installed online; the offline wheelhouse has no
torch build). LOTA weights are not baked in: put them at
`./data/weights/` once (see docs/LOTA.md) and mount `./data`. With
compose, `docker compose up -d api` serves the API on port 8765 (set
`MODEL_API_KEY` and `VII_API_KEYS` first; the server refuses
unauthenticated non-loopback binds) and
`docker compose run --rm vii lota /clips/shot.mp4` runs one-shot
screens. Details live in docker-compose.yml and the Dockerfile header.

## What a check produces

1. Claims with verdicts plus cited evidence URLs
2. Claim vs reality narrative per claim
3. Transcript with speaker turns
4. AI generation probability over sampled frames
5. Spam format score with named signals
6. Originality and forensics findings
7. Per capability ledger (success, partial, unavailable, failed)

## Datasets

1. Real world pilot: 14 videos, 20972 frames indexed, under
   data/evaluation/real_world_pilot, with reproducible builders
2. AI detection: 975 labeled images plus a measured 40 sample eval
   under data/evaluation/ai_detection
3. Operator CSV inbox: drop a file at data/dataset.csv, then validate
   and ingest through the documented workflow in docs/DATASET.md

## Documentation

1. docs/ARCHITECTURE.md: boundaries, data flow, decisions
2. docs/TECH_STACK.md: chosen technologies and rejected options
3. docs/API.md: /v1 contract, auth, errors
4. docs/DATASET.md: CSV schema and evaluation workflow
5. docs/DEVELOPMENT.md: setup, testing, linting, migrations
6. docs/SECURITY.md: auth, isolation, SSRF and upload boundaries
7. docs/LOTA.md: bit-plane screening, video extension, citation
8. THIRD_PARTY_NOTICES.md: adapted third-party code and licenses

## Layout

Source lives under src/vii. Major areas: config, domain (typed
contracts), persistence (SQLAlchemy plus Alembic migrations), meta
(provider adapter), media (ingestion, guards, ffmpeg, hashing),
evidence, verification, integrity (forensics, AI, spam),
lota (local bit-plane screening), dataset,
reports, api (FastAPI /v1), application (pipeline, worker), checker
and client (library), tui and cli (terminal), mcp_server (agent
tools), ui (optional desktop).


<div align="center">
  <sub>© 2026 Try Studio. All rights reserved.</sub>
  <br>
  <sub>This project is the intellectual property of Try Studio.</sub>
</div>
