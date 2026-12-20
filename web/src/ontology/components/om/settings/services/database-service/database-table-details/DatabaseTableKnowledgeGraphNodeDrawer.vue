<script lang="ts" setup>
import { AlertTriangleIcon, ExternalLinkIcon, Loader2Icon, XIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerClose,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import type { OntologyNode } from "@/ontology/components/om/governance/ontology/types";
import {
  buildKnowledgeGraphDetailFields,
  buildKnowledgeGraphReferenceGroups,
  buildKnowledgeGraphTagGroups,
  canLoadKnowledgeGraphNodeDetail,
  createKnowledgeGraphNodeFallback,
  type KnowledgeGraphNodeDetail,
  knowledgeGraphDetailDescription,
  knowledgeGraphDetailDisplayName,
  knowledgeGraphDetailIdentity,
  knowledgeGraphNodeDetailRoute,
  knowledgeGraphNodeTypeLabel,
  loadKnowledgeGraphNodeDetail,
} from "./database-table-knowledge-graph-node-detail";

const open = defineModel<boolean>("open", { default: false });

const props = defineProps<{
  node: OntologyNode | null;
}>();

const router = useRouter();
const detail = ref<KnowledgeGraphNodeDetail | null>(null);
const detailLoading = ref(false);
const detailError = ref("");
let requestSequence = 0;

const content = computed(() =>
  props.node ? (detail.value ?? createKnowledgeGraphNodeFallback(props.node)) : null
);
const displayName = computed(() =>
  props.node && content.value
    ? knowledgeGraphDetailDisplayName(props.node, content.value)
    : "节点详情"
);
const typeLabel = computed(() => knowledgeGraphNodeTypeLabel(props.node?.type));
const identity = computed(() =>
  props.node && content.value
    ? knowledgeGraphDetailIdentity(props.node, content.value)
    : { fqn: "-", id: "-" }
);
const description = computed(() =>
  props.node && content.value
    ? knowledgeGraphDetailDescription(props.node, content.value)
    : "暂无描述"
);
const overviewFields = computed(() =>
  props.node && content.value ? buildKnowledgeGraphDetailFields(props.node, content.value) : []
);
const referenceGroups = computed(() =>
  props.node && content.value ? buildKnowledgeGraphReferenceGroups(props.node, content.value) : []
);
const tagGroups = computed(() =>
  content.value ? buildKnowledgeGraphTagGroups(content.value) : []
);
const detailRoute = computed(() =>
  props.node ? knowledgeGraphNodeDetailRoute(props.node, content.value) : undefined
);

watch(
  [open, () => props.node],
  ([isOpen, node]) => {
    const sequence = ++requestSequence;
    detailError.value = "";
    detailLoading.value = false;
    detail.value = node ? createKnowledgeGraphNodeFallback(node) : null;
    if (!isOpen || !node || !canLoadKnowledgeGraphNodeDetail(node)) {
      return;
    }

    detailLoading.value = true;
    void loadKnowledgeGraphNodeDetail(node)
      .then((loaded) => {
        if (sequence === requestSequence) {
          detail.value = loaded;
        }
      })
      .catch((error) => {
        if (sequence === requestSequence) {
          detailError.value = error instanceof Error ? error.message : "完整节点详情加载失败";
        }
      })
      .finally(() => {
        if (sequence === requestSequence) {
          detailLoading.value = false;
        }
      });
  },
  { immediate: true }
);

async function viewDetail() {
  if (!detailRoute.value) {
    return;
  }
  const target = detailRoute.value;
  open.value = false;
  await router.push(target);
}

/** 判断当前条目是否位于双列信息网格的最后一行。 */
function isLastInfoGridRow(index: number, length: number) {
  return index >= length - (length % 2 === 0 ? 2 : 1);
}
</script>

<template>
  <Drawer direction="right" handle-only v-model:open="open" :should-scale-background="false">
    <DrawerContent class="h-screen w-full! max-w-[96vw] sm:max-w-xl!">
      <DrawerHeader class="relative shrink-0 gap-1 border-b px-5 py-4 pr-14">
        <div class="flex min-w-0 items-center gap-2">
          <DrawerTitle class="truncate text-base">{{ displayName }}</DrawerTitle>
          <Badge class="h-5 shrink-0 rounded-md px-1.5 text-[11px] font-normal" variant="secondary">{{ typeLabel }}</Badge>
        </div>
        <DrawerDescription class="truncate font-mono text-xs">{{ identity.fqn }}</DrawerDescription>
        <DrawerClose as-child>
          <Button class="absolute top-3 right-3 size-8" size="icon" type="button" variant="ghost">
            <XIcon class="size-4" />
            <span class="sr-only">关闭节点详情</span>
          </Button>
        </DrawerClose>
      </DrawerHeader>

      <div class="min-h-0 flex-1 overflow-y-auto" v-if="node && content">
        <div class="flex min-h-40 items-center justify-center gap-2 text-sm text-muted-foreground" v-if="detailLoading">
          <Loader2Icon class="size-4 animate-spin" />
          正在加载完整节点详情...
        </div>

        <div class="space-y-4 px-5 py-4" v-else>
          <div class="flex gap-2 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-800" v-if="detailError">
            <AlertTriangleIcon class="mt-0.5 size-4 shrink-0" />
            <span>完整详情加载失败，当前展示图谱摘要：{{ detailError }}</span>
          </div>

          <section class="overflow-hidden rounded-lg border bg-background">
            <div class="flex min-w-0 items-center justify-between gap-4 px-4 py-3">
              <p class="shrink-0 text-[13px] font-medium text-muted-foreground">FQN:</p>
              <p class="min-w-0 flex-1 break-all text-right font-mono text-xs leading-6 text-foreground" :title="identity.fqn">{{ identity.fqn }}</p>
            </div>
          </section>

          <section class="overflow-hidden rounded-lg border bg-background">
            <div class="border-b bg-muted/60 px-4 py-3">
              <h3 class="text-sm font-medium">描述</h3>
            </div>
            <p class="whitespace-pre-wrap wrap-break-word px-4 py-3 text-sm leading-6 text-foreground">{{ description }}</p>
          </section>

          <section class="overflow-hidden rounded-lg border bg-background" v-if="overviewFields.length">
            <div class="border-b bg-muted/60 px-4 py-3">
              <h3 class="text-sm font-medium">概览</h3>
            </div>
            <div class="grid sm:grid-cols-2">
              <div
                class="flex min-w-0 items-center justify-between gap-4 border-border/70 px-4 py-3"
                v-for="(field, index) in overviewFields"
                :key="field.label"
                :class="[isLastInfoGridRow(index, overviewFields.length) ? '' : 'border-b', 'sm:odd:border-r']">
                <p class="shrink-0 truncate text-[13px] font-medium text-muted-foreground">{{ field.label }}:</p>
                <p class="min-w-0 flex-1 break-all text-right text-sm font-medium leading-6 text-foreground" :title="field.value">{{ field.value }}</p>
              </div>
            </div>
          </section>

          <section class="overflow-hidden rounded-lg border bg-background" v-if="referenceGroups.length">
            <div class="border-b bg-muted/60 px-4 py-3">
              <h3 class="text-sm font-medium">关联信息</h3>
            </div>
            <div>
              <div
                class="flex min-w-0 items-center justify-between gap-4 border-border/70 px-4 py-3"
                v-for="(group, index) in referenceGroups"
                :key="group.label"
                :class="index === referenceGroups.length - 1 ? '' : 'border-b'">
                <p class="shrink-0 truncate text-[13px] font-medium text-muted-foreground">{{ group.label }}:</p>
                <div class="flex min-w-0 flex-1 flex-wrap justify-end gap-1.5">
                  <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" variant="secondary" v-for="item in group.items" :key="item" :title="item">
                    <span class="truncate">{{ item }}</span>
                  </Badge>
                  <span class="text-sm text-muted-foreground" v-if="group.items.length === 0">-</span>
                </div>
              </div>
            </div>
          </section>

          <section class="overflow-hidden rounded-lg border bg-background" v-if="tagGroups.length">
            <div class="border-b bg-muted/60 px-4 py-3">
              <h3 class="text-sm font-medium">治理信息</h3>
            </div>
            <div>
              <div
                class="flex min-w-0 items-center justify-between gap-4 border-border/70 px-4 py-3"
                v-for="(group, index) in tagGroups"
                :key="group.label"
                :class="index === tagGroups.length - 1 ? '' : 'border-b'">
                <p class="shrink-0 truncate text-[13px] font-medium text-muted-foreground">{{ group.label }}:</p>
                <div class="flex min-w-0 flex-1 flex-wrap justify-end gap-1.5">
                  <Badge class="h-6 max-w-full rounded-lg px-2 leading-5" variant="outline" v-for="item in group.items" :key="item" :title="item">
                    <span class="truncate">{{ item }}</span>
                  </Badge>
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>

      <DrawerFooter class="shrink-0 flex-row items-center border-t px-5 py-3">
        <span class="text-xs text-muted-foreground" v-if="!detailRoute">当前类型暂无详情页面</span>
        <Button
          class="ml-auto min-w-28"
          size="sm"
          type="button"
          :disabled="!detailRoute"
          :title="detailRoute ? '进入对应详情页面' : '当前节点类型暂无可用详情页面'"
          @click="viewDetail">
          查看详情
          <ExternalLinkIcon class="size-4" />
        </Button>
      </DrawerFooter>
    </DrawerContent>
  </Drawer>
</template>
