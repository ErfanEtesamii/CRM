"""Import every model module so metadata and subscribers are registered (used by app,
worker, Alembic and tests). Later modules add their imports here."""
from app.core import audit  # noqa: F401  (before_flush hook)
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.identity import service as identity_service  # noqa: F401  (security subscriber)
from app.modules.identity import registry as identity_registry  # noqa: F401
from app.shared import models as shared_models  # noqa: F401
from app.modules.people import models as people_models  # noqa: F401
from app.modules.people import service as people_service  # noqa: F401  (stats subscriber)
from app.modules.people import registry as people_registry  # noqa: F401
from app.modules.people import io_specs as people_io  # noqa: F401
from app.modules.pipelines import models as pipeline_models  # noqa: F401
from app.modules.pipelines import registry as pipeline_registry  # noqa: F401
from app.modules.pipelines import io_specs as pipeline_io  # noqa: F401
from app.modules.activities import models as activity_models  # noqa: F401
from app.modules.activities import service as activity_service  # noqa: F401  (health provider, subscribers)
from app.modules.activities import registry as activity_registry  # noqa: F401

from app.modules.billing import models as billing_models  # noqa: F401
from app.modules.billing import service as billing_service  # noqa: F401  (stock, health subscribers)
from app.modules.billing import registry as billing_registry  # noqa: F401

from app.modules.sms import models as sms_models  # noqa: F401
from app.modules.sms import service as sms_service  # noqa: F401  (registers the SMS sender and subscribers)
from app.modules.sms import registry as sms_registry  # noqa: F401

from app.modules.automation import models as automation_models  # noqa: F401
from app.modules.automation import assignment as automation_assignment  # noqa: F401  (subscribers)
from app.modules.automation import cadence as automation_cadence  # noqa: F401  (subscribers)
from app.modules.automation import engine as automation_engine  # noqa: F401  (subscriber on every event)
from app.modules.bots import models as bot_models  # noqa: F401
from app.modules.bots import service as bot_service  # noqa: F401  (hooks and subscribers)
from app.modules.sync import models as sync_models  # noqa: F401
from app.modules.sync import service as sync_service  # noqa: F401  (order.synced subscriber)
from app.modules.club import models as club_models  # noqa: F401
from app.modules.club import service as club_service  # noqa: F401  (subscribers + merge hook)
from app.modules.analytics import models as analytics_models  # noqa: F401
from app.modules.analytics import facts as analytics_facts  # noqa: F401  (incremental fact refresh subscribers)

from app.modules.integrations import models as integrations_models  # noqa: F401
from app.modules.forms import models as forms_models  # noqa: F401
from app.modules.surveys import models as survey_models  # noqa: F401
from app.modules.tickets import models as ticket_models  # noqa: F401
from app.modules.warranty import models as warranty_models  # noqa: F401
from app.modules.ai import models as ai_models  # noqa: F401
from app.modules.integrations import service as integrations_service  # noqa: F401  (webhook fan-out subscriber)
from app.modules.tickets import service as tickets_service  # noqa: F401  (status subscriber)
from app.modules.surveys import service as surveys_service  # noqa: F401
from app.modules.forms import service as forms_service  # noqa: F401
from app.modules.warranty import service as warranty_service  # noqa: F401
from app.modules.acquisition import models as acquisition_models  # noqa: F401
from app.modules.acquisition import service as acquisition_service  # noqa: F401  (telephony defaults)
from app.modules.acquisition import aida as acquisition_aida  # noqa: F401  (assistant defaults)
from app.modules.acquisition import accounting as acquisition_accounting  # noqa: F401  (invoice.issued subscriber)


from app.modules.ordersync import models as ordersync_models  # noqa: F401


def load_all():
    return True
