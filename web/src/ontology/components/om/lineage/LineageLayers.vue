<script lang="ts" setup>
import {
  BoxesIcon,
  Columns3Icon,
  DatabaseIcon,
  NetworkIcon,
  ShieldCheckIcon,
} from "lucide-vue-next";
import { computed } from "vue";
import { Button } from "@/components/ui/button";
import type { LineagePlatformView } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

const props = defineProps<{
  isPlatformLineage?: boolean;
}>();

const emit = defineEmits<{
  platformView: [view: LineagePlatformView];
}>();

const store = useMetadataLineageStore();

const serviceEntityTypes = new Set([
  "apiService",
  "dashboardService",
  "databaseService",
  "driveService",
  "messagingService",
  "metadataService",
  "mlmodelService",
  "pipelineService",
  "searchService",
  "securityService",
  "service",
  "storageService",
]);

const platformViews: Array<{
  icon: unknown;
  label: string;
  value: LineagePlatformView;
}> = [
  { icon: DatabaseIcon, label: "服务", value: "Service" },
  { icon: NetworkIcon, label: "域", value: "Domain" },
  { icon: BoxesIcon, label: "数据产品", value: "DataProduct" },
];

const isPlatformContext = computed(() => props.isPlatformLineage || !store.entityFqn);
const entityType = computed(() =>
  String(store.entity?.entityType ?? store.entity?.type ?? store.entityType ?? "")
);
const isServiceType = computed(() => serviceEntityTypes.has(entityType.value));
const showColumnAndObservability = computed(
  () => Boolean(entityType.value) && !isServiceType.value
);
const showService = computed(() => isPlatformContext.value || !isServiceType.value);
const showDomain = computed(
  () =>
    isPlatformContext.value ||
    (Boolean(entityType.value) &&
      entityType.value !== "domain" &&
      Boolean(store.entity?.domains?.length))
);
const showDataProduct = computed(
  () =>
    isPlatformContext.value ||
    (Boolean(entityType.value) &&
      entityType.value !== "domain" &&
      Boolean(store.entity?.dataProducts?.length))
);

function handlePlatformView(view: LineagePlatformView) {
  if (!isPlatformContext.value && store.platformView === view) {
    emit("platformView", "None");
    return;
  }

  emit("platformView", view);
}
</script>

<template>
  <aside class="absolute bottom-4 left-4 z-10 flex items-end gap-3" v-if="!store.isEditMode">
    <div class="lineage-layers-bar flex items-center gap-2 rounded-lg bg-background p-1 shadow-xs">
      <Button
        class="h-7"
        title="Column Level Lineage"
        type="button"
        variant="ghost"
        v-if="showColumnAndObservability"
        :class="store.isColumnLineageEnabled ? 'bg-accent text-accent-foreground hover:text-accent-foreground' : ''"
        @click="store.toggleColumnLineage(!store.isColumnLineageEnabled)">
        <Columns3Icon class="size-4" />
        {{ "列" }}
      </Button>
      <Button
        class="h-7"
        title="Data Observability"
        type="button"
        variant="ghost"
        v-if="showColumnAndObservability"
        :class="store.isDataObservabilityEnabled ? 'bg-accent text-accent-foreground hover:text-accent-foreground' : ''"
        @click="store.toggleDataObservability(!store.isDataObservabilityEnabled)">
        <ShieldCheckIcon class="size-4" />
        {{ "观测" }}
      </Button>

      <Button
        class="h-7 "
        type="button"
        variant="ghost"
        v-for="view in platformViews"
        v-show="view.value === 'Service' ? showService : view.value === 'Domain' ? showDomain : showDataProduct"
        :key="view.value"
        :class="store.platformView === view.value ? 'bg-accent text-accent-foreground hover:text-accent-foreground' : ''"
        :title="view.label"
        @click="handlePlatformView(view.value)">
        <component class="size-4" :is="view.icon" />
        {{ view.label }}
      </Button>
    </div>
  </aside>
</template>

<style scoped>
.lineage-layers-bar {
  box-sizing: border-box;
  height: 34px;
}
</style>
