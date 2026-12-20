import { describe, expect, it } from "vitest";

import type { MetadataAsset, TagLabel } from "@/ontology/api/om";
import {
  buildLineageNodePatch,
  createLineageNodeEditDraft,
  fullLineageNodeEditPermissions,
  mergeEditableTags,
  resolveLineageNodeEditCapability,
  splitEditableTags,
} from "@/ontology/components/om/lineage/lineage-node-edit";

describe("lineage node edit utilities", () => {
  it("maps regular assets and services to their own adapters", () => {
    expect(resolveLineageNodeEditCapability({ entityType: "table" })).toMatchObject({
      kind: "asset",
      metadataAssetType: "table",
      updateSupported: true,
    });
    expect(resolveLineageNodeEditCapability({ entityType: "apiService" })).toMatchObject({
      kind: "service",
      serviceCategory: "apiServices",
      updateSupported: true,
    });
    expect(resolveLineageNodeEditCapability({ entityType: "domain" })).toMatchObject({
      kind: "domain",
    });
    expect(resolveLineageNodeEditCapability({ entityType: "dataProduct" })).toMatchObject({
      kind: "dataProduct",
    });
    expect(resolveLineageNodeEditCapability({ entityType: "tableColumn" })).toMatchObject({
      kind: "unsupported",
      updateSupported: false,
    });
  });

  it("hides nonsensical domain and data product fields by entity type", () => {
    const domain = resolveLineageNodeEditCapability({ entityType: "domain" });
    const dataProduct = resolveLineageNodeEditCapability({ entityType: "dataProduct" });
    const table = resolveLineageNodeEditCapability({ entityType: "table" });

    expect(domain.editableFields).not.toContain("domains");
    expect(domain.editableFields).not.toContain("dataProducts");
    expect(dataProduct.editableFields).not.toContain("dataProducts");
    expect(table.editableFields).toContain("dataProducts");
  });

  it("normalizes legacy owner without discarding it", () => {
    const owner = { id: "owner-id", type: "team" };
    expect(createLineageNodeEditDraft({ name: "orders", owner }).owners).toEqual([owner]);
  });

  it("splits editable tag groups and preserves system and unknown labels", () => {
    const tags: TagLabel[] = [
      { source: "Classification", tagFQN: "PII.Sensitive" },
      { source: "Glossary", tagFQN: "Business.Customer" },
      { source: "Classification", tagFQN: "Tier.Tier1" },
      { source: "Classification", tagFQN: "Certification.Approved" },
      { source: "External", tagFQN: "External.Managed" },
    ];

    expect(splitEditableTags(tags)).toEqual({
      classificationTags: [tags[0]],
      glossaryTerms: [tags[1]],
      preservedTags: [tags[3], tags[4]],
      tier: tags[2],
    });
  });

  it("changes only the permitted tag group without losing other labels", () => {
    const original: TagLabel[] = [
      { source: "Classification", tagFQN: "PII.Old" },
      { source: "Glossary", tagFQN: "Business.Customer" },
      { source: "Classification", tagFQN: "Tier.Tier1" },
      { source: "Classification", tagFQN: "Certification.Approved" },
      { source: "External", tagFQN: "External.Managed" },
    ];
    const merged = mergeEditableTags(
      original,
      {
        glossaryTerms: [],
        tags: [{ source: "Classification", tagFQN: "PII.New" }],
        tier: undefined,
      },
      { glossaryTerms: false, tags: true, tier: false }
    );

    expect(merged.map((tag) => tag.tagFQN)).toEqual([
      "Business.Customer",
      "Tier.Tier1",
      "Certification.Approved",
      "External.Managed",
      "PII.New",
    ]);
  });

  it("builds a minimal patch and supports explicit clearing", () => {
    const original: MetadataAsset = {
      description: "original",
      displayName: "Orders",
      domains: [{ fullyQualifiedName: "domain.sales", type: "domain" }],
      name: "orders",
      owners: [{ id: "owner-id", type: "user" }],
      tags: [{ source: "Classification", tagFQN: "PII.Old" }],
    };
    const draft = createLineageNodeEditDraft(original);
    draft.description = "";
    draft.owners = [];
    draft.tags = [{ source: "Classification", tagFQN: "PII.New" }];
    const permissions = fullLineageNodeEditPermissions(false);
    permissions.description = true;
    permissions.owners = true;
    permissions.tags = true;

    expect(
      buildLineageNodePatch(
        original,
        draft,
        resolveLineageNodeEditCapability({ entityType: "table" }),
        permissions
      )
    ).toEqual([
      { op: "remove", path: "/description" },
      { op: "replace", path: "/owners", value: [] },
      { op: "replace", path: "/tags", value: [{ source: "Classification", tagFQN: "PII.New" }] },
    ]);
  });

  it("returns no patch when nothing changed", () => {
    const original: MetadataAsset = {
      description: "<p>kept markup</p>",
      displayName: "Orders",
      name: "orders",
      tags: [{ source: "Classification", tagFQN: "PII.Sensitive" }],
    };
    expect(
      buildLineageNodePatch(
        original,
        createLineageNodeEditDraft(original),
        resolveLineageNodeEditCapability({ entityType: "table" }),
        fullLineageNodeEditPermissions(true)
      )
    ).toEqual([]);
  });
});
