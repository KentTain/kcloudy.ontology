"""分类标签域实体声明：分类 / 标签"""

from ontology.entities.capabilities import (
    NO_SOCIAL_CAPABILITIES,
    NO_SOCIAL_WITH_CSV_CAPABILITIES,
)
from ontology.entities.list_filters import tag_filter
from ontology.models.classification import (
    ClassificationEntity,
    ClassificationEntityVersion,
    TagEntity,
    TagEntityVersion,
)
from ontology.registry import EntitySpec

CLASSIFICATION_SPEC = EntitySpec(
    entity_type="classification",
    collection_path="classifications",
    model=ClassificationEntity,
    version_model=ClassificationEntityVersion,
    permission_resource="classification",
    capabilities=NO_SOCIAL_WITH_CSV_CAPABILITIES,
)

TAG_SPEC = EntitySpec(
    entity_type="tag",
    collection_path="tags",
    model=TagEntity,
    version_model=TagEntityVersion,
    permission_resource="tag",
    capabilities=NO_SOCIAL_CAPABILITIES,
    list_filter_resolvers=(tag_filter,),
)
