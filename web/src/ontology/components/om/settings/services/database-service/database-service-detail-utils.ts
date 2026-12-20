import type { IngestionPipelineEntity, PipelineType, ServiceEntity } from "@/ontology/api/om";
import { getConnectionSchema } from "@/ontology/components/om/settings/services/connection-schema-utils";

export const DATABASE_AGENT_TYPES: Array<{
  capability: string[];
  label: string;
  value: PipelineType;
}> = [
  {
    capability: ["supportsMetadataExtraction"],
    label: "添加元数据代理",
    value: "metadata",
  },
  {
    capability: ["supportsUsageExtraction"],
    label: "添加使用率代理",
    value: "usage",
  },
  {
    capability: ["supportsLineageExtraction", "supportsViewLineageExtraction"],
    label: "添加血缘关系代理",
    value: "lineage",
  },
  {
    capability: ["supportsProfiler"],
    label: "添加分析器代理",
    value: "profiler",
  },
  {
    capability: ["supportsProfiler"],
    label: "添加自动分类代理",
    value: "autoClassification",
  },
  {
    capability: ["supportsDBTExtraction"],
    label: "添加 dbt 代理",
    value: "dbt",
  },
];

export function getAvailableDatabaseAgentTypes(
  service: ServiceEntity,
  pipelines: IngestionPipelineEntity[]
) {
  const schema = service.serviceType
    ? getConnectionSchema("databaseServices", service.serviceType)
    : undefined;
  const properties = schema?.properties ?? {};
  const existingUsage = pipelines.some((pipeline) => pipeline.pipelineType === "usage");

  return DATABASE_AGENT_TYPES.filter((agentType) => {
    if (agentType.value === "usage" && existingUsage) {
      return false;
    }
    if (!schema) {
      return true;
    }
    return agentType.capability.some(
      (field) =>
        properties[field]?.default === true ||
        properties[field]?.const === true ||
        properties[field]?.type === "boolean"
    );
  });
}

export function serviceEntityType(serviceCategory: "databaseServices") {
  return serviceCategory.slice(0, -1);
}
