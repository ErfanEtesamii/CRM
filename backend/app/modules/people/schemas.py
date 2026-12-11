from datetime import date
import uuid

from pydantic import BaseModel, Field


class PhoneSchema(BaseModel):
    number: str = Field(min_length=3, max_length=50)
    kind: str = Field("mobile", pattern="^(mobile|phone|fax|whatsapp)$")
    is_primary: bool = False
    sms_opt_out: bool = False


class AddressSchema(BaseModel):
    title: str | None = None
    province: str | None = None
    city: str | None = None
    county: str | None = None
    address_line: str | None = None
    postal_code: str | None = None
    is_default: bool = False


class CompanyLinkSchema(BaseModel):
    company_id: uuid.UUID
    role: str | None = None
    is_primary: bool = False


class PersonIn(BaseModel):
    first_name: str | None = Field(None, max_length=100)
    last_name: str | None = Field(None, max_length=150)
    display_name: str | None = Field(None, max_length=300)
    phones: list[PhoneSchema] | None = None
    emails: list[str] | None = None
    addresses: list[AddressSchema] | None = None
    group_ids: list[uuid.UUID] | None = None
    companies: list[CompanyLinkSchema] | None = None
    job_title: str | None = None
    manual_code: str | None = None
    owner_id: uuid.UUID | None = None
    related_user_ids: list[uuid.UUID] | None = None
    vip: bool | None = None
    birthday: date | None = None
    gender: str | None = Field(None, pattern="^(male|female)$")
    source_id: uuid.UUID | None = None
    referrer_person_id: uuid.UUID | None = None
    notes_summary: str | None = None
    custom: dict | None = None


class PersonCreate(PersonIn):
    force: bool = False         # «add as new anyway» after the duplicate warning


class CompanyIn(BaseModel):
    name: str | None = Field(None, max_length=300)
    phones: list[PhoneSchema] | None = None
    emails: list[str] | None = None
    addresses: list[AddressSchema] | None = None
    group_ids: list[uuid.UUID] | None = None
    manual_code: str | None = None
    economic_code: str | None = None
    national_id: str | None = None
    registration_no: str | None = None
    industry: str | None = None
    owner_id: uuid.UUID | None = None
    related_user_ids: list[uuid.UUID] | None = None
    vip: bool | None = None
    notes_summary: str | None = None
    custom: dict | None = None


class CompanyCreate(CompanyIn):
    name: str = Field(min_length=1, max_length=300)
    force: bool = False


class QueryIn(BaseModel):
    filter: dict | None = None
    q: str | None = None
    group_id: uuid.UUID | None = None
    sort: str = "-created_at"
    page: int = Field(1, ge=1)
    size: int = Field(25, ge=1, le=200)


class DupCheckIn(BaseModel):
    entity: str = Field("person", pattern="^(person|company)$")
    phones: list[str] = []
    emails: list[str] = []
    name: str | None = None
    city: str | None = None
    national_id: str | None = None
    exclude_id: uuid.UUID | None = None


class BulkIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=5000)
    action: str = Field(pattern="^(add_group|remove_group|change_owner|delete|set_vip|unset_vip|send_sms|enroll_club)$")
    group_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None


class FollowupIn(BaseModel):
    period: str | None = Field(None, pattern="^(weekly|biweekly|monthly|quarterly|semiannual|yearly)$")
    owner_id: uuid.UUID | None = None


class MergeIn(BaseModel):
    entity: str = Field(pattern="^(person|company)$")
    survivor_id: uuid.UUID
    loser_id: uuid.UUID
    choices: dict[str, str] = {}


class GroupIn(BaseModel):
    entity: str = Field("person", pattern="^(person|company)$")
    name: str = Field(min_length=2, max_length=150)
    sort: int = 0


class OptOutIn(BaseModel):
    number: str
    opt_out: bool = True


class ImportRunIn(BaseModel):
    mapping: dict[str, str]
    options: dict = {}


class ExportIn(BaseModel):
    entity: str = Field(pattern="^(person|company)$")
    filter: dict | None = None
    columns: list[str] = []
