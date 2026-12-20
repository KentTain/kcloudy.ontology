"""本体工作区（③ 层 Fuseki 持久图）"""

from ontology.services.workspace.fuseki_client import (
    FusekiClient,
    get_fuseki_client,
    set_fuseki_client,
)
from ontology.services.workspace.artifact_service import OntologyArtifactService
from ontology.services.workspace.concept_service import (
    OntologyConceptSchemeService,
    OntologyConceptService,
)
from ontology.services.workspace.inference_service import OntologyInferenceService
from ontology.services.workspace.mapping_service import OntologyMappingService
from ontology.services.workspace.model_service import (
    OntologyModelService,
    workspace_graph,
)
from ontology.services.workspace.release_service import OntologyReleaseService
from ontology.services.workspace.rule_service import OntologyRuleService
from ontology.services.workspace.shacl_service import OntologyShaclService

__all__ = [
    "FusekiClient",
    "OntologyArtifactService",
    "OntologyConceptSchemeService",
    "OntologyConceptService",
    "OntologyInferenceService",
    "OntologyMappingService",
    "OntologyModelService",
    "OntologyReleaseService",
    "OntologyRuleService",
    "OntologyShaclService",
    "get_fuseki_client",
    "set_fuseki_client",
    "workspace_graph",
]
