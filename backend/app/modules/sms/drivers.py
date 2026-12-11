"""SMS drivers (SPEC 7.4). A driver only talks to one provider; queueing, spacing, retries and
opt-out live in service.py. Tests use FakeDriver, never a real network."""
from dataclasses import dataclass
from typing import Awaitable, Callable, Protocol

import httpx


class NetworkError(Exception):
    pass


@dataclass
class SendResult:
    ok: bool
    provider_id: str | None = None
    retryable: bool = True
    error: str | None = None


@dataclass
class DeliveryStatus:
    state: str                      # sent | delivered | failed | unknown
    error: str | None = None


HttpFn = Callable[..., Awaitable[tuple[int, dict]]]


async def default_http(method: str, url: str, json: dict | None = None, auth: tuple[str, str] | None = None,
                       headers: dict | None = None, timeout: float = 15) -> tuple[int, dict]:
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as c:
            r = await c.request(method, url, json=json, auth=auth, headers=headers)
    except httpx.HTTPError as e:
        raise NetworkError(str(e)) from e
    try:
        data = r.json()
    except ValueError:
        data = {}
    return r.status_code, data if isinstance(data, dict) else {}


class SmsDriver(Protocol):
    needs_internet: bool

    async def send(self, to: str, text: str) -> SendResult: ...
    async def status(self, provider_id: str) -> DeliveryStatus: ...
    async def health(self) -> bool: ...


def _to_international(number: str) -> str:
    return "+98" + number[1:] if number.startswith("09") else number


class AndroidGatewayDriver:
    """Company SIM in an Android phone running an SMS-gateway app: office Wi-Fi (local_url) first,
    then the cloud relay (cloud_url)."""

    def __init__(self, cfg: dict, http: HttpFn | None = None):
        self.cfg = cfg or {}
        self.http = http or default_http
        # a purely local gateway works without internet access
        self.needs_internet = not (self.cfg.get("local_url") and not self.cfg.get("cloud_url"))

    def _routes(self) -> list[str]:
        return [r.rstrip("/") for r in (self.cfg.get("local_url"), self.cfg.get("cloud_url")) if r]

    def _auth(self):
        u, p = self.cfg.get("username"), self.cfg.get("password") or self.cfg.get("api_key")
        return (u, p) if u and p else None

    async def send(self, to: str, text: str) -> SendResult:
        for route in self._routes():
            try:
                code, data = await self.http("POST", route + "/message", json={
                    "phoneNumbers": [_to_international(to)], "message": text}, auth=self._auth(), timeout=15)
            except NetworkError:
                continue
            if 200 <= code < 300:
                return SendResult(ok=True, provider_id=str(data.get("id") or data.get("messageId") or ""))
            if 400 <= code < 500 and code not in (408, 429):
                return SendResult(ok=False, retryable=False, error=f"gateway_rejected_{code}")
        return SendResult(ok=False, retryable=True, error="gateway_unreachable")

    async def status(self, provider_id: str) -> DeliveryStatus:
        for route in self._routes():
            try:
                code, data = await self.http("GET", f"{route}/message/{provider_id}", auth=self._auth(), timeout=10)
            except NetworkError:
                continue
            if code == 200:
                st = str(data.get("state", "")).lower()
                if st == "delivered":
                    return DeliveryStatus("delivered")
                if st == "failed":
                    return DeliveryStatus("failed", data.get("reason") or "failed")
                if st == "sent":
                    return DeliveryStatus("sent")
        return DeliveryStatus("unknown")

    async def health(self) -> bool:
        for route in self._routes():
            try:
                code, _ = await self.http("GET", route + "/health", auth=self._auth(), timeout=5)
            except NetworkError:
                continue
            if code < 500:
                return True
        return False


class PanelDriver:
    """Bulk-SMS panel (Modir Payamak and similar). Interface-only for now: the HTTP endpoint comes from
    the line settings (api_url) and the real call is exercised against the provider at deployment."""
    needs_internet = True

    def __init__(self, cfg: dict, http: HttpFn | None = None):
        self.cfg = cfg or {}
        self.http = http or default_http

    async def send(self, to: str, text: str) -> SendResult:
        url = self.cfg.get("api_url")
        if not url:
            return SendResult(ok=False, retryable=False, error="panel_not_configured")
        try:
            code, data = await self.http("POST", url, json={
                "username": self.cfg.get("username"), "password": self.cfg.get("password") or self.cfg.get("api_key"),
                "from": self.cfg.get("sender"), "to": to, "text": text}, timeout=20)
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="panel_unreachable")
        if 200 <= code < 300 and data.get("ok", True):
            return SendResult(ok=True, provider_id=str(data.get("id") or ""))
        return SendResult(ok=False, retryable=code >= 500 or code == 429, error=f"panel_error_{code}")

    async def status(self, provider_id: str) -> DeliveryStatus:
        return DeliveryStatus("unknown")

    async def health(self) -> bool:
        return bool(self.cfg.get("api_url"))


class FakeDriver:
    """Records messages; `script` is a list of SendResult consumed in order (then success)."""
    needs_internet = False

    def __init__(self, script: list[SendResult] | None = None):
        self.sent: list[tuple[str, str]] = []
        self.script = list(script or [])
        self.statuses: dict[str, DeliveryStatus] = {}
        self.up = True
        self._n = 0

    async def send(self, to: str, text: str) -> SendResult:
        if self.script:
            r = self.script.pop(0)
            if not r.ok:
                return r
        self._n += 1
        self.sent.append((to, text))
        return SendResult(ok=True, provider_id=f"fake-{self._n}")

    async def status(self, provider_id: str) -> DeliveryStatus:
        return self.statuses.get(provider_id, DeliveryStatus("unknown"))

    async def health(self) -> bool:
        return self.up


DRIVERS = {"android_gateway": AndroidGatewayDriver, "panel_modirpayamak": PanelDriver, "panel_generic": PanelDriver}
# tests / dev: {line_id: driver instance} or a single instance under key None
OVERRIDES: dict = {}


def get_driver(line, http: HttpFn | None = None) -> SmsDriver:
    if line.id in OVERRIDES:
        return OVERRIDES[line.id]
    if None in OVERRIDES:
        return OVERRIDES[None]
    cls = DRIVERS.get(line.driver)
    if cls is None:
        raise ValueError(line.driver)
    return cls(line.driver_config or {}, http)
