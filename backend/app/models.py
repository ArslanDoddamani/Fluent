"""SQLAlchemy ORM models. Schema changes must go through Alembic migrations."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now()


# ---------------------------------------------------------------- profile / settings
class UserProfile(Base):
    __tablename__ = "user_profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), default="")
    self_level: Mapped[str] = mapped_column(String(50), default="")
    uncomfortable_situations: Mapped[list] = mapped_column(JSON, default=list)
    speaking_frequency: Mapped[str] = mapped_column(String(100), default="")
    thinking_language: Mapped[str] = mapped_column(String(100), default="")
    primary_goal: Mapped[str] = mapped_column(Text, default="")
    profession: Mapped[str] = mapped_column(String(100), default="Software engineer (remote)")
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class LearningPreferences(Base):
    __tablename__ = "learning_preferences"
    id: Mapped[int] = mapped_column(primary_key=True)
    daily_minutes: Mapped[int] = mapped_column(Integer, default=45)
    reference_accent: Mapped[str] = mapped_column(String(20), default="en-IN")  # en-IN | en-GB | en-US
    # clarity = clear international English (own accent kept); en-US / en-GB = work towards that accent
    accent_goal: Mapped[str] = mapped_column(String(20), default="clarity", server_default="clarity")
    theme: Mapped[str] = mapped_column(String(10), default="system")
    allow_early_next_day: Mapped[bool] = mapped_column(Boolean, default=True)


class AppSetting(Base):
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict | list | str | int | float | bool | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class AIModelConfig(Base):
    __tablename__ = "ai_model_config"
    role: Mapped[str] = mapped_column(String(40), primary_key=True)
    model: Mapped[str] = mapped_column(String(200))
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


# ---------------------------------------------------------------- plan
class LearningPlan(Base):
    __tablename__ = "learning_plan"
    id: Mapped[int] = mapped_column(primary_key=True)
    baseline_assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessment.id"), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    focus_weights: Mapped[dict] = mapped_column(JSON, default=dict)
    priorities: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    started_on: Mapped[date | None] = mapped_column(Date, nullable=True)  # set when the learner presses Start
    phases: Mapped[list[LearningPhase]] = relationship(back_populates="plan", order_by="LearningPhase.number")
    days: Mapped[list[PlanDay]] = relationship(back_populates="plan", order_by="PlanDay.day_number")


class LearningPhase(Base):
    __tablename__ = "learning_phase"
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("learning_plan.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(100))
    start_day: Mapped[int] = mapped_column(Integer)
    end_day: Mapped[int] = mapped_column(Integer)
    objectives: Mapped[list] = mapped_column(JSON, default=list)
    personal_focus: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[LearningPlan] = relationship(back_populates="phases")


class PlanDay(Base):
    __tablename__ = "plan_day"
    __table_args__ = (UniqueConstraint("plan_id", "day_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("learning_plan.id", ondelete="CASCADE"))
    phase_number: Mapped[int] = mapped_column(Integer)
    day_number: Mapped[int] = mapped_column(Integer)
    theme: Mapped[str] = mapped_column(String(200))
    vocab_theme: Mapped[str] = mapped_column(String(200), default="")
    speaking_topic: Mapped[dict] = mapped_column(JSON, default=dict)
    conversation_scenario: Mapped[dict] = mapped_column(JSON, default=dict)
    pronunciation_focus: Mapped[str] = mapped_column(String(200), default="")
    grammar_focus: Mapped[str] = mapped_column(String(200), default="")
    listening_focus: Mapped[str] = mapped_column(String(200), default="")
    speaking_seconds: Mapped[int] = mapped_column(Integer, default=90)
    assessment_kind: Mapped[str | None] = mapped_column(String(30), nullable=True)
    emphasis: Mapped[dict] = mapped_column(JSON, default=dict)
    adaptation_note: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[LearningPlan] = relationship(back_populates="days")


# ---------------------------------------------------------------- daily lessons
class DailyLesson(Base):
    __tablename__ = "daily_lesson"
    id: Mapped[int] = mapped_column(primary_key=True)
    plan_day_id: Mapped[int] = mapped_column(ForeignKey("plan_day.id", ondelete="CASCADE"), unique=True)
    day_number: Mapped[int] = mapped_column(Integer, unique=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # generating | active | completed | failed
    started_on: Mapped[date] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    generation_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    adaptation: Mapped[dict] = mapped_column(JSON, default=dict)
    tasks: Mapped[list[DailyTask]] = relationship(back_populates="lesson", order_by="DailyTask.order")


class DailyTask(Base):
    __tablename__ = "daily_task"
    __table_args__ = (UniqueConstraint("lesson_id", "task_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("daily_lesson.id", ondelete="CASCADE"))
    task_type: Mapped[str] = mapped_column(String(30))
    order: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|in_progress|completed
    content: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lesson: Mapped[DailyLesson] = relationship(back_populates="tasks")


class TaskCompletion(Base):
    __tablename__ = "task_completion"
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("daily_task.id", ondelete="CASCADE"), unique=True)
    completed_on: Mapped[date] = mapped_column(Date)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    active_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ConversationMessage(Base):
    __tablename__ = "conversation_message"
    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("daily_task.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    recording_id: Mapped[int | None] = mapped_column(ForeignKey("recording.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- audio / speech
class Recording(Base):
    __tablename__ = "recording"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))  # speaking|pronunciation|assessment|conversation
    path: Mapped[str] = mapped_column(String(500))
    mime: Mapped[str] = mapped_column(String(50), default="audio/wav")
    duration_seconds: Mapped[float] = mapped_column(Float, default=0)
    sample_rate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Transcription(Base):
    __tablename__ = "transcription"
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recording.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(30))  # endpoint | audio_model | local_whisper
    model: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class SpeakingSession(Base):
    __tablename__ = "speaking_session"
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recording.id"))
    transcription_id: Mapped[int | None] = mapped_column(ForeignKey("transcription.id"), nullable=True)
    context: Mapped[str] = mapped_column(String(30))  # daily|assessment|conversation|pronunciation
    task_id: Mapped[int | None] = mapped_column(ForeignKey("daily_task.id"), nullable=True)
    assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessment.id"), nullable=True)
    learning_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt: Mapped[str] = mapped_column(Text, default="")
    duration_seconds: Mapped[float] = mapped_column(Float, default=0)
    speech_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    speaking_rate_wpm: Mapped[float | None] = mapped_column(Float, nullable=True)
    filler_count: Mapped[int] = mapped_column(Integer, default=0)
    fillers_per_minute: Mapped[float | None] = mapped_column(Float, nullable=True)
    filler_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AIFeedback(Base):
    __tablename__ = "ai_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    task_id: Mapped[int | None] = mapped_column(ForeignKey("daily_task.id"), nullable=True)
    speaking_session_id: Mapped[int | None] = mapped_column(ForeignKey("speaking_session.id"), nullable=True)
    assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessment.id"), nullable=True)
    model: Mapped[str] = mapped_column(String(200), default="")
    analysis_basis: Mapped[str] = mapped_column(String(20))  # audio | transcript | text
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class PronunciationRecord(Base):
    __tablename__ = "pronunciation_record"
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int] = mapped_column(ForeignKey("recording.id"))
    task_id: Mapped[int | None] = mapped_column(ForeignKey("daily_task.id"), nullable=True)
    assessment_id: Mapped[int | None] = mapped_column(ForeignKey("assessment.id"), nullable=True)
    target_text: Mapped[str] = mapped_column(Text)
    focus: Mapped[str] = mapped_column(String(200), default="")
    analysis_basis: Mapped[str] = mapped_column(String(20))
    word_match_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    feedback: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- weakness tracking (SRS)
class VocabularyItem(Base):
    __tablename__ = "vocabulary_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    word: Mapped[str] = mapped_column(String(100), unique=True)
    meaning: Mapped[str] = mapped_column(Text, default="")
    part_of_speech: Mapped[str] = mapped_column(String(40), default="")
    pronunciation: Mapped[str] = mapped_column(String(200), default="")
    example: Mapped[str] = mapped_column(Text, default="")
    usage: Mapped[str] = mapped_column(Text, default="")
    synonyms: Mapped[list] = mapped_column(JSON, default=list)
    category: Mapped[str] = mapped_column(String(30), default="everyday")
    source: Mapped[str] = mapped_column(String(30), default="lesson")  # lesson|assessment_gap
    first_seen_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new|learning|known
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[int] = mapped_column(Integer, default=0)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    correct_count: Mapped[int] = mapped_column(Integer, default=0)
    wrong_count: Mapped[int] = mapped_column(Integer, default=0)
    used_correctly_count: Mapped[int] = mapped_column(Integer, default=0)
    last_reviewed: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class VocabularyReview(Base):
    __tablename__ = "vocabulary_review"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("vocabulary_item.id", ondelete="CASCADE"))
    review_type: Mapped[str] = mapped_column(String(20))  # recall|usage|recognition
    response: Mapped[str] = mapped_column(Text, default="")
    correct: Mapped[bool] = mapped_column(Boolean)
    quality: Mapped[int] = mapped_column(Integer, default=0)
    feedback: Mapped[str] = mapped_column(Text, default="")
    learning_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class SpellingWord(Base):
    __tablename__ = "spelling_word"
    id: Mapped[int] = mapped_column(primary_key=True)
    word: Mapped[str] = mapped_column(String(100), unique=True)
    meaning: Mapped[str] = mapped_column(Text, default="")
    memory_tip: Mapped[str] = mapped_column(Text, default="")
    ease: Mapped[float] = mapped_column(Float, default=2.5)
    interval_days: Mapped[int] = mapped_column(Integer, default=0)
    repetitions: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    correct_count: Mapped[int] = mapped_column(Integer, default=0)
    wrong_count: Mapped[int] = mapped_column(Integer, default=0)
    mastered: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class SpellingAttempt(Base):
    __tablename__ = "spelling_attempt"
    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(ForeignKey("spelling_word.id", ondelete="CASCADE"))
    exercise_type: Mapped[str] = mapped_column(String(30))
    attempt: Mapped[str] = mapped_column(String(200))
    correct: Mapped[bool] = mapped_column(Boolean)
    context: Mapped[str] = mapped_column(String(20), default="daily")  # daily|assessment|retry
    learning_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class SpellingMistake(Base):
    __tablename__ = "spelling_mistake"
    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(ForeignKey("spelling_word.id", ondelete="CASCADE"))
    attempt: Mapped[str] = mapped_column(String(200))
    error_pattern: Mapped[str] = mapped_column(String(200), default="")
    explanation: Mapped[str] = mapped_column(Text, default="")
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class GrammarMistake(Base):
    __tablename__ = "grammar_mistake"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(60))
    original: Mapped[str] = mapped_column(Text)
    corrected: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(30))  # speaking|grammar|conversation|assessment
    learning_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    times_practiced: Mapped[int] = mapped_column(Integer, default=0)
    times_correct: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- assessments
class Assessment(Base):
    __tablename__ = "assessment"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # baseline|weekly|phase|midphase|advanced|final
    scheduled_day: Mapped[int] = mapped_column(Integer)
    form: Mapped[str] = mapped_column(String(10), default="full")  # full | short
    status: Mapped[str] = mapped_column(String(20), default="in_progress")  # in_progress|scoring|completed
    form_seed: Mapped[int] = mapped_column(Integer, default=0)
    items: Mapped[dict] = mapped_column(JSON, default=dict)  # frozen item selection per section
    progress: Mapped[dict] = mapped_column(JSON, default=dict)  # section -> completed bool
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AssessmentResponse(Base):
    __tablename__ = "assessment_response"
    __table_args__ = (UniqueConstraint("assessment_id", "section", "item_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id", ondelete="CASCADE"))
    section: Mapped[str] = mapped_column(String(30))
    item_key: Mapped[str] = mapped_column(String(60))
    response: Mapped[dict] = mapped_column(JSON, default=dict)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    recording_id: Mapped[int | None] = mapped_column(ForeignKey("recording.id"), nullable=True)
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class SkillScore(Base):
    __tablename__ = "skill_score"
    __table_args__ = (UniqueConstraint("assessment_id", "skill"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessment.id", ondelete="CASCADE"))
    skill: Mapped[str] = mapped_column(String(40))
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    basis: Mapped[str] = mapped_column(String(20))  # objective | ai_estimate | mixed | self_report | unavailable
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- breaks
class LearningBreak(Base):
    """A pause in the programme. end_date is the resume date (exclusive); NULL while the break is active."""
    __tablename__ = "learning_break"
    id: Mapped[int] = mapped_column(primary_key=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reason: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- progress
class DailyProgress(Base):
    __tablename__ = "daily_progress"
    id: Mapped[int] = mapped_column(primary_key=True)
    calendar_date: Mapped[date] = mapped_column(Date)
    learning_day: Mapped[int] = mapped_column(Integer)
    tasks_completed: Mapped[int] = mapped_column(Integer, default=0)
    tasks_total: Mapped[int] = mapped_column(Integer, default=0)
    speaking_seconds: Mapped[float] = mapped_column(Float, default=0)
    day_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    self_confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5 self-report
    __table_args__ = (UniqueConstraint("calendar_date", "learning_day"),)


class WeeklyProgress(Base):
    __tablename__ = "weekly_progress"
    id: Mapped[int] = mapped_column(primary_key=True)
    week_number: Mapped[int] = mapped_column(Integer, unique=True)  # learning-week (days 1-7 = week 1)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
