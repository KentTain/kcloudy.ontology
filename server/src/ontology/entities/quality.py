"""质量域实体声明：套件 / 用例 / 定义库"""

from ontology.models.quality import (
    TestCaseEntity,
    TestCaseEntityVersion,
    TestSuiteEntity,
    TestSuiteEntityVersion,
)
from ontology.models.quality import (
    OmTestDefinitionEntity,
    OmTestDefinitionEntityVersion,
)
from ontology.entities.capabilities import NO_BULK_CAPABILITIES
from ontology.registry import EntitySpec

TEST_SUITE_SPEC = EntitySpec(
    entity_type="testSuite",
    collection_path="testSuites",
    model=TestSuiteEntity,
    version_model=TestSuiteEntityVersion,
    permission_resource="quality",
)

TEST_CASE_SPEC = EntitySpec(
    entity_type="testCase",
    collection_path="testCases",
    model=TestCaseEntity,
    version_model=TestCaseEntityVersion,
    permission_resource="quality",
)

TEST_DEFINITION_SPEC = EntitySpec(
    entity_type="testDefinition",
    collection_path="testDefinitions",
    model=OmTestDefinitionEntity,
    version_model=OmTestDefinitionEntityVersion,
    permission_resource="test-definition",
    capabilities=NO_BULK_CAPABILITIES,
)
