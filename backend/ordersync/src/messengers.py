"""Telegram and/or Bale behind one "bot API" object (CRM addition).

Bale's Bot API is Telegram compatible, so TelegramNotifier and the customer
SMS panel keep working unchanged: a Bale chat is written "bale:<chat id>" and
every call for such a chat goes to Bale, everything else to Telegram. Updates
of both bots are merged into one stream with its own running update_id.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

from src.config import settings
from src.logger import get_logger

log = get_logger(__name__)

TELEGRAM_BASE = "https://api.telegram.org"
BALE_BASE = "https://tapi.bale.ai"
BALE_PREFIX = "bale:"


def parse_chat_id(raw: str):
    """int, "@channel", "bale:<int|@channel>" or None when unusable."""
    raw = (raw or "").strip()
    if raw.startswith(BALE_PREFIX):
        rest = raw[len(BALE_PREFIX):]
        return raw if rest.startswith("@") or rest.lstrip("-").isdigit() else None
    if raw.startswith("@"):
        return raw
    try:
        return int(raw)
    except ValueError:
        return None


def bale_chat_ids() -> list[str]:
    out = []
    for i in range(1, 11):
        value = os.getenv(f"BALE_CHAT_ID_{i}", "").strip()
        if value:
            out.append(value if value.startswith(BALE_PREFIX) else BALE_PREFIX + value)
    return out


def bale_chat_names() -> dict[str, str]:
    names = {}
    for i in range(1, 11):
        cid, name = os.getenv(f"BALE_CHAT_ID_{i}", "").strip(), os.getenv(f"BALE_CHAT_NAME_{i}", "").strip()
        if cid and name:
            names[cid if cid.startswith(BALE_PREFIX) else BALE_PREFIX + cid] = name
    return names


def has_token() -> bool:
    return bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip() or os.getenv("BALE_BOT_TOKEN", "").strip())


class MessengerClient:
    """Quacks like the httpx.Client TelegramNotifier posts to: post("/method", json=...)."""

    def __init__(self, telegram_token: str = "", bale_token: str = "", timeout: float = 15.0,
                 state_path: str | Path | None = None) -> None:
        self._clients: dict[str, httpx.Client] = {}
        if telegram_token:
            self._clients["telegram"] = httpx.Client(base_url=f"{TELEGRAM_BASE}/bot{telegram_token}", timeout=timeout)
        if bale_token:
            self._clients["bale"] = httpx.Client(base_url=f"{BALE_BASE}/bot{bale_token}", timeout=timeout)
        self._state_path = Path(state_path) if state_path else Path(settings.db_path).resolve().parent / "messenger_offsets.json"

    @classmethod
    def from_env(cls) -> "MessengerClient":
        return cls(os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("BALE_BOT_TOKEN", "").strip())

    def close(self) -> None:
        for client in self._clients.values():
            client.close()

    def post(self, path: str, json: dict | None = None) -> httpx.Response:
        method, body = path.lstrip("/"), dict(json or {})
        if method == "getUpdates":
            return self._updates(path, body)
        if method == "getMe" or method == "setMyCommands":
            return self._any(path, body)
        transport = "telegram"
        for key in ("chat_id", "callback_query_id"):
            value = body.get(key)
            if isinstance(value, str) and value.startswith(BALE_PREFIX):
                transport, body[key] = "bale", value[len(BALE_PREFIX):]
        client = self._clients.get(transport)
        if client is None:
            return self._reply(path, 400, {"ok": False, "description": f"{transport} bot token is not set"})
        return client.post(path, json=body or None)

    # -- helpers -------------------------------------------------------
    @staticmethod
    def _reply(path: str, status: int, payload: dict) -> httpx.Response:
        return httpx.Response(status, json=payload, request=httpx.Request("POST", f"https://messenger.local{path}"))

    def _any(self, path: str, body: dict) -> httpx.Response:
        """Succeeds when at least one configured bot accepts the call."""
        good, last, error = None, None, None
        for client in self._clients.values():
            try:
                resp = client.post(path, json=body or None)
            except httpx.TransportError as exc:
                error = exc
                continue
            last = resp
            if resp.status_code == 200:
                good = good or resp
        if good is not None or last is not None:
            return good if good is not None else last
        if error is not None:
            raise error
        return self._reply(path, 400, {"ok": False, "description": "no bot token is set"})

    def _load(self) -> dict:
        try:
            return json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _updates(self, path: str, body: dict) -> httpx.Response:
        state = self._load()
        seeding = body.get("offset") == -1
        merged, errors = [], []
        for name, client in self._clients.items():
            request = dict(body)
            if seeding or name not in state:
                request["offset"] = -1
            else:
                request["offset"] = int(state[name]) + 1
            try:
                resp = client.post(path, json=request)
                data = resp.json()
                if resp.status_code != 200 or not data.get("ok"):
                    errors.append(f"{name}: HTTP {resp.status_code}")
                    continue
            except (httpx.TransportError, ValueError) as exc:
                errors.append(f"{name}: {type(exc).__name__}")
                continue
            results = data.get("result") or []
            if results:
                state[name] = results[-1]["update_id"]
            else:
                state.setdefault(name, 0)
            # a bot seen for the first time only fast-forwards past its backlog
            if seeding or request["offset"] == -1:
                continue
            merged.extend(self._tag(name, u) for u in results)
        if len(errors) == len(self._clients) and errors:
            return self._reply(path, 400, {"ok": False, "description": "; ".join(errors)})
        counter = int(state.get("counter", 0))
        for update in merged:
            counter += 1
            update["update_id"] = counter
        state["counter"] = counter
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        self._state_path.write_text(json.dumps(state), encoding="utf-8")
        if seeding:
            merged = [{"update_id": counter}] if counter else []
        return self._reply(path, 200, {"ok": True, "result": merged})

    @staticmethod
    def _tag(transport: str, update: dict) -> dict:
        if transport != "bale":
            return update

        def tag_chat(message):
            chat = (message or {}).get("chat")
            if chat and "id" in chat:
                chat["id"] = f"{BALE_PREFIX}{chat['id']}"

        tag_chat(update.get("message"))
        query = update.get("callback_query")
        if query:
            tag_chat(query.get("message"))
            if query.get("id") is not None:
                query["id"] = f"{BALE_PREFIX}{query['id']}"
        return update
