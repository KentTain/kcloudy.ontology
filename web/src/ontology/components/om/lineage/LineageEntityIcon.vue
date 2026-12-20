<script lang="ts" setup>
import { computed } from "vue";

import type { LineageNodeData } from "@/ontology/api/om";

const props = defineProps<{
  entity: LineageNodeData;
  size?: "sm" | "md";
}>();

const assetModules = import.meta.glob("../../../assets/{entity,service}/*.{png,svg}", {
  eager: true,
  import: "default",
}) as Record<string, string>;

function asset(path: string) {
  return assetModules[path] ?? "";
}

const entityIconMap: Record<string, string> = {
  apiCollection: asset("../../../assets/entity/ic-api-collection-default.svg"),
  apiEndpoint: asset("../../../assets/entity/ic-api-endpoint-default.svg"),
  apiService: asset("../../../assets/entity/ic-api-service-default.svg"),
  chart: asset("../../../assets/entity/chart.svg"),
  dashboard: asset("../../../assets/entity/ic-dashboard.svg"),
  database: asset("../../../assets/entity/ic-database.svg"),
  databaseSchema: asset("../../../assets/entity/ic-schema.svg"),
  databaseService: asset("../../../assets/service/ic-custom-database.svg"),
  dataProduct: asset("../../../assets/entity/ic-data-product.svg"),
  directory: asset("../../../assets/entity/ic-directory.svg"),
  domain: asset("../../../assets/entity/ic-domain.svg"),
  driveService: asset("../../../assets/entity/ic-drive-service.svg"),
  file: asset("../../../assets/entity/ic-file.svg"),
  glossaryTerm: asset("../../../assets/entity/book.svg"),
  metadataService: asset("../../../assets/entity/metadata-service.svg"),
  metric: asset("../../../assets/entity/metric.svg"),
  mlmodel: asset("../../../assets/entity/ic-ml-model.svg"),
  mlmodelService: asset("../../../assets/service/ic-custom-model.svg"),
  pipeline: asset("../../../assets/entity/ic-pipeline.svg"),
  pipelineService: asset("../../../assets/service/pipeline.svg"),
  searchIndex: asset("../../../assets/service/ic-custom-search.svg"),
  searchService: asset("../../../assets/service/ic-custom-search.svg"),
  service: asset("../../../assets/entity/default-service-icon.svg"),
  spreadsheet: asset("../../../assets/entity/ic-spreadsheet.svg"),
  storageService: asset("../../../assets/service/ic-custom-storage.svg"),
  storedProcedure: asset("../../../assets/entity/ic-stored-procedure.svg"),
  table: asset("../../../assets/entity/ic-table.svg"),
  tag: asset("../../../assets/entity/tag.svg"),
  topic: asset("../../../assets/entity/ic-topic.svg"),
  worksheet: asset("../../../assets/entity/ic-worksheet.svg"),
};

const serviceIconMap: Record<string, string> = {
  airbyte: asset("../../../assets/service/Airbyte.png"),
  airflow: asset("../../../assets/service/service-icon-airflow.png"),
  alationsink: asset("../../../assets/service/service-icon-alation-sink.png"),
  amundsen: asset("../../../assets/service/service-icon-amundsen.png"),
  athena: asset("../../../assets/service/service-icon-athena.png"),
  atlas: asset("../../../assets/service/service-icon-atlas.svg"),
  azuresql: asset("../../../assets/service/service-icon-azuresql.png"),
  bigquery: asset("../../../assets/service/service-icon-query.png"),
  bigtable: asset("../../../assets/service/service-icon-bigtable.png"),
  cassandra: asset("../../../assets/service/service-icon-cassandra.png"),
  clickhouse: asset("../../../assets/service/service-icon-clickhouse.png"),
  cockroach: asset("../../../assets/service/service-icon-cockroach.png"),
  couchbase: asset("../../../assets/service/service-icon-couchbase.svg"),
  dagster: asset("../../../assets/service/service-icon-dagster.png"),
  databricks: asset("../../../assets/service/service-icon-databrick.png"),
  databrickspipeline: asset("../../../assets/service/service-icon-databrick.png"),
  datalake: asset("../../../assets/service/service-icon-datalake.png"),
  db2: asset("../../../assets/service/service-icon-ibmdb2.png"),
  dbtcloud: asset("../../../assets/service/service-icon-dbt.png"),
  deltalake: asset("../../../assets/service/service-icon-delta-lake.png"),
  domo: asset("../../../assets/service/service-icon-domo.png"),
  domodashboard: asset("../../../assets/service/service-icon-domo.png"),
  domodatabase: asset("../../../assets/service/service-icon-domo.png"),
  domopipeline: asset("../../../assets/service/service-icon-domo.png"),
  doris: asset("../../../assets/service/service-icon-doris.png"),
  druid: asset("../../../assets/service/service-icon-druid.png"),
  dynamodb: asset("../../../assets/service/service-icon-dynamodb.png"),
  elasticsearch: asset("../../../assets/service/elasticsearch.svg"),
  exasol: asset("../../../assets/service/service-icon-exasol.png"),
  fivetran: asset("../../../assets/service/service-icon-fivetran.png"),
  flink: asset("../../../assets/service/service-icon-flink.png"),
  gcs: asset("../../../assets/service/service-icon-gcs.png"),
  glue: asset("../../../assets/service/service-icon-glue.png"),
  gluepipeline: asset("../../../assets/service/service-icon-glue.png"),
  googledrive: asset("../../../assets/service/service-icon-google-drive.svg"),
  grafana: asset("../../../assets/service/service-icon-grafana.png"),
  greenplum: asset("../../../assets/service/service-icon-greenplum.png"),
  hex: asset("../../../assets/service/service-icon-hex.svg"),
  hive: asset("../../../assets/service/service-icon-hive.png"),
  impala: asset("../../../assets/service/service-icon-impala.png"),
  iomete: asset("../../../assets/service/service-icon-iomete.png"),
  kafka: asset("../../../assets/service/service-icon-kafka.png"),
  kafkaconnect: asset("../../../assets/service/service-icon-kafka.png"),
  kinesis: asset("../../../assets/service/service-icon-kinesis.png"),
  lightdash: asset("../../../assets/service/service-icon-lightdash.png"),
  looker: asset("../../../assets/service/service-icon-looker.png"),
  mariadb: asset("../../../assets/service/service-icon-mariadb.png"),
  metabase: asset("../../../assets/service/service-icon-metabase.png"),
  microstrategy: asset("../../../assets/service/service-icon-microstrategy.svg"),
  mlflow: asset("../../../assets/service/service-icon-mlflow.png"),
  mode: asset("../../../assets/service/service-icon-mode.png"),
  mongodb: asset("../../../assets/service/service-icon-mongodb.png"),
  mssql: asset("../../../assets/service/service-icon-mssql.png"),
  mysql: asset("../../../assets/service/service-icon-sql.png"),
  nifi: asset("../../../assets/service/service-icon-nifi.png"),
  openlineage: asset("../../../assets/service/service-icon-openlineage.svg"),
  openmetadata: asset("../../../assets/service/logo-monogram.svg"),
  opensearch: asset("../../../assets/service/open-search.svg"),
  oracle: asset("../../../assets/service/service-icon-oracle.png"),
  pinotdb: asset("../../../assets/service/service-icon-pinot.png"),
  postgres: asset("../../../assets/service/service-icon-post.png"),
  powerbi: asset("../../../assets/service/service-icon-power-bi.png"),
  presto: asset("../../../assets/service/service-icon-presto.png"),
  pubsub: asset("../../../assets/service/service-icon-pubsub.svg"),
  qliksense: asset("../../../assets/service/service-icon-qlik-sense.png"),
  questdb: asset("../../../assets/service/service-icon-questdb.png"),
  quicksight: asset("../../../assets/service/service-icon-quicksight.png"),
  redash: asset("../../../assets/service/service-icon-redash.png"),
  redpanda: asset("../../../assets/service/service-icon-redpanda.png"),
  redshift: asset("../../../assets/service/service-icon-redshift.png"),
  rest: asset("../../../assets/service/ic-service-rest-api.svg"),
  s3: asset("../../../assets/service/service-icon-amazon-s3.svg"),
  sagemaker: asset("../../../assets/service/service-icon-sagemaker.png"),
  salesforce: asset("../../../assets/service/service-icon-salesforce.png"),
  saperp: asset("../../../assets/service/service-icon-sap-erp.png"),
  saphana: asset("../../../assets/service/service-icon-sap-hana.png"),
  sas: asset("../../../assets/service/service-icon-sas.svg"),
  scikit: asset("../../../assets/service/service-icon-scikit.png"),
  sftp: asset("../../../assets/service/service-icon-sftp.svg"),
  sigma: asset("../../../assets/service/service-icon-sigma.png"),
  singlestore: asset("../../../assets/service/service-icon-singlestore.png"),
  snowflake: asset("../../../assets/service/service-icon-snowflakes.png"),
  spark: asset("../../../assets/service/service-icon-spark.png"),
  spline: asset("../../../assets/service/service-icon-spline.png"),
  sqlite: asset("../../../assets/service/service-icon-sqlite.png"),
  ssrs: asset("../../../assets/service/service-icon-ssrs.png"),
  starrocks: asset("../../../assets/service/service-icon-starrocks.png"),
  superset: asset("../../../assets/service/service-icon-superset.png"),
  tableau: asset("../../../assets/service/service-icon-tableau.png"),
  teradata: asset("../../../assets/service/teradata.svg"),
  timescale: asset("../../../assets/service/service-icon-timescale.png"),
  trino: asset("../../../assets/service/service-icon-trino.png"),
  unitycatalog: asset("../../../assets/service/service-icon-unitycatalog.svg"),
  vertica: asset("../../../assets/service/service-icon-vertica.png"),
};

const defaultServiceIconMap: Record<string, string> = {
  apiService: asset("../../../assets/service/ic-service-rest-api.svg"),
  dashboardService: asset("../../../assets/entity/ic-dashboard.svg"),
  databaseService: asset("../../../assets/service/ic-custom-database.svg"),
  driveService: asset("../../../assets/service/ic-custom-drive.svg"),
  messagingService: asset("../../../assets/service/topic.svg"),
  metadataService: asset("../../../assets/entity/metadata-service.svg"),
  mlmodelService: asset("../../../assets/service/ic-custom-model.svg"),
  pipelineService: asset("../../../assets/service/pipeline.svg"),
  searchService: asset("../../../assets/service/ic-custom-search.svg"),
  securityService: asset("../../../assets/service/security-safe.svg"),
  service: asset("../../../assets/entity/default-service-icon.svg"),
  storageService: asset("../../../assets/service/ic-custom-storage.svg"),
};

function normalize(value?: string) {
  return String(value ?? "")
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "");
}

const iconUrl = computed(() => {
  if (props.entity.style?.iconURL) {
    return props.entity.style.iconURL;
  }

  const serviceType = normalize(props.entity.serviceType);
  if (serviceType && serviceIconMap[serviceType]) {
    return serviceIconMap[serviceType];
  }

  const entityType = String(props.entity.entityType ?? props.entity.type ?? "");
  return (
    defaultServiceIconMap[entityType] ??
    entityIconMap[entityType] ??
    entityIconMap[entityType.charAt(0).toLowerCase() + entityType.slice(1)] ??
    entityIconMap.service
  );
});
</script>

<template>
  <img :alt="entity.name || entity.entityType || 'entity'" :class="size === 'sm' ? 'size-5' : 'size-7'" :src="iconUrl" />
</template>
