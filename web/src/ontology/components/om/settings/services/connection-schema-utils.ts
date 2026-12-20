import { isProxy, toRaw } from "vue";

import type { ServiceCategory } from "@/ontology/api/om";

import { connectionLabelZh } from "./connection-label-zh";

export interface JsonSchema {
  additionalProperties?: boolean | JsonSchema | Record<string, unknown>;
  const?: unknown;
  default?: unknown;
  description?: string;
  enum?: unknown[];
  format?: string;
  items?: JsonSchema;
  mask?: boolean;
  oneOf?: JsonSchema[];
  properties?: Record<string, JsonSchema>;
  required?: string[];
  title?: string;
  type?: string | string[];
  uiFieldType?: string;
}

export interface ConnectionSchemaField {
  description?: string;
  enumOptions?: Array<{ label: string; value: string }>;
  key: string;
  label: string;
  oneOfOptions?: Array<{ label: string; schema: JsonSchema; value: string }>;
  path: string[];
  required: boolean;
  schema: JsonSchema;
  type: "array" | "boolean" | "enum" | "number" | "object" | "password" | "string";
}

export interface SchemaToFieldsOptions {
  includeFilterPatterns?: boolean;
}

const schemaModules = import.meta.glob("./connection-schemas/connections/**/*.json", {
  eager: true,
  import: "default",
}) as Record<string, JsonSchema>;

const filterPatternFields = new Set([
  "databaseFilterPattern",
  "schemaFilterPattern",
  "tableFilterPattern",
  "storedProcedureFilterPattern",
  "apiCollectionFilterPattern",
  "apiEndpointFilterPattern",
  "dashboardFilterPattern",
  "containerFilterPattern",
  "mlModelFilterPattern",
  "pipelineFilterPattern",
  "topicFilterPattern",
  "searchIndexFilterPattern",
  "chartFilterPattern",
  "dataModelFilterPattern",
  "projectFilterPattern",
  "classificationFilterPattern",
  "directoryFilterPattern",
  "fileFilterPattern",
  "spreadsheetFilterPattern",
  "worksheetFilterPattern",
]);

const hiddenFields = new Set([
  "type",
  "supportsIncrementalMetadataExtraction",
  "supportsMetadataExtraction",
  "supportsSystemProfile",
  "supportsDataDiff",
  "supportsUsageExtraction",
  "supportsLineageExtraction",
  "supportsViewLineageExtraction",
  "supportsProfiler",
  "supportsDatabase",
  "supportsQueryComment",
  "supportsDBTExtraction",
]);

const schemaPathByService: Partial<Record<ServiceCategory, Record<string, string>>> = {
  apiServices: {
    REST: "api/restConnection.json",
    Rest: "api/restConnection.json",
  },
  dashboardServices: {
    CustomDashboard: "dashboard/customDashboardConnection.json",
    DomoDashboard: "dashboard/domoDashboardConnection.json",
    Grafana: "dashboard/grafanaConnection.json",
    Hex: "dashboard/hexConnection.json",
    Lightdash: "dashboard/lightdashConnection.json",
    Looker: "dashboard/lookerConnection.json",
    Metabase: "dashboard/metabaseConnection.json",
    MicroStrategy: "dashboard/microStrategyConnection.json",
    Mode: "dashboard/modeConnection.json",
    PowerBI: "dashboard/powerBIConnection.json",
    QlikCloud: "dashboard/qlikCloudConnection.json",
    QlikSense: "dashboard/qlikSenseConnection.json",
    QuickSight: "dashboard/quickSightConnection.json",
    Redash: "dashboard/redashConnection.json",
    Sigma: "dashboard/sigmaConnection.json",
    Ssrs: "dashboard/ssrsConnection.json",
    Superset: "dashboard/supersetConnection.json",
    Tableau: "dashboard/tableauConnection.json",
    ThoughtSpot: "dashboard/thoughtSpotConnection.json",
  },
  databaseServices: {
    Athena: "database/athenaConnection.json",
    AzureSQL: "database/azureSQLConnection.json",
    BigQuery: "database/bigQueryConnection.json",
    BigTable: "database/bigTableConnection.json",
    BurstIQ: "database/burstIQConnection.json",
    Cassandra: "database/cassandraConnection.json",
    Clickhouse: "database/clickhouseConnection.json",
    Cockroach: "database/cockroachConnection.json",
    Couchbase: "database/couchbaseConnection.json",
    CustomDatabase: "database/customDatabaseConnection.json",
    Databricks: "database/databricksConnection.json",
    Datalake: "database/datalakeConnection.json",
    Db2: "database/db2Connection.json",
    DeltaLake: "database/deltaLakeConnection.json",
    DomoDatabase: "database/domoDatabaseConnection.json",
    Doris: "database/dorisConnection.json",
    Dremio: "database/dremioConnection.json",
    Druid: "database/druidConnection.json",
    DynamoDB: "database/dynamoDBConnection.json",
    Exasol: "database/exasolConnection.json",
    Glue: "database/glueConnection.json",
    Greenplum: "database/greenplumConnection.json",
    Hive: "database/hiveConnection.json",
    Impala: "database/impalaConnection.json",
    Iomete: "database/iometeConnection.json",
    MariaDB: "database/mariaDBConnection.json",
    MongoDB: "database/mongoDBConnection.json",
    Mssql: "database/mssqlConnection.json",
    Mysql: "database/mysqlConnection.json",
    Oracle: "database/oracleConnection.json",
    PinotDB: "database/pinotDBConnection.json",
    Postgres: "database/postgresConnection.json",
    Presto: "database/prestoConnection.json",
    QuestDB: "database/questdbConnection.json",
    Redshift: "database/redshiftConnection.json",
    SAS: "database/sasConnection.json",
    Salesforce: "database/salesforceConnection.json",
    SapErp: "database/sapErpConnection.json",
    SapHana: "database/sapHanaConnection.json",
    SingleStore: "database/singleStoreConnection.json",
    Snowflake: "database/snowflakeConnection.json",
    SQLite: "database/sqliteConnection.json",
    StarRocks: "database/starrocksConnection.json",
    Teradata: "database/teradataConnection.json",
    Timescale: "database/timescaleConnection.json",
    Trino: "database/trinoConnection.json",
    UnityCatalog: "database/unityCatalogConnection.json",
    Vertica: "database/verticaConnection.json",
  },
  driveServices: {
    CustomDrive: "drive/customDriveConnection.json",
    GoogleDrive: "drive/googleDriveConnection.json",
    SFTP: "drive/sftpConnection.json",
    Sftp: "drive/sftpConnection.json",
  },
  messagingServices: {
    CustomMessaging: "messaging/customMessagingConnection.json",
    Kafka: "messaging/kafkaConnection.json",
    Kinesis: "messaging/kinesisConnection.json",
    PubSub: "messaging/pubSubConnection.json",
    Redpanda: "messaging/redpandaConnection.json",
  },
  metadataServices: {
    AlationSink: "metadata/alationSinkConnection.json",
    Amundsen: "metadata/amundsenConnection.json",
    Atlas: "metadata/atlasConnection.json",
  },
  mlmodelServices: {
    CustomMlModel: "mlmodel/customMlModelConnection.json",
    Mlflow: "mlmodel/mlflowConnection.json",
    SageMaker: "mlmodel/sageMakerConnection.json",
  },
  pipelineServices: {
    Airbyte: "pipeline/airbyteConnection.json",
    Airflow: "pipeline/airflowConnection.json",
    CustomPipeline: "pipeline/customPipelineConnection.json",
    Dagster: "pipeline/dagsterConnection.json",
    DatabricksPipeline: "pipeline/databricksPipelineConnection.json",
    DBTCloud: "pipeline/dbtCloudConnection.json",
    DbtCloud: "pipeline/dbtCloudConnection.json",
    DomoPipeline: "pipeline/domoPipelineConnection.json",
    Fivetran: "pipeline/fivetranConnection.json",
    Flink: "pipeline/flinkConnection.json",
    GluePipeline: "pipeline/gluePipelineConnection.json",
    KafkaConnect: "pipeline/kafkaConnectConnection.json",
    KinesisFirehose: "pipeline/kinesisFirehoseConnection.json",
    Nifi: "pipeline/nifiConnection.json",
    OpenLineage: "pipeline/openLineageConnection.json",
    Spline: "pipeline/splineConnection.json",
  },
  searchServices: {
    CustomSearch: "search/customSearchConnection.json",
    ElasticSearch: "search/elasticSearchConnection.json",
    OpenSearch: "search/openSearchConnection.json",
  },
  storageServices: {
    CustomStorage: "storage/customStorageConnection.json",
    GCS: "storage/gcsConnection.json",
    Gcs: "storage/gcsConnection.json",
    S3: "storage/s3Connection.json",
  },
};

export function getConnectionSchema(
  serviceCategory: ServiceCategory,
  serviceType: string
): JsonSchema | undefined {
  const relativePath = schemaPathByService[serviceCategory]?.[serviceType];
  if (!relativePath) {
    return undefined;
  }

  const moduleKey = `./connection-schemas/connections/${relativePath}`;
  return cloneSchema(schemaModules[moduleKey]);
}

export function getConnectionSchemaFields(
  serviceCategory: ServiceCategory,
  serviceType: string,
  options: SchemaToFieldsOptions = {}
): ConnectionSchemaField[] {
  const schema = getConnectionSchema(serviceCategory, serviceType);
  return schema ? schemaToFields(schema, [], options) : [];
}

/** 基本配置（顶层必填 ∪ 指定字段）/ 高级配置（其余顶层选填，表单侧默认折叠）分组。
 * extraBasicKeys：按字段 key 补入基本配置的选填项（数据库服务传连接协议 scheme
 * 与认证配置 authType——后者内含密码子字段，属连接必备语义） */
export function splitBasicAdvancedFields<T extends { key: string; required: boolean }>(
  fields: T[],
  extraBasicKeys: string[] = []
): { advanced: T[]; basic: T[] } {
  const extra = new Set(extraBasicKeys);
  return {
    advanced: fields.filter((field) => !field.required && !extra.has(field.key)),
    basic: fields.filter((field) => field.required || extra.has(field.key)),
  };
}

/** 数据库服务基本配置的固定补入字段（连接协议 + 认证配置类型，47 连接器同构） */
export const DATABASE_BASIC_FIELD_KEYS = ["scheme", "authType"];

export function schemaToFields(
  schema: JsonSchema,
  parentPath: string[] = [],
  options: SchemaToFieldsOptions = {}
) {
  const fields: ConnectionSchemaField[] = [];
  const required = new Set(schema.required ?? []);

  for (const [key, childSchema] of Object.entries(schema.properties ?? {})) {
    if (shouldHideField(key) && !(options.includeFilterPatterns && filterPatternFields.has(key))) {
      continue;
    }

    const path = [...parentPath, key];
    fields.push({
      description: childSchema.description,
      enumOptions: enumOptions(childSchema),
      key,
      // label 中文映射优先（connection-label-zh），未命中回退 schema title / key 驼峰
      label: connectionLabelZh(childSchema.title) ?? childSchema.title ?? startCase(key),
      oneOfOptions: oneOfOptions(childSchema),
      path,
      required: required.has(key),
      schema: childSchema,
      type: fieldType(childSchema),
    });
  }

  return fields;
}

export function validateConnectionData(
  serviceCategory: ServiceCategory,
  serviceType: string,
  data: Record<string, unknown>
) {
  const schema = getConnectionSchema(serviceCategory, serviceType);
  if (!schema) {
    return {};
  }

  const errors: Record<string, string> = {};
  validateSchemaRequired(schema, data, [], errors);
  return errors;
}

export function getSchemaDefaultData(schema?: JsonSchema) {
  if (!schema) {
    return {};
  }

  const data: Record<string, unknown> = {};
  for (const [key, childSchema] of Object.entries(schema.properties ?? {})) {
    if (shouldHideField(key) && key !== "type") {
      continue;
    }
    if (childSchema.const !== undefined && childSchema.const !== null) {
      data[key] = childSchema.const;
      continue;
    }
    if (childSchema.default !== undefined && childSchema.default !== null) {
      data[key] = childSchema.default;
      continue;
    }
    if (childSchema.properties) {
      const childData = getSchemaDefaultData(childSchema);
      if (Object.keys(childData).length) {
        data[key] = childData;
      }
    }
  }
  return data;
}

export function fieldType(schema: JsonSchema): ConnectionSchemaField["type"] {
  if (schema.oneOf?.length) {
    return "object";
  }
  if (schema.enum?.length) {
    return "enum";
  }
  if (schema.format === "password" || schema.mask) {
    return "password";
  }
  const type = Array.isArray(schema.type) ? schema.type[0] : schema.type;
  if (type === "boolean") {
    return "boolean";
  }
  if (type === "integer" || type === "number") {
    return "number";
  }
  if (type === "object") {
    return "object";
  }
  if (type === "array") {
    return "array";
  }
  return "string";
}

export function getValueByPath(data: Record<string, unknown>, path: string[]) {
  let current: unknown = data;
  for (const key of path) {
    if (!current || typeof current !== "object") {
      return undefined;
    }
    current = (current as Record<string, unknown>)[key];
  }
  return current;
}

export function setValueByPath(data: Record<string, unknown>, path: string[], value: unknown) {
  const next = cloneConnectionData(data);
  let current = next;

  for (const key of path.slice(0, -1)) {
    if (!current[key] || typeof current[key] !== "object") {
      current[key] = {};
    }
    current = current[key] as Record<string, unknown>;
  }

  const lastKey = path.at(-1);
  if (lastKey) {
    if (value === undefined || value === null || value === "") {
      delete current[lastKey];
    } else {
      current[lastKey] = value;
    }
  }

  return next;
}

function cloneConnectionData<T>(value: T): T {
  const rawValue = isProxy(value) ? toRaw(value) : value;

  if (Array.isArray(rawValue)) {
    return rawValue.map((item) => cloneConnectionData(item)) as T;
  }

  if (rawValue && typeof rawValue === "object") {
    const output: Record<string, unknown> = {};
    for (const [key, childValue] of Object.entries(rawValue as Record<string, unknown>)) {
      output[key] = cloneConnectionData(childValue);
    }
    return output as T;
  }

  return rawValue;
}

export function parseArrayValue(value: unknown) {
  if (Array.isArray(value)) {
    return value.join("\n");
  }
  return String(value ?? "");
}

export function normalizeArrayInput(value: string) {
  return value
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function parseObjectEntryValue(value: string) {
  const trimmed = value.trim();
  if (!trimmed) {
    return "";
  }

  try {
    return JSON.parse(trimmed) as unknown;
  } catch {
    return trimmed;
  }
}

export function stringifyObjectEntryValue(value: unknown) {
  if (value === undefined || value === null) {
    return "";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

export function supportsAdditionalProperties(schema: JsonSchema) {
  return Boolean(schema.additionalProperties);
}

export function selectedOneOfSchema(schema: JsonSchema, value: unknown) {
  if (!value || typeof value !== "object") {
    return schema.oneOf?.[0];
  }

  const recordValue = value as Record<string, unknown>;
  const type = recordValue.type;
  const typeMatch = schema.oneOf?.find((option) => {
    const typeSchema = option.properties?.type;
    return typeSchema?.const === type || typeSchema?.default === type;
  });

  if (typeMatch) {
    return typeMatch;
  }

  const valueKeys = Object.keys(recordValue);
  if (valueKeys.length) {
    return (
      schema.oneOf?.find((option) => valueKeys.some((key) => Boolean(option.properties?.[key]))) ??
      schema.oneOf?.[0]
    );
  }

  return schema.oneOf?.[0];
}

function validateSchemaRequired(
  schema: JsonSchema,
  data: Record<string, unknown>,
  path: string[],
  errors: Record<string, string>
) {
  for (const key of schema.required ?? []) {
    if (shouldHideField(key)) {
      continue;
    }
    const nextPath = [...path, key];
    const value = getValueByPath(data, nextPath);
    if (value === undefined || value === null || value === "") {
      errors[nextPath.join(".")] = "此字段为必填项";
    }
  }

  for (const [key, childSchema] of Object.entries(schema.properties ?? {})) {
    if (shouldHideField(key)) {
      continue;
    }
    const nextPath = [...path, key];
    const childValue = getValueByPath(data, nextPath);
    if (childSchema.oneOf?.length && childValue && typeof childValue === "object") {
      const selected = selectedOneOfSchema(childSchema, childValue);
      if (selected) {
        validateSchemaRequired(selected, data, nextPath, errors);
      }
      continue;
    }
    if (
      childSchema.properties &&
      childValue &&
      typeof childValue === "object" &&
      !Array.isArray(childValue)
    ) {
      validateSchemaRequired(childSchema, data, nextPath, errors);
    }
  }
}

function enumOptions(schema: JsonSchema) {
  return schema.enum?.map((item) => ({
    label: String(item),
    value: String(item),
  }));
}

function oneOfOptions(schema: JsonSchema) {
  return schema.oneOf?.map((option, index) => ({
    label: connectionLabelZh(option.title) ?? option.title ?? `Option ${index + 1}`,
    schema: option,
    value: oneOfOptionValue(option, index),
  }));
}

function oneOfOptionValue(schema: JsonSchema, index: number) {
  const typeSchema = schema.properties?.type;
  return String(typeSchema?.default ?? typeSchema?.const ?? schema.title ?? index);
}

function shouldHideField(key: string) {
  return hiddenFields.has(key) || filterPatternFields.has(key);
}

function cloneSchema(schema?: JsonSchema) {
  return schema ? structuredClone(schema) : undefined;
}

function startCase(value: string) {
  return value
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}
