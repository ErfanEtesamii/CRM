"""Import every model module so metadata and subscribers are registered (used by app,
worker, Alembic and tests). Later modules add their imports here."""
from app.core import audit  # noqa: F401  (before_flush hook)
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.identity import service as identity_service  # noqa: F401  (security subscriber)
from app.modules.identity import registry as identity_registry  # noqa: F401
from app.shared import models as shared_models  # noqa: F401


def load_all():
    return True
