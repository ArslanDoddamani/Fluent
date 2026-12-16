"""Pydantic schemas for every structured AI response. All AI output is validated against these."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

Score = int | None


def _clamp(v):
    if v is None:
        return None
    return max(0, min(100, int(round(float(v)))))


class _Scored(BaseModel):
    """Base for models whose fields are all 0-100 scores (or null = unavailable)."""

    @field_validator("*", mode="before")
    @classmethod
    def _clamp_all(cls, v):
        return _clamp(v)


# ----------------------------------------------------------------- speaking
class GrammarError(BaseModel):
    original: str
    corrected: str
    category: str = "other"
    explanation: str = ""


class ImprovedSentence(BaseModel):
    original: str
    improved: str
    why: str = ""


class VocabFeedback(BaseModel):
    used: str
    suggestion: str
    why: str = ""


class SpeakingScores(_Scored):
    fluency: Score = None
    grammar: Score = None
    vocabulary: Score = None
    sentence_formation: Score = None
    coherence: Score = None



class SpeakingEvaluation(BaseModel):
    summary: str
    scores: SpeakingScores
    grammar_errors: list[GrammarError] = Field(default_factory=list)
    improved_sentences: list[ImprovedSentence] = Field(default_factory=list)
    vocabulary_feedback: list[VocabFeedback] = Field(default_factory=list)
    repetition_notes: str = ""
    hesitation_notes: str = ""
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    practice_recommendations: list[str] = Field(default_factory=list)
    recurring_patterns: list[str] = Field(default_factory=list)


# ----------------------------------------------------------------- pronunciation
class PronScores(_Scored):
    word_pronunciation: Score = None
    syllable_clarity: Score = None
    word_stress: Score = None
    rhythm: Score = None
    intonation: Score = None
    consonant_clarity: Score = None
    vowel_clarity: Score = None
    intelligibility: Score = None
    consistency: Score = None
    target_accent_match: Score = None  # only scored when the learner has an accent goal



class WordIssue(BaseModel):
    word: str
    heard_as: str = ""
    issue: str
    tip: str = ""


class PronunciationAnalysis(BaseModel):
    heard_text: str = ""
    scores: PronScores
    unavailable: list[str] = Field(default_factory=list)
    word_issues: list[WordIssue] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    drills: list[str] = Field(default_factory=list)
    target_accent_notes: list[str] = Field(default_factory=list)


class VerbatimTranscript(BaseModel):
    transcript: str


# ----------------------------------------------------------------- vocabulary
class WordCard(BaseModel):
    word: str
    meaning: str
    part_of_speech: str
    pronunciation: str
    example: str
    usage: str = ""
    synonyms: list[str] = Field(default_factory=list)
    category: Literal["everyday", "conversational", "professional"] = "everyday"


class WordCards(BaseModel):
    words: list[WordCard]


class UsageJudgement(BaseModel):
    word: str
    correct: bool
    feedback: str
    improved: str = ""


class UsageJudgements(BaseModel):
    results: list[UsageJudgement]


# ----------------------------------------------------------------- spelling
class SpellingItem(BaseModel):
    word: str
    meaning_clue: str
    common_misspelling: str
    example_sentence: str = ""
    memory_tip: str = ""


class SpellingItems(BaseModel):
    words: list[SpellingItem]


class SpellingDiagnosis(BaseModel):
    word: str
    error_pattern: str
    explanation: str
    memory_tip: str


class SpellingDiagnoses(BaseModel):
    results: list[SpellingDiagnosis]


# ----------------------------------------------------------------- grammar
class GrammarItem(BaseModel):
    type: Literal["mcq", "fill_blank", "correct_sentence", "rewrite_natural", "formalize", "question_form"]
    category: str
    prompt: str
    options: list[str] = Field(default_factory=list)
    answer: str
    acceptable_answers: list[str] = Field(default_factory=list)
    explanation: str


class GrammarItems(BaseModel):
    items: list[GrammarItem]


class FreeAnswerJudgement(BaseModel):
    index: int
    correct: bool
    feedback: str
    model_answer: str = ""


class FreeAnswerJudgements(BaseModel):
    results: list[FreeAnswerJudgement]


# ----------------------------------------------------------------- listening
class ScriptLine(BaseModel):
    speaker: str
    text: str


class ListeningQuestion(BaseModel):
    question: str
    options: list[str]
    answer_index: int
    type: Literal["detail", "main_idea", "phrase_meaning", "intention"] = "detail"
    explanation: str = ""


class ListeningExercise(BaseModel):
    title: str
    context: str = ""
    lines: list[ScriptLine]
    questions: list[ListeningQuestion]


# ----------------------------------------------------------------- conversation
class ConversationCorrection(BaseModel):
    original: str
    improved: str
    why: str = ""
    category: str = "other"


class ConversationScores(_Scored):
    communication: Score = None
    grammar: Score = None
    vocabulary: Score = None
    naturalness: Score = None



class ConversationReport(BaseModel):
    overall: str
    corrections: list[ConversationCorrection] = Field(default_factory=list)
    better_phrases: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    scores: ConversationScores


# ----------------------------------------------------------------- planning / progress
class Priority(BaseModel):
    skill: str
    weakness: str
    success_measure: str


class CustomTopic(BaseModel):
    phase: int
    title: str
    prompt: str


class PlanPersonalisation(BaseModel):
    summary: str
    focus_weights: dict[str, float]
    priorities: list[Priority]
    phase_focus: list[str]
    custom_topics: list[CustomTopic] = Field(default_factory=list)


class SkillChange(BaseModel):
    skill: str
    explanation: str


class ProgressComparison(BaseModel):
    headline: str
    changes: list[SkillChange]
    recommendations: list[str]


class RatedResponse(BaseModel):
    fluency: Score = None
    clarity: Score = None
    structure: Score = None
    vocabulary: Score = None
    grammar: Score = None
    sentence_formation: Score = None
    confidence_behaviours: Score = None
    grammar_errors: list[GrammarError] = Field(default_factory=list)
    vocabulary_gaps: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    notes: str = ""

    @field_validator("fluency", "clarity", "structure", "vocabulary", "grammar", "sentence_formation",
                     "confidence_behaviours", mode="before")
    @classmethod
    def _clamp_scores(cls, v):
        return _clamp(v)


class VocabAssessmentJudgement(BaseModel):
    index: int
    score: int  # 0 wrong, 1 partially, 2 fully correct usage
    feedback: str = ""
