import { ref } from "vue";
import { toast } from "vue-sonner";

import {
  type Domain,
  type EntityReference,
  metadataClient,
  type OpenMetadataTeam,
  type OpenMetadataUser,
  type Tag,
} from "@/ontology/api/om";
import {
  normalizeListResponse,
  normalizeSearchResponse,
} from "@/ontology/components/om/common/member-options";
import { type TagLabelOption, tagToOption } from "../../common/tag-picker/tag-label-option";
import { entityReferenceDisplayName } from "./glossary-utils";

export {
  mergeTagLabelOptions as mergeOptions,
  normalizeTagForSubmit,
  type TagLabelOption,
  tagOptionsFromLabels,
} from "../../common/tag-picker/tag-label-option";

export interface EntityReferenceOption {
  label: string;
  reference: EntityReference;
  value: string;
}

const DEFAULT_LIMIT = 20;
let cachedTagOptions: TagLabelOption[] | undefined;

export function useGlossaryFormSelectOptions() {
  const ownerOptions = ref<EntityReferenceOption[]>([]);
  const ownerLoading = ref(false);
  const tagOptions = ref<TagLabelOption[]>([]);
  const tagLoading = ref(false);
  const domainOptions = ref<EntityReferenceOption[]>([]);
  const domainLoading = ref(false);

  async function loadOwnerOptions(query = "") {
    ownerLoading.value = true;
    try {
      ownerOptions.value = await fetchOwnerOptions(query);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "所有者列表加载失败");
    } finally {
      ownerLoading.value = false;
    }
  }

  async function loadTagOptions(query = "") {
    tagLoading.value = true;
    try {
      tagOptions.value = await fetchTagOptions(query);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "标签列表加载失败");
    } finally {
      tagLoading.value = false;
    }
  }

  async function loadDomainOptions(query = "") {
    domainLoading.value = true;
    try {
      const response = await metadataClient.api.domain.listDomains({
        query,
        size: DEFAULT_LIMIT,
      });
      domainOptions.value = response.items.map(domainToOption);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "域列表加载失败");
    } finally {
      domainLoading.value = false;
    }
  }

  return {
    domainLoading,
    domainOptions,
    loadDomainOptions,
    loadOwnerOptions,
    loadTagOptions,
    ownerLoading,
    ownerOptions,
    tagLoading,
    tagOptions,
  };
}

async function fetchOwnerOptions(query: string) {
  const trimmed = query.trim();
  if (trimmed) {
    const [users, teams] = await Promise.all([
      metadataClient.api.members.searchEntities<OpenMetadataUser>({
        limit: DEFAULT_LIMIT,
        query: trimmed,
        searchIndex: "USER",
      }),
      metadataClient.api.members.searchEntities<OpenMetadataTeam>({
        limit: DEFAULT_LIMIT,
        query: trimmed,
        searchIndex: "TEAM",
      }),
    ]);
    return [
      ...normalizeSearchResponse(users).data.map(userToOption),
      ...normalizeSearchResponse(teams).data.map(teamToOption),
    ];
  }

  const [users, teams] = await Promise.all([
    metadataClient.api.members.listUsers({
      fields: "profile,teams",
      include: "non-deleted",
      limit: DEFAULT_LIMIT,
    }),
    metadataClient.api.members.listTeams({
      fields: "profile,parents",
      include: "non-deleted",
      limit: DEFAULT_LIMIT,
    }),
  ]);

  return [
    ...normalizeListResponse(users, 1, DEFAULT_LIMIT).data.map(userToOption),
    ...normalizeListResponse(teams, 1, DEFAULT_LIMIT).data.map(teamToOption),
  ];
}

async function fetchTagOptions(query: string) {
  const trimmed = query.trim();
  if (trimmed || !cachedTagOptions) {
    const response = await metadataClient.api.members.searchEntities<Tag>({
      limit: 100,
      query: trimmed ? `*${trimmed}*` : "*",
      queryFilter: {
        query: {
          bool: {
            must: [{ term: { disabled: "false" } }],
          },
        },
      },
      searchIndex: "TAG",
    });
    const options = normalizeSearchResponse(response).data.map(tagToOption);
    if (trimmed) {
      return options;
    }
    cachedTagOptions = options;
  } else {
    return cachedTagOptions.slice(0, 100);
  }

  return cachedTagOptions ?? [];
}

function userToOption(user: OpenMetadataUser): EntityReferenceOption {
  const reference: EntityReference = {
    displayName: user.displayName,
    fullyQualifiedName: user.fullyQualifiedName,
    id: user.id,
    name: user.name,
    type: "user",
  };
  return {
    label: entityReferenceDisplayName(reference),
    reference,
    value: user.id,
  };
}

function teamToOption(team: OpenMetadataTeam): EntityReferenceOption {
  const reference: EntityReference = {
    displayName: team.displayName,
    fullyQualifiedName: team.fullyQualifiedName,
    id: team.id,
    name: team.name,
    type: "team",
  };
  return {
    label: entityReferenceDisplayName(reference),
    reference,
    value: team.id,
  };
}

function domainToOption(domain: Domain): EntityReferenceOption {
  const reference: EntityReference = {
    displayName: domain.displayName,
    fullyQualifiedName: domain.fullyQualifiedName,
    id: domain.id,
    name: domain.name,
    type: "domain",
  };
  return {
    label: entityReferenceDisplayName(reference),
    reference,
    value: domain.id || domain.fullyQualifiedName || domain.name || "",
  };
}

export function ownerOptionsFromReferences(
  references?: EntityReference[]
): EntityReferenceOption[] {
  return (references ?? []).map((reference) => ({
    label: entityReferenceDisplayName(reference),
    reference,
    value: reference.id || reference.fullyQualifiedName || reference.name || "",
  }));
}
