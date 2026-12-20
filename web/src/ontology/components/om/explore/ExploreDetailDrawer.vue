<script lang="ts" setup>
import { computed } from "vue";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Spinner } from "@/components/ui/spinner";
import { splitTagLabels } from "@/ontology/api/om/definition/explore";
import { metadataAssetLabels } from "@/ontology/api/om/models/metadata-asset";
import type { MetadataAsset, TagLabel } from "@/ontology/api/om/schemas";
import ExploreTagEditor from "./ExploreTagEditor.vue";

const props = defineProps<{
  asset?: MetadataAsset;
  error?: string;
  loading: boolean;
  metadataSubmitting: boolean;
  open: boolean;
}>();

const emit = defineEmits<{
  metadataSave: [asset: MetadataAsset, tags: TagLabel[]];
  "update:open": [value: boolean];
}>();

const tags = computed(() => splitTagLabels(props.asset?.tags ?? []));
const typeLabel = computed(() => {
  const type = String(props.asset?.entityType ?? props.asset?.type ?? "");
  return type in metadataAssetLabels
    ? metadataAssetLabels[type as keyof typeof metadataAssetLabels]
    : type || "-";
});
const owner = computed(
  () =>
    props.asset?.owner?.displayName ||
    props.asset?.owner?.name ||
    props.asset?.owners
      ?.map((item) => item.displayName || item.name)
      .filter(Boolean)
      .join(", ") ||
    "-"
);

function saveClassificationTags(nextTags: TagLabel[]) {
  if (!props.asset) {
    return;
  }
  emit("metadataSave", props.asset, [...nextTags, ...tags.value.glossaryTerms]);
}

function saveGlossaryTerms(nextTerms: TagLabel[]) {
  if (!props.asset) {
    return;
  }
  emit("metadataSave", props.asset, [...tags.value.classificationTags, ...nextTerms]);
}
</script>

<template>
  <Sheet :open="open" @update:open="emit('update:open', $event)">
    <SheetContent class="w-full overflow-hidden p-0 sm:max-w-2xl">
      <SheetHeader class="border-b px-6 py-5">
        <SheetTitle>{{ asset?.displayName || asset?.name || "资产详情" }}</SheetTitle>
        <SheetDescription class="truncate">{{ asset?.fullyQualifiedName || "查看 OpenMetadata 数据资产核心信息" }}</SheetDescription>
      </SheetHeader>

      <div class="min-h-0 flex-1 overflow-auto px-6 py-5">
        <div class="flex h-48 items-center justify-center" v-if="loading">
          <Spinner />
        </div>

        <div class="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive" v-else-if="error">
          {{ error }}
        </div>

        <div class="grid gap-5" v-else-if="asset">
          <section class="grid gap-3">
            <div class="grid grid-cols-2 gap-3 text-sm">
              <div class="rounded-md border p-3">
                <div class="text-xs text-muted-foreground">名称</div>
                <div class="mt-1 break-all font-medium">{{ asset.name || "-" }}</div>
              </div>
              <div class="rounded-md border p-3">
                <div class="text-xs text-muted-foreground">显示名称</div>
                <div class="mt-1 break-all font-medium">{{ asset.displayName || "-" }}</div>
              </div>
              <div class="rounded-md border p-3">
                <div class="text-xs text-muted-foreground">类型</div>
                <div class="mt-1 font-medium">{{ typeLabel }}</div>
              </div>
              <div class="rounded-md border p-3">
                <div class="text-xs text-muted-foreground">Owner</div>
                <div class="mt-1 break-all font-medium">{{ owner }}</div>
              </div>
            </div>

            <div class="rounded-md border p-3 text-sm">
              <div class="text-xs text-muted-foreground">服务 / 层级</div>
              <div class="mt-2 flex flex-wrap gap-1">
                <Badge variant="outline" v-if="asset.service?.displayName || asset.service?.name">
                  {{ asset.service?.displayName || asset.service?.name }}
                </Badge>
                <Badge variant="outline" v-if="asset.database?.displayName || asset.database?.name">
                  {{ asset.database?.displayName || asset.database?.name }}
                </Badge>
                <Badge variant="outline" v-if="asset.databaseSchema?.displayName || asset.databaseSchema?.name">
                  {{ asset.databaseSchema?.displayName || asset.databaseSchema?.name }}
                </Badge>
                <span class="text-muted-foreground" v-if="!asset.service && !asset.database && !asset.databaseSchema">-</span>
              </div>
            </div>

            <div class="rounded-md border p-3 text-sm">
              <div class="text-xs text-muted-foreground">描述</div>
              <p class="mt-2 whitespace-pre-wrap text-sm leading-6">{{ asset.description || "暂无描述" }}</p>
            </div>
          </section>

          <ExploreTagEditor
            source="Classification"
            title="标签"
            :disabled="metadataSubmitting"
            :items="tags.classificationTags"
            @save="saveClassificationTags" />
          <ExploreTagEditor source="Glossary" title="术语" :disabled="metadataSubmitting" :items="tags.glossaryTerms" @save="saveGlossaryTerms" />

          <section class="rounded-md border p-3" v-if="asset.columns?.length">
            <div class="mb-2 text-sm font-medium">字段</div>
            <div class="grid gap-2">
              <div
                class="flex items-start justify-between gap-3 rounded bg-muted/40 px-2 py-1.5 text-sm"
                v-for="column in asset.columns.slice(0, 12)"
                :key="column.name">
                <span class="font-medium">{{ column.name }}</span>
                <span class="text-muted-foreground">{{ column.dataType || "-" }}</span>
              </div>
            </div>
          </section>
        </div>

        <div class="text-sm text-muted-foreground" v-else>请选择资产查看详情。</div>
      </div>

      <div class="border-t px-6 py-3">
        <Button type="button" variant="outline" @click="emit('update:open', false)">关闭</Button>
      </div>
    </SheetContent>
  </Sheet>
</template>
