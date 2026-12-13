"""FastAPI application entry point."""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.hardening import BodyLimit, SecurityHeaders, check_production
from app.core.logging import setup_logging
from app.models import load_all  # noqa: F401  (registers every model and subscriber)
from app.modules.identity.service import AuthError, Conflict
from app.shared.custom_fields import CustomFieldError
from app.shared.filter_engine import FilterError
from app.modules.billing.service import Forbidden as BillingForbidden
from app.api.v1 import api_router

setup_logging()
settings = get_settings()
check_production(settings)
app = FastAPI(title="Faraz CRM API", version="0.1.0", openapi_url="/api/v1/openapi.json", docs_url="/api/docs")
app.add_middleware(BodyLimit)
app.add_middleware(SecurityHeaders, production=settings.environment.lower() == "production")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(AuthError)
async def _auth(_: Request, e: AuthError):
    return JSONResponse({"detail": {"code": e.code, "message": str(e)}}, status_code=e.status)


@app.exception_handler(Conflict)
async def _conflict(_: Request, e: Conflict):
    return JSONResponse({"detail": {"code": "conflict", "message": str(e)}}, status_code=409)


@app.exception_handler(BillingForbidden)
async def _billing_forbidden(_: Request, e: BillingForbidden):
    return JSONResponse({"detail": {"code": "forbidden", "message": str(e), "permission": e.permission}}, status_code=403)


@app.exception_handler(FilterError)
async def _filter(_: Request, e: FilterError):
    return JSONResponse({"detail": {"code": "bad_filter", "message": str(e)}}, status_code=400)


@app.exception_handler(CustomFieldError)
async def _cf(_: Request, e: CustomFieldError):
    return JSONResponse({"detail": {"code": "invalid_custom", "errors": e.errors}}, status_code=422)


@app.get("/api/health")
@app.get("/api/health/live")
async def health():
    """Liveness: the process answers. Used by the container health check."""
    return {"ok": True}


@app.get("/api/health/ready")
async def ready():
    """Readiness: database and Redis answer and the schema is at the latest migration. 503 with the failing part otherwise (no secrets)."""
    from sqlalchemy import text
    from app.core.db import sessionmaker
    checks: dict = {}
    try:
        async with sessionmaker()() as s:
            await s.execute(text("select 1"))
            v = (await s.execute(text("select version_num from alembic_version"))).scalar_one_or_none()
            checks["database"] = True
            checks["migrated"] = v is not None
    except Exception:  # noqa: BLE001
        checks["database"], checks["migrated"] = False, False
    try:
        if settings.jobs_inline:
            checks["redis"] = True
        else:
            import redis.asyncio as aioredis
            r = aioredis.from_url(settings.redis_url)
            checks["redis"] = bool(await r.ping())
            await r.aclose()
    except Exception:  # noqa: BLE001
        checks["redis"] = False
    ok = all(checks.values())
    return JSONResponse({"ok": ok, **checks}, status_code=200 if ok else 503)


app.include_router(api_router, prefix="/api/v1")
