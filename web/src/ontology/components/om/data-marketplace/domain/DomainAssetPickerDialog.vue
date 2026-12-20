<script lang="ts" setup>
import { computed, ref } from "vue";
import { toast } from "vue-sonner";

import { type Domain, metadataClient, type SearchQueryFilter } from "@/ontology/api/om";
import AssetSelectionModal from "@/ontology/components/om/asset-manager/AssetSelectionModal.vue";
import type { AssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-types";
import { assetToEntityReference } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import { buildAssetPickerExcludeFilter, domainDisplayName, domainFqn } from "./domain-utils";

const props = defineProps<{
  open: boolean;
  domain?: Domain;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  saved: [];
}>();

const DOMAIN_ASSET_SELECTION_EXCLUDED_ENTITY_TYPES = [] as const;
const submitting = ref(false);
const currentDomainFqn = computed(() => domainFqn(props.domain));
const title = computed(() => `为「${domainDisplayName(props.domain)}」添加资产`);
const queryFilter = computed<SearchQueryFilter | undefined>(() =>
  currentDomainFqn.value ? buildAssetPickerExcludeFilter(currentDomainFqn.value) : undefined
);

async function handleSubmit(assets: AssetRecord[]) {
  if (!currentDomainFqn.value || assets.length === 0 || submitting.value) {
    return;
  }

  submitting.value = true;
  try {
    await metadataClient.api.domain.addAssetsToDomain(currentDomainFqn.value, {
      assets: assets.map(assetToEntityReference),
    });
    toast.success(`已向域添加 ${assets.length} 个资产`);
    emit("update:open", false);
    emit("saved");
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "添加资产失败");
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <AssetSelectionModal
    search-index="all"
    :excluded-entity-types="DOMAIN_ASSET_SELECTION_EXCLUDED_ENTITY_TYPES"
    :open="open"
    :query-filter="queryFilter"
    :submitting="submitting"
    :title="title"
    @submit="handleSubmit"
    @update:open="emit('update:open', $event)" />
</template>
