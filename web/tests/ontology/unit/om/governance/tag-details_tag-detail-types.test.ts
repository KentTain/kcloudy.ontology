import { describe, expect, it } from "vitest";

import { createAssetSearchParams } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import {
  buildTagAssetCountSearchParams,
  buildTagAssetQueryFilter,
  buildTagDataQualityFilters,
  parseTagDetailRouteParam,
  TAG_ASSET_SEARCH_INDEX,
  tagDataQualityFilterKey,
  tagDetailPath,
  tagDisplayName,
  tagStatus,
} from "@/ontology/components/om/governance/tag-details/tag-detail-types";

describe("tag detail route utilities", () => {
  it("parses string and array route params with optional tab", () => {
    expect(parseTagDetailRouteParam("PII.Sensitive")).toEqual({
      fqn: "PII.Sensitive",
      hasUnknownTab: false,
      tab: "overview",
    });
    expect(parseTagDetailRouteParam(["PII.Sensitive", "assets"])).toEqual({
      fqn: "PII.Sensitive",
      hasUnknownTab: false,
      tab: "assets",
    });
  });

  it("falls back unknown trailing tab to overview without throwing", () => {
    expect(parseTagDetailRouteParam(["PII.Sensitive", "unknown"])).toEqual({
      fqn: "PII.Sensitive",
      hasUnknownTab: true,
      tab: "overview",
    });
  });

  it("keeps undecodable route params as raw text", () => {
    expect(parseTagDetailRouteParam("%E0%A4%A").fqn).toBe("%E0%A4%A");
  });

  it("builds canonical detail paths", () => {
    expect(tagDetailPath("PII.Sensitive")).toBe("/ontology/governance/categories/PII.Sensitive");
    expect(tagDetailPath("PII.Sensitive", "activity_feed")).toBe(
      "/ontology/governance/categories/PII.Sensitive/activity_feed"
    );
  });
});

describe("tag detail display and filters", () => {
  it("uses the requested display name fallback order", () => {
    expect(
      tagDisplayName({
        displayName: "Sensitive Data",
        fullyQualifiedName: "PII.Sensitive",
        name: "Sensitive",
      })
    ).toBe("Sensitive Data");
    expect(tagDisplayName({ fullyQualifiedName: "PII.Sensitive", name: "" })).toBe("PII.Sensitive");
  });

  it("classifies tag status", () => {
    expect(tagStatus({}).label).toBe("生效中");
    expect(tagStatus({ disabled: true }).label).toBe("已禁用");
    expect(tagStatus({ deleted: true, disabled: true }).label).toBe("已删除");
  });

  it("builds the tag asset query filter", () => {
    expect(JSON.stringify(buildTagAssetQueryFilter("PII.Sensitive"))).toContain("tags.tagFQN");
    expect(JSON.stringify(buildTagAssetQueryFilter("PII.Sensitive"))).toContain("PII.Sensitive");
  });

  it("builds tag asset search params against all indexes with default page size", () => {
    const params = createAssetSearchParams({
      rawQueryFilter: buildTagAssetQueryFilter("BusinessDomain.BOMManagement"),
      searchIndex: TAG_ASSET_SEARCH_INDEX,
    });

    expect(params.index).toBe(TAG_ASSET_SEARCH_INDEX);
    expect(params.size).toBe(10);
    expect(params.deleted).toBe(false);
    expect(params.query).toBe("");
    expect(JSON.stringify(params.queryFilter)).toContain("tags.tagFQN");
    expect(JSON.stringify(params.queryFilter)).toContain("BusinessDomain.BOMManagement");
  });

  it("builds tag asset count params without fetching rows", () => {
    const params = buildTagAssetCountSearchParams("BusinessDomain.BOMManagement");

    expect(params.index).toBe(TAG_ASSET_SEARCH_INDEX);
    expect(params.size).toBe(0);
    expect(params.fetchSource).toBe(false);
    expect(params.trackTotalHits).toBe(true);
    expect(JSON.stringify(params.queryFilter)).toContain("tags.tagFQN");
    expect(JSON.stringify(params.queryFilter)).toContain("BusinessDomain.BOMManagement");
  });

  it("maps data quality filters from classification", () => {
    expect(tagDataQualityFilterKey("Tier.Tier1")).toBe("tier");
    expect(tagDataQualityFilterKey("Certification.Gold")).toBe("certification");
    expect(tagDataQualityFilterKey("PII.Sensitive")).toBe("tags");
    expect(buildTagDataQualityFilters("Certification.Gold")).toEqual({
      certification: ["Certification.Gold"],
    });
  });
});
