<script lang="ts" setup>
import { Loader2Icon } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import {
  type DataProduct,
  type EntityReference,
  type GlossaryTerm,
  metadataClient,
} from "@/ontology/api/om";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import {
  normalizeTagForSubmit,
  tagOptionsFromLabels,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import TierSelectPicker from "@/ontology/components/om/common/tier-select-picker/TierSelectPicker.vue";
import {
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { buildJsonPatch, conflictMessage } from "../glossary/glossary-utils";
import OntologyNodeRelations from "./OntologyNodeRelations.vue";
import type { OntologyGraphData, OntologyNode } from "./types";
import { isTermNode, isValidUUID } from "./utils/graph-builders";

const props = defineProps<{
  graphData: OntologyGraphData | null;
  node: OntologyNode | null;
  open: boolean;
}>();

const emit = defineEmits<{
  saved: [node: OntologyNode, term: GlossaryTerm];
  "update:open": [open: boolean];
}>();

const detail = ref<GlossaryTerm | null>(null);
const detailLoading = ref(false);
const saveLoading = ref(false);
const detailError = ref<string | null>(null);
const displayName = ref("");
const description = ref("");
const selectedOwners = ref<EntityReferenceOption[]>([]);
const selectedDomains = ref<EntityReferenceOption[]>([]);
const selectedTier = ref<TagLabelOption | null>(null);
const selectedTags = ref<TagLabelOption[]>([]);
const selectedDataProducts = ref<EntityReferenceOption[]>([]);
const dataProductOptions = ref<EntityReferenceOption[]>([]);
const dataProductLoading = ref(false);
const requestSeq = ref(0);
let dataProductController: AbortController | undefined;
let dataProductRequestSeq = 0;

const isEditableTerm = computed(() => Boolean(props.node && isTermNode(props.node)));
const resolvedDetail = computed(() => detail.value ?? termFromNode(props.node));
computed(() =>
  (resolvedDetail.value?.owners ?? [])
    .map((owner) => owner.displayName || owner.name || owner.id)
    .filter(Boolean)
);
computed(() => resolvedDetail.value?.tags ?? []);
const resolvedTermId = computed(
  () =>
    detail.value?.id ||
    (props.node?.termId && isValidUUID(props.node.termId)
      ? props.node.termId
      : props.node?.id && isValidUUID(props.node.id)
        ? props.node.id
        : undefined)
);
const overviewPatch = computed(() =>
  resolvedDetail.value ? buildOverviewPatch(resolvedDetail.value) : []
);
const canSave = computed(
  () =>
    Boolean(props.node) &&
    isEditableTerm.value &&
    Boolean(resolvedTermId.value) &&
    !detailError.value &&
    !detailLoading.value &&
    !saveLoading.value &&
    overviewPatch.value.length > 0
);

watch(
  () => [props.open, props.node?.id, props.node?.fullyQualifiedName],
  () => {
    if (props.open && props.node) {
      void loadTermDetail(props.node);
      return;
    }
    resetState();
  },
  { immediate: true }
);

onBeforeUnmount(() => dataProductController?.abort());

async function loadTermDetail(node: OntologyNode) {
  const seq = requestSeq.value + 1;
  requestSeq.value = seq;
  resetState();
  applyDetailToForm(termFromNode(node));

  if (!isTermNode(node) || !node.fullyQualifiedName) {
    return;
  }

  detailLoading.value = true;
  try {
    const term = await metadataClient.api.glossary.getGlossaryTermByFqn(node.fullyQualifiedName, {
      fields: ["owners", "domains", "tags", "dataProducts", "extension"],
    });
    if (seq !== requestSeq.value) {
      return;
    }
    detail.value = term;
    applyDetailToForm(term);
    void loadDataProducts(seq);
  } catch (error) {
    if (seq !== requestSeq.value) {
      return;
    }
    detailError.value = error instanceof Error ? error.message : "术语详情加载失败";
    toast.error(detailError.value);
  } finally {
    if (seq === requestSeq.value) {
      detailLoading.value = false;
    }
  }
}

async function loadDataProducts(seq: number, query = "") {
  const currentDataProductSeq = ++dataProductRequestSeq;
  dataProductController?.abort();
  dataProductController = new AbortController();
  dataProductLoading.value = true;
  try {
    const result = await metadataClient.api.dataProduct.listDataProducts({
      deleted: false,
      page: 1,
      query,
      signal: dataProductController.signal,
      size: 50,
    });
    if (seq !== requestSeq.value || currentDataProductSeq !== dataProductRequestSeq) {
      return;
    }
    dataProductOptions.value = mergeReferenceOptions(
      result.items.map(dataProductToOption),
      selectedDataProducts.value
    );
  } catch (error) {
    if (
      !(error instanceof DOMException && error.name === "AbortError") &&
      seq === requestSeq.value &&
      currentDataProductSeq === dataProductRequestSeq
    ) {
      toast.error(error instanceof Error ? error.message : "数据产品列表加载失败");
    }
  } finally {
    if (seq === requestSeq.value && currentDataProductSeq === dataProductRequestSeq) {
      dataProductLoading.value = false;
    }
  }
}

async function saveOverview() {
  if (!props.node || !resolvedTermId.value || !resolvedDetail.value) {
    return;
  }

  const patch = overviewPatch.value;
  if (patch.length === 0) {
    return;
  }

  saveLoading.value = true;
  try {
    const saved = await metadataClient.api.glossary.patchGlossaryTerm(resolvedTermId.value, patch);
    detail.value = saved;
    applyDetailToForm(saved);
    emit("saved", props.node, saved);
    toast.success("术语概览已保存");
  } catch (error) {
    toast.error(conflictMessage(error, "术语概览保存失败"));
  } finally {
    saveLoading.value = false;
    // 关闭抽屉
    emit("update:open", false);
  }
}

function buildOverviewPatch(original: GlossaryTerm) {
  const originalForPatch: Record<string, unknown> = {
    ...(original as unknown as Record<string, unknown>),
    dataProducts: original.dataProducts?.length ? original.dataProducts : undefined,
    domains: original.domains?.length ? original.domains : undefined,
    owners: original.owners?.length ? original.owners : undefined,
    tags: original.tags ?? [],
  };

  return buildJsonPatch<Record<string, unknown>>(originalForPatch, {
    dataProducts: referencesFromOptions(selectedDataProducts.value),
    description: description.value.trim(),
    displayName: displayName.value.trim() || undefined,
    domains: referencesFromOptions(selectedDomains.value),
    owners: referencesFromOptions(selectedOwners.value),
    tags: mergeSelectedTags(original),
  });
}

function applyDetailToForm(term: GlossaryTerm | null) {
  displayName.value = term?.displayName ?? "";
  description.value = term?.description ?? "";
  selectedOwners.value = optionsFromReferences(term?.owners);
  selectedDomains.value = optionsFromReferences(term?.domains, "fqn");
  selectedTier.value = tagOptionsFromLabels(term?.tags?.filter(isTierTag))[0] ?? null;
  selectedTags.value = tagOptionsFromLabels(term?.tags?.filter((tag) => !isTierTag(tag)));
  selectedDataProducts.value = optionsFromReferences(term?.dataProducts, "fqn");
  dataProductOptions.value = [...selectedDataProducts.value];
}

function resetState() {
  dataProductRequestSeq += 1;
  dataProductController?.abort();
  detail.value = null;
  detailLoading.value = false;
  saveLoading.value = false;
  detailError.value = null;
  displayName.value = "";
  description.value = "";
  selectedOwners.value = [];
  selectedDomains.value = [];
  selectedTier.value = null;
  selectedTags.value = [];
  selectedDataProducts.value = [];
  dataProductOptions.value = [];
  dataProductLoading.value = false;
}

function mergeSelectedTags(original: GlossaryTerm) {
  const selectedTagsByFqn = new Map(
    selectedTags.value.map((option) => [option.tag.tagFQN, option.tag])
  );
  const tier = selectedTier.value?.tag;
  const tags = [];
  let tierAdded = false;

  for (const originalTag of original.tags ?? []) {
    if (isTierTag(originalTag)) {
      if (tier && !tierAdded) {
        tags.push(tier);
        tierAdded = true;
      }
      continue;
    }
    const selectedTag = selectedTagsByFqn.get(originalTag.tagFQN);
    if (selectedTag) {
      tags.push(selectedTag);
      selectedTagsByFqn.delete(originalTag.tagFQN);
    }
  }
  tags.push(...selectedTagsByFqn.values());
  if (tier && !tierAdded) {
    tags.push(tier);
  }
  return tags.map(normalizeTagForSubmit);
}

function isTierTag(tag: { tagFQN: string }) {
  return tag.tagFQN.startsWith("Tier.");
}

function dataProductToOption(product: DataProduct): EntityReferenceOption {
  const reference: EntityReference = {
    displayName: product.displayName,
    fullyQualifiedName: product.fullyQualifiedName,
    id: product.id,
    name: product.name,
    type: "dataProduct",
  };
  return {
    label:
      product.displayName ||
      product.name ||
      product.fullyQualifiedName ||
      product.id ||
      "未命名数据产品",
    reference,
    value: product.fullyQualifiedName || product.id || "",
  };
}

function mergeReferenceOptions(
  options: EntityReferenceOption[],
  selected: EntityReferenceOption[]
) {
  const map = new Map([...selected, ...options].map((option) => [option.value, option]));
  return [...map.values()].filter((option) => option.value);
}

function termFromNode(node: OntologyNode | null): GlossaryTerm | null {
  if (!node) {
    return null;
  }

  return {
    description: node.description,
    displayName: node.originalLabel || node.label,
    fullyQualifiedName: node.fullyQualifiedName,
    id: node.termId || node.id,
    name: node.fullyQualifiedName?.split(".").at(-1) || node.label,
    owners: node.owners,
    tags: node.searchSource?.tags as GlossaryTerm["tags"],
  };
}
</script>

<template>
  <Sheet :open="open" @update:open="emit('update:open', Boolean($event))">
    <SheetContent class="flex w-full flex-col overflow-hidden p-0 data-[side=right]:sm:max-w-xl">
      <SheetHeader class="border-b p-5 py-4">
        <SheetTitle class="truncate text-lg">{{ node?.label ?? "实体详情" }}</SheetTitle>
        <SheetDescription class="break-all">层级：{{ node?.fullyQualifiedName }}
          <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline">{{ node?.type }}</Badge>
        </SheetDescription>
      </SheetHeader>
      <ScrollArea class="min-h-0 flex-1">
        <div class="space-y-5 px-5" v-if="node">
          <section class="space-y-4">
            <div class="flex items-center justify-between gap-3">
              <div class="flex items-center gap-1.5 text-xs text-muted-foreground" v-if="detailLoading">
                <Loader2Icon class="size-3.5 animate-spin" />
                加载详情
              </div>
            </div>

            <div class="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" v-if="detailError">
              {{ detailError }}
            </div>

            <div class="grid gap-4 -mt-3">
              <div class="grid gap-2">
                <Label for="ontology-drawer-display-name">显示名称</Label>
                <Input
                  id="ontology-drawer-display-name"
                  placeholder="用于页面展示的名称"
                  v-model="displayName"
                  :disabled="!isEditableTerm || detailLoading || saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label for="ontology-drawer-description">描述</Label>
                <Textarea
                  class="min-h-18 max-h-28"
                  id="ontology-drawer-description"
                  placeholder="定义术语含义、适用范围和使用示例"
                  v-model="description"
                  :disabled="!isEditableTerm || detailLoading || saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>所有者</Label>
                <UserPicker
                  empty-text="暂无所有者"
                  multiple
                  placeholder="选择用户"
                  v-model="selectedOwners"
                  :disabled="!isEditableTerm || detailLoading || saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>域</Label>
                <DomainPicker
                  empty-text="暂无域"
                  multiple
                  placeholder="选择域"
                  v-model="selectedDomains"
                  :disabled="!isEditableTerm || detailLoading || saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>分级</Label>
                <TierSelectPicker placeholder="选择分级" v-model="selectedTier" :disabled="!isEditableTerm || detailLoading || saveLoading" />
              </div>

              <div class="grid gap-2">
                <Label>标签</Label>
                <TagPicker
                  empty-text="暂无标签"
                  placeholder="选择分类标签"
                  v-model="selectedTags"
                  :disabled="!isEditableTerm || detailLoading || saveLoading"
                  :show-line="false" />
              </div>

              <div class="grid gap-2">
                <Label>数据产品</Label>
                <UniversalSelect
                  empty-text="暂无数据产品"
                  label-key="label"
                  multiple
                  placeholder="选择数据产品"
                  value-key="value"
                  v-model="selectedDataProducts"
                  :disabled="!isEditableTerm || detailLoading || saveLoading"
                  :loading="dataProductLoading"
                  :options="dataProductOptions"
                  @search="(query: string) => loadDataProducts(requestSeq, query)" />
              </div>
            </div>
          </section>

          <template v-if="isTermNode(node)">
            <section class="space-y-3">
              <OntologyNodeRelations :graph-data="graphData" :node="node" />
            </section>
          </template>
        </div>
      </ScrollArea>
      <div class="flex shrink-0 justify-end gap-2 border-t p-4">
        <Button type="button" variant="outline" :disabled="saveLoading" @click="emit('update:open', false)"> 取消 </Button>
        <Button type="button" :disabled="!canSave" @click="saveOverview">
          <Loader2Icon class="size-4 animate-spin" v-if="saveLoading" />
          保存
        </Button>
      </div>
    </SheetContent>
  </Sheet>
</template>
