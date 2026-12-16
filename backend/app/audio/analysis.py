"""Objective audio + transcript measurements. No AI involved — these are the ground-truth metrics.

Audio arrives as 16-bit PCM mono WAV (the browser converts its recording to WAV before upload).
"""
from __future__ import annotations

import io
import re
import wave
from collections import Counter
from dataclasses import asdict, dataclass, field

import numpy as np


@dataclass
class AudioMetrics:
    duration_seconds: float
    sample_rate: int
    speech_seconds: float
    silence_seconds: float
    pause_count: int  # pauses >= 0.6 s between speech segments
    long_pause_count: int  # pauses >= 1.5 s
    longest_pause_seconds: float
    mean_pause_seconds: float
    speech_ratio: float
    is_silent: bool

    def to_dict(self) -> dict:
        return asdict(self)


def read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data), "rb") as w:
        sr = w.getframerate()
        ch = w.getnchannels()
        sw = w.getsampwidth()
        frames = w.readframes(w.getnframes())
    if sw != 2:
        raise ValueError("Expected 16-bit PCM WAV")
    x = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def analyse_audio(data: bytes) -> AudioMetrics:
    x, sr = read_wav(data)
    duration = len(x) / sr if sr else 0.0
    frame = int(sr * 0.03)
    if frame <= 0 or len(x) < frame:
        return AudioMetrics(round(duration, 2), sr, 0, round(duration, 2), 0, 0, 0, 0, 0, True)
    n = len(x) // frame
    rms = np.sqrt(np.mean(x[: n * frame].reshape(n, frame) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    noise_floor = np.percentile(db, 10)
    peak = np.percentile(db, 95)
    if peak < -50 or peak - noise_floor < 8:
        return AudioMetrics(round(duration, 2), sr, 0, round(duration, 2), 0, 0, 0, 0, 0, True)
    threshold = max(noise_floor + 0.35 * (peak - noise_floor), -55)
    voiced = db > threshold
    # smooth: fill gaps < 150ms, remove blips < 90ms
    voiced = _close_gaps(voiced, max_gap=5)
    voiced = _remove_short(voiced, min_len=3)
    fd = frame / sr
    speech_s = float(voiced.sum() * fd)
    # pauses = unvoiced runs strictly between voiced runs
    pauses: list[float] = []
    idx = np.flatnonzero(voiced)
    if len(idx):
        inner = voiced[idx[0] : idx[-1] + 1]
        run = 0
        for v in inner:
            if not v:
                run += 1
            elif run:
                pauses.append(run * fd)
                run = 0
    sig = [p for p in pauses if p >= 0.6]
    return AudioMetrics(
        duration_seconds=round(duration, 2),
        sample_rate=sr,
        speech_seconds=round(speech_s, 2),
        silence_seconds=round(duration - speech_s, 2),
        pause_count=len(sig),
        long_pause_count=len([p for p in pauses if p >= 1.5]),
        longest_pause_seconds=round(max(pauses, default=0.0), 2),
        mean_pause_seconds=round(float(np.mean(sig)) if sig else 0.0, 2),
        speech_ratio=round(speech_s / duration, 3) if duration else 0.0,
        is_silent=speech_s < 0.5,
    )


def _close_gaps(v: np.ndarray, max_gap: int) -> np.ndarray:
    v = v.copy()
    i, n = 0, len(v)
    while i < n:
        if not v[i]:
            j = i
            while j < n and not v[j]:
                j += 1
            if 0 < i and j < n and (j - i) <= max_gap:
                v[i:j] = True
            i = j
        else:
            i += 1
    return v


def _remove_short(v: np.ndarray, min_len: int) -> np.ndarray:
    v = v.copy()
    i, n = 0, len(v)
    while i < n:
        if v[i]:
            j = i
            while j < n and v[j]:
                j += 1
            if (j - i) < min_len:
                v[i:j] = False
            i = j
        else:
            i += 1
    return v


# ------------------------------------------------------------------ filler detection
HESITATIONS = {"um", "umm", "ummm", "uh", "uhh", "uhm", "ah", "ahh", "aah", "er", "erm", "hmm", "hm", "mm", "eh"}
_TOKEN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?|[.,!?;:\-—…]")
_PUNCT = set(".,!?;:-—…")
_LIKE_VERB_PREV = {"i", "you", "we", "they", "would", "'d", "don't", "doesn't", "didn't", "do", "does",
                   "did", "really", "also", "just", "to", "will", "might", "feel", "feels", "look", "looks",
                   "looked", "sound", "sounds", "sounded", "seem", "seems", "seemed", "something", "anything",
                   "nothing", "more", "much", "people", "he", "she", "it", "who", "not", "is", "are", "was",
                   "were", "be", "exactly", "things", "stuff", "languages", "tools", "dogs", "cats"}


@dataclass
class FillerReport:
    total_words: int
    filler_count: int
    fillers: dict[str, int]
    occurrences: list[dict] = field(default_factory=list)  # {index, token, kind}
    repetitions: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text)


def word_count(text: str) -> int:
    return len([t for t in tokenize(text) if t not in _PUNCT and t.lower() not in HESITATIONS])


def detect_fillers(text: str) -> FillerReport:
    """Context-aware filler detection on a verbatim transcript.

    - Hesitation sounds (um/uh/ah/er/hmm) always count.
    - "like" counts only when used as a discourse marker (not "I like", "looks like", "like this one").
    - "actually"/"basically"/"literally" count when used as clause-initial or comma-wrapped discourse
      markers AND they occur more than once (a single well-placed "actually" is natural).
    - "you know", "I mean", "kind of"/"sort of" (as hedges between commas), sentence-initial "so",
      "okay" used as a turn-filler, and repeated "and" (and... and / "and and").
    """
    toks = tokenize(text)
    lower = [t.lower() for t in toks]
    words_idx = [i for i, t in enumerate(lower) if t not in _PUNCT]
    occ: list[dict] = []

    def prev_tok(i, k=1):
        j = i - k
        return lower[j] if j >= 0 else "."

    def next_tok(i, k=1):
        j = i + k
        return lower[j] if j < len(lower) else "."

    clause_start = lambda i: prev_tok(i) in _PUNCT or i == 0 or prev_tok(i) in {"and", "but", "so"}
    discourse_candidates: list[dict] = []
    for i, t in enumerate(lower):
        if t in _PUNCT:
            continue
        if t in HESITATIONS:
            occ.append({"index": i, "token": "um/uh" if t[0] in "ue" else t, "kind": "hesitation"})
        elif t == "like":
            p, n = prev_tok(i), next_tok(i)
            if p in _LIKE_VERB_PREV or p in {"a", "the"}:
                continue
            if n in {"this", "that", "these", "those", "a", "an", "the"} and p not in _PUNCT and p not in {"was", "is", "it's"}:
                continue
            if p in _PUNCT or n in _PUNCT or p in {"was", "it's", "and", "um", "uh"} or n in {"i", "you", "we", "um", "uh", "so"}:
                occ.append({"index": i, "token": "like", "kind": "discourse"})
        elif t in {"actually", "basically", "literally"}:
            if clause_start(i) or next_tok(i) in _PUNCT:
                discourse_candidates.append({"index": i, "token": t, "kind": "discourse"})
        elif t == "know" and prev_tok(i) == "you" and (next_tok(i) in _PUNCT or prev_tok(i, 2) in _PUNCT):
            occ.append({"index": i, "token": "you know", "kind": "discourse"})
        elif t == "mean" and prev_tok(i) == "i" and (prev_tok(i, 2) in _PUNCT or next_tok(i) in _PUNCT):
            occ.append({"index": i, "token": "i mean", "kind": "discourse"})
        elif t == "so" and (i == 0 or prev_tok(i) in {".", "?", "!"}) and next_tok(i) in _PUNCT | {"um", "uh", "so", "like"}:
            occ.append({"index": i, "token": "so", "kind": "discourse"})
        elif t == "okay" and (prev_tok(i) in _PUNCT or i == 0) and next_tok(i) in _PUNCT and i > 3:
            occ.append({"index": i, "token": "okay", "kind": "discourse"})
        elif t == "and" and (next_tok(i) == "and" or (next_tok(i) in {",", "…", "—"} and next_tok(i, 2) == "and")):
            occ.append({"index": i, "token": "repeated and", "kind": "repetition"})
    # discourse adverbs: only count when used more than once in the response
    by_word = Counter(c["token"] for c in discourse_candidates)
    occ.extend(c for c in discourse_candidates if by_word[c["token"]] >= 2)

    # immediate word repetitions ("I I", "the the") — tracked separately, not counted as fillers
    reps = 0
    for a, b in zip(words_idx, words_idx[1:]):
        if lower[a] == lower[b] and lower[a] not in HESITATIONS and lower[a] != "and" and lower[a] not in {"very", "bye", "no"}:
            reps += 1
    counts = Counter(o["token"] for o in occ)
    return FillerReport(
        total_words=len(words_idx),
        filler_count=len(occ),
        fillers=dict(counts.most_common()),
        occurrences=sorted(occ, key=lambda o: o["index"]),
        repetitions=reps,
    )


def speech_metrics(transcript: str, audio: AudioMetrics | None) -> dict:
    """Combine transcript and audio measurements into the objective metric block."""
    fr = detect_fillers(transcript)
    wc = word_count(transcript)
    dur = audio.duration_seconds if audio else None
    speech_s = audio.speech_seconds if audio and not audio.is_silent else None
    minutes = (dur or 0) / 60
    return {
        "duration_seconds": dur,
        "speech_seconds": speech_s,
        "word_count": wc,
        # Words per minute over the whole recording (includes pauses) — the conventional speaking rate.
        "speaking_rate_wpm": round(wc / minutes, 1) if minutes > 0.05 else None,
        # Articulation rate: words per minute of actual voiced time (excludes pauses).
        "articulation_rate_wpm": round(wc / (speech_s / 60), 1) if speech_s and speech_s > 3 else None,
        "filler_count": fr.filler_count,
        "fillers_per_minute": round(fr.filler_count / minutes, 2) if minutes > 0.05 else None,
        "filler_percentage": round(100 * fr.filler_count / max(1, fr.total_words), 1),
        "fillers": fr.fillers,
        "filler_occurrences": fr.occurrences,
        "repetitions": fr.repetitions,
        "pause_count": audio.pause_count if audio else None,
        "long_pause_count": audio.long_pause_count if audio else None,
        "longest_pause_seconds": audio.longest_pause_seconds if audio else None,
        "mean_pause_seconds": audio.mean_pause_seconds if audio else None,
        "pauses_per_minute": round(audio.pause_count / minutes, 2) if audio and minutes > 0.05 else None,
        "speech_ratio": audio.speech_ratio if audio else None,
    }


def word_match_ratio(reference: str, heard: str) -> float:
    """Fraction of reference words recovered (in order) by the transcript — an intelligibility proxy."""
    ref = [w.lower() for w in tokenize(reference) if w not in _PUNCT]
    hyp = [w.lower() for w in tokenize(heard) if w not in _PUNCT and w.lower() not in HESITATIONS]
    if not ref:
        return 0.0
    # LCS length
    dp = [0] * (len(hyp) + 1)
    for r in ref:
        prev = 0
        for j, h in enumerate(hyp, 1):
            cur = dp[j]
            dp[j] = prev + 1 if r == h else max(dp[j], dp[j - 1])
            prev = cur
    return round(dp[-1] / len(ref), 3)
