"""洞察域实体声明：KPI / 图表"""

from ontology.entities.capabilities import NO_BULK_CAPABILITIES
from ontology.models.insights import (
    OmInsightChartEntity,
    OmInsightChartEntityVersion,
    OmKpiEntity,
    OmKpiEntityVersion,
)
from ontology.registry import EntitySpec

KPI_SPEC = EntitySpec(
    entity_type="kpi",
    collection_path="kpis",
    model=OmKpiEntity,
    version_model=OmKpiEntityVersion,
    permission_resource="kpi",
    capabilities=NO_BULK_CAPABILITIES,
)

INSIGHT_CHART_SPEC = EntitySpec(
    entity_type="insightChart",
    collection_path="insightCharts",
    model=OmInsightChartEntity,
    version_model=OmInsightChartEntityVersion,
    permission_resource="insight-chart",
    capabilities=NO_BULK_CAPABILITIES,
)
