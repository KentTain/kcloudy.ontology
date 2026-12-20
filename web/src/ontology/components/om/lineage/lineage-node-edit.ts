import {
  type EntityReference,
  type JsonPatchOperation,
  type LineageNodeData,
  type MetadataAsset,
  metadataClient,
  type ServiceCategory,
  type TagLabel,
} from "@/ontology/api/om";
import {
  isMetadataAssetType,
  type MetadataAssetType,
} from "@/ontology/api/om/models/metadata-asset";

export type LineageNodeEditField =
  | "dataProducts"
  | "description"
  | "displayName"
  | "domains"
  | "glossaryTerms"
  | "owners"
  | "tags"
  | "tier";

export type LineageNodeEditPermissions = Record<LineageNodeEditField, boolean>;

export interface LineageNodeEditCapability {
  detailSupported: boolean;
  editableFields: LineageNodeEditField[];
  entityType: string;
  kind: "asset" | "dataProduct" | "domain" | "service" | "unsupported";
  metadataAssetType?: MetadataAssetType;
  readOnlyReason?: string;
  serviceCategory?: ServiceCategory;
  updateSupported: boolean;
}

export interface EditableTagGroups {
  classificationTags: TagLabel[];
  glossaryTerms: TagLabel[];
  preservedTags: TagLabel[];
  tier?: TagLabel;
}

export interface LineageNodeEditDraft {
  dataProducts: EntityReference[];
  description: string;
  displayName: string;
  domains: EntityReference[];
  glossaryTerms: TagLabel[];
  owners: EntityReference[];
  tags: TagLabel[];
  tier?: TagLabel;
}

const COMMON_FIELDS: LineageNodeEditField[] = [
  "displayName",
  "description",
  "owners",
  "domains",
  "tier",
  "glossaryTerms",
  "tags",
];
const DATA_PRODUCT_ASSET_TYPES = new Set<MetadataAssetType>([
  "apiCollection",
  "apiEndpoint",
  "chart",
  "container",
  "dashboard",
  "dashboardDataModel",
  "database",
  "databaseSchema",
  "directory",
  "file",
  "metric",
  "mlmodel",
  "pipeline",
  "searchIndex",
  "spreadsheet",
  "storedProcedure",
  "table",
  "topic",
  "worksheet",
]);

const SERVICE_CATEGORIES: Record<string, ServiceCategory> = {
  apiService: "apiServices",
  dashboardService: "dashboardServices",
  databaseService: "databaseServices",
  driveService: "driveServices",
  messagingService: "messagingServices",
  metadataService: "metadataServices",
  mlModelService: "mlmodelServices",
  mlmodelService: "mlmodelServices",
  pipelineService: "pipelineServices",
  searchService: "searchServices",
  securityService: "securityServices",
  storageService: "storageServices",
};

export function resolveLineageNodeEditCapability(
  node: Pick<LineageNodeData, "entityType" | "type">
): LineageNodeEditCapability {
  const entityType = String(node.entityType ?? node.type ?? "");
  const serviceCategory = SERVICE_CATEGORIES[entityType];
  if (serviceCategory) {
    return {
      detailSupported: true,
      editableFields: [...COMMON_FIELDS],
      entityType,
      kind: "service",
      serviceCategory,
      updateSupported: true,
    };
  }

  if (
    !isMetadataAssetType(entityType) ||
    entityType === "tableColumn" ||
    entityType === "query" ||
    entityType === "tag" ||
    entityType === "glossaryTerm"
  ) {
    return {
      detailSupported: false,
      editableFields: [],
      entityType,
      kind: "unsupported",
      readOnlyReason: entityType ? "当前实体类型暂不支持编辑" : "无法解析实体类型",
      updateSupported: false,
    };
  }

  if (entityType === "domain" || entityType === "dataProduct") {
    return {
      detailSupported: true,
      editableFields:
        entityType === "domain"
          ? [...COMMON_FIELDS.filter((field) => field !== "domains")]
          : [...COMMON_FIELDS],
      entityType,
      kind: entityType,
      metadataAssetType: entityType,
      updateSupported: true,
    };
  }

  const editableFields = [...COMMON_FIELDS];
  if (DATA_PRODUCT_ASSET_TYPES.has(entityType)) {
    editableFields.push("dataProducts");
  }

  return {
    detailSupported: true,
    editableFields,
    entityType,
    kind: "asset",
    metadataAssetType: entityType,
    updateSupported: true,
  };
}

export async function loadLineageNodeDetail(
  capability: LineageNodeEditCapability,
  fqn: string
): Promise<MetadataAsset> {
  if (capability.kind === "domain") {
    const domain = await metadataClient.api.domain.getDomainByName(fqn, {
      fields: ["owners", "tags", "extension"],
    });
    return { ...domain, name: domain.name ?? fqn, type: domain.type ?? "domain" };
  }
  if (capability.kind === "dataProduct") {
    const dataProduct = await metadataClient.api.dataProduct.getDataProductByFqn(fqn);
    return {
      ...dataProduct,
      name: dataProduct.name ?? fqn,
      type: dataProduct.type ?? "dataProduct",
    };
  }
  if (capability.kind === "asset" && capability.metadataAssetType) {
    return metadataClient.api.explore.getAssetDetail(capability.metadataAssetType, fqn);
  }
  if (capability.kind === "service" && capability.serviceCategory) {
    const service = await metadataClient.api.settingsServices.getServiceByFqn(
      capability.serviceCategory,
      fqn,
      {
        fields: "owners,domains,tags",
        include: "all",
      }
    );
    return {
      ...service,
      entityType: capability.entityType,
      tags: normalizeTags(service.tags),
      type: capability.entityType,
    } as MetadataAsset;
  }
  throw new Error(capability.readOnlyReason ?? "当前实体类型暂无详情接口");
}

export async function patchLineageNode(
  capability: LineageNodeEditCapability,
  entityId: string,
  patch: JsonPatchOperation[]
): Promise<MetadataAsset> {
  if (capability.kind === "domain") {
    const domain = await metadataClient.api.domain.patchDomain(entityId, patch);
    return { ...domain, name: domain.name ?? "", type: domain.type ?? "domain" };
  }
  if (capability.kind === "dataProduct") {
    const dataProduct = await metadataClient.api.dataProduct.patchDataProduct(entityId, patch);
    return {
      ...dataProduct,
      name: dataProduct.name ?? "",
      type: dataProduct.type ?? "dataProduct",
    };
  }
  if (capability.kind === "asset" && capability.metadataAssetType) {
    return metadataClient.api.explore.patchAsset(capability.metadataAssetType, entityId, patch);
  }
  if (capability.kind === "service" && capability.serviceCategory) {
    const service = await metadataClient.api.settingsServices.patchService(
      capability.serviceCategory,
      entityId,
      patch
    );
    return {
      ...service,
      entityType: capability.entityType,
      tags: normalizeTags(service.tags),
      type: capability.entityType,
    } as MetadataAsset;
  }
  throw new Error(capability.readOnlyReason ?? "当前实体类型暂无更新接口");
}

export function createLineageNodeEditDraft(entity: MetadataAsset): LineageNodeEditDraft {
  const groups = splitEditableTags(entity.tags);
  return {
    dataProducts: [...(entity.dataProducts ?? [])],
    description: entity.description ?? "",
    displayName: entity.displayName ?? "",
    domains: [...(entity.domains ?? [])],
    glossaryTerms: groups.glossaryTerms,
    owners: [...(entity.owners ?? (entity.owner ? [entity.owner] : []))],
    tags: groups.classificationTags,
    tier: groups.tier,
  };
}

export function splitEditableTags(tags: TagLabel[] = []): EditableTagGroups {
  const result: EditableTagGroups = {
    classificationTags: [],
    glossaryTerms: [],
    preservedTags: [],
  };
  for (const tag of tags) {
    if (isTierTag(tag)) {
      if (!result.tier) {
        result.tier = tag;
      } else {
        result.preservedTags.push(tag);
      }
    } else if (tag.source === "Glossary") {
      result.glossaryTerms.push(tag);
    } else if (tag.source === "Classification" && !isSystemTag(tag)) {
      result.classificationTags.push(tag);
    } else {
      result.preservedTags.push(tag);
    }
  }
  return result;
}

export function mergeEditableTags(
  originalTags: TagLabel[] = [],
  draft: Pick<LineageNodeEditDraft, "glossaryTerms" | "tags" | "tier">,
  permissions: Pick<LineageNodeEditPermissions, "glossaryTerms" | "tags" | "tier">
): TagLabel[] {
  const selectedByGroup = {
    glossaryTerms: permissions.glossaryTerms
      ? draft.glossaryTerms
      : originalTags.filter((tag) => tag.source === "Glossary"),
    tags: permissions.tags
      ? draft.tags
      : originalTags.filter(
          (tag) => tag.source === "Classification" && !isTierTag(tag) && !isSystemTag(tag)
        ),
    tier: permissions.tier ? (draft.tier ? [draft.tier] : []) : originalTags.filter(isTierTag),
  };
  const selectedMaps = Object.fromEntries(
    Object.entries(selectedByGroup).map(([group, tags]) => [
      group,
      new Map(tags.map((tag) => [tag.tagFQN, tag])),
    ])
  ) as Record<"glossaryTerms" | "tags" | "tier", Map<string, TagLabel>>;
  const used = new Set<string>();
  const merged: TagLabel[] = [];

  for (const tag of originalTags) {
    const group = editableTagGroup(tag);
    if (!group) {
      pushUnique(merged, used, tag);
      continue;
    }
    const selected = selectedMaps[group].get(tag.tagFQN);
    if (selected) {
      pushUnique(merged, used, selected);
    }
  }
  for (const group of ["tags", "glossaryTerms", "tier"] as const) {
    for (const tag of selectedMaps[group].values()) {
      pushUnique(merged, used, tag);
    }
  }
  return merged;
}

export function buildLineageNodePatch(
  original: MetadataAsset,
  draft: LineageNodeEditDraft,
  capability: LineageNodeEditCapability,
  permissions: LineageNodeEditPermissions
): JsonPatchOperation[] {
  const supported = new Set(capability.editableFields);
  const patch: JsonPatchOperation[] = [];
  addScalarPatch(
    patch,
    original,
    "displayName",
    draft.displayName || undefined,
    supported.has("displayName") && permissions.displayName
  );
  addScalarPatch(
    patch,
    original,
    "description",
    draft.description || undefined,
    supported.has("description") && permissions.description
  );
  addArrayPatch(
    patch,
    "owners",
    original.owners ?? (original.owner ? [original.owner] : undefined),
    draft.owners,
    supported.has("owners") && permissions.owners
  );
  addArrayPatch(
    patch,
    "domains",
    original.domains,
    draft.domains,
    supported.has("domains") && permissions.domains
  );
  addArrayPatch(
    patch,
    "dataProducts",
    original.dataProducts,
    draft.dataProducts,
    supported.has("dataProducts") && permissions.dataProducts
  );

  if (supported.has("tags") || supported.has("glossaryTerms") || supported.has("tier")) {
    const tags = mergeEditableTags(original.tags, draft, {
      glossaryTerms: supported.has("glossaryTerms") && permissions.glossaryTerms,
      tags: supported.has("tags") && permissions.tags,
      tier: supported.has("tier") && permissions.tier,
    });
    addArrayPatch(patch, "tags", original.tags, tags, true);
  }
  return patch;
}

export function fullLineageNodeEditPermissions(editable: boolean): LineageNodeEditPermissions {
  return {
    dataProducts: editable,
    description: editable,
    displayName: editable,
    domains: editable,
    glossaryTerms: editable,
    owners: editable,
    tags: editable,
    tier: editable,
  };
}

function normalizeTags(tags: Array<TagLabel | { tagFQN?: string }> | undefined): TagLabel[] {
  return (tags ?? []).filter((tag): tag is TagLabel => Boolean(tag.tagFQN));
}

function editableTagGroup(tag: TagLabel): "glossaryTerms" | "tags" | "tier" | undefined {
  if (isTierTag(tag)) {
    return "tier";
  }
  if (tag.source === "Glossary") {
    return "glossaryTerms";
  }
  if (tag.source === "Classification" && !isSystemTag(tag)) {
    return "tags";
  }
  return undefined;
}

function isTierTag(tag: TagLabel) {
  return tag.tagFQN.startsWith("Tier.");
}

function isSystemTag(tag: TagLabel) {
  return tag.tagFQN.startsWith("Certification.") || tag.source === "Certification";
}

function pushUnique(target: TagLabel[], used: Set<string>, tag: TagLabel) {
  if (!used.has(tag.tagFQN)) {
    used.add(tag.tagFQN);
    target.push(tag);
  }
}

function sameValue(left: unknown, right: unknown) {
  return JSON.stringify(left ?? null) === JSON.stringify(right ?? null);
}

function addScalarPatch(
  patch: JsonPatchOperation[],
  original: MetadataAsset,
  field: "description" | "displayName",
  value: string | undefined,
  enabled: boolean
) {
  if (!enabled || sameValue(original[field], value)) {
    return;
  }
  if (value === undefined) {
    if (original[field] !== undefined) {
      patch.push({ op: "remove", path: `/${field}` });
    }
    return;
  }
  patch.push({ op: original[field] === undefined ? "add" : "replace", path: `/${field}`, value });
}

function addArrayPatch(
  patch: JsonPatchOperation[],
  field: "dataProducts" | "domains" | "owners" | "tags",
  original: unknown[] | undefined,
  value: unknown[],
  enabled: boolean
) {
  if (!enabled || sameValue(original ?? [], value)) {
    return;
  }
  patch.push({ op: original === undefined ? "add" : "replace", path: `/${field}`, value });
}
