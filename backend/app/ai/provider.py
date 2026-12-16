"""OpenAI-compatible provider abstraction.

Every network call to the AI provider goes through this module. It handles:
- retries with exponential backoff on timeouts / 429 / 5xx
- JSON-structured output validated with Pydantic (with one repair attempt)
- audio input via OpenAI-style `input_audio` content parts (only used when the
  capability probe has verified that the configured audio model accepts audio)
- /audio/transcriptions and /audio/speech endpoints
The API key is read server-side only and never logged.
"""
from __future__ import annotations

import base64
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ..config import get_settings, read_secret

log = logging.getLogger("fluent90.ai")
T = TypeVar("T", bound=BaseModel)


class AIError(Exception):
    """Raised when the provider cannot fulfil a request. Message is safe to show to the user."""

    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class AINotConfigured(AIError):
    pass


@dataclass
class ChatResult:
    content: str
    model: str
    usage: dict
    finish_reason: str | None = None


def _extract_json(text: str) -> Any:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
        if start < 0:
            raise
        end = max(text.rfind("}"), text.rfind("]"))
        return json.loads(text[start : end + 1])


DEFAULT_TRANSPORT: httpx.BaseTransport | None = None  # tests inject a mock transport here


class AIProvider:
    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 timeout: float | None = None, max_retries: int | None = None,
                 transport: httpx.BaseTransport | None = None):
        s = get_settings()
        self.base_url = (base_url or read_secret("IQ_API_BASE_URL") or s.iq_api_base_url).rstrip("/")
        for suffix in ("/chat/completions",):
            if self.base_url.endswith(suffix):
                self.base_url = self.base_url[: -len(suffix)]
        self._api_key = api_key if api_key is not None else read_secret("IQ_API_KEY")
        self.timeout = timeout or s.ai_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else s.ai_max_retries
        self._transport = transport or DEFAULT_TRANSPORT

    @property
    def configured(self) -> bool:
        return bool(self._api_key) and bool(self.base_url)

    # ------------------------------------------------------------------ HTTP core
    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.timeout, transport=self._transport)

    def _request(self, method: str, path: str, *, json_body: dict | None = None,
                 files: dict | None = None, data: dict | None = None, raw: bool = False):
        if not self.base_url:
            raise AINotConfigured("AI provider base URL is not configured. Set IQ_API_BASE_URL in .env or in Settings.")
        if not self._api_key:
            raise AINotConfigured("AI provider API key is not configured. Add it in Settings → AI configuration.")
        url = f"{self.base_url}{path}"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        last_err: AIError | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with self._client() as c:
                    r = c.request(method, url, headers=headers, json=json_body, files=files, data=data)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last_err = AIError(f"Network error contacting AI provider: {type(e).__name__}", retryable=True)
            else:
                if r.status_code < 400:
                    return r if raw else r.json()
                msg = r.text[:500]
                try:
                    msg = r.json().get("error", {}).get("message", msg)
                except Exception:
                    pass
                retryable = r.status_code in (408, 409, 429) or r.status_code >= 500
                last_err = AIError(f"AI provider returned HTTP {r.status_code}: {msg}",
                                   status=r.status_code, retryable=retryable)
                if not retryable:
                    raise last_err
            if attempt < self.max_retries:
                delay = min(2 ** attempt, 8)
                log.warning("AI request %s failed (%s); retrying in %ss", path, last_err, delay)
                time.sleep(delay)
        assert last_err is not None
        raise last_err

    # ------------------------------------------------------------------ chat
    def chat(self, model: str, messages: list[dict], *, temperature: float | None = None,
             max_tokens: int | None = None, json_mode: bool = False) -> ChatResult:
        body: dict[str, Any] = {"model": model, "messages": messages}
        if temperature is not None:
            body["temperature"] = temperature
        if max_tokens:
            body["max_tokens"] = max_tokens
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        try:
            data = self._request("POST", "/chat/completions", json_body=body)
        except AIError as e:
            # Some models reject response_format / temperature; retry once without them.
            if e.status == 400 and (json_mode or temperature is not None):
                body.pop("response_format", None)
                body.pop("temperature", None)
                data = self._request("POST", "/chat/completions", json_body=body)
            else:
                raise
        try:
            content = data["choices"][0]["message"]["content"] or ""
            finish = data["choices"][0].get("finish_reason")
        except (KeyError, IndexError, TypeError) as e:
            raise AIError(f"Unexpected response shape from provider: {str(data)[:200]}") from e
        if isinstance(content, list):  # some providers return content parts
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return ChatResult(content=content, model=data.get("model", model), usage=data.get("usage", {}),
                          finish_reason=finish)

    def chat_json(self, model: str, system: str, user: str | list, schema: type[T], *,
                  temperature: float | None = None, max_tokens: int | None = None,
                  history: list[dict] | None = None) -> tuple[T, str]:
        """Chat call whose reply must validate against `schema`. Returns (parsed, model_used)."""
        schema_hint = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        sys = (f"{system}\n\nRespond ONLY with a JSON object that validates against this JSON Schema "
               f"(no markdown, no commentary):\n{schema_hint}")
        messages = [{"role": "system", "content": sys}, *(history or []), {"role": "user", "content": user}]
        res = self.chat(model, messages, temperature=temperature, max_tokens=max_tokens, json_mode=True)
        if res.finish_reason == "length":
            # Output was cut off (models with internal reasoning count those tokens too): retry with more room.
            bigger = min(32000, (max_tokens or 4000) * 2)
            log.warning("AI output truncated at max_tokens=%s; retrying with %s", max_tokens, bigger)
            max_tokens = bigger
            res = self.chat(model, messages, temperature=temperature, max_tokens=max_tokens, json_mode=True)
        try:
            return schema.model_validate(_extract_json(res.content)), res.model
        except (ValidationError, json.JSONDecodeError, ValueError) as err:
            repair = messages + [
                {"role": "assistant", "content": res.content},
                {"role": "user", "content": f"That reply did not validate: {str(err)[:800]}. "
                                            "Return the corrected JSON object only."},
            ]
            res2 = self.chat(model, repair, temperature=temperature, max_tokens=max_tokens, json_mode=True)
            try:
                return schema.model_validate(_extract_json(res2.content)), res2.model
            except (ValidationError, json.JSONDecodeError, ValueError) as err2:
                raise AIError(f"AI returned output that failed validation twice: {str(err2)[:300]}") from err2

    @staticmethod
    def audio_part(wav_bytes: bytes, fmt: str = "wav") -> dict:
        return {"type": "input_audio",
                "input_audio": {"data": base64.b64encode(wav_bytes).decode(), "format": fmt}}

    # ------------------------------------------------------------------ audio endpoints
    def transcribe(self, model: str, wav_bytes: bytes, prompt: str | None = None) -> str:
        data = {"model": model, "response_format": "json", "language": "en"}
        if "diarize" in model:
            # Diarization models reject `prompt` and require a chunking strategy for longer audio.
            data["chunking_strategy"] = "auto"
        elif prompt:
            data["prompt"] = prompt
        res = self._request("POST", "/audio/transcriptions",
                            files={"file": ("speech.wav", wav_bytes, "audio/wav")}, data=data)
        text = res.get("text") if isinstance(res, dict) else None
        if text is None:
            raise AIError("Transcription endpoint returned no text")
        return text

    def speech(self, model: str, text: str, voice: str = "alloy", speed: float = 1.0) -> bytes:
        r = self._request("POST", "/audio/speech", json_body={
            "model": model, "input": text, "voice": voice, "response_format": "mp3", "speed": speed,
        }, raw=True)
        if not r.content or len(r.content) < 200:
            raise AIError("Speech endpoint returned no audio")
        return r.content

    def list_models(self) -> list[str]:
        data = self._request("GET", "/models")
        items = data.get("data", []) if isinstance(data, dict) else []
        return sorted({m.get("id") for m in items if isinstance(m, dict) and m.get("id")})
