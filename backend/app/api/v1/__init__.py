from fastapi import APIRouter

from app.modules.identity.router import router as identity_router
from app.shared.router import router as shared_router

api_router = APIRouter()
api_router.include_router(identity_router)
api_router.include_router(shared_router)
