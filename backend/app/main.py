"""FastAPI application entry point."""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.models import load_all  # noqa: F401  (registers every model and subscriber)
from app.modules.identity.service import AuthError, Conflict
from app.shared.custom_fields import CustomFieldError
from app.shared.filter_engine import FilterError
from app.modules.billing.service import Forbidden as BillingForbidden
from app.api.v1 import api_router

setup_logging()
settings = get_settings()
app = FastAPI(title="Faraz CRM API", version="0.1.0", openapi_url="/api/v1/openapi.json", docs_url="/api/docs")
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
async def health():
    return {"ok": True}


app.include_router(api_router, prefix="/api/v1")
