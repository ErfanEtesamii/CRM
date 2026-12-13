"""Part 12 hardening: production start-up guard, security headers, request size limit."""
import logging

from starlette.responses import JSONResponse

log = logging.getLogger(__name__)
MAX_BODY = 30 * 1024 * 1024                       # imports are the largest legitimate upload
WEAK_SECRETS = {"change-me-in-env", "change-me-to-a-long-random-string", "dev", "secret", "changeme"}
WEAK_PASSWORDS = {"ChangeMe!2026", "changeme", "password", "admin"}


def production_problems(s) -> list[str]:
    """Settings that must never reach a real server. Empty list = fine."""
    out = []
    if s.jwt_secret in WEAK_SECRETS or len(s.jwt_secret) < 32:
        out.append("JWT_SECRET must be a random string of at least 32 characters")
    if s.seed_owner_password in WEAK_PASSWORDS:
        out.append("SEED_OWNER_PASSWORD still has the default value")
    if "localhost" in s.cors_origins or "*" in s.cors_origins:
        out.append("CORS_ORIGINS must list only the public https origin")
    if not s.public_base_url.startswith("https://"):
        out.append("PUBLIC_BASE_URL must be https")
    if s.jobs_inline:
        out.append("JOBS_INLINE must be false (the worker runs the jobs)")
    return out


def check_production(s):
    if s.environment.lower() != "production":
        return
    problems = production_problems(s)
    if problems:
        raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))


class SecurityHeaders:
    """Pure ASGI middleware (no buffering). API responses are never cached or framed; HSTS only in production."""

    def __init__(self, app, production: bool = False):
        self.app, self.production = app, production

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def wrapped(msg):
            if msg["type"] == "http.response.start":
                h = {k.decode().lower(): v for k, v in msg.get("headers", [])}
                add = {b"x-content-type-options": b"nosniff", b"x-frame-options": b"DENY", b"referrer-policy": b"same-origin",
                       b"permissions-policy": b"camera=(), microphone=(), geolocation=()"}
                path = scope.get("path", "")
                if "cache-control" not in h and path.startswith("/api/") and "/embed.js" not in path:
                    add[b"cache-control"] = b"no-store"
                if self.production:
                    add[b"strict-transport-security"] = b"max-age=31536000; includeSubDomains"
                msg["headers"] = list(msg.get("headers", [])) + [(k, v) for k, v in add.items() if k.decode() not in h]
            await send(msg)
        await self.app(scope, receive, wrapped)


class BodyLimit:
    """Rejects declared bodies above MAX_BODY before they are read (413)."""

    def __init__(self, app, limit: int = MAX_BODY):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            for k, v in scope.get("headers", []):
                if k == b"content-length":
                    try:
                        too_big = int(v) > self.limit
                    except ValueError:
                        too_big = True
                    if too_big:
                        return await JSONResponse({"detail": {"code": "too_large", "message": "حجم درخواست بیش از حد مجاز است"}}, status_code=413)(scope, receive, send)
        await self.app(scope, receive, send)
