<script lang="ts" setup>
import { XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { UniversalSelect } from "@/components";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import type { MetadataAsset } from "@/ontology/api/om";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import { type LineageEntityOption, useLineageEntitySearch } from "./use-lineage-entity-search";

const emit = defineEmits<{
  select: [asset: MetadataAsset];
}>();

const store = useMetadataLineageStore();
const selectedValue = ref<LineageEntityOption | null>(null);
const { hasMore, loadMore, loading, options, reset, search } = useLineageEntitySearch();

const open = computed({
  get: () => store.addNodePanelOpen,
  set: (value: boolean) => {
    if (!value) {
      store.closeAddNodePanel();
    }
  },
});

watch(open, (isOpen) => {
  if (isOpen) {
    selectedValue.value = null;
    reset();
  }
});

function choose(value: LineageEntityOption | LineageEntityOption[] | null) {
  if (Array.isArray(value) || !value) {
    return;
  }
  selectedValue.value = value;
  emit("select", value.asset);
}
</script>

<template>
  <Drawer direction="right" v-model:open="open" :should-scale-background="false">
    <DrawerContent class="h-screen w-[560px] max-w-[90vw] sm:max-w-[560px] data-[vaul-drawer-direction=right]:sm:max-w-[560px]">
      <DrawerHeader class="flex-row items-start justify-between border-b">
        <div>
          <DrawerTitle>添加实体</DrawerTitle>
          <DrawerDescription>选择资产作为节点加入血缘图，再拖拽节点边缘建立上下游连线。</DrawerDescription>
        </div>
        <Button size="icon" type="button" variant="ghost" @click="store.closeAddNodePanel">
          <XIcon class="size-4" />
        </Button>
      </DrawerHeader>
      <div class="min-h-0 flex-1 space-y-4 overflow-auto p-4 text-sm">
        <UniversalSelect
          clearable
          empty-text="暂无可选实体"
          label-key="label"
          loading-text="实体加载中..."
          placeholder="搜索资产名称或路径"
          value-key="value"
          :has-more="hasMore"
          :loading="loading"
          :model-value="selectedValue"
          :options="options"
          @load-more="loadMore"
          @search="search"
          @update:model-value="choose">
          <template #option="{ option }">
            <div class="flex min-w-0 flex-col">
              <span class="truncate text-sm font-medium">{{ option.label }}</span>
              <span class="mt-0.5 truncate text-xs text-muted-foreground"> {{ option.entityType }} · {{ option.fqn }} </span>
            </div>
          </template>
        </UniversalSelect>
        <p class="rounded-md bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
          新增节点仅存在于当前编辑会话，保存血缘连线后随图生效；取消编辑将一并丢弃。
        </p>
      </div>
    </DrawerContent>
  </Drawer>
</template>
