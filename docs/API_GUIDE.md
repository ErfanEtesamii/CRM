# Open API guide

Base: `https://<your-domain>/api/v1/open`. Everything outside `/open/*` is the internal API and is not for integrations.

## Tokens and scopes
Settings → API → create token. It is shown **once** (`fz_live_…`; sandbox: `fz_test_…`). Send `Authorization: Bearer <token>`.
Scopes are `<resource>:read|write` (e.g. `people:read`, `deals:write`); `*:read` and `*:write` are wildcards; write does not imply read. Check with `GET /open/ping`.

## Sandbox
A separate tenant with fake data. Create a sandbox token in the same screen; it can never read real data. Use it while developing.

## Reading
- Lists use cursor pagination: `?limit=50&cursor=<next_cursor from the previous page>`.
- `?filter=` takes the same field keys as the UI filter (e.g. `deal.amount>1000000`); `?expand=person,owner` embeds related records.
- Errors: JSON `{"detail": {"code": "...", "message": "..."}}`; 401 bad token, 403 missing scope, 404, 409 idempotency conflict, 422 validation, 429 rate limit (see `Retry-After`).

## Writing and idempotency
Send `Idempotency-Key: <unique string>` on POST/PATCH. The same key and body within 24 h replays the stored response (`Idempotent-Replayed: true`); the same key with a different body is 409. Deals/cases also dedupe by external id.

## Webhooks
Settings → API → webhooks (https URLs only). Events come from the outbox; retries after 30 s, 2 min, 10 min, 30 min, 1 h, 2 h, 4 h, then the delivery is marked failed (replay from the screen). Header: `X-Faraz-Signature: t=<unix>,v1=<hex>` where `v1 = HMAC_SHA256(secret, "<t>.<raw body>")`. Reject if `t` is older than 10 minutes.

```python
import hmac, hashlib, time
def verify(secret: str, raw_body: bytes, header: str) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    if abs(time.time() - int(parts["t"])) > 600:
        return False
    mac = hmac.new(secret.encode(), parts["t"].encode() + b"." + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(mac, parts["v1"])
```
Respond 2xx quickly; process asynchronously. Make the handler idempotent (the same event id can arrive twice).
