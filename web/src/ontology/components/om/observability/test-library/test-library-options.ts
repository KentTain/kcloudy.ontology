import type {
  CreateTestDefinition,
  DataQualityDimension,
  DataType,
  TestCaseParameterDefinition,
  TestDataType,
  TestDefinition,
  TestEntityType,
  TestPlatform,
  UpdateTestDefinition,
} from "@/ontology/api/om";

export interface TestLibraryOption<T extends string = string> {
  label: string;
  value: T;
}

export interface TestDefinitionParameterFormValue {
  dataType?: TestDataType | "";
  description?: string;
  displayName?: string;
  name: string;
  required: boolean;
}

export interface TestDefinitionFormValues {
  dataQualityDimension?: DataQualityDimension | "";
  description?: string;
  displayName?: string;
  enabled: boolean;
  entityType: TestEntityType;
  name: string;
  parameterDefinition: TestDefinitionParameterFormValue[];
  sqlExpression?: string;
  supportedDataTypes: DataType[];
  supportedServices: string[];
  testPlatforms: TestPlatform[];
}

export const entityTypeOptions: TestLibraryOption<TestEntityType>[] = [
  { label: "表", value: "TABLE" },
  { label: "列", value: "COLUMN" },
];

export const testPlatformOptions: TestLibraryOption<TestPlatform>[] = [
  { label: "dbt", value: "dbt" },
  { label: "Deequ", value: "Deequ" },
  { label: "Great Expectations", value: "GreatExpectations" },
  { label: "OpenMetadata", value: "OpenMetadata" },
  { label: "Other", value: "Other" },
  { label: "Soda", value: "Soda" },
];

export const dataQualityDimensionOptions: TestLibraryOption<DataQualityDimension>[] = [
  { label: "Accuracy", value: "Accuracy" },
  { label: "Completeness", value: "Completeness" },
  { label: "Consistency", value: "Consistency" },
  { label: "Integrity", value: "Integrity" },
  { label: "No Dimension", value: "NoDimension" },
  { label: "SQL", value: "SQL" },
  { label: "Uniqueness", value: "Uniqueness" },
  { label: "Validity", value: "Validity" },
];

export const dataTypeOptions: TestLibraryOption<DataType>[] = [
  { label: "STRING", value: "STRING" },
  { label: "INT", value: "INT" },
  { label: "BIGINT", value: "BIGINT" },
  { label: "NUMBER", value: "NUMBER" },
  { label: "DECIMAL", value: "DECIMAL" },
  { label: "DOUBLE", value: "DOUBLE" },
  { label: "FLOAT", value: "FLOAT" },
  { label: "BOOLEAN", value: "BOOLEAN" },
  { label: "DATE", value: "DATE" },
  { label: "DATETIME", value: "DATETIME" },
  { label: "TIMESTAMP", value: "TIMESTAMP" },
  { label: "TIME", value: "TIME" },
  { label: "ARRAY", value: "ARRAY" },
  { label: "MAP", value: "MAP" },
  { label: "SET", value: "SET" },
  { label: "JSON", value: "JSON" },
  { label: "TEXT", value: "TEXT" },
  { label: "VARCHAR", value: "VARCHAR" },
  { label: "UNKNOWN", value: "UNKNOWN" },
];

export const parameterDataTypeOptions: TestLibraryOption<TestDataType>[] = [
  { label: "STRING", value: "STRING" },
  { label: "INT", value: "INT" },
  { label: "NUMBER", value: "NUMBER" },
  { label: "DECIMAL", value: "DECIMAL" },
  { label: "DOUBLE", value: "DOUBLE" },
  { label: "FLOAT", value: "FLOAT" },
  { label: "BOOLEAN", value: "BOOLEAN" },
  { label: "DATE", value: "DATE" },
  { label: "DATETIME", value: "DATETIME" },
  { label: "TIMESTAMP", value: "TIMESTAMP" },
  { label: "TIME", value: "TIME" },
  { label: "ARRAY", value: "ARRAY" },
  { label: "MAP", value: "MAP" },
  { label: "SET", value: "SET" },
];

export const databaseServiceTypeOptions: TestLibraryOption[] = [
  { label: "Athena", value: "Athena" },
  { label: "AzureSQL", value: "AzureSQL" },
  { label: "BigQuery", value: "BigQuery" },
  { label: "BigTable", value: "BigTable" },
  { label: "BurstIQ", value: "BurstIQ" },
  { label: "Cassandra", value: "Cassandra" },
  { label: "Clickhouse", value: "Clickhouse" },
  { label: "Cockroach", value: "Cockroach" },
  { label: "Couchbase", value: "Couchbase" },
  { label: "CustomDatabase", value: "CustomDatabase" },
  { label: "Databricks", value: "Databricks" },
  { label: "Datalake", value: "Datalake" },
  { label: "Db2", value: "Db2" },
  { label: "Dbt", value: "Dbt" },
  { label: "DeltaLake", value: "DeltaLake" },
  { label: "DomoDatabase", value: "DomoDatabase" },
  { label: "Doris", value: "Doris" },
  { label: "Dremio", value: "Dremio" },
  { label: "Druid", value: "Druid" },
  { label: "DynamoDB", value: "DynamoDB" },
  { label: "Epic", value: "Epic" },
  { label: "Exasol", value: "Exasol" },
  { label: "Glue", value: "Glue" },
  { label: "Greenplum", value: "Greenplum" },
  { label: "Hive", value: "Hive" },
  { label: "Impala", value: "Impala" },
  { label: "Informix", value: "Informix" },
  { label: "Iomete", value: "Iomete" },
  { label: "MariaDB", value: "MariaDB" },
  { label: "MicrosoftAccess", value: "MicrosoftAccess" },
  { label: "MicrosoftFabric", value: "MicrosoftFabric" },
  { label: "MongoDB", value: "MongoDB" },
  { label: "Mssql", value: "Mssql" },
  { label: "Mysql", value: "Mysql" },
  { label: "Oracle", value: "Oracle" },
  { label: "PinotDB", value: "PinotDB" },
  { label: "Postgres", value: "Postgres" },
  { label: "Presto", value: "Presto" },
  { label: "QueryLog", value: "QueryLog" },
  { label: "QuestDB", value: "QuestDB" },
  { label: "Redshift", value: "Redshift" },
  { label: "SAS", value: "SAS" },
  { label: "SQLite", value: "SQLite" },
  { label: "Salesforce", value: "Salesforce" },
  { label: "SapErp", value: "SapErp" },
  { label: "SapHana", value: "SapHana" },
  { label: "SapSuccessFactors", value: "SapSuccessFactors" },
  { label: "ServiceNow", value: "ServiceNow" },
  { label: "SingleStore", value: "SingleStore" },
  { label: "Snowflake", value: "Snowflake" },
  { label: "SSAS", value: "SSAS" },
  { label: "StarRocks", value: "StarRocks" },
  { label: "Synapse", value: "Synapse" },
  { label: "Teradata", value: "Teradata" },
  { label: "Timescale", value: "Timescale" },
  { label: "Trino", value: "Trino" },
  { label: "UnityCatalog", value: "UnityCatalog" },
  { label: "Vertica", value: "Vertica" },
];

export function testDefinitionDisplayName(testDefinition: TestDefinition) {
  return (
    testDefinition.displayName || testDefinition.name || testDefinition.fullyQualifiedName || "-"
  );
}

export function getEntityTypeLabel(value?: string) {
  return entityTypeOptions.find((option) => option.value === value)?.label ?? "-";
}

export function getTestPlatformLabel(value: string) {
  return testPlatformOptions.find((option) => option.value === value)?.label ?? value;
}

export function getDataQualityDimensionLabel(value?: string) {
  if (!value) {
    return "-";
  }

  return dataQualityDimensionOptions.find((option) => option.value === value)?.label ?? value;
}

export function isTestDefinitionEnabled(testDefinition: TestDefinition) {
  return testDefinition.enabled !== false;
}

export function isExternalTestDefinition(testDefinition: TestDefinition) {
  // testPlatforms 可缺（OM 契约可选），缺省视为非外部
  const platforms = testDefinition.testPlatforms ?? [];
  return platforms.length > 0 && !platforms.includes("OpenMetadata");
}

export function isSystemTestDefinition(testDefinition: TestDefinition) {
  return testDefinition.provider === "system";
}

export function canEditTestDefinition(testDefinition: TestDefinition) {
  return !isSystemTestDefinition(testDefinition);
}

export function canDeleteTestDefinition(testDefinition: TestDefinition) {
  return !isSystemTestDefinition(testDefinition);
}

export function canToggleTestDefinition(testDefinition: TestDefinition) {
  return !isExternalTestDefinition(testDefinition);
}

export function buildValidatorClass(entityType: TestEntityType, sqlExpression?: string) {
  if (!sqlExpression?.trim()) {
    return undefined;
  }

  return entityType === "COLUMN"
    ? "ColumnRuleLibrarySqlExpressionValidator"
    : "TableRuleLibrarySqlExpressionValidator";
}

export function defaultTestDefinitionFormValues(): TestDefinitionFormValues {
  return {
    dataQualityDimension: "",
    description: "",
    displayName: "",
    enabled: true,
    entityType: "TABLE",
    name: "",
    parameterDefinition: [],
    sqlExpression: "",
    supportedDataTypes: [],
    supportedServices: [],
    testPlatforms: ["OpenMetadata"],
  };
}

export function formValuesFromTestDefinition(
  testDefinition: TestDefinition
): TestDefinitionFormValues {
  return {
    dataQualityDimension: testDefinition.dataQualityDimension ?? "",
    description: testDefinition.description ?? "",
    displayName: testDefinition.displayName ?? "",
    enabled: isTestDefinitionEnabled(testDefinition),
    entityType: testDefinition.entityType ?? "TABLE",
    name: testDefinition.name,
    parameterDefinition: (testDefinition.parameterDefinition ?? []).map((parameter) => ({
      dataType: parameter.dataType ?? "",
      description: parameter.description ?? "",
      displayName: parameter.displayName ?? "",
      name: parameter.name ?? "",
      required: parameter.required === true,
    })),
    sqlExpression: testDefinition.sqlExpression ?? "",
    supportedDataTypes: testDefinition.supportedDataTypes ?? [],
    supportedServices: testDefinition.supportedServices ?? [],
    testPlatforms: testDefinition.testPlatforms ?? ["OpenMetadata"],
  };
}

export function normalizeFormValues(
  values: TestDefinitionFormValues
): CreateTestDefinition & Pick<UpdateTestDefinition, "enabled"> {
  const sqlExpression = normalizeString(values.sqlExpression);
  const payload: CreateTestDefinition & Pick<UpdateTestDefinition, "enabled"> = {
    enabled: values.enabled,
    entityType: values.entityType,
    name: values.name.trim(),
    testPlatforms: values.testPlatforms,
  };

  const displayName = normalizeString(values.displayName);
  const description = normalizeString(values.description);
  const dataQualityDimension = normalizeString(values.dataQualityDimension);
  const parameterDefinition = normalizeParameterDefinition(values.parameterDefinition);
  const validatorClass = buildValidatorClass(values.entityType, sqlExpression);

  if (displayName) {
    payload.displayName = displayName;
  }
  if (description) {
    payload.description = description;
  }
  if (sqlExpression) {
    payload.sqlExpression = sqlExpression;
  }
  if (dataQualityDimension) {
    payload.dataQualityDimension = dataQualityDimension as DataQualityDimension;
  }
  if (values.supportedDataTypes.length > 0) {
    payload.supportedDataTypes = values.supportedDataTypes;
  }
  if (values.supportedServices.length > 0) {
    payload.supportedServices = values.supportedServices;
  } else {
    payload.supportedServices = [];
  }
  if (parameterDefinition.length > 0) {
    payload.parameterDefinition = parameterDefinition;
  }
  if (validatorClass) {
    payload.validatorClass = validatorClass;
  }

  return payload;
}

function normalizeString(value?: string) {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
}

function normalizeParameterDefinition(
  parameters: TestDefinitionParameterFormValue[]
): TestCaseParameterDefinition[] {
  return parameters
    .map((parameter) => {
      const normalized: TestCaseParameterDefinition = {
        name: parameter.name.trim(),
        required: parameter.required,
      };
      const displayName = normalizeString(parameter.displayName);
      const description = normalizeString(parameter.description);

      if (displayName) {
        normalized.displayName = displayName;
      }
      if (description) {
        normalized.description = description;
      }
      if (parameter.dataType) {
        normalized.dataType = parameter.dataType;
      }

      return normalized;
    })
    .filter((parameter) => Boolean(parameter.name));
}
