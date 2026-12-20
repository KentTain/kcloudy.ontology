"""ontology 模块数据库模型

聚合导入全部模型文件，确保 `import ontology.models` 即可拿到完整的
Base.metadata 表注册（autogenerate / 独立入口依赖此保证）。
"""

from framework.database import create_base_model, create_module_base

Base = create_module_base(schema="ontology")
BaseModel = create_base_model(Base)

from .entity_base import (  # noqa: E402
    OntologyEntityBase,
    OntologyEntityVersionBase,
)
from .alerts import (  # noqa: E402
    OmEventSubscriptionEntity,
    OmEventSubscriptionEntityVersion,
    OmNotificationTemplateEntity,
    OmNotificationTemplateEntityVersion,
    OmAlertDelivery,
)
from .asset import (  # noqa: E402
    DatabaseEntity,
    DatabaseEntityVersion,
    DatabaseSchemaEntity,
    DatabaseSchemaEntityVersion,
    TableEntity,
    TableEntityVersion,
    DashboardEntity,
    DashboardEntityVersion,
    ApiCollectionEntity,
    ApiCollectionEntityVersion,
    ApiEndpointEntity,
    ApiEndpointEntityVersion,
    OmAssetEntity,
    OmAssetEntityVersion,
)
from .classification import (  # noqa: E402
    ClassificationEntity,
    ClassificationEntityVersion,
    TagEntity,
    TagEntityVersion,
)
from .collaboration import (  # noqa: E402
    OmThread,
    OmThreadPost,
    OmTask,
    OmTaskComment,
    OmAnnouncement,
    OmCustomProperty,
    OmTaskFormField,
    TaskAutomationRule,
)
from .contract import (  # noqa: E402
    DataContractEntity,
    DataContractEntityVersion,
)
from .domain import (  # noqa: E402
    DomainEntity,
    DomainEntityVersion,
    DataProductEntity,
    DataProductEntityVersion,
)
from .entity_data_plane import (  # noqa: E402
    OmSampleData,
    OmProfile,
)
from .entity_relation import (  # noqa: E402
    EntityRelationEdge,
)
from .ontology_application import (  # noqa: E402
    OmOntologyApplication,
    APPLICATION_NAME_PATTERN,
    APPLICATION_CONFIG_KEYS,
    APPLICATION_ICON_CONFIG_KEYS,
)
from .ontology_job import (  # noqa: E402
    OmOntologyJob,
    JOB_TYPES,
    JOB_STATUSES,
    JOB_TERMINAL_STATUSES,
)
from .workspace import (  # noqa: E402
    OmMappingRevision,
    REVISION_ACTIONS,
)
from .glossary import (  # noqa: E402
    GlossaryEntity,
    GlossaryEntityVersion,
    GlossaryTermEntity,
    GlossaryTermEntityVersion,
    TermRelationType,
)
from .insights import (  # noqa: E402
    OmWebAnalyticEvent,
    OmKpiEntity,
    OmKpiEntityVersion,
    OmInsightChartEntity,
    OmInsightChartEntityVersion,
    OmKpiResult,
    OmReportData,
)
from .metric import (  # noqa: E402
    MetricEntity,
    MetricEntityVersion,
    OmCustomUnit,
)
from .quality import (  # noqa: E402
    TestSuiteEntity,
    TestSuiteEntityVersion,
    TestCaseEntity,
    TestCaseEntityVersion,
    OmTestDefinitionEntity,
    OmTestDefinitionEntityVersion,
    OmTestCaseResult,
    OmIncidentStatus,
    OmDimensionResult,
)
from .embedding import (  # noqa: E402
    EntityEmbedding,
)
