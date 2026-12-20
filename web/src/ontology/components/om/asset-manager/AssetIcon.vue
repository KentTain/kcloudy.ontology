<script lang="ts" setup>
import { BookMarkedIcon, CircleGaugeIcon, GlobeIcon, PackageIcon, TagsIcon } from "lucide-vue-next";
import type { Component } from "vue";
import { computed } from "vue";

import { getServiceIconSrc } from "@/ontology/components/om/service-icon-utils";
import {
  assetIconModules,
  getAssetEntityIconSrc,
  getGovernanceAssetIconClass,
} from "./asset-icon-utils";
import type { AssetRecord } from "./asset-manager-types";

const props = defineProps<{
  asset: AssetRecord;
  class?: string;
  iconClass?: string;
}>();

const fallbackIcon = assetIconModules["../../../assets/entity/default-service-icon.svg"] ?? "";

type AssetIconRender =
  | {
      component: Component;
      type: "component";
    }
  | {
      src: string;
      type: "image";
    };

const governanceIconMap: Partial<Record<AssetRecord["entityType"], Component>> = {
  dataProduct: PackageIcon,
  domain: GlobeIcon,
  glossary: BookMarkedIcon,
  glossaryTerm: BookMarkedIcon,
  metric: CircleGaugeIcon,
  tag: TagsIcon,
};

const _icon = computed<AssetIconRender>(() => {
  const governanceIcon = governanceIconMap[props.asset.entityType];
  if (governanceIcon) {
    return {
      component: governanceIcon,
      type: "component",
    };
  }

  if (props.asset.raw.style?.iconURL) {
    return {
      src: props.asset.raw.style.iconURL,
      type: "image",
    };
  }

  return {
    src:
      (props.asset.serviceType ? getServiceIconSrc(props.asset.serviceType) : undefined) ??
      getAssetEntityIconSrc(props.asset.entityType) ??
      fallbackIcon,
    type: "image",
  };
});

const _componentIconClass = computed(
  () => props.iconClass || getGovernanceAssetIconClass(props.asset.entityType)
);
</script>

<template>
  <span :class="['flex size-8 shrink-0 items-center justify-center rounded-md border bg-background', props.class]">
    <component :is="_icon.component" v-if="_icon.type === 'component'" :class="['size-5', _componentIconClass]" />
    <img class="size-5 object-contain" v-else :alt="`${asset.entityType} icon`" :src="_icon.src" />
  </span>
</template>
