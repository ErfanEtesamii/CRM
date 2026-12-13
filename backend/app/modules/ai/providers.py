"""LLM provider interface (SPEC 12.6). The CRM never depends on a vendor: a provider is a small class."""
from dataclasses import dataclass, field
import json
import logging
import re

import httpx

log = logging.getLogger(__name__)


@dataclass
class LLMResult:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0


class LLMError(Exception):
    pass


class LLMProvider:
    name = "base"

    async def complete(self, system: str, prompt: str, *, task: str = "", max_tokens: int = 600) -> LLMResult:  # pragma: no cover - interface
        raise NotImplementedError


class FakeProvider(LLMProvider):
    """Deterministic provider used by tests and the owner demo. `canned[task]` overrides the default answer."""
    name = "fake"

    def __init__(self, canned: dict | None = None):
        self.canned = canned or {}
        self.calls: list[tuple[str, str, str]] = []

    async def complete(self, system, prompt, *, task="", max_tokens=600):
        self.calls.append((task, system, prompt))
        if task in self.canned:
            out = self.canned[task]
            out = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
        elif task == "summary":
            lines = [ln.strip("- ").strip() for ln in prompt.splitlines() if ln.strip().startswith("-")][:5]
            out = "\n".join(f"• {ln}" for ln in (lines or ["اطلاعات کافی برای خلاصه وجود ندارد"]))
        elif task == "next_action":
            out = json.dumps({"action": "تماس بگیرید و وضعیت را بپرسید", "reason": "مدتی است فعالیتی ثبت نشده است"}, ensure_ascii=False)
        elif task == "draft":
            out = "سلام، از اعتماد شما سپاسگزاریم. همکاران ما در فرازهنر در خدمتتان هستند."
        elif task == "ask":
            out = json.dumps({"report": "sales", "params": {"period": "this_month"}, "filter": None}, ensure_ascii=False)
        elif task == "names":
            out = "[]"
        else:
            out = ""
        return LLMResult(out, tokens_in=max(len(prompt) // 4, 1), tokens_out=max(len(out) // 4, 1))


class OpenAICompatProvider(LLMProvider):
    """Any server that speaks the OpenAI chat-completions API (OpenAI, OpenRouter, a local vLLM/Ollama gateway)."""
    name = "openai"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 45.0, post=None):
        self.base_url, self.api_key, self.model, self.timeout = base_url.rstrip("/"), api_key, model, timeout
        self._post = post

    async def _do(self, url, headers, body):
        if self._post is not None:
            return await self._post(url, headers, body)
        async with httpx.AsyncClient(timeout=self.timeout) as c:
            r = await c.post(url, headers=headers, json=body)
            r.raise_for_status()
            return r.json()

    async def complete(self, system, prompt, *, task="", max_tokens=600):
        try:
            data = await self._do(f"{self.base_url}/chat/completions", {"Authorization": f"Bearer {self.api_key}"},
                                  {"model": self.model, "max_tokens": max_tokens, "temperature": 0.2,
                                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            text = data["choices"][0]["message"]["content"]
            u = data.get("usage") or {}
            return LLMResult(text, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)))
        except Exception as e:  # noqa: BLE001 - never leak the key through an error message
            raise LLMError("پاسخی از سرویس هوش مصنوعی دریافت نشد") from e


def parse_json(text: str):
    """The model may wrap JSON in prose or code fences; take the first object/array."""
    m = re.search(r"(\{.*\}|\[.*\])", text or "", re.S)
    if not m:
        raise LLMError("پاسخ هوش مصنوعی قابل فهم نبود")
    try:
        return json.loads(m.group(1))
    except ValueError as e:
        raise LLMError("پاسخ هوش مصنوعی قابل فهم نبود") from e
