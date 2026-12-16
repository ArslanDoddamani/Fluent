"""Specialised AI agents. Each agent has one responsibility and its own prompt file in ./prompts.

Agents receive only the minimal context needed for their task (privacy requirement): never the full
learning history.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from . import schemas as S
from .config_store import get_role
from .provider import AIError, AIProvider

PROMPT_DIR = Path(__file__).parent / "prompts"


@lru_cache
def load_prompt(name: str) -> str:
    base = (PROMPT_DIR / "_tutor_principles.md").read_text()
    return base + "\n\n" + (PROMPT_DIR / f"{name}.md").read_text()


def _j(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)


class Agents:
    """Facade over the provider with per-role model selection."""

    def __init__(self, db: Session, provider: AIProvider | None = None):
        self.db = db
        self.p = provider or AIProvider()

    def _cfg(self, role: str):
        r = get_role(self.db, role)
        return r.model, r.temperature, r.max_tokens

    def _json(self, role: str, prompt: str, user, schema, history=None, temperature=None):
        model, temp, toks = self._cfg(role)
        return self.p.chat_json(model, load_prompt(prompt), user, schema,
                                temperature=temperature if temperature is not None else temp,
                                max_tokens=toks, history=history)

    # ------------------------------------------------------------------ audio agents
    def transcribe_with_audio_model(self, wav: bytes) -> tuple[str, str]:
        model, _, toks = self._cfg("audio")
        res, used = self.p.chat_json(
            model, load_prompt("transcriber"),
            [{"type": "text", "text": "Transcribe this recording verbatim."}, self.p.audio_part(wav)],
            S.VerbatimTranscript, temperature=0, max_tokens=toks)
        return res.transcript, used

    def analyse_pronunciation(self, wav: bytes, reference_text: str | None, focus: str,
                              accent: str, accent_goal: str = "clarity") -> tuple[S.PronunciationAnalysis, str]:
        model, temp, toks = self._cfg("audio")
        names = {"en-IN": "Indian English", "en-GB": "British English (RP)", "en-US": "General American English"}
        accent_name = names.get(accent, accent)
        goal = (f"ACCENT GOAL: the learner wants to sound {names[accent_goal]}. Use target-accent mode and score "
                "target_accent_match.\n" if accent_goal in ("en-US", "en-GB") else
                "Accent goal: clear international English (no target accent). Leave target_accent_match null.\n")
        text = (goal + f"Reference accent for comparison: {accent_name}.\n"
                f"Practice focus: {focus or 'general clarity'}.\n"
                + (f"Reference text the learner was asked to read:\n\"{reference_text}\"" if reference_text
                   else "The learner spoke spontaneously (no reference text)."))
        return self.p.chat_json(model, load_prompt("pronunciation_coach"),
                                [{"type": "text", "text": text}, self.p.audio_part(wav)],
                                S.PronunciationAnalysis, temperature=temp, max_tokens=toks)

    # ------------------------------------------------------------------ speaking
    def evaluate_speaking(self, prompt: str, transcript: str, metrics: dict, focus: list[str],
                          level_hint: str = "") -> tuple[S.SpeakingEvaluation, str]:
        objective = {k: metrics.get(k) for k in (
            "duration_seconds", "word_count", "speaking_rate_wpm", "filler_count", "fillers_per_minute",
            "fillers", "repetitions", "pause_count", "long_pause_count", "longest_pause_seconds")}
        user = (f"Speaking prompt: {prompt}\n\nVerbatim transcript:\n\"\"\"{transcript}\"\"\"\n\n"
                f"Objective metrics (ground truth):\n{_j(objective)}\n\n"
                f"Learner's recurring focus areas: {', '.join(focus) or 'none yet'}\n{level_hint}")
        return self._json("reasoning", "speaking_evaluator", user, S.SpeakingEvaluation)

    def rate_assessment_response(self, task: str, transcript: str, metrics: dict,
                                 criteria: str) -> tuple[S.RatedResponse, str]:
        user = (f"Assessment task: {task}\nCriteria to rate: {criteria}\n\n"
                f"Verbatim transcript:\n\"\"\"{transcript}\"\"\"\n\nObjective metrics:\n"
                f"{_j({k: metrics.get(k) for k in ('duration_seconds','word_count','speaking_rate_wpm','filler_count','fillers_per_minute','pause_count','long_pause_count')})}\n"
                "Rate fluency, clarity, structure, vocabulary, grammar, sentence_formation and confidence_behaviours "
                "(observable behaviours only: keeps talking, few restarts, completes thoughts, direct statements — "
                "NOT inferred emotions). List up to 5 grammar_errors quoting the transcript, and vocabulary_gaps "
                "(places where the learner clearly searched for a word or used a vague word).")
        return self._json("reasoning", "assessment_rater", user, S.RatedResponse, temperature=0)

    # ------------------------------------------------------------------ vocabulary
    def generate_words(self, count: int, theme: str, phase: int, level: str, exclude: list[str],
                       categories: str) -> list[S.WordCard]:
        user = (f"Create {count} word cards.\nTheme for today: {theme}\nCurriculum phase: {phase} of 3\n"
                f"Learner level: {level}\nCategory mix: {categories}\n"
                f"Exclusion list (already learned): {', '.join(exclude[-400:]) or 'none'}")
        res, _ = self._json("text", "vocabulary_teacher", user, S.WordCards)
        seen = {w.lower() for w in exclude}
        out = []
        for w in res.words:
            if w.word.lower() not in seen:
                seen.add(w.word.lower())
                out.append(w)
        if len(out) < max(3, count // 2):
            raise AIError("Vocabulary generation returned too few new words")
        return out[:count]

    def judge_usage(self, pairs: list[dict]) -> list[S.UsageJudgement]:
        user = "Evaluate each sentence's use of the target word:\n" + _j(pairs)
        res, _ = self._json("reasoning", "vocabulary_teacher", user, S.UsageJudgements, temperature=0)
        return res.results

    # ------------------------------------------------------------------ spelling
    def generate_spelling(self, count: int, level: str, exclude: list[str]) -> list[S.SpellingItem]:
        user = (f"Choose {count} commonly misspelled, frequently used words for a {level} learner.\n"
                f"Do not include: {', '.join(exclude[-400:]) or 'none'}")
        res, _ = self._json("text", "spelling_teacher", user, S.SpellingItems)
        return [w for w in res.words if w.word.lower() not in {e.lower() for e in exclude}][:count]

    def diagnose_spelling(self, mistakes: list[dict]) -> list[S.SpellingDiagnosis]:
        user = "Diagnose these spelling mistakes (word = correct spelling, attempt = learner):\n" + _j(mistakes)
        res, _ = self._json("text", "spelling_teacher", user, S.SpellingDiagnoses, temperature=0.3)
        return res.results

    # ------------------------------------------------------------------ grammar
    def generate_grammar(self, count: int, focus: str, recurring: list[dict], phase: int,
                         level: str) -> list[S.GrammarItem]:
        user = (f"Create {count} grammar exercises. Use a mix of types; at least 2 free-text types.\n"
                f"Today's focus: {focus}\nPhase: {phase} of 3 (phase 3 = more professional register)\n"
                f"Learner level: {level}\n"
                f"Learner's recurring mistakes (build items that target these):\n{_j(recurring[:8]) if recurring else 'none recorded yet'}")
        res, _ = self._json("text", "grammar_teacher", user, S.GrammarItems)
        return res.items[:count]

    def judge_free_answers(self, items: list[dict]) -> list[S.FreeAnswerJudgement]:
        user = "Judge each learner answer (index refers to the item):\n" + _j(items)
        res, _ = self._json("reasoning", "grammar_teacher", user, S.FreeAnswerJudgements, temperature=0)
        return res.results

    # ------------------------------------------------------------------ listening
    def generate_listening(self, focus: str, difficulty: str, fmt: str, words: int,
                           n_questions: int) -> S.ListeningExercise:
        user = (f"Write a listening exercise.\nTopic/situation: {focus}\nDifficulty: {difficulty}\n"
                f"Format: {fmt}\nLength: about {words} words\nNumber of questions: {n_questions}")
        res, _ = self._json("text", "listening_teacher", user, S.ListeningExercise)
        for q in res.questions:
            if not (0 <= q.answer_index < len(q.options)):
                raise AIError("Listening question has an invalid answer index")
        return res

    # ------------------------------------------------------------------ conversation
    def conversation_reply(self, scenario: dict, history: list[dict]) -> str:
        model, temp, toks = self._cfg("conversation")
        sys = (load_prompt("conversation_partner") +
               f"\n\nScenario: {scenario.get('title')}\nYour role: {scenario.get('partner_role')}\n"
               f"Learner's role: {scenario.get('learner_role')}\nGoal: {scenario.get('goal')}")
        msgs = [{"role": "system", "content": sys}] + history[-30:]
        if not history:
            msgs.append({"role": "user", "content": "(The learner has joined. Open the conversation naturally, in character.)"})
        return self.p.chat(model, msgs, temperature=temp, max_tokens=toks).content.strip()

    def conversation_report(self, scenario: dict, history: list[dict]) -> tuple[S.ConversationReport, str]:
        transcript = "\n".join(f"{'LEARNER' if m['role'] == 'user' else 'PARTNER'}: {m['content']}" for m in history)
        user = f"Scenario: {scenario.get('title')} — {scenario.get('goal')}\n\nConversation:\n{transcript}"
        return self._json("reasoning", "conversation_reviewer", user, S.ConversationReport)

    # ------------------------------------------------------------------ planning
    def personalise_plan(self, baseline: dict, profile: dict) -> S.PlanPersonalisation:
        user = f"Learner profile (self-reported):\n{_j(profile)}\n\nBaseline assessment:\n{_j(baseline)}"
        res, _ = self._json("reasoning", "curriculum_planner", user, S.PlanPersonalisation)
        return res

    def compare_progress(self, before: dict, after: dict) -> S.ProgressComparison:
        user = f"Earlier assessment:\n{_j(before)}\n\nLater assessment:\n{_j(after)}"
        res, _ = self._json("reasoning", "progress_evaluator", user, S.ProgressComparison, temperature=0.2)
        return res

    def judge_vocab_assessment(self, items: list[dict]) -> list[S.VocabAssessmentJudgement]:
        class _R(S.BaseModel):
            results: list[S.VocabAssessmentJudgement]
        user = ("Score each sentence for correct, natural use of the target word: 2 = correct meaning and "
                "grammar, 1 = meaning right but awkward/grammar error, 0 = wrong meaning or word missing.\n" + _j(items))
        res, _ = self._json("reasoning", "assessment_rater", user, _R, temperature=0)
        return res.results
