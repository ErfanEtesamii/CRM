"""FastAPI dependencies: DB session, current user, require(permission), tenancy, actor context."""
from collections.abc import AsyncIterator
import uuid

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import Actor, set_actor, set_tenant
from app.core.db import sessionmaker
from app.core.security import decode_access_token
from app.core.visibility import can

bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


async def db(request: Request) -> AsyncIterator[AsyncSession]:
    set_actor(Actor(type="user", ip=client_ip(request), user_agent=request.headers.get("user-agent")))
    async with sessionmaker()() as session:
        yield session


async def current_user(request: Request, session: AsyncSession = Depends(db),
                       cred: HTTPAuthorizationCredentials | None = Depends(bearer)):
    from app.modules.identity.models import User
    from app.modules.identity.service import is_session_active
    if cred is None:
        raise HTTPException(401, detail={"code": "no_token", "message": "ابتدا وارد شوید"})
    try:
        data = decode_access_token(cred.credentials)
    except jwt.PyJWTError:
        raise HTTPException(401, detail={"code": "bad_token", "message": "نشست منقضی شده است؛ دوباره وارد شوید"})
    set_tenant(uuid.UUID(data["tid"]))
    # Permissions are read from the DB on every request (SPEC 1.4): a revoked permission
    # takes effect on the very next request.
    user = await session.get(User, uuid.UUID(data["sub"]), populate_existing=True)
    if user is None or not user.is_active or not await is_session_active(session, uuid.UUID(data["sid"])):
        raise HTTPException(401, detail={"code": "inactive", "message": "دسترسی شما قطع شده است"})
    set_actor(Actor(type="user", id=user.id, name=user.full_name, ip=client_ip(request),
                    user_agent=request.headers.get("user-agent")))
    request.state.session_family = uuid.UUID(data["sid"])
    return user


def require(*permissions: str):
    async def dep(user=Depends(current_user)):
        for p in permissions:
            if not can(user, p):
                raise HTTPException(403, detail={"code": "forbidden", "message": "شما اجازه این کار را ندارید",
                                                 "permission": p})
        return user
    return dep
