import { describe, expect, it } from "vitest";

import type { TagLabel } from "@/ontology/api/om";
import {
  buildDataProductAssetPickerFilter,
  buildDataProductAssetRelationFilter,
  buildDataProductMetadataPatch,
  dataProductDetailPath,
  dataProductDisplayName,
  getDataProductCertificationTag,
  getDataProductClassificationTags,
  parseDataProductRouteParam,
  resolveDataProductDetailPermissions,
  splitDataProductTags,
  visibleDataProductDetailTabs,
} from "@/ontology/components/om/data-marketplace/data-product/data-product-detail-types";

describe("data product detail utilities", () => {
  it("round-trips encoded FQNs and tabs", () => {
    const path = dataProductDetailPath("team.Customer 360", "input-output-ports");

    expect(path).toBe(
      "/ontology/data-marketplace/data-product/team.Customer%20360/input-output-ports"
    );
    expect(parseDataProductRouteParam(["team.Customer%20360", "input-output-ports"])).toEqual({
      fqn: "team.Customer 360",
      tab: "input-output-ports",
    });
  });

  it("keeps an unknown final route segment as part of the FQN", () => {
    expect(parseDataProductRouteParam(["team", "Customer", "unknown-segment"])).toEqual({
      fqn: "team/Customer/unknown-segment",
      tab: "overview",
    });
  });

  it("uses the requested display name fallback order", () => {
    expect(dataProductDisplayName({})).toBe("-");
    expect(dataProductDisplayName({ fullyQualifiedName: "team.Customer" })).toBe("team.Customer");
    expect(
      dataProductDisplayName({
        displayName: "Customer 360",
        fullyQualifiedName: "team.Customer",
        name: "Customer",
      })
    ).toBe("Customer 360");
  });

  it("splits glossary and classification tags without losing values", () => {
    const tags: TagLabel[] = [
      { source: "Glossary", tagFQN: "Glossary.Customer" },
      { source: "Classification", tagFQN: "PII.Sensitive" },
    ];

    expect(splitDataProductTags(tags)).toEqual({
      classificationTags: [tags[1]],
      glossaryTerms: [tags[0]],
    });
  });

  it("keeps tier and certification out of editable classification tags", () => {
    const tags: TagLabel[] = [
      { source: "Classification", tagFQN: "Tier.Gold" },
      { source: "Classification", tagFQN: "Certification.Approved" },
      { source: "Classification", tagFQN: "PII.Sensitive" },
    ];

    expect(getDataProductClassificationTags(tags)).toEqual([tags[2]]);
    expect(
      getDataProductCertificationTag({
        certification: {
          appliedDate: 1,
          expiryDate: 2,
          tagLabel: tags[1],
        },
        tags,
      })
    ).toEqual(tags[1]);
  });

  it("builds relation and picker filters with current product exclusion", () => {
    const relation = buildDataProductAssetRelationFilter("team.Customer");
    const picker = buildDataProductAssetPickerFilter("team.Customer", [
      { fullyQualifiedName: "domain.sales", type: "domain" },
    ]);

    expect(JSON.stringify(relation)).toContain("dataProducts.fullyQualifiedName");
    expect(JSON.stringify(picker)).toContain("domain.sales");
    expect(JSON.stringify(picker)).toContain('"entityType"');
    expect(JSON.stringify(picker)).toContain("testSuite");
  });

  it("keeps all detail tabs available for an explicit custom-property permission state", () => {
    expect(
      visibleDataProductDetailTabs({
        Delete: false,
        EditAll: false,
        EditCustomFields: false,
        ViewAll: false,
        ViewBasic: true,
        ViewCustomFields: false,
      }).map((tab) => tab.value)
    ).toEqual([
      "overview",
      "activity-feed",
      "input-output-ports",
      "assets",
      "contract",
      "custom-properties",
    ]);
  });

  it("uses conservative permissions for authenticated non-admin users", () => {
    const permissions = resolveDataProductDetailPermissions(
      { deleted: false, id: "product-id" },
      { id: "user-id", isAdmin: false, name: "analyst" }
    );

    expect(permissions).toEqual({
      Delete: false,
      EditAll: false,
      EditCustomFields: false,
      ViewAll: false,
      ViewBasic: true,
      ViewCustomFields: false,
    });
  });

  it("grants the base admin detail capabilities for a non-deleted product", () => {
    const permissions = resolveDataProductDetailPermissions(
      { deleted: false, id: "product-id" },
      { id: "admin-id", isAdmin: true, name: "admin" }
    );

    expect(permissions).toEqual({
      Delete: true,
      EditAll: true,
      EditCustomFields: true,
      ViewAll: true,
      ViewBasic: true,
      ViewCustomFields: true,
    });
  });

  it("adds previously missing metadata fields instead of replacing them", () => {
    const owner = { id: "owner-id", name: "owner", type: "user" };
    const domain = {
      fullyQualifiedName: "domain.sales",
      name: "sales",
      type: "domain",
    };

    expect(
      buildDataProductMetadataPatch(
        { id: "product-id" },
        {
          domains: [domain],
          owners: [owner],
        }
      )
    ).toEqual([
      { op: "add", path: "/domains", value: [domain] },
      { op: "add", path: "/owners", value: [owner] },
    ]);
  });

  it("does not write empty array fields that are absent on the entity", () => {
    expect(
      buildDataProductMetadataPatch({ id: "product-id" }, { experts: [], owners: [], tags: [] })
    ).toEqual([]);
  });

  it("patches and removes data product certification", () => {
    const certification = {
      appliedDate: 1,
      expiryDate: 2,
      tagLabel: {
        source: "Classification",
        tagFQN: "Certification.Approved",
      },
    };

    expect(buildDataProductMetadataPatch({ id: "product-id" }, { certification })).toEqual([
      { op: "add", path: "/certification", value: certification },
    ]);

    expect(buildDataProductMetadataPatch({ certification }, { certification: undefined })).toEqual([
      { op: "remove", path: "/certification" },
    ]);
  });
});
