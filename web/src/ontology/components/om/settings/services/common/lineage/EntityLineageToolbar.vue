<script lang="ts" setup>
import {
  DownloadIcon,
  Loader2Icon,
  Maximize2Icon,
  Minimize2Icon,
  PlusIcon,
  RefreshCwIcon,
  SearchIcon,
  SettingsIcon,
  SquarePenIcon,
  XIcon,
} from "lucide-vue-next";
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { Select } from "@/components";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { MetadataAsset } from "@/ontology/api/om";
import { displayEntityName } from "@/ontology/components/om/lineage/lineage-layout";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";

type LineageMode = "lineage" | "impact_analysis";

const props = withDefaults(
  defineProps<{
    deleted?: boolean;
    disabled?: boolean;
    editAccess?: boolean;
    editMode?: boolean;
    fullscreen?: boolean;
    impactSearchValue?: string;
    mode?: LineageMode;
    class?: string;
  }>(),
  {
    class: "",
    deleted: false,
    disabled: false,
    editAccess: false,
    editMode: false,
    fullscreen: false,
    impactSearchValue: "",
    mode: "lineage",
  }
);

const emit = defineEmits<{
  addEntity: [];
  cancel: [];
  config: [];
  exportCsv: [];
  exportPng: [];
  fullscreen: [];
  refresh: [];
  save: [];
  selectEntity: [asset: MetadataAsset];
  toggleEdit: [];
  "update:impactSearchValue": [value: string];
  "update:mode": [mode: LineageMode];
}>();

const store = useMetadataLineageStore();
const selectedValue = ref<string | number | null>(null);
const loading = ref(false);
const options = ref<MetadataAsset[]>([]);
let timer: ReturnType<typeof setTimeout> | undefined;
const isActionDisabled = computed(() => props.disabled || store.loading);
const canEditLineage = computed(
  () =>
    props.editAccess && props.mode === "lineage" && store.platformView === "None" && !props.editMode
);
const isEditing = computed(() => Boolean(props.editMode));
const impactSearchModel = computed({
  get: () => props.impactSearchValue,
  set: (value: string) => emit("update:impactSearchValue", value),
});

function search(value: string) {
  if (timer) {
    clearTimeout(timer);
  }
  timer = setTimeout(async () => {
    loading.value = true;
    try {
      const response = await store.searchEntities(value.trim());
      options.value = response.items;
    } finally {
      loading.value = false;
    }
  }, 300);
}

function optionValue(asset: MetadataAsset) {
  return asset.id || asset.fullyQualifiedName || "";
}

function choose(value: string | number | null) {
  selectedValue.value = value;
  const asset = options.value.find((item) => String(optionValue(item)) === String(value));
  if (!asset) {
    return;
  }
  emit("selectEntity", asset);
}

function updateMode(value: string | number) {
  emit("update:mode", value as LineageMode);
}

onMounted(() => {
  search("");
});

onBeforeUnmount(() => {
  if (timer) {
    clearTimeout(timer);
  }
});
</script>

<template>
  <div class="flex flex-col gap-3 bg-background px-5 py-3 lg:flex-row lg:items-center lg:justify-between" :class="props.class">
    <Tabs :model-value="mode" @update:model-value="updateMode">
      <TabsList class="h-9 min-w-45">
        <TabsTrigger class="h-7" value="lineage">血缘关系</TabsTrigger>
        <TabsTrigger class="h-7" value="impact_analysis" :disabled="deleted || editMode">影响分析</TabsTrigger>
      </TabsList>
    </Tabs>
    <div class="flex-1" v-if="mode === 'lineage'">
      <Select
        class="w-full lg:max-w-xl"
        empty-text="暂无可选实体"
        placeholder="搜索实体以查看血缘"
        search-placeholder="搜索名称、路径或类型"
        select-content-class="w-full"
        trigger-class="h-9 bg-background min-w-[360px]"
        :disabled="isEditing"
        :label-key="displayEntityName"
        :loading="loading"
        :model-value="selectedValue"
        :options="options"
        :value-key="optionValue"
        @search="search"
        @update:model-value="choose">
        <template #option="{ option }">
          <div class="flex min-w-0 flex-col">
            <span class="truncate text-sm font-medium">{{ displayEntityName(option) }}</span>
            <span class="mt-0.5 truncate text-xs text-muted-foreground">
              {{ option.entityType || option.type || "entity" }}
              · {{ option.fullyQualifiedName }}
            </span>
          </div>
        </template>
        <template #trigger="{ selectedOption }">
          <span class="truncate text-sm font-normal">
            {{ selectedOption ? displayEntityName(selectedOption) : "搜索实体以查看血缘" }}
          </span>
        </template>
      </Select>
    </div>

    <div class="min-h-9 flex-1" v-else>
      <div class="relative w-full lg:max-w-90">
        <SearchIcon class="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input class="h-9 pl-8" placeholder="搜索资产或列" v-model="impactSearchModel" />
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <template v-if="isEditing">
        <Button size="sm" type="button" variant="outline" @click="emit('addEntity')">
          <PlusIcon class="size-4" />
          添加实体
        </Button>
        <Button size="sm" type="button" :disabled="store.savingLineage" @click="emit('save')">
          <Loader2Icon class="size-4 animate-spin" v-if="store.savingLineage" />
          保存
        </Button>
        <Button size="sm" type="button" variant="outline" :disabled="store.savingLineage" @click="emit('cancel')">
          <XIcon class="size-4" />
          取消
        </Button>
      </template>
      <template v-else>
        <Button size="sm" type="button" variant="outline" :disabled="isActionDisabled" @click="emit('refresh')">
          <RefreshCwIcon class="size-4" />
          刷新
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger as-child>
            <Button size="sm" type="button" variant="outline" :disabled="isActionDisabled">
              <DownloadIcon class="size-4" />
              导出
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem @click="emit('exportCsv')">
              <DownloadIcon class="mr-2 size-4" />
              {{ mode === "impact_analysis" ? "导出影响分析 CSV" : "导出血缘 CSV" }}
            </DropdownMenuItem>
            <DropdownMenuItem v-if="mode === 'lineage'" @click="emit('exportPng')">
              <DownloadIcon class="mr-2 size-4" />
              导出血缘图片
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <Button
          size="sm"
          type="button"
          variant="outline"
          v-if="canEditLineage"
          :disabled="isActionDisabled || deleted"
          @click="emit('toggleEdit')">
          <SquarePenIcon class="size-4" />
          编辑
        </Button>
        <Button size="sm" type="button" variant="outline" :disabled="isActionDisabled" @click="emit('config')">
          <SettingsIcon class="size-4" />
          配置
        </Button>
        <Button size="sm" type="button" variant="outline" :disabled="isActionDisabled" @click="emit('fullscreen')">
          <component class="size-4" :is="fullscreen ? Minimize2Icon : Maximize2Icon" />
          {{ fullscreen ? "退出全屏" : "全屏" }}
        </Button>
      </template>
    </div>
  </div>
</template>
