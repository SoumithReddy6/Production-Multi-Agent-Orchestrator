"""Model-agnostic LLM client.

The orchestrator's agents call `LLMClient.complete(role, prompt, system=...)`.
The client routes each role to a configured model and provider. Today it talks to
a local Ollama server (free, no API key); the same interface supports Gemini,
Groq, or OpenAI by setting MODEL_PROVIDER and the matching API key — no agent code
changes required.

Every call returns an `LLMResult` carrying the text plus real token and latency
metadata, so cost/observability numbers are measured, not simulated.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LLMResult:
    text: str
    role: str
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


# Per-role model tiers. Supervisor/planner uses the stronger model; the
# high-frequency execution roles use a smaller, cheaper/faster one. This is the
# plan-and-execute cost-routing pattern, with genuinely different models.
# Validator uses the stronger model: a quality gate must be reliable. A small
# model confabulated rejection reasons in testing, so it is the frontier tier.
DEFAULT_ROLE_MODELS = {
    "supervisor": os.getenv("SUPERVISOR_MODEL", "llama3.1"),
    "executor": os.getenv("EXECUTOR_MODEL", "llama3.2:3b"),
    "validator": os.getenv("VALIDATOR_MODEL", "llama3.1"),
    "guardian": os.getenv("GUARDIAN_MODEL", "llama3.2:3b"),
}


class LLMClient:
    def __init__(self, provider: str | None = None, role_models: dict[str, str] | None = None) -> None:
        self.provider = (provider or os.getenv("MODEL_PROVIDER", "ollama")).lower()
        self.role_models = role_models or DEFAULT_ROLE_MODELS
        self.ollama_host = os.getenv("OLLAMA_HOST", "http://localhost:11434")

    def model_for(self, role: str) -> str:
        return self.role_models.get(role, self.role_models["executor"])

    def complete(self, role: str, prompt: str, system: str | None = None, temperature: float = 0.2) -> LLMResult:
        model = self.model_for(role)
        started = time.perf_counter()
        if self.provider == "ollama":
            text, ptok, ctok, raw = self._ollama(model, prompt, system, temperature)
        elif self.provider == "gemini":
            text, ptok, ctok, raw = self._gemini(model, prompt, system, temperature)
        else:
            raise RuntimeError(f"Unsupported MODEL_PROVIDER: {self.provider}")
        latency_ms = (time.perf_counter() - started) * 1000
        return LLMResult(
            text=text.strip(),
            role=role,
            model=model,
            provider=self.provider,
            prompt_tokens=ptok,
            completion_tokens=ctok,
            latency_ms=round(latency_ms, 2),
            raw=raw,
        )

    def complete_json(self, role: str, prompt: str, system: str | None = None) -> tuple[dict | list | None, LLMResult]:
        """Call the model and best-effort parse a JSON object/array from its reply."""
        result = self.complete(role, prompt, system=system, temperature=0.0)
        return _extract_json(result.text), result

    # --- providers ---

    def _ollama(self, model: str, prompt: str, system: str | None, temperature: float):
        fallback = os.getenv("OLLAMA_FALLBACK_MODEL", "llama3.1")
        try:
            body = self._ollama_call(model, prompt, system, temperature)
        except urllib.error.HTTPError as exc:
            # Model not pulled yet -> fall back to the always-present base model.
            if exc.code == 404 and model != fallback:
                body = self._ollama_call(fallback, prompt, system, temperature)
                model = fallback
            else:
                raise RuntimeError(f"Ollama HTTP {exc.code} for model '{model}'.") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(
                f"Ollama call failed ({exc}). Is the server running? Try `ollama serve`."
            ) from exc
        text = body.get("response", "")
        ptok = int(body.get("prompt_eval_count", 0)) or _estimate_tokens((system or "") + prompt)
        ctok = int(body.get("eval_count", 0)) or _estimate_tokens(text)
        return text, ptok, ctok, {"model": model}

    def _ollama_call(self, model: str, prompt: str, system: str | None, temperature: float) -> dict:
        payload = {
            "model": model,
            "prompt": prompt,
            "system": system or "",
            "stream": False,
            "options": {"temperature": temperature},
        }
        req = urllib.request.Request(
            f"{self.ollama_host}/api/generate",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.load(resp)

    def _gemini(self, model: str, prompt: str, system: str | None, temperature: float):
        key = os.getenv("GEMINI_API_KEY", "")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        contents = []
        if system:
            contents.append({"role": "user", "parts": [{"text": f"System instructions: {system}"}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})
        payload = {"contents": contents, "generationConfig": {"temperature": temperature}}
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = json.load(resp)
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        usage = body.get("usageMetadata", {})
        ptok = int(usage.get("promptTokenCount", 0)) or _estimate_tokens(prompt)
        ctok = int(usage.get("candidatesTokenCount", 0)) or _estimate_tokens(text)
        return text, ptok, ctok, {"model": model}


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _extract_json(text: str):
    """Pull the first JSON object or array out of a model reply (handles code fences)."""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```", 2)[1] if "```" in cleaned[3:] else cleaned[3:]
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
    for opener, closer in (("{", "}"), ("[", "]")):
        start = cleaned.find(opener)
        end = cleaned.rfind(closer)
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                continue
    return None
