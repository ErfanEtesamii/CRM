from datetime import datetime
import uuid

from pydantic import BaseModel, EmailStr, Field

from app.modules.identity.models import VISIBILITY_ENTITIES, VISIBILITY_LEVELS


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshIn(BaseModel):
    refresh_token: str


class RoleBrief(BaseModel):
    id: uuid.UUID
    name: str
    key: str | None = None
    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    mobile: str | None
    full_name: str
    avatar: str | None
    is_active: bool
    code: int | None
    last_login_at: datetime | None
    role: RoleBrief
    visibility_group_id: uuid.UUID | None
    deleted_at: datetime | None = None
    model_config = {"from_attributes": True}


class MeOut(UserOut):
    permissions: list[str]
    settings: dict


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2)
    password: str = Field(min_length=8)
    mobile: str | None = None
    role_id: uuid.UUID
    visibility_group_id: uuid.UUID | None = None


class UserUpdate(BaseModel):
    full_name: str | None = None
    mobile: str | None = None
    role_id: uuid.UUID | None = None
    visibility_group_id: uuid.UUID | None = None
    telegram_chat_id: str | None = None
    bale_chat_id: str | None = None


class DeactivateIn(BaseModel):
    target_user_id: uuid.UUID | None = None
    per_entity: dict[str, uuid.UUID] = {}


class RoleIn(BaseModel):
    name: str = Field(min_length=2)
    permissions: list[str] = []


class RoleOut(BaseModel):
    id: uuid.UUID
    name: str
    key: str | None
    is_system: bool
    permissions: list[str]
    model_config = {"from_attributes": True}


class VisibilityGroupIn(BaseModel):
    name: str
    rules: dict[str, str]

    def check(self):
        for e, lvl in self.rules.items():
            if e not in VISIBILITY_ENTITIES or lvl not in VISIBILITY_LEVELS:
                raise ValueError(f"{e}={lvl}")


class VisibilityGroupOut(BaseModel):
    id: uuid.UUID
    name: str
    rules: dict
    model_config = {"from_attributes": True}


class TeamMemberIn(BaseModel):
    user_id: uuid.UUID
    weight: int = 1


class TeamIn(BaseModel):
    name: str
    manager_user_id: uuid.UUID | None = None
    description: str | None = None
    members: list[TeamMemberIn] = []


class SecurityIn(BaseModel):
    ip_allowlist: list[str] = []
    notify_on: list[str] = []
    max_failed_logins: int = Field(3, ge=1, le=20)
