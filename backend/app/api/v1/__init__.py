from fastapi import APIRouter

from app.modules.identity.router import router as identity_router
from app.shared.router import router as shared_router
from app.modules.people.router import router as people_router
from app.modules.pipelines.router import router as pipelines_router
from app.modules.activities.router import router as activities_router
from app.modules.billing.router import public as billing_public_router, router as billing_router
from app.modules.sms.router import public as sms_public_router, router as sms_router
from app.modules.automation.router import router as automation_router
from app.modules.bots.router import public as bots_public_router, router as bots_router
from app.modules.sync.router import router as sync_router
from app.modules.didar_compat.router import router as didar_compat_router
from app.modules.club.router import public as club_public_router, router as club_router
from app.modules.analytics.router import router as analytics_router

api_router = APIRouter()
api_router.include_router(identity_router)
api_router.include_router(shared_router)
api_router.include_router(people_router)
api_router.include_router(pipelines_router)
api_router.include_router(activities_router)
api_router.include_router(billing_router)
api_router.include_router(billing_public_router)
api_router.include_router(sms_router)
api_router.include_router(sms_public_router)
api_router.include_router(automation_router)
api_router.include_router(bots_router)
api_router.include_router(bots_public_router)
api_router.include_router(sync_router)
api_router.include_router(didar_compat_router)
api_router.include_router(club_router)
api_router.include_router(club_public_router)
api_router.include_router(analytics_router)
