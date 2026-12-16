# Fluent90 — Personal AI English Communication Coach

A local, private, 90-day adaptive training system for spoken English. It starts with a baseline
assessment of 10 skills, builds a personalised 90-day plan, gives you a ready-made set of
activities every day, tracks every mistake until it's fixed, and measures whether you actually
improve with comparable checkpoint assessments (Day 1 → 7 → 14 → 21 → 30 → 45 → 60 → 75 → 90).

**How the adaptive loop works:** assessment evidence → per-skill practice weights → daily tasks.
Every mistake (spelling, grammar, vocabulary, pronunciation word, filler) goes into spaced-repetition
queues and keeps coming back until you get it right. After each day, recent practice signals
re-weight the upcoming days. Weak skills get more time, and no skill drops below half weight.

---

## 1. Prerequisites
- macOS or Linux
- **Python 3.11+** (tested on 3.14)
- **Node.js 20+** (tested on 24)
- Google Chrome, Edge or Safari (for microphone recording and the local listening voices)
- An API key and base URL for an OpenAI-compatible provider (set `IQ_API_BASE_URL` in `.env` or in Settings)

## 2. Installation
```bash
cd Fluent90
./scripts/setup.sh                 # backend venv + frontend packages + database
./scripts/setup.sh --with-whisper  # optional: also install local Whisper (offline transcription)
```

## 3. API key configuration
Either:
- edit `.env` (created by setup from `.env.example`) and set `IQ_API_KEY=...`, **or**
- start the app and paste the key into **Settings → AI provider connection**. It is saved to
  `data/secrets.env` with `0600` permissions.

The key is only ever read by the local backend. The browser talks only to `localhost`, so the key
never appears in frontend code, browser network requests or logs.

## 4. Model configuration
Each job has its own model role. Change them in **Settings → Models** (use "Load available models"
to see what your key can access) or in `.env`:

| Role | Model | Why (benchmarked on your provider, Dec 2026) |
|---|---|---|
| `audio` | `gemini-4-carbon` | Most consistent pronunciation scoring (identical scores on repeat runs) and the clearest American vs Indian-English separation (93 vs 32–35); keeps "um/uh/like" when transcribing |
| `reasoning` | `claude-sonnet-5-5` | Caught every planted mistake (including Indian-English ones like "since three years", "revert to you"), identical rubric scores across repeat runs, clear explanations |
| `text` | `claude-sonnet-5-5` | Accurate exercises and answer keys (a wrong key would teach wrong English); runs in the background so speed doesn't matter |
| `conversation` | `claude-sonnet-5-5` | Natural replies in about 3 s |
| `transcription` | `gpt-4o-transcribe-diarize` | `/audio/transcriptions` fallback (the only transcription model available on this provider). Used only if the audio model fails |
| `tts` | `gpt-4o-mini-tts` | Only if you choose provider voices. Browser voices are the default (free and private) |

Models were chosen for accuracy first; cost decided only between equally accurate options.
**Estimated cost:** about $0.50–0.60/day (about $50–60 for 90 days). Pronunciation analysis is about $0.04
per recording. Re-run the benchmark any time with `cd backend && .venv/bin/python -m tools.benchmark_models`
(results go to `data/benchmarks/`).

**Audio support is verified, never assumed.** Run **Settings → Test capabilities** after changing
models. Fluent90 sends a real recorded sentence to each service: the audio model, the
transcription endpoint and TTS. It uses only what demonstrably works. If the audio model can't
take audio input:
- transcription falls back to the transcription endpoint, then to local Whisper;
- pronunciation is clearly labelled **"Transcript only"**, and audio-level scores (stress, rhythm,
  intonation…) are shown as **unavailable** instead of being invented.

## 5. Starting the application
```bash
./scripts/start.sh      # opens http://localhost:5173 (backend runs on 127.0.0.1:8765)
```
On first launch you'll go through the welcome checks and the baseline assessment (about 40–60 min,
which you can pause and resume). After that, the app opens on **Today**, the daily dashboard.

### Days are prepared one day ahead
While you work on a day, the AI-generated parts of the next day are prepared in the background: new
words, new spelling words, the listening clip and new grammar questions. When the next day starts,
the personal parts come from your latest results: due reviews, yesterday's misspellings, grammar
corrections "from your speaking", tricky pronunciation words, and the adapted amounts. These are added
instantly, so the next day opens without waiting. If the app was closed before preparation finished,
it catches up the next time it's open, and any generation interrupted by closing the app is restarted
automatically.

### Taking a break
Press **Take a break** on Today, for as many days as you need. While you're on a break, no new learning
days start and nothing is lost. Break days don't break your streak, and an unfinished day stays exactly
where you left it. Press **Resume training** when you're back: you continue from the next learning day, and
the projected **Day 90 date** at the top of Today moves automatically (it shows how many days it shifted).

## 6. Stopping the application
`Ctrl+C` in the terminal running `start.sh`, or `./scripts/stop.sh`.

## 7. Database location
`data/fluent90.db` (SQLite). Change the location with `FLUENT90_DATA_DIR` in `.env`.
Schema changes go through Alembic migrations (`backend/migrations/`), applied automatically on startup.

## 8. Audio recording storage
`data/audio/YYYY-MM/*.wav` (16 kHz mono WAV, converted in the browser).
Retention is configurable in Settings ("Keep audio recordings for N days", 0 = forever). Old audio
files are deleted on startup. Transcripts, metrics, scores and feedback are always kept.

## 9. Backup and restore
- **Settings → Back up data** (or "data + audio") writes `data/backups/fluent90-backup-*.zip`
  (a consistent SQLite snapshot). Download it from the list.
- **Settings → Restore from file** validates the zip, **automatically creates a safety backup of
  your current state**, replaces the database, restores any audio, and runs migrations.
- Manual: stop the app and copy `data/fluent90.db` (and `data/audio/`).

## 10. Troubleshooting
| Problem | Fix |
|---|---|
| "AI provider API key is not configured" | Add the key in Settings or `.env`, then run Test capabilities |
| Capability test fails for audio input | Your audio model may not accept audio via chat completions. Pick another audio model, or rely on transcription + transcript-only analysis |
| No transcription method available | Test capabilities, or `./scripts/setup.sh --with-whisper` (local Whisper downloads a ~150 MB model on first use) |
| Microphone blocked | Allow microphone access for `localhost` in the browser's site settings |
| No Indian/British voice for listening | Install the system voice (macOS: System Settings → Accessibility → Spoken Content → Manage Voices), or switch to provider TTS |
| A task says "Could not be prepared" | The AI call failed. Press **Retry** on the task. Nothing is lost |
| "Port already in use" | `./scripts/stop.sh` |
| Logs | `data/logs/backend.log`, `data/logs/frontend.log` |

---

## Privacy
- Everything is stored locally. There are no accounts, cloud database, analytics, telemetry or third-party tracking.
- Data that leaves your computer: only the item being analysed (one recording, or one set of
  answers) plus a short list of your recurring mistake categories. It goes to your configured AI
  provider. The UI marks every such action with "Sends … to your AI provider". Your full learning
  history is never sent.
- Listening voices default to the browser's local speech synthesis.

## Scoring principles
- Skill scores (0–100) change **only** at assessments. Completing tasks never inflates them.
- Every score shows its basis: **Objective** (exact correctness, measured duration and filler
  counts), **AI estimate** (fixed rubric), **Objective + AI**, or **Unavailable**.
- Checkpoints use a fixed, difficulty-stratified item bank (`backend/app/content/assessment_bank.py`)
  with comparable speaking slots, so Day 1 and Day 90 are directly comparable. Short weekly forms are
  flagged as less precise.
- Confidence = observable speaking behaviours + speaking-time completion + your self-report. It is
  never "detected" from your voice.
- **Accent goal** (Settings, or the intro questionnaire): *American*, *British*, or *Clear English
  (keep my own accent)*. With an accent goal, every other pronunciation day is an accent-specific drill
  (American R, flap T, /æ/ and /ɑ/ vowels, alveolar T/D, reductions, dark L, schwa, intonation, linking),
  listening uses that accent's voices, and each recording gets an **accent match** score (0–100).
  Accent match is tracked separately: the Pronunciation and Accent-intelligibility skill scores still
  measure clarity, so clear Indian-English speech is never marked as unclear.
- Filler detection is deterministic and context-aware: "I like Python" is not a filler, and a single
  well-placed "actually" is natural.

## Project layout
```
backend/   FastAPI + SQLAlchemy + Alembic
  app/ai/          provider abstraction, capability probe, agents, prompts/*.md (one per agent)
  app/audio/       WAV metrics (pauses, speech time), filler detection, speech pipeline
  app/services/    assessment, scoring, curriculum, daily lifecycle, tasks, SRS, progress, backup
  app/content/     assessment item bank, curriculum topic bank
  tests/           unit + integration tests (offline fake provider)
frontend/  React + TypeScript + Vite + Tailwind + Recharts
  src/pages, src/components, src/lib     e2e/  Playwright browser drivers
scripts/   setup.sh start.sh stop.sh test.sh e2e.sh
```

## Tests
```bash
./scripts/test.sh   # backend pytest (29) + frontend typecheck + vitest (6)
./scripts/e2e.sh    # headless Chrome: baseline assessment + full Day 1 against an offline fake AI
```
The fake AI provider (`backend/tests/fake_ai.py`) is test-only. The real app never uses it.
