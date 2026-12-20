<script lang="ts" setup>
import { HistoryIcon, Trash2Icon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { RecentlyViewedItem } from "@/ontology/api/om";
import AssetIcon from "@/ontology/components/om/asset-manager/AssetIcon.vue";
import { normalizeAssetRecord } from "@/ontology/components/om/asset-manager/asset-manager-utils";
import { formatEntityType, formatTime, getEntityPath } from "./my-data-utils";
import { clearRecentlyViewedItems, getRecentlyViewedItems } from "./recently-viewed";

const props = defineProps<{
  open: boolean;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
}>();

const router = useRouter();
const items = ref<RecentlyViewedItem[]>([]);
const hasItems = computed(() => items.value.length > 0);

function refresh() {
  items.value = getRecentlyViewedItems();
}

function updateOpen(value: boolean) {
  emit("update:open", value);
}

async function openItem(item: RecentlyViewedItem) {
  const path = getEntityPath(item);
  if (!path) {
    toast.warning("该历史记录缺少可跳转路径");
    return;
  }

  updateOpen(false);
  await router.push(path);
}

function clearItems() {
  clearRecentlyViewedItems();
  refresh();
}

function toAssetRecord(item: RecentlyViewedItem) {
  return normalizeAssetRecord({
    displayName: item.displayName,
    entityType: item.entityType,
    fullyQualifiedName: item.fullyQualifiedName,
    id: item.id,
    name: item.name,
    serviceType: item.serviceType,
  });
}

watch(
  () => props.open,
  (value) => {
    if (value) {
      refresh();
    }
  },
  { immediate: true }
);
</script>

<template>
  <Dialog :open="open" @update:open="updateOpen">
    <DialogContent class="sm:max-w-xl">
      <DialogHeader>
        <DialogTitle>最近访问</DialogTitle>
        <DialogDescription>最近访问过的数据资产。</DialogDescription>
      </DialogHeader>

      <div class="max-h-115 overflow-auto" v-if="hasItems">
        <button
          class="flex mb-1 w-full items-center gap-3 rounded-md px-2 py-3 text-left hover:bg-muted bg-muted/80"
          type="button"
          v-for="item in items"
          :key="`${item.entityType}:${item.fullyQualifiedName}`"
          @click="openItem(item)">
          <AssetIcon class="size-7" :asset="toAssetRecord(item)" />
          <span class="min-w-0 flex-1 flex justify-between items-center">
            <span class="flex items-center gap-2  ">
              <span class="block truncate text-sm font-medium">{{ item.displayName || item.name }}</span>
              <Badge variant="secondary">{{ formatEntityType(item.entityType) }}</Badge>
            </span>
            <span class="text-xs text-muted-foreground">{{ formatTime(item.updatedAt) }}</span>
          </span>
        </button>
      </div>

      <div class="flex min-h-48 flex-col items-center justify-center text-center" v-else>
        <HistoryIcon class="size-10 text-muted-foreground/70" />
        <h3 class="mt-3 text-sm font-medium">暂无历史记录</h3>
        <p class="mt-1 text-sm text-muted-foreground">打开资产详情后会出现在这里。</p>
      </div>

      <div class="flex justify-end">
        <Button class="gap-2" size="sm" type="button" variant="outline" v-if="hasItems" @click="clearItems">
          <Trash2Icon class="size-4" />
          清空
        </Button>
      </div>
    </DialogContent>
  </Dialog>
</template>
