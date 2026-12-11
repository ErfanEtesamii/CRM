"""Online payment gateways (SPEC 6.2.7): a small driver interface, a mock gateway for demos
and tests, and a Zarinpal/IDPay-style driver that only builds requests (no network call is
made from tests; real keys are entered in settings and never logged)."""
from dataclasses import dataclass
import secrets


@dataclass
class StartResult:
    txn: str
    redirect_url: str


class Gateway:
    name = "base"

    def start(self, *, amount: int, description: str, callback_url: str, config: dict) -> StartResult:
        raise NotImplementedError

    def verify(self, *, txn: str, amount: int, params: dict, config: dict) -> tuple[bool, str | None]:
        """-> (paid, reference)"""
        raise NotImplementedError


class MockGateway(Gateway):
    name = "mock"

    def start(self, *, amount, description, callback_url, config):
        txn = "MOCK-" + secrets.token_hex(6)
        return StartResult(txn, f"{callback_url}?txn={txn}&status=OK")

    def verify(self, *, txn, amount, params, config):
        ok = params.get("status") == "OK" and txn.startswith("MOCK-")
        return ok, ("REF-" + txn[5:]) if ok else None


class ZarinpalStyleGateway(Gateway):
    """Interface-only driver: documents the request/response shape; the HTTP call is made by
    `transport` (injected), so tests use a fake and production wiring happens in Part 12."""
    name = "zarinpal"

    def __init__(self, transport=None):
        self.transport = transport

    def start(self, *, amount, description, callback_url, config):
        if self.transport is None:
            raise RuntimeError("درگاه پرداخت واقعی هنوز متصل نشده است")
        res = self.transport("request", {"merchant_id": config.get("merchant_id"), "amount": amount,
                                         "description": description, "callback_url": callback_url})
        return StartResult(res["authority"], res["pay_url"])

    def verify(self, *, txn, amount, params, config):
        if self.transport is None or params.get("Status") != "OK":
            return False, None
        res = self.transport("verify", {"merchant_id": config.get("merchant_id"), "amount": amount, "authority": txn})
        return res.get("code") in (100, 101), str(res.get("ref_id") or "")


DRIVERS: dict[str, Gateway] = {"mock": MockGateway(), "zarinpal": ZarinpalStyleGateway(),
                               "idpay": ZarinpalStyleGateway()}


def driver(name: str | None) -> Gateway | None:
    return DRIVERS.get(name or "")
