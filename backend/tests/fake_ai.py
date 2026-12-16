"""A fake OpenAI-compatible provider used by tests (httpx MockTransport).

It answers each Fluent90 agent with schema-valid JSON so the full application flow can be tested
offline. It records every request so tests can assert on models used and payload contents.
"""
from __future__ import annotations

import itertools
import json
import re

import httpx

PROBE = "The quick brown fox jumps over the lazy dog near the riverbank."
_counter = itertools.count(1)


class FakeAI:
    def __init__(self):
        self.requests: list[dict] = []
        self.fail_next = 0  # number of upcoming requests that return HTTP 500
        self.fail_status = 500
        self.audio_supported = True
        self.transcript = "Um, so, the quick brown fox, like, jumps over the lazy dog near the riverbank. Actually it was fine."

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def models_used(self) -> list[str]:
        return [r["body"].get("model") for r in self.requests if r["path"].endswith("/chat/completions")]

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        body = {}
        if request.headers.get("content-type", "").startswith("application/json"):
            body = json.loads(request.content or b"{}")
        self.requests.append({"path": path, "body": body, "auth": request.headers.get("authorization")})
        if self.fail_next > 0:
            self.fail_next -= 1
            return httpx.Response(self.fail_status, json={"error": {"message": "upstream failure"}})
        if path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": m} for m in ("gemini-4-neon", "gpt-5-4-nano", "gpt-5-4-mini")]})
        if path.endswith("/audio/transcriptions"):
            return httpx.Response(200, json={"text": self.transcript})
        if path.endswith("/audio/speech"):
            return httpx.Response(200, content=b"ID3" + b"\x00" * 800, headers={"content-type": "audio/mpeg"})
        if path.endswith("/chat/completions"):
            content = self.chat(body)
            if content is None:
                return httpx.Response(400, json={"error": {"message": "audio input not supported by this model"}})
            return httpx.Response(200, json={"model": body["model"], "choices": [{"message": {"role": "assistant", "content": content}}]})
        return httpx.Response(404, json={"error": {"message": "not found"}})

    # ------------------------------------------------------------------ chat
    def chat(self, body: dict) -> str | None:
        msgs = body["messages"]
        system = msgs[0]["content"] if msgs[0]["role"] == "system" else ""
        last = msgs[-1]["content"]
        has_audio = isinstance(last, list) and any(p.get("type") == "input_audio" for p in last)
        if has_audio and not self.audio_supported:
            return None
        user = last if isinstance(last, str) else " ".join(p.get("text", "") for p in last if isinstance(p, dict))
        role = re.search(r"# Role: ([A-Za-z ]+)", system)
        role = role.group(1).strip() if role else ""
        n = int(m.group(1)) if (m := re.search(r"(?:Create|Choose) (\d+)", user)) else 5

        if not role:
            return "ready"
        if role.startswith("Verbatim transcriber"):
            return json.dumps({"transcript": self.transcript})
        if role.startswith("Pronunciation Coach"):
            return json.dumps({"heard_text": PROBE, "scores": {"word_pronunciation": 72, "syllable_clarity": 70, "word_stress": 60,
                               "rhythm": 65, "intonation": None, "consonant_clarity": 75, "vowel_clarity": 68,
                               "intelligibility": 80, "consistency": 70,
                               "target_accent_match": 55 if "ACCENT GOAL" in user else None},
                               "unavailable": ["intonation: recording too short"],
                               "word_issues": [{"word": "riverbank", "heard_as": "riverbunk", "issue": "vowel", "tip": "open the a"}],
                               "strengths": ["Clear consonants in 'quick brown'"], "improvements": ["Stress RIV-er-bank"],
                               "drills": ["bank / bunk"]})
        if role.startswith("Speaking Evaluator"):
            return json.dumps({"summary": "Clear answer with some fillers.",
                               "scores": {"fluency": 62, "grammar": 70, "vocabulary": 66, "sentence_formation": 64, "coherence": 72},
                               "grammar_errors": [{"original": "I am facing one issue in API", "corrected": "I'm facing an issue with the API",
                                                   "category": "articles", "explanation": "Use 'an issue with'."}],
                               "improved_sentences": [{"original": "I am facing one issue in API.", "improved": "I'm facing an issue with the API.", "why": "natural collocation"}],
                               "vocabulary_feedback": [], "strengths": ["Good structure"], "improvements": ["Fewer 'like'"],
                               "practice_recommendations": ["Pause instead of 'um'"], "recurring_patterns": ["articles"]})
        if role.startswith("Assessment Rater"):
            if "Score each sentence" in user:
                items = json.loads(user[user.index("["):])
                return json.dumps({"results": [{"index": it["index"], "score": 2, "feedback": "Good"} for it in items]})
            return json.dumps({"fluency": 60, "clarity": 65, "structure": 62, "vocabulary": 63, "grammar": 66,
                               "sentence_formation": 61, "confidence_behaviours": 58,
                               "grammar_errors": [{"original": "I am working here since 2021", "corrected": "I have been working here since 2021",
                                                   "category": "tenses", "explanation": "present perfect continuous"}],
                               "vocabulary_gaps": ["deadline"], "strengths": ["Clear"], "improvements": ["Structure"], "notes": ""})
        if role.startswith("Vocabulary Teacher"):
            if "Evaluate each sentence" in user:
                pairs = json.loads(user[user.index("["):])
                return json.dumps({"results": [{"word": p["word"], "correct": True, "feedback": "Correct use", "improved": p["sentence"]} for p in pairs]})
            words = []
            if "fill details for these exact words:" in user:
                names = user.split("fill details for these exact words:")[1].split("\n")[0].split(",")
                words = [w.strip() for w in names]
            else:
                words = [f"word{next(_counter)}" for _ in range(n)]
            return json.dumps({"words": [{"word": w, "meaning": f"meaning of {w}", "part_of_speech": "adjective",
                                          "pronunciation": "WURD", "example": f"This is {w}.", "usage": "common",
                                          "synonyms": [], "category": "everyday"} for w in words]})
        if role.startswith("Spelling Teacher"):
            if "Diagnose" in user:
                items = json.loads(user[user.index("["):])
                return json.dumps({"results": [{"word": i["word"], "error_pattern": "doubled consonant", "explanation": "x",
                                                "memory_tip": "one collar, two sleeves"} for i in items]})
            return json.dumps({"words": [{"word": w, "meaning_clue": f"clue {w}", "common_misspelling": w[:-1],
                                          "example_sentence": f"I wrote {w} today.", "memory_tip": "tip"}
                                         for w in (f"spellword{next(_counter)}" for _ in range(n))]})
        if role.startswith("Grammar Teacher"):
            if "Judge each" in user:
                items = json.loads(user[user.index("["):])
                return json.dumps({"results": [{"index": i["index"], "correct": True, "feedback": "Good", "model_answer": i["model_answer"]} for i in items]})
            items = []
            for i in range(n):
                if i % 2 == 0:
                    items.append({"type": "mcq", "category": "articles", "prompt": f"I have ___ idea {i}.", "options": ["a", "an", "the"],
                                  "answer": "an", "acceptable_answers": [], "explanation": "vowel sound"})
                else:
                    items.append({"type": "rewrite_natural", "category": "prepositions", "prompt": f"Discuss about it {i}",
                                  "options": [], "answer": "Discuss it", "acceptable_answers": [], "explanation": "no 'about'"})
            return json.dumps({"items": items})
        if role.startswith("Listening Teacher"):
            q = n if (m := re.search(r"Number of questions: (\d+)", user)) is None else int(m.group(1))
            return json.dumps({"title": "Clip", "context": "office", "lines": [{"speaker": "A", "text": "Hello there."}, {"speaker": "B", "text": "Hi!"}],
                               "questions": [{"question": f"Q{i}", "options": ["a", "b", "c", "d"], "answer_index": 1, "type": "detail", "explanation": "b"} for i in range(q)]})
        if role.startswith("Conversation Partner"):
            return "That sounds great! What would you like to order?"
        if role.startswith("Conversation Reviewer"):
            return json.dumps({"overall": "Good conversation.", "corrections": [{"original": "I want one coffee", "improved": "Could I have a coffee?", "why": "polite", "category": "politeness"}],
                               "better_phrases": ["Could I get…"], "strengths": ["Polite"], "improvements": ["Articles"],
                               "scores": {"communication": 80, "grammar": 70, "vocabulary": 72, "naturalness": 68}})
        if role.startswith("Curriculum Planner"):
            return json.dumps({"summary": "Focus on fluency and spelling.", "focus_weights": {"spelling": 1.6, "speaking_fluency": 1.4},
                               "priorities": [{"skill": "speaking_fluency", "weakness": "fillers", "success_measure": "<3/min"}],
                               "phase_focus": ["p1", "p2", "p3"],
                               "custom_topics": [{"phase": 1, "title": "Explaining my last PR", "prompt": "Explain your last pull request."}]})
        if role.startswith("Progress Evaluator"):
            return json.dumps({"headline": "Steady improvement", "changes": [{"skill": "spelling", "explanation": "more correct"}],
                               "recommendations": ["keep going"]})
        return "ok"
