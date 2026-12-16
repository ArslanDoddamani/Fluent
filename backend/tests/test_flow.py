"""Integration tests covering the full learner journey through the HTTP API."""
import os

from sqlalchemy import func, select

from app.db import SessionLocal, reset_engine
from app.models import DailyLesson, DailyTask, PlanDay

from .conftest import long_wav


def complete_assessment(client, aid: int, wav: bytes, intro: bool = False):
    st = client.get(f"/api/assessments/{aid}").json()
    items = st["items"]
    if intro:
        r = client.post(f"/api/assessments/{aid}/intro", json={
            "name": "A", "self_level": "intermediate", "uncomfortable_situations": ["meetings"],
            "speaking_frequency": "daily", "thinking_language": "Kannada", "primary_goal": "fluency",
            "daily_minutes": 45, "reference_accent": "en-IN"})
        assert r.status_code == 200
    for sec in ("speaking", "professional", "pronunciation"):
        for it in items[sec]:
            r = client.post(f"/api/assessments/{aid}/record", data={"section": sec, "item_key": it["key"], "self_confidence": "3"},
                            files={"audio": ("a.wav", wav, "audio/wav")})
            assert r.status_code == 200, r.text
        client.post(f"/api/assessments/{aid}/sections/{sec}/complete")
    for it in items["vocabulary"]:
        resp = {"value": it["options"][0]} if it.get("options") else {"value": "I definitely suggest we avoid delays."}
        client.post(f"/api/assessments/{aid}/answer", json={"section": "vocabulary", "item_key": it["key"], "response": resp})
    client.post(f"/api/assessments/{aid}/sections/vocabulary/complete")
    for it in items["spelling"]:
        client.post(f"/api/assessments/{aid}/answer", json={"section": "spelling", "item_key": it["key"], "response": {"value": "wrng"}})
    client.post(f"/api/assessments/{aid}/sections/spelling/complete")
    for it in items["grammar"]:
        client.post(f"/api/assessments/{aid}/answer", json={"section": "grammar", "item_key": it["key"], "response": {"index": 1}})
    client.post(f"/api/assessments/{aid}/sections/grammar/complete")
    for clip in items["listening"]:
        for q in clip["questions"]:
            client.post(f"/api/assessments/{aid}/answer", json={"section": "listening", "item_key": q["key"], "response": {"index": 1}})
    client.post(f"/api/assessments/{aid}/sections/listening/complete")
    r = client.post(f"/api/assessments/{aid}/finalize")
    assert r.status_code == 200, r.text
    st = client.get(f"/api/assessments/{aid}").json()
    assert st["status"] == "completed", st
    return st


def baseline_only(client, wav):
    """Baseline done and plan created, but the 90 days not yet started."""
    client.post("/api/settings/test")
    st = client.post("/api/onboarding/start").json()
    return complete_assessment(client, st["id"], wav, intro=True)


def onboard(client, wav):
    assert client.post("/api/settings/test").json()["audio_input"]["ok"]
    st = client.post("/api/onboarding/start").json()
    assert [s["key"] for s in st["sections"]][0] == "intro"
    # answers must not leak to the browser
    assert "answer" not in str(st["items"]["grammar"][0]) and "answer_index" not in st["items"]["grammar"][0]
    rep = complete_assessment(client, st["id"], wav, intro=True)
    assert client.get("/api/today").json()["state"] == "ready_to_start"
    assert client.post("/api/programme/start").json()["lesson"]["day"] == 1
    return rep


def complete_day(client, wav):
    today = client.get("/api/today").json()
    assert today["state"] == "active", today
    lesson = today["lesson"]
    for t in lesson["tasks"]:
        assert t["generation"] == "ready", t
        detail = client.get(f"/api/tasks/{t['id']}").json()
        tid = t["id"]
        typ = t["type"]
        if typ == "vocabulary":
            ans = []
            words = {w["id"]: w["word"] for w in detail["view"]["new_words"] + detail["view"]["review_words"]}
            for q in detail["view"]["quiz"]:
                ans.append({"item_id": q["item_id"], "type": q["type"],
                            "value": words[q["item_id"]] if q["type"] == "recall" else f"I use {words[q['item_id']]} daily."})
            r = client.post(f"/api/tasks/{tid}/vocabulary/submit", json={"answers": ans})
        elif typ == "spelling":
            for it in detail["content"]["items"]:
                r = client.post(f"/api/tasks/{tid}/spelling/answer", json={"key": it["key"], "value": "zzz"})
                assert r.json()["correct"] is False and "correct_spelling" in r.json()
                word = r.json()["correct_spelling"]
                # Look-Cover-Write-Check retry: always the word itself
                r = client.post(f"/api/tasks/{tid}/spelling/answer", json={"key": it["key"], "value": word, "retry": True})
        elif typ == "speaking":
            r = client.post(f"/api/tasks/{tid}/speaking/record", data={"self_confidence": "3"},
                            files={"audio": ("a.wav", long_wav(70), "audio/wav")})
            assert r.json()["attempt"]["evaluation"] is not None, r.text
        elif typ == "pronunciation":
            for i, _ in enumerate(detail["content"]["targets"]):
                r = client.post(f"/api/tasks/{tid}/pronunciation/{i}", files={"audio": ("a.wav", wav, "audio/wav")})
                assert r.json()["result"]["basis"] == "audio"
        elif typ == "listening":
            r = client.post(f"/api/tasks/{tid}/listening/submit", json={"answers": [1] * len(detail["content"]["questions"])})
        elif typ == "grammar":
            r = client.post(f"/api/tasks/{tid}/grammar/submit", json={"answers": ["an"] * len(detail["content"]["items"])})
        elif typ == "conversation":
            client.post(f"/api/tasks/{tid}/conversation/start")
            for i in range(detail["content"]["min_turns"]):
                client.post(f"/api/tasks/{tid}/conversation/message", json={"text": f"I want one coffee {i}"})
            r = client.post(f"/api/tasks/{tid}/conversation/finish")
        elif typ == "assessment":
            complete_assessment(client, detail["content"]["assessment_id"], wav)
            r = client.post(f"/api/tasks/{tid}/check")
        assert r.status_code == 200, (typ, r.text)
        assert r.json()["task_completed"], (typ, r.json())
    return lesson


def test_full_journey(client, fake_ai, wav, data_dir):
    # first launch: no plan, onboarding required, day not started
    assert client.get("/api/today").json()["state"] == "onboarding"
    base = onboard(client, wav)
    rep = base["report"]
    assert rep["skills"]["spelling"]["score"] == 0.0  # all spelling answers were wrong
    assert rep["skills"]["pronunciation"]["basis"] == "ai_estimate"
    assert rep["spelling_mistakes"] and rep["fillers"]["total"] > 0
    plan = client.get("/api/plan").json()
    assert len(plan["days"]) == 90 and len(plan["phases"]) == 3
    assert [d["day"] for d in plan["days"] if d["assessment_kind"]] == [1, 7, 14, 21, 30, 45, 60, 75, 90]

    # Day 1 is generated once; repeated opens do not duplicate tasks or advance the day
    t1 = client.get("/api/today").json()
    t1b = client.get("/api/today").json()
    assert t1["lesson"]["day"] == t1b["lesson"]["day"] == 1
    db = SessionLocal()
    assert db.scalar(select(func.count()).select_from(DailyTask)) == 7
    db.close()
    # assessment mistakes were fed into the adaptive review queues
    voc = client.get("/api/tasks/%d" % t1["lesson"]["tasks"][0]["id"]).json()
    assert voc["type"] == "vocabulary" and voc["view"]["review_words"], "assessment vocabulary gaps must be scheduled for review"

    complete_day(client, wav)
    after = client.get("/api/today").json()
    assert after["state"] == "day_complete" and after["next_day"] == 2

    # persistence across restart: completed tasks remain completed
    reset_engine()
    again = client.get("/api/today").json()
    assert again["state"] == "day_complete"
    assert all(t["status"] == "completed" for t in again["lesson"]["tasks"])

    # next calendar day: day 2 starts automatically
    os.environ["FLUENT90_FAKE_TODAY"] = "2099-01-02"
    try:
        d2 = client.get("/api/today").json()
        assert d2["lesson"]["day"] == 2
        # miss several calendar days: resume with day 2, no backlog
        os.environ["FLUENT90_FAKE_TODAY"] = "2099-01-09"
        assert client.get("/api/today").json()["lesson"]["day"] == 2
        db = SessionLocal()
        assert db.scalar(select(func.count()).select_from(DailyLesson)) == 2
        db.close()
    finally:
        os.environ.pop("FLUENT90_FAKE_TODAY", None)

    dash = client.get("/api/progress/dashboard").json()
    assert dash["assessed"]["latest"]["overall"] is not None
    assert dash["practice"]["speaking_minutes"] > 0
    assert client.get("/api/progress/notebook").json()["spelling"]
    ts = client.get("/api/progress/timeseries").json()
    assert ts["speaking"] and ts["daily"]


def test_assessment_day_and_day90_comparison(client, fake_ai, wav):
    onboard(client, wav)
    complete_day(client, wav)
    # jump to day 7 (checkpoint) by marking intermediate days complete
    db = SessionLocal()
    from app.services import daily
    for d in range(2, 7):
        lesson = daily.start_day(db, d)
        for t in lesson.tasks:
            t.status = "completed"
        db.commit()
        daily.complete_lesson(db, lesson)
    db.close()
    os.environ["FLUENT90_FAKE_TODAY"] = "2099-02-01"
    try:
        today = client.get("/api/today").json()
        assert today["lesson"]["day"] == 7
        assert [t["type"] for t in today["lesson"]["tasks"]] == ["assessment", "vocabulary", "spelling"]
        complete_day(client, wav)
    finally:
        os.environ.pop("FLUENT90_FAKE_TODAY", None)

    # final (day 90) assessment uses the full comparable form and compares to baseline
    from app.services import assessment as A
    db = SessionLocal()
    final = A.create(db, "final", 90)
    assert final.form == "full"
    aid = final.id
    db.close()
    st = complete_assessment(client, aid, wav)
    comp = st["report"]["comparison"]
    assert comp["before_day"] == 1 and comp["after_day"] == 90 and comp["comparable"]
    assert {r["skill"] for r in comp["skills"]} >= {"spelling", "speaking_fluency", "listening"}
    hist = client.get("/api/assessments").json()
    ids = [h["id"] for h in hist if h["status"] == "completed"]
    r = client.get(f"/api/assessments/compare?before={ids[0]}&after={aid}").json()
    assert r["after_day"] == 90


def test_incomplete_task_is_not_marked_completed(client, fake_ai, wav):
    onboard(client, wav)
    lesson = client.get("/api/today").json()["lesson"]
    sp = next(t for t in lesson["tasks"] if t["type"] == "spelling")
    detail = client.get(f"/api/tasks/{sp['id']}").json()
    first = detail["content"]["items"][0]
    r = client.post(f"/api/tasks/{sp['id']}/spelling/answer", json={"key": first["key"], "value": "zzz"}).json()
    assert r["task_completed"] is False
    # saving UI state (pause) doesn't complete it either
    client.post(f"/api/tasks/{sp['id']}/state", json={"state": {"index": 1}})
    assert client.get(f"/api/tasks/{sp['id']}").json()["status"] == "in_progress"
    # too-short speaking recording does not complete speaking
    spk = next(t for t in lesson["tasks"] if t["type"] == "speaking")
    r = client.post(f"/api/tasks/{spk['id']}/speaking/record", files={"audio": ("a.wav", wav, "audio/wav")}).json()
    assert r["task_completed"] is False


def test_ai_failure_is_reported_not_faked(client, fake_ai, wav):
    onboard(client, wav)
    lesson = client.get("/api/today").json()["lesson"]
    spk = next(t for t in lesson["tasks"] if t["type"] == "speaking")
    # transcription succeeds (audio model), then evaluation fails on every retry
    orig = fake_ai.chat

    def failing(body):
        if "Speaking Evaluator" in body["messages"][0]["content"]:
            return "{not valid"
        return orig(body)
    fake_ai.chat = failing
    r = client.post(f"/api/tasks/{spk['id']}/speaking/record", files={"audio": ("a.wav", long_wav(70), "audio/wav")}).json()
    assert r["attempt"]["evaluation"] is None and r["attempt"]["evaluation_error"]
    assert r["task_completed"] is False
    fake_ai.chat = orig
    r = client.post(f"/api/tasks/{spk['id']}/speaking/retry/0").json()
    assert r["attempt"]["evaluation"] and r["task_completed"] is True


def test_transcript_only_mode_is_labelled(client, fake_ai, wav):
    fake_ai.audio_supported = False
    fake_ai.transcript = "The quick brown fox jumps over the lazy dog near the riverbank."
    caps = client.post("/api/settings/test").json()
    assert caps["transcription_endpoint"]["ok"] is True and caps["audio_input"]["ok"] is False
    st = client.post("/api/onboarding/start").json()
    st = complete_assessment(client, st["id"], wav, intro=True)
    skills = st["report"]["skills"]
    assert skills["pronunciation"]["score"] is None and skills["pronunciation"]["basis"] == "unavailable"
    assert skills["accent_intelligibility"]["basis"] == "objective"
    assert st["report"]["pronunciation_basis"] == "transcript"


def test_change_models_and_api_errors(client, fake_ai):
    r = client.put("/api/settings/models", json={"text": {"model": "my-cheap-model", "temperature": 0.5, "max_tokens": 1000}})
    assert r.status_code == 200
    assert next(m for m in r.json()["models"] if m["role"] == "text")["model"] == "my-cheap-model"
    client.post("/api/settings/test")
    assert "my-cheap-model" in fake_ai.models_used()
    # key never returned in clear text
    client.put("/api/settings/connection", json={"api_key": "sk-supersecret-9999"})
    s = client.get("/api/settings").json()
    assert "supersecret" not in str(s) and s["connection"]["api_key_masked"].endswith("9999")
    # the new key is used immediately for subsequent server-side requests
    client.post("/api/settings/test")
    assert fake_ai.requests[-1]["auth"] == "Bearer sk-supersecret-9999"


def test_ai_unavailable_during_generation_shows_error_and_retry(client, fake_ai, wav):
    baseline_only(client, wav)
    from app.ai.config_store import set_setting
    db = SessionLocal()
    set_setting(db, "prepared_day:1", {})  # nothing prepared in advance → must generate live
    db.close()
    fake_ai.fail_next = 10_000
    lesson = client.post("/api/programme/start").json()["lesson"]
    errs = [t for t in lesson["tasks"] if t["generation"] == "error"]
    assert errs and all("HTTP 500" in t["generation_error"] for t in errs)
    # tasks that need no AI (speaking, pronunciation, conversation scenario) are still available
    assert any(t["generation"] == "ready" for t in lesson["tasks"])
    fake_ai.fail_next = 0
    client.post(f"/api/tasks/{errs[0]['id']}/retry-generation")
    assert client.get(f"/api/tasks/{errs[0]['id']}").json()["generation"] == "ready"


def test_backup_and_restore(client, fake_ai, wav):
    onboard(client, wav)
    b = client.post("/api/backups", json={"include_audio": True}).json()
    data = client.get(f"/api/backups/{b['name']}").content
    # destroy progress, then restore
    db = SessionLocal()
    db.query(PlanDay).delete()
    db.commit()
    db.close()
    r = client.post("/api/backups/restore", files={"file": ("b.zip", data, "application/zip")})
    assert r.status_code == 200, r.text
    assert len(client.get("/api/plan").json()["days"]) == 90
    assert client.post("/api/backups/restore", files={"file": ("x.zip", b"nope", "application/zip")}).status_code == 400


def test_conversation_start_is_idempotent_under_concurrency(client, fake_ai, wav):
    from concurrent.futures import ThreadPoolExecutor
    onboard(client, wav)
    conv = next(t for t in client.get("/api/today").json()["lesson"]["tasks"] if t["type"] == "conversation")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda _: client.post(f"/api/tasks/{conv['id']}/conversation/start"), range(4)))
    msgs = client.get(f"/api/tasks/{conv['id']}").json()["messages"]
    assert len(msgs) == 1 and msgs[0]["role"] == "assistant"


def test_american_accent_goal(client, fake_ai, wav):
    from app.content.curriculum_bank import AMERICAN_PRONUNCIATION
    from app.services.curriculum import pronunciation_focus_for
    american = {p[0] for p in AMERICAN_PRONUNCIATION}
    assert pronunciation_focus_for(2, "en-US") in american and pronunciation_focus_for(3, "en-US") not in american
    assert not any(pronunciation_focus_for(d, "clarity") in american for d in range(1, 91))

    client.post("/api/settings/test")
    st = client.post("/api/onboarding/start").json()
    # the intro can set the goal; the report keeps clarity and accent match separate
    client.post(f"/api/assessments/{st['id']}/intro", json={"accent_goal": "en-US", "reference_accent": "en-US"})
    st = complete_assessment(client, st["id"], wav)
    pron = st["report"]["skills"]["pronunciation"]
    assert pron["evidence"]["target_accent_match"] == 55.0
    assert pron["score"] != 55.0  # accent match is not mixed into the clarity score
    plan = client.get("/api/plan").json()
    assert sum(d["pronunciation_focus"] in american for d in plan["days"]) == 45
    # American drills reach the daily task and its analysis
    lesson = client.post("/api/programme/start").json()["lesson"]
    pt = next(t for t in lesson["tasks"] if t["type"] == "pronunciation")
    r = client.post(f"/api/tasks/{pt['id']}/pronunciation/0", files={"audio": ("a.wav", wav, "audio/wav")}).json()
    assert r["result"]["scores"]["target_accent_match"] == 55
    # switching back to clarity re-plans unstarted days without touching started ones
    client.put("/api/settings/preferences", json={"accent_goal": "clarity"})
    days = client.get("/api/plan").json()["days"]
    assert not any(d["pronunciation_focus"] in american for d in days if d["status"] == "upcoming")
    assert client.get("/api/settings").json()["preferences"]["accent_goal"] == "clarity"


def test_break_pauses_programme_keeps_streak_and_moves_finish_date(client, fake_ai, wav):
    baseline_only(client, wav)
    os.environ["FLUENT90_FAKE_TODAY"] = "2099-03-01"
    try:
        client.post("/api/programme/start")
        complete_day(client, wav)                      # day 1 done on Mar 1
        sched = client.get("/api/today").json()["schedule"]
        assert sched["days_completed"] == 1 and sched["days_shifted"] == 0
        r = client.post("/api/break/start", json={"reason": "travel"}).json()
        assert r["state"] == "on_break" and r["schedule"]["on_break"]["reason"] == "travel"
        os.environ["FLUENT90_FAKE_TODAY"] = "2099-03-06"   # 5 days later, still on break
        t = client.get("/api/today").json()
        assert t["state"] == "on_break"
        db = SessionLocal()
        assert db.scalar(select(func.count()).select_from(DailyLesson)) == 1  # no day generated during break
        db.close()
        r = client.post("/api/break/end").json()          # resume on Mar 6
        assert r["state"] == "active" and r["lesson"]["day"] == 2
        assert r["streak"]["current"] == 1                 # break days did not reset the streak
        complete_day(client, wav)
        t = client.get("/api/today").json()
        assert t["streak"]["current"] == 2                 # Mar 1 + Mar 6 (Mar 2-5 were break days)
        s = t["schedule"]
        # Day 1 on Mar 1, break Mar 2-5, Day 2 on Mar 6 → Day 90 moves 4 days later
        assert s["original_finish"] == "2099-05-29" and s["projected_finish"] == "2099-06-02" and s["days_shifted"] == 4
        assert s["break_days"] == 4
        assert client.post("/api/break/end").status_code == 400
    finally:
        os.environ.pop("FLUENT90_FAKE_TODAY", None)


def test_programme_waits_for_start(client, fake_ai, wav):
    client.post("/api/settings/test")
    st = client.post("/api/onboarding/start").json()
    complete_assessment(client, st["id"], wav, intro=True)
    os.environ["FLUENT90_FAKE_TODAY"] = "2099-04-01"
    try:
        # days pass after the baseline: nothing starts, no lessons are generated
        for d in ("2099-04-01", "2099-04-05"):
            os.environ["FLUENT90_FAKE_TODAY"] = d
            t = client.get("/api/today").json()
            assert t["state"] == "ready_to_start" and "lesson" not in t
        assert t["schedule"]["not_started"] and t["schedule"]["projected_finish"] == "2099-07-03"
        assert client.post("/api/break/start", json={}).status_code == 400
        db = SessionLocal()
        assert db.scalar(select(func.count()).select_from(DailyLesson)) == 0
        db.close()
        # pressing Start on Apr 5 makes that Day 1; Day 90 = Jul 3
        r = client.post("/api/programme/start").json()
        assert r["state"] == "active" and r["lesson"]["day"] == 1 and r["lesson"]["started_on"] == "2099-04-05"
        assert r["schedule"]["original_finish"] == "2099-07-03"
        # pressing it again is harmless
        assert client.post("/api/programme/start").json()["lesson"]["day"] == 1
    finally:
        os.environ.pop("FLUENT90_FAKE_TODAY", None)


def test_start_reuses_prepared_day1_and_redates_it(client, fake_ai, wav):
    onboard(client, wav)  # starts Day 1 today
    from app.models import LearningPlan
    db = SessionLocal()
    db.query(LearningPlan).update({"started_on": None})  # simulate a Day 1 prepared before Start existed
    db.commit()
    db.close()
    os.environ["FLUENT90_FAKE_TODAY"] = "2099-05-10"
    try:
        assert client.get("/api/today").json()["state"] == "ready_to_start"
        r = client.post("/api/programme/start").json()
        assert r["lesson"]["day"] == 1 and r["lesson"]["started_on"] == "2099-05-10"
        assert len(r["lesson"]["tasks"]) == 7  # prepared exercises kept, not regenerated
        db = SessionLocal()
        assert db.scalar(select(func.count()).select_from(DailyLesson)) == 1
        db.close()
    finally:
        os.environ.pop("FLUENT90_FAKE_TODAY", None)


def test_next_day_is_prepared_ahead_and_still_uses_latest_results(client, fake_ai, wav):
    from app.services.tasks import prepared_for
    baseline_only(client, wav)
    db = SessionLocal()
    assert set(prepared_for(db, 1)) == {"vocabulary", "spelling", "listening", "grammar"}  # ready before Start
    db.close()
    os.environ["FLUENT90_FAKE_TODAY"] = "2099-08-01"
    try:
        client.post("/api/programme/start")
        db = SessionLocal()
        assert prepared_for(db, 1) == {}                      # Day 1 consumed its prepared content
        day2 = prepared_for(db, 2)                            # Day 2 prepared while doing Day 1
        assert set(day2) == {"vocabulary", "spelling", "listening", "grammar"}
        prepared_words = [c["word"] for c in day2["vocabulary"]["cards"]]
        listening_title = day2["listening"]["title"]
        db.close()
        complete_day(client, wav)                             # Day 1: every spelling answer wrong first time
        misspelled = {w["word"] for w in client.get("/api/progress/notebook").json()["spelling"]}

        os.environ["FLUENT90_FAKE_TODAY"] = "2099-08-02"
        n_before = len(fake_ai.requests)
        lesson = client.get("/api/today").json()["lesson"]
        assert lesson["day"] == 2 and all(t["generation"] == "ready" for t in lesson["tasks"])
        day2_gen = [r for r in fake_ai.requests[n_before:]]
        tasks = {t["type"]: client.get(f"/api/tasks/{t['id']}").json() for t in lesson["tasks"]}
        # prepared AI content was used (no wait) ...
        new_words = [w["word"] for w in tasks["vocabulary"]["view"]["new_words"]]
        assert new_words and set(new_words) <= set(prepared_words)
        assert tasks["listening"]["content"]["title"] == listening_title
        # ... and Day 1 results still shaped Day 2: yesterday's words and misspellings come back for review
        assert tasks["vocabulary"]["view"]["review_words"]
        assert any(i.get("review") for i in tasks["spelling"]["content"]["items"])
        assert any(i.get("review") for i in tasks["grammar"]["content"]["items"])  # "From your speaking"
        assert misspelled
        # only Day 3's background preparation talks to the AI now, not Day 2's start
        db = SessionLocal()
        assert set(prepared_for(db, 3)) == {"vocabulary", "spelling", "listening", "grammar"}
        db.close()
        assert len(day2_gen) == 4  # only the 4 Day-3 preparation calls
    finally:
        os.environ.pop("FLUENT90_FAKE_TODAY", None)


def test_generation_interrupted_by_closing_the_app_is_resumed(client, fake_ai, wav):
    onboard(client, wav)
    lesson = client.get("/api/today").json()["lesson"]
    gid = next(t["id"] for t in lesson["tasks"] if t["type"] == "grammar")
    db = SessionLocal()
    t = db.get(DailyTask, gid)
    t.content = {"generation": "pending"}  # as if the app was closed mid-generation
    db.commit()
    db.close()
    reset_engine()  # "restart"
    lesson = client.get("/api/today").json()["lesson"]
    assert next(t for t in lesson["tasks"] if t["id"] == gid)["generation"] == "ready"
