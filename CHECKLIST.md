# Development checklist

Legend: ✅ done and verified by automated tests and/or a browser run · ⚠️ done, needs real-provider verification

## Phase 1 — Architecture, setup, database
- ✅ FastAPI backend, React/TS/Vite/Tailwind frontend, Vite proxy (API key never reaches the browser)
- ✅ 27 normalised SQLite tables, Alembic migration `0001`, auto-migrate on startup
- ✅ setup / start / stop / test / e2e scripts, `.env.example`

## Phase 2 — AI provider
- ✅ OpenAI-compatible provider abstraction: retries with backoff (408/409/429/5xx/network), timeouts, no retry on auth errors
- ✅ Pydantic-validated JSON output with one repair attempt; failures surface as errors and are never faked
- ✅ Per-role models (audio / reasoning / text / conversation / transcription / tts), editable in Settings
- ✅ API key in `.env` or `data/secrets.env` (0600); masked in the UI; never logged
- ✅ Live capability probe using a real speech clip (audio input, transcription endpoint, TTS, models list, local Whisper)
- ⚠️ Actual audio support of `gemini-4-neon` on the provider: no key was available during development, so run **Settings → Test capabilities**

## Phase 3 — Audio
- ✅ Browser recording → 16 kHz mono WAV (Web Audio), timer, level meter, playback, re-record
- ✅ Objective audio metrics: duration, speech time, pauses, long pauses, longest pause
- ✅ Transcription chain: audio model (verbatim) → endpoint (filler-preserving prompt) → local Whisper
- ✅ Context-aware filler detection; per-session fillers/min, %, breakdown, comparison with previous sessions
- ✅ Analysis basis labelled everywhere (audio / transcript / objective / AI)
- ⚠️ Local Whisper path installed but not exercised end-to-end (needs a one-time model download)

## Phase 4 — Assessment
- ✅ Welcome checks (config, DB, AI, microphone, voices)
- ✅ 8-section baseline (intro, 5 speaking, 30 vocabulary, 30 spelling, 20 grammar, 3 listening clips / 12 questions, reading + spontaneous pronunciation, 3 professional)
- ✅ Pause/resume; no feedback during the test; background speech analysis; background scoring with polling
- ✅ Report: 10 skill scores with basis + evidence, strongest/weakest, grammar issues, fillers, spelling mistakes, vocabulary gaps, pronunciation weaknesses
- ✅ Checkpoints on days 7, 14, 21, 30, 45, 60, 75, 90 (full forms on 30/60/90), item rotation, comparison with baseline + AI explanation

## Phase 5 — Curriculum
- ✅ 90-day plan with 3 phases, evidence-based focus weights, AI strategy, priorities and personal topics
- ✅ Adaptation after every day and assessment (spelling/vocabulary/grammar/filler/pronunciation signals; harder speaking when fluency improves fast)

## Phase 6 — Daily engine
- ✅ 7 daily tasks (vocabulary, spelling, speaking, pronunciation, listening, grammar, conversation); assessment days are lighter
- ✅ SM-2 spaced repetition for words, spelling and grammar mistakes; Look-Cover-Write-Check
- ✅ Completion only when the activity is really done (e.g. speaking needs an analysed recording of ≥ min(30 s, half the target))
- ✅ Learning day separate from calendar date; no skipping, no backlog, no advancing just by opening the app; optional early start
- ✅ Generation failures shown per task with Retry; idempotent conversation start

## Phase 7 — Progress
- ✅ Dashboard, radar, skill small multiples, overall-by-assessment, fillers/min, WPM, duration, spelling accuracy, retention, words learned, daily completion, weekly comparison
- ✅ Mistake notebook (spelling / grammar / vocabulary / pronunciation / fillers), word bank, assessment history and comparison

## Phase 8 — UI
- ✅ All 16 screens; light/dark theme; keyboard support; loading, empty and error states
- ✅ Every screen checked in headless Chrome with zero console errors

## Post-launch changes
- ✅ Transcription model switched to `gpt-4o-transcribe-diarize` (the only one available); its requests omit `prompt` and add `chunking_strategy` (tested on 4 s / 68 s / 228 s audio)
- ✅ Accent goal (American / British / clear English): 10 American drills, accent match score, plan re-assignment when the goal changes. Checked against real `gemini-4-neon`: American voice 94 vs Indian-English voice 34, with intelligibility 98 vs 88
- ✅ Truncated AI output (`finish_reason=length`, reasoning models) is retried with double the token budget; default limits raised

- ✅ Models re-selected by benchmark (`backend/tools/benchmark_models.py`): audio `gemini-4-carbon`; reasoning, text and conversation `claude-sonnet-5-5`; real cost about $0.04 per pronunciation analysis
- ✅ Take a break / Resume: no days generated during a break, streak preserved, projected Day-90 date auto-corrects (migration `0003`, unit + browser tests)

- ✅ "Start Day 1" button: the plan waits after the baseline; Day 90 is counted from the day you press Start (migration `0004`)
- ✅ Next day prepared ahead in the background; personal reviews and mistakes are added instantly at day start; interrupted generation resumes after a restart (tests: prepared content used, Day 1 results present, no AI calls at Day 2 start)

## Phase 9 — Testing & docs
- ✅ Backend: 29 tests (units, provider, journey, persistence across restart, no duplication, day progression, missed days, AI failure, transcript-only mode, model change, backup/restore, Day 1 vs Day 90)
- ✅ Frontend: typecheck + 6 vitest tests
- ✅ E2E: `scripts/e2e.sh` completes the baseline and all of Day 1 in a real browser with a fake microphone
- ✅ README
