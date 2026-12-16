"""SM-2 style spaced repetition shared by vocabulary, spelling and grammar mistakes."""
from __future__ import annotations

from datetime import date, timedelta


def sm2(ease: float, interval: int, reps: int, quality: int, today: date | None = None
        ) -> tuple[float, int, int, date]:
    """quality 0-5 (>=3 = recalled). Returns (ease, interval_days, repetitions, due_date)."""
    today = today or date.today()
    quality = max(0, min(5, quality))
    if quality < 3:
        reps = 0
        interval = 1  # see it again tomorrow (and again later today in the retry loop)
    else:
        reps += 1
        if reps == 1:
            interval = 1
        elif reps == 2:
            interval = 3
        else:
            interval = max(1, round(interval * ease))
    ease = max(1.3, ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)))
    return round(ease, 3), interval, reps, today + timedelta(days=interval)


def levenshtein(a: str, b: str) -> int:
    a, b = a.lower(), b.lower()
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def normalise_answer(s: str) -> str:
    return " ".join(s.strip().lower().replace("’", "'").rstrip(".!?").split())
