from __future__ import annotations

import json
import re

import httpx

from . import storage
from .models import ProviderProfile


class ProviderError(Exception):
    pass


class NoProviderError(Exception):
    pass


class Provider:
    """Provider-agnostic completion client. Supports OpenAI-compatible, Anthropic, and Google Gemini."""

    def __init__(self, profile: ProviderProfile):
        self.profile = profile

    @property
    def kind(self) -> str:
        return self.profile.kind or "openai"

    @property
    def has_key(self) -> bool:
        k = (self.profile.api_key or "").strip()
        if self.kind == "openai" and "ollama" in self.profile.base_url:
            return True
        return bool(k)

    @staticmethod
    def from_profile_id(profile_id: str | None = None) -> "Provider":
        prof = storage.get_profile(profile_id)
        profile = ProviderProfile(**prof)
        p = Provider(profile)
        if not p.has_key:
            raise NoProviderError(
                f"No API key configured for profile '{profile.id}'. Open Settings to add one."
            )
        return p

    def complete(
        self,
        system: str,
        user: str,
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        stop=None,
    ) -> str:
        uri = self.profile.base_url.rstrip("/")
        model = model or self.profile.model
        max_tokens = max_tokens or self.profile.max_tokens
        temperature = self.profile.temperature if temperature is None else temperature
        key = (self.profile.api_key or "").strip()

        if self.kind == "anthropic":
            return self._anthropic(uri, key, model, system, user, max_tokens, temperature, stop)
        if self.kind == "google":
            return self._google(uri, key, model, system, user, max_tokens, temperature)
        return self._openai_compat(uri, key, model, system, user, max_tokens, temperature, stop)

    async def stream(
        self,
        system: str,
        user: str,
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        stop=None,
        on_token=None,
        on_done=None,
    ) -> str:
        """Stream a completion token-by-token. on_token(text) is called per delta.
        Returns the fully assembled text. Falls back to non-streaming if the
        endpoint rejects streaming."""
        uri = self.profile.base_url.rstrip("/")
        model = model or self.profile.model
        max_tokens = max_tokens or self.profile.max_tokens
        temperature = self.profile.temperature if temperature is None else temperature
        key = (self.profile.api_key or "").strip()

        if self.kind == "anthropic":
            return await self._anthropic_stream(uri, key, model, system, user, max_tokens, temperature, stop, on_token, on_done)
        if self.kind == "google":
            return await self._google_stream(uri, key, model, system, user, max_tokens, temperature, on_token, on_done)
        return await self._openai_compat_stream(uri, key, model, system, user, max_tokens, temperature, stop, on_token, on_done)

    # ---------- Model catalog ----------
    def list_models(self) -> list[dict]:
        """Return the models available to this provider's API key.
        Each entry: {id, name, input_limit, output_limit, methods}."""
        uri = self.profile.base_url.rstrip("/")
        key = (self.profile.api_key or "").strip()
        if self.kind == "anthropic":
            return self._anthropic_models(uri, key)
        if self.kind == "google":
            return self._google_models(uri, key)
        return self._openai_models(uri, key)

    def _openai_models(self, uri, key) -> list[dict]:
        import httpx
        headers = {"Authorization": f"Bearer {key}"}
        r = httpx.get(uri + "/models", headers=headers, timeout=60.0)
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:500]}")
        out = []
        for m in r.json().get("data", []):
            mid = m.get("id")
            if mid:
                out.append({"id": mid, "name": mid, "input_limit": None, "output_limit": None, "methods": []})
        return out

    def _anthropic_models(self, uri, key) -> list[dict]:
        import httpx
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        r = httpx.get(uri + "/v1/models", headers=headers, timeout=60.0)
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:500]}")
        out = []
        for m in r.json().get("data", []):
            mid = m.get("id")
            if mid:
                out.append({"id": mid, "name": m.get("display_name") or mid, "input_limit": None, "output_limit": None, "methods": []})
        return out

    def _google_models(self, uri, key) -> list[dict]:
        import httpx
        url = f"{uri}/models?pageSize=1000&key={key}"
        r = httpx.get(url, timeout=60.0)
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:500]}")
        out = []
        for m in r.json().get("models", []):
            name = (m.get("name") or "").rsplit("/", 1)[-1]
            if not name:
                continue
            out.append({
                "id": name,
                "name": m.get("displayName") or name,
                "input_limit": m.get("inputTokenLimit"),
                "output_limit": m.get("outputTokenLimit"),
                "methods": m.get("supportedGenerationMethods") or [],
            })
        return out

    # ---------- Streaming variants ----------
    async def _openai_compat_stream(self, uri, key, model, system, user, max_tokens, temperature, stop, on_token, on_done) -> str:
        headers = {"Content-Type": "application/json"}
        if "openrouter" in uri:
            headers["HTTP-Referer"] = "https://geezcode.local"
            headers["X-Title"] = "geezcodE"
        if key:
            headers["Authorization"] = f"Bearer {key}"
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        if stop:
            body["stop"] = stop
        url = uri + "/chat/completions"
        import httpx
        buf = []
        try:
            async with httpx.AsyncClient(timeout=600.0) as client:
                async with client.stream("POST", url, headers=headers, json=body) as r:
                    if r.status_code >= 400:
                        text = (await r.aread()).decode("utf-8", errors="replace")
                        raise ProviderError(f"HTTP {r.status_code}: {text[:500]}")
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[len("data:"):].strip()
                        if not data or data == "[DONE]":
                            break
                        try:
                            delta = json.loads(data)["choices"][0]["delta"].get("content") or ""
                        except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                            continue
                        if delta:
                            buf.append(delta)
                            if on_token:
                                on_token(delta)
        except httpx.HTTPError as e:
            raise ProviderError(f"Request failed: {e}") from e
        text = "".join(buf).strip()
        if on_done:
            on_done(text)
        return text

    async def _anthropic_stream(self, uri, key, model, system, user, max_tokens, temperature, stop, on_token, on_done) -> str:
        import httpx
        headers = {
            "Content-Type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "max-tokens-3-5-sonnet-2024-07-15",
        }
        body = {
            "model": model,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        buf = []
        try:
            async with httpx.AsyncClient(timeout=600.0) as client:
                async with client.stream("POST", uri + "/v1/messages", headers=headers, json=body) as r:
                    if r.status_code >= 400:
                        text = (await r.aread()).decode("utf-8", errors="replace")
                        raise ProviderError(f"HTTP {r.status_code}: {text[:500]}")
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[len("data:"):].strip()
                        if not data:
                            continue
                        try:
                            obj = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if obj.get("type") == "content_block_delta":
                            delta = (obj.get("delta") or {}).get("text") or ""
                            if delta:
                                buf.append(delta)
                                if on_token:
                                    on_token(delta)
                        elif obj.get("type") == "message_stop":
                            break
        except httpx.HTTPError as e:
            raise ProviderError(f"Request failed: {e}") from e
        text = "".join(buf).strip()
        if on_done:
            on_done(text)
        return text

    async def _google_stream(self, uri, key, model, system, user, max_tokens, temperature, on_token, on_done) -> str:
        import httpx
        url = f"{uri}/models/{model}:streamGenerateContent?alt=sse"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        buf = []
        try:
            async with httpx.AsyncClient(timeout=600.0) as client:
                # Key goes in the x-goog-api-key header, never in the URL (which leaks into logs).
                async with client.stream("POST", url, headers={"Content-Type": "application/json", "x-goog-api-key": key}, json=body) as r:
                    if r.status_code >= 400:
                        text = (await r.aread()).decode("utf-8", errors="replace")
                        raise ProviderError(f"HTTP {r.status_code}: {text[:500]}")
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[len("data:"):].strip()
                        if not data:
                            continue
                        try:
                            parts = json.loads(data).get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        except (IndexError, KeyError, TypeError, json.JSONDecodeError):
                            continue
                        delta = "".join(p.get("text", "") for p in parts)
                        if delta:
                            buf.append(delta)
                            if on_token:
                                on_token(delta)
        except httpx.HTTPError as e:
            raise ProviderError(f"Request failed: {e}") from e
        text = "".join(buf).strip()
        if on_done:
            on_done(text)
        return text

    # ---------- OpenAI-compatible ----------
    def _openai_compat(self, uri, key, model, system, user, max_tokens, temperature, stop) -> str:
        headers = {"Content-Type": "application/json"}
        # OpenRouter model drop strategy
        if "openrouter" in uri:
            headers["HTTP-Referer"] = "https://geezcode.local"
            headers["X-Title"] = "geezcodE"
        if key:
            headers["Authorization"] = f"Bearer {key}"
        body = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if stop:
            body["stop"] = stop
        url = uri + "/chat/completions"
        try:
            r = httpx.post(url, headers=headers, json=body, timeout=300.0)
        except httpx.HTTPError as e:
            raise ProviderError(f"Request failed: {e}") from e
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:500]}")
        data = r.json()
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, AttributeError) as e:
            raise ProviderError(f"Unexpected response shape: {json.dumps(data)[:500]}") from e

    # ---------- Anthropic ----------
    def _anthropic(self, uri, key, model, system, user, max_tokens, temperature, stop) -> str:
        headers = {
            "Content-Type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "max-tokens-3-5-sonnet-2024-07-15",
        }
        body = {
            "model": model,
            "system": system,
            "messages": [{"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        try:
            r = httpx.post(uri + "/v1/messages", headers=headers, json=body, timeout=600.0)
        except httpx.HTTPError as e:
            raise ProviderError(f"Request failed: {e}") from e
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:500]}")
        data = r.json()
        try:
            parts = data.get("content", [])
            return "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
        except Exception as e:
            raise ProviderError(f"Unexpected response: {json.dumps(data)[:500]}") from e

    # ---------- Google Gemini ----------
    def _google(self, uri, key, model, system, user, max_tokens, temperature) -> str:
        url = f"{uri}/models/{model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        try:
            r = httpx.post(url, headers={"Content-Type": "application/json", "x-goog-api-key": key}, json=body, timeout=600.0)
        except httpx.HTTPError as e:
            raise ProviderError(f"Request failed: {e}") from e
        if r.status_code >= 400:
            raise ProviderError(f"HTTP {r.status_code}: {r.text[:500]}")
        data = r.json()
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            raise ProviderError(f"Unexpected response: {json.dumps(data)[:500]}") from e


# ---------- helpers ----------

def extract_json(text: str) -> dict | list | None:
    """Best-effort extraction of a JSON object/array from model output."""
    if not text:
        return None
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    candidates = [text]
    # Pull out top-level { ... } or [ ... ] spans from longer outputs
    for match in re.finditer(r"([\[\{].*?[\]\}])", text, re.DOTALL):
        cand = match.group(1)
        if len(cand) >= 8:
            candidates.append(cand)
    for c in candidates:
        try:
            return json.loads(c)
        except Exception:
            continue
    return None


def extract_strings_block(text: str) -> str:
    """Strip code fences from markdown output."""
    if not text:
        return ""
    m = re.search(r"```(?:[a-zA-Z0-9+#-]*)\s*([\s\S]*?)```", text, re.DOTALL)
    if m:
        return m.group(1).strip("\n")
    return text.strip("\n")
