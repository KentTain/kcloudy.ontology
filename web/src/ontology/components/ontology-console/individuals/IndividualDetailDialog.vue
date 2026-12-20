<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[80vh] flex-col sm:max-w-xl">
      <DialogHeader class="shrink-0">
        <DialogTitle class="truncate">实例详情：{{ target?.name }}</DialogTitle>
        <DialogDescription class="break-all">{{ target?.uri }}</DialogDescription>
      </DialogHeader>

      <div class="min-h-0 flex-1 overflow-y-auto" v-if="target">
        <div class="grid gap-4">
          <section class="space-y-2">
            <h3 class="text-sm font-semibold">基础信息</h3>
            <DescriptionList
              :items="[
                { label: '名称', value: target.name },
                { label: '所属类 URI', value: target.class || '-' },
                { label: '业务键', value: target.businessKey || '-' },
                { label: '来源系统', value: target.sourceSystem || '-' },
                { label: '版本', value: `v${target.version}` },
              ]"
              bordered />
          </section>

          <section class="space-y-2">
            <h3 class="text-sm font-semibold">属性</h3>
            <div class="overflow-hidden rounded-md border" v-if="propertyEntries.length">
              <div class="grid grid-cols-[1fr_2fr] gap-3 border-b bg-muted/30 px-3 py-1.5 text-xs font-medium text-muted-foreground">
                <span>属性</span>
                <span>值</span>
              </div>
              <div
                class="grid grid-cols-[1fr_2fr] gap-3 border-b px-3 py-1.5 text-sm last:border-b-0"
                :key="entry.key"
                v-for="entry in propertyEntries">
                <span class="truncate font-medium" :title="entry.key">{{ entry.key }}</span>
                <span class="break-all text-muted-foreground">{{ formatValue(entry.value) }}</span>
              </div>
            </div>
            <p class="text-sm text-muted-foreground" v-else>该实例未携带属性键值。</p>
          </section>

          <Collapsible v-model:open="rawOpen">
            <CollapsibleTrigger class="flex items-center gap-1 text-sm font-semibold">
              <ChevronRightIcon class="size-4 transition-transform" :class="{ 'rotate-90': rawOpen }" />
              原始数据
            </CollapsibleTrigger>
            <CollapsibleContent>
              <pre class="mt-2 max-h-64 overflow-auto rounded-md border bg-muted/10 px-3 py-2 text-xs">{{ formatJson(target) }}</pre>
            </CollapsibleContent>
          </Collapsible>
        </div>
      </div>

      <DialogFooter class="shrink-0">
        <Button variant="outline" @click="close">关闭</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { ChevronRightIcon } from "@lucide/vue";
import { computed, ref } from "vue";

import {
  Button,
  DescriptionList,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { getIndividual, type OntologyIndividual } from "@/ontology/api/governance/workspaceIndividuals";

defineOptions({ name: "IndividualDetailDialog" });

const open = ref(false);
const rawOpen = ref(false);
const target = ref<OntologyIndividual | null>(null);
let openRequestId = 0;

const propertyEntries = computed(() =>
  Object.entries(target.value?.properties ?? {}).map(([key, value]) => ({ key, value }))
);

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

function openDetail(item: OntologyIndividual) {
  const requestId = ++openRequestId;
  target.value = item;
  rawOpen.value = false;
  open.value = true;
  // 列表聚合为薄投影不含 properties，打开后单查全量补齐属性键值（竞态守卫）
  void getIndividual(item.id)
    .then((full) => {
      if (openRequestId === requestId && open.value) {
        target.value = full;
      }
    })
    .catch(() => {
      // 单查失败保留列表行数据（属性区显示空态说明）
    });
}


function close() {
  open.value = false;
}

function handleOpenChange(value: boolean) {
  open.value = value;
}

defineExpose({ openDetail });
</script>
