<script lang="ts" setup>
import { computed } from "vue";
import { Badge } from "@/components/ui/badge";
import type { MetadataAsset } from "@/ontology/api/om";
import AssetIcon from "@/ontology/components/om/asset-manager/AssetIcon.vue";
import { normalizeAssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import { formatEntityType, formatServiceType, getAssetDisplayName } from "./my-data-utils";

const props = defineProps<{
  asset: MetadataAsset;
}>();

defineEmits<{
  click: [];
}>();

const assetRecord = computed(() => normalizeAssetRecord(props.asset));
</script>

<template>
  <button class="group flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-left hover:bg-muted/80" type="button" @click="$emit('click')">
    <AssetIcon class="size-9" :asset="assetRecord" />
    <span class="min-w-0 flex-1">
      <span class="block truncate text-sm font-medium text-foreground">{{ getAssetDisplayName(asset) }}</span>
      <span class="mt-0.5 flex min-w-0 items-center gap-2">
        <span class="truncate text-xs text-muted-foreground">{{ formatServiceType(asset.serviceType) }}</span>
      </span>
    </span>
    <Badge class="h-6 max-w-27.5 truncate px-2 text-[12px] leading-5 rounded-lg" variant="secondary">
      {{ formatEntityType(String(asset.entityType ?? asset.type ?? "")) }}
    </Badge>
  </button>
</template>
