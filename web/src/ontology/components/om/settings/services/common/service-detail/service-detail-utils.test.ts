import { describe, expect, it } from "vitest";

import type { IngestionPipelineEntity, ServiceEntity } from "@/ontology/api/om";
import {
  buildServiceAssetSearchQueryFilter,
  getSupportedServiceAgentTypes,
  serviceDetailTabs,
  serviceEntityTypeForCategory,
} from "./service-detail-utils";

describe("service-detail-utils API service behavior", () => {
  it("maps service categories to OpenMetadata entity types", () => {
    expect(serviceEntityTypeForCategory("apiServices")).toBe("apiService");
    expect(serviceEntityTypeForCategory("databaseServices")).toBe("databaseService");
  });

  it("uses API Collection as the API service asset tab", () => {
    expect(serviceDetailTabs("apiCollections")).toEqual([
      { label: "概览", value: "insights" },
      { label: "API 集合", value: "apiCollections" },
      { label: "代理", value: "agents" },
      { label: "连接", value: "connection" },
    ]);
  });

  it("filters service assets by FQN and only adds a search clause when needed", () => {
    expect(buildServiceAssetSearchQueryFilter("apis.orders", "")).toEqual({
      query: {
        bool: {
          must: [
            {
              term: {
                "service.fullyQualifiedName.keyword": "apis.orders",
              },
            },
          ],
        },
      },
    });

    expect(buildServiceAssetSearchQueryFilter("apis.orders", "  list  ")).toMatchObject({
      query: {
        bool: {
          must: [
            {
              term: {
                "service.fullyQualifiedName.keyword": "apis.orders",
              },
            },
            {
              multi_match: {
                fields: ["name", "displayName", "fullyQualifiedName"],
                query: "list",
                type: "phrase_prefix",
              },
            },
          ],
        },
      },
    });
  });

  it("only exposes metadata ingestion for API services", () => {
    const service: ServiceEntity = {
      connection: {
        config: {
          supportsMetadataExtraction: true,
        },
      },
      name: "orders",
      serviceType: "Rest",
    };
    const pipelines: IngestionPipelineEntity[] = [];

    expect(
      getSupportedServiceAgentTypes("apiServices", service, pipelines).map((item) => item.value)
    ).toEqual(["metadata"]);
  });

  it("does not assume metadata support for an API service without a schema", () => {
    const service: ServiceEntity = {
      connection: { config: {} },
      name: "webhook-orders",
      serviceType: "WEBHOOK",
    };

    expect(getSupportedServiceAgentTypes("apiServices", service)).toEqual([]);
  });
});

describe("service-detail-utils database service agent types", () => {
  const databaseService = (config: Record<string, unknown>): ServiceEntity => ({
    connection: { config },
    name: "pg_prod",
    serviceType: "Postgres",
  });

  it("keeps dbt selectable for a dbt-capable connector (批 B 放行)", () => {
    const values = getSupportedServiceAgentTypes(
      "databaseServices",
      databaseService({ supportsDBTExtraction: true })
    ).map((item) => item.value);
    expect(values).toContain("dbt");
  });

  it("exposes usage for a usage-capable connector (批 C 放行)", () => {
    const values = getSupportedServiceAgentTypes(
      "databaseServices",
      databaseService({ supportsUsageExtraction: true, supportsDBTExtraction: true })
    ).map((item) => item.value);
    expect(values).toContain("usage");
    expect(values).toContain("dbt");
  });
});
