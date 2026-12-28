"""SMS drivers (SPEC 7.4). A driver only talks to one provider; queueing, spacing, retries and
opt-out live in service.py. Tests use FakeDriver, never a real network."""
import json
import re
from dataclasses import dataclass
from typing import Awaitable, Callable, Protocol
from urllib.parse import quote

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
                       headers: dict | None = None, timeout: float = 15, data: dict | None = None,
                       params: dict | None = None) -> tuple[int, dict]:
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as c:
            r = await c.request(method, url, json=json, auth=auth, headers=headers, data=data, params=params)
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


class _ProviderBase:
    """Common shape of the Iranian bulk-SMS providers (Didar «اتصال به عموم سرویس‌دهندگان پیامک»): config holds
    api_key (or username/password) and sender line. Each subclass maps one documented send call."""
    needs_internet = True
    label = ""

    def __init__(self, cfg: dict, http: HttpFn | None = None):
        self.cfg = cfg or {}
        self.http = http or default_http

    def _fail(self, code: int, err: str) -> SendResult:
        return SendResult(ok=False, retryable=code >= 500 or code in (0, 408, 429), error=err)

    async def status(self, provider_id: str) -> DeliveryStatus:
        return DeliveryStatus("unknown")

    async def health(self) -> bool:
        return bool(self.cfg.get("api_key") or (self.cfg.get("username") and self.cfg.get("password")))


class KavenegarDriver(_ProviderBase):
    label = "کاوه‌نگار"

    async def send(self, to: str, text: str) -> SendResult:
        key = self.cfg.get("api_key")
        if not key:
            return SendResult(ok=False, retryable=False, error="kavenegar_no_key")
        try:
            code, data = await self.http("POST", f"https://api.kavenegar.com/v1/{key}/sms/send.json",
                                         data={"receptor": to, "message": text, "sender": self.cfg.get("sender") or ""})
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="kavenegar_unreachable")
        st = (data.get("return") or {}).get("status")
        if code == 200 and st == 200:
            entries = data.get("entries") or [{}]
            return SendResult(ok=True, provider_id=str(entries[0].get("messageid") or ""))
        return self._fail(code, f"kavenegar_{st or code}")

    async def status(self, provider_id: str) -> DeliveryStatus:
        try:
            code, data = await self.http("POST", f"https://api.kavenegar.com/v1/{self.cfg.get('api_key')}/sms/status.json",
                                         data={"messageid": provider_id})
        except NetworkError:
            return DeliveryStatus("unknown")
        st = ((data.get("entries") or [{}])[0]).get("status")
        return DeliveryStatus({10: "delivered", 1: "sent", 2: "sent", 4: "sent", 5: "sent", 6: "failed", 11: "failed", 13: "failed", 14: "failed"}.get(st, "unknown"))


class SmsIrDriver(_ProviderBase):
    label = "SMS.ir"

    async def send(self, to: str, text: str) -> SendResult:
        try:
            code, data = await self.http("POST", "https://api.sms.ir/v1/send/bulk", headers={"X-API-KEY": self.cfg.get("api_key") or ""},
                                         json={"lineNumber": self.cfg.get("sender"), "messageText": text, "mobiles": [to]})
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="smsir_unreachable")
        if code == 200 and data.get("status") == 1:
            ids = (data.get("data") or {}).get("messageIds") or [""]
            return SendResult(ok=True, provider_id=str(ids[0]))
        return self._fail(code, f"smsir_{data.get('status') or code}")


class IppanelDriver(_ProviderBase):
    """IPPanel (فراز اس‌ام‌اس، ملی‌پیامک نسل جدید و دیگر پنل‌های IPPanel)."""
    label = "IPPanel / فراز اس‌ام‌اس"

    async def send(self, to: str, text: str) -> SendResult:
        try:
            code, data = await self.http("POST", self.cfg.get("api_url") or "https://api2.ippanel.com/api/v1/sms/send/webservice/single",
                                         headers={"apikey": self.cfg.get("api_key") or ""},
                                         json={"recipient": [to], "sender": self.cfg.get("sender"), "message": text})
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="ippanel_unreachable")
        if code in (200, 201) and str(data.get("status", "OK")).upper() in ("OK", "SUCCESS", "TRUE"):
            return SendResult(ok=True, provider_id=str((data.get("data") or {}).get("message_id") or ""))
        return self._fail(code, f"ippanel_{code}")


class MelipayamakDriver(_ProviderBase):
    """Melipayamak / Modir Payamak REST (rest.payamak-panel.com)."""
    label = "ملی‌پیامک / مدیر پیامک"

    async def send(self, to: str, text: str) -> SendResult:
        try:
            code, data = await self.http("POST", self.cfg.get("api_url") or "https://rest.payamak-panel.com/api/SendSMS/SendSMS",
                                         data={"username": self.cfg.get("username"), "password": self.cfg.get("password"),
                                               "to": to, "from": self.cfg.get("sender"), "text": text, "isflash": "false"})
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="melipayamak_unreachable")
        if code == 200 and str(data.get("RetStatus")) == "1":
            return SendResult(ok=True, provider_id=str(data.get("Value") or ""))
        return self._fail(code, f"melipayamak_{data.get('RetStatus', code)}")


class ModirPayamakDriver(MelipayamakDriver):
    """Modir Payamak. With an API token: its IPPanel Edge API (the one Order Sync uses). Lines configured
    earlier with a panel username/password keep the classic REST call."""
    label = "مدیر پیامک"
    EDGE_URL = "https://edge.ippanel.com/v1/api/send"

    async def send(self, to: str, text: str) -> SendResult:
        if self.cfg.get("username") or not self.cfg.get("api_key"):
            return await super().send(to, text)
        try:
            code, data = await self.http("POST", self.cfg.get("api_url") or self.EDGE_URL,
                                         headers={"Authorization": self.cfg["api_key"]},
                                         json={"sending_type": "webservice",
                                               "from_number": _to_international(self.cfg.get("sender") or ""),
                                               "message": text, "params": {"recipients": [_to_international(to)]}})
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="modirpayamak_unreachable")
        meta = data.get("meta") or {}
        if code in (200, 201) and meta.get("status") is not False:
            ids = (data.get("data") or {}).get("message_outbox_ids") or [""]
            return SendResult(ok=True, provider_id=str(ids[0]))
        return self._fail(code, f"modirpayamak_{meta.get('message_code') or code}")


class CustomHttpDriver(_ProviderBase):
    """Any other SMS app: the owner describes its HTTP call. {to} {text} {sender} {api_key} are filled into the
    URL (percent-encoded), the header values and the string values of the JSON body template."""
    label = "سرویس دلخواه"

    def _fill(self, value, values: dict, quoted: bool = False):
        if isinstance(value, dict):
            return {k: self._fill(v, values) for k, v in value.items()}
        if isinstance(value, list):
            return [self._fill(v, values) for v in value]
        if not isinstance(value, str):
            return value
        # one pass: text typed by a user can never expand a second placeholder
        return re.sub(r"\{(to|text|sender|api_key)\}",
                      lambda m: quote(values[m[1]], safe="") if quoted else values[m[1]], value)

    async def send(self, to: str, text: str) -> SendResult:
        url = str(self.cfg.get("api_url") or "")
        if not url.startswith(("https://", "http://")):
            return SendResult(ok=False, retryable=False, error="custom_no_url")
        method = str(self.cfg.get("method") or "POST").upper()
        if method not in ("GET", "POST"):
            return SendResult(ok=False, retryable=False, error="custom_bad_method")
        values = {"to": to, "text": text, "sender": str(self.cfg.get("sender") or ""),
                  "api_key": str(self.cfg.get("api_key") or "")}
        try:
            headers = json.loads(self.cfg.get("headers") or "{}")
            body = json.loads(self.cfg.get("body") or "null")
            if not isinstance(headers, dict) or not isinstance(body, (dict, list, type(None))):
                raise ValueError
        except ValueError:
            return SendResult(ok=False, retryable=False, error="custom_bad_json")
        kwargs: dict = {"headers": self._fill(headers, values)}
        if body is not None and method == "POST":
            kwargs["data" if self.cfg.get("body_type") == "form" else "json"] = self._fill(body, values)
        try:
            code, data = await self.http(method, self._fill(url, values, quoted=True), **kwargs)
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="custom_unreachable")
        if 200 <= code < 300:
            return SendResult(ok=True, provider_id=str(data.get("id") or data.get("messageId") or ""))
        return self._fail(code, f"custom_{code}")

    async def health(self) -> bool:
        return bool(self.cfg.get("api_url"))


class GhasedakDriver(_ProviderBase):
    label = "قاصدک"

    async def send(self, to: str, text: str) -> SendResult:
        try:
            code, data = await self.http("POST", "https://api.ghasedak.me/v2/sms/send/simple", headers={"apikey": self.cfg.get("api_key") or ""},
                                         data={"message": text, "receptor": to, "linenumber": self.cfg.get("sender") or ""})
        except NetworkError:
            return SendResult(ok=False, retryable=True, error="ghasedak_unreachable")
        res = data.get("result") or {}
        if code == 200 and res.get("code") == 200:
            items = (data.get("items") or [""])
            return SendResult(ok=True, provider_id=str(items[0]))
        return self._fail(code, f"ghasedak_{res.get('code') or code}")


DRIVERS = {"android_gateway": AndroidGatewayDriver, "panel_modirpayamak": ModirPayamakDriver, "custom_http": CustomHttpDriver, "panel_generic": PanelDriver,
           "kavenegar": KavenegarDriver, "smsir": SmsIrDriver, "ippanel": IppanelDriver, "melipayamak": MelipayamakDriver,
           "ghasedak": GhasedakDriver}
DRIVER_LABELS = {"android_gateway": "سیم‌کارت شرکت (گیت‌وی اندروید)", "panel_generic": "پنل عمومی (نشانی دلخواه)",
                 "panel_modirpayamak": "مدیر پیامک", "kavenegar": "کاوه‌نگار", "smsir": "SMS.ir", "ippanel": "IPPanel / فراز اس‌ام‌اس",
                 "melipayamak": "ملی‌پیامک", "ghasedak": "قاصدک",
                 "custom_http": "سرویس دلخواه (API هر اپ پیامکی)"}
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
