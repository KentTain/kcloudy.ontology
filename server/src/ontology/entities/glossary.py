"""术语域实体声明：术语表 / 术语"""

from ontology.entities.list_filters import glossary_term_filter
from ontology.models.glossary import (
    GlossaryEntity,
    GlossaryEntityVersion,
    GlossaryTermEntity,
    GlossaryTermEntityVersion,
)
from ontology.registry import ALL_CAPABILITIES, EntitySpec

GLOSSARY_SPEC = EntitySpec(
    entity_type="glossary",
    collection_path="glossaries",
    model=GlossaryEntity,
    version_model=GlossaryEntityVersion,
    permission_resource="glossary",
    capabilities=ALL_CAPABILITIES,
)

GLOSSARY_TERM_SPEC = EntitySpec(
    entity_type="glossaryTerm",
    collection_path="glossaryTerms",
    model=GlossaryTermEntity,
    version_model=GlossaryTermEntityVersion,
    permission_resource="term",
    capabilities=ALL_CAPABILITIES,
    list_filter_resolvers=(glossary_term_filter,),
)
