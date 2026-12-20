<script lang="ts" setup>
import { AlertTriangleIcon, Loader2Icon, XIcon } from "lucide-vue-next";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { UniversalSelect } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  type DataProduct,
  type EntityReference,
  type MetadataAsset,
  metadataClient,
} from "@/ontology/api/om";
import DomainPicker from "@/ontology/components/om/common/domain-picker/DomainPicker.vue";
import GlossaryTermPicker from "@/ontology/components/om/common/glossary-term-picker/GlossaryTermPicker.vue";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import {
  type TagLabelOption,
  tagOptionsFromLabels,
} from "@/ontology/components/om/common/tag-picker/tag-label-option";
import TierSelectPicker from "@/ontology/components/om/common/tier-select-picker/TierSelectPicker.vue";
import {
  type EntityReferenceOption,
  optionsFromReferences,
  referencesFromOptions,
} from "@/ontology/components/om/common/user-picker/entity-reference-option";
import UserPicker from "@/ontology/components/om/common/user-picker/UserPicker.vue";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";
import { useMetadataLineageStore } from "@/ontology/stores/metadata-lineage.store";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import { displayEntityName, getLineageChildren } from "./lineage-layout";
import {
  buildLineageNodePatch,
  createLineageNodeEditDraft,
  fullLineageNodeEditPermissions,
  type LineageNodeEditDraft,
  type LineageNodeEditField,
  loadLineageNodeDetail,
  patchLineageNode,
  resolveLineageNodeEditCapability,
} from "./lineage-node-edit";

const store = useMetadataLineageStore();
const userStore = useMetadataUserStore();
const detail = ref<MetadataAsset>();
const detailLoading = ref(false);
const detailError = ref("");
const saving = ref(false);
const displayNameDraft = ref("");
const descriptionDraft = ref("");
const ownerDraft = ref<EntityReferenceOption[]>([]);
const domainDraft = ref<EntityReferenceOption[]>([]);
const tagDraft = ref<TagLabelOption[]>([]);
const glossaryDraft = ref<TagLabelOption[]>([]);
const tierDraft = ref<TagLabelOption | null>(null);
const dataProductDraft = ref<EntityReferenceOption[]>([]);
const dataProductOptions = ref<EntityReferenceOption[]>([]);
const dataProductLoading = ref(false);
let requestSequence = 0;
let dataProductController: AbortController | undefined;

const selectedEntity = computed(() => store.selectedNode?.data.entity);
const capability = computed(() => resolveLineageNodeEditCapability(selectedEntity.value ?? {}));
const editable = computed(
  () =>
    Boolean(detail.value?.id) &&
    !detail.value?.deleted &&
    !detailError.value &&
    capability.value.updateSupported &&
    isAdminUser(userStore.user)
);
const permissions = computed(() => fullLineageNodeEditPermissions(editable.value));
const children = computed(() =>
  selectedEntity.value ? getLineageChildren(selectedEntity.value) : []
);
const currentDraft = computed<LineageNodeEditDraft>(() => ({
  dataProducts: referencesFromOptions(dataProductDraft.value) ?? [],
  description: descriptionDraft.value,
  displayName: displayNameDraft.value,
  domains: referencesFromOptions(domainDraft.value) ?? [],
  glossaryTerms: glossaryDraft.value.map((option) => option.tag),
  owners: referencesFromOptions(ownerDraft.value) ?? [],
  tags: tagDraft.value.map((option) => option.tag),
  tier: tierDraft.value?.tag,
}));
const patch = computed(() =>
  detail.value
    ? buildLineageNodePatch(detail.value, currentDraft.value, capability.value, permissions.value)
    : []
);
const dirty = computed(() => patch.value.length > 0);
const canSave = computed(
  () => editable.value && capability.value.editableFields.length > 0 && Boolean(detail.value?.id)
);
const readOnlyReason = computed(() => {
  if (detailLoading.value) {
    return "正在加载完整实体详情";
  }
  if (detailError.value) {
    return "详情加载失败，当前仅展示血缘摘要";
  }
  if (detail.value?.deleted || selectedEntity.value?.deleted) {
    return "已删除实体仅支持查看";
  }
  if (!capability.value.updateSupported) {
    return capability.value.readOnlyReason ?? "当前实体类型暂不支持编辑";
  }
  if (!isAdminUser(userStore.user)) {
    return "正式实体权限接口尚未接入，当前仅管理员可编辑";
  }
  if (!detail.value?.id) {
    return "缺少稳定实体 ID，无法保存";
  }
  return "";
});
const open = computed({
  get: () => Boolean(store.selectedNode),
  set: (value) => {
    if (!value) {
      store.clearSelection();
    }
  },
});

watch(
  () => selectedEntity.value,
  (entity) => {
    const sequence = ++requestSequence;
    dataProductController?.abort();
    resetDraft(entity);
    detailError.value = "";
    if (!entity) {
      detail.value = undefined;
      detailLoading.value = false;
      return;
    }
    const fqn = entity.fullyQualifiedName;
    if (!capability.value.detailSupported || !fqn || entity.isTempTable) {
      detail.value = entity;
      detailError.value =
        capability.value.readOnlyReason ?? (!fqn ? "缺少实体路径" : "当前节点不支持编辑");
      return;
    }
    detailLoading.value = true;
    void loadLineageNodeDetail(capability.value, fqn)
      .then((loaded) => {
        if (sequence !== requestSequence || selectedEntity.value !== entity) {
          return;
        }
        detail.value = loaded;
        resetDraft(loaded);
        if (capability.value.editableFields.includes("dataProducts")) {
          void loadDataProducts(sequence);
        }
      })
      .catch((error) => {
        if (sequence !== requestSequence) {
          return;
        }
        detail.value = entity;
        detailError.value = error instanceof Error ? error.message : "实体详情加载失败";
      })
      .finally(() => {
        if (sequence === requestSequence) {
          detailLoading.value = false;
        }
      });
  },
  { immediate: true }
);

watch(dirty, (value) => store.setNodeEditState({ dirty: value }), {
  flush: "sync",
  immediate: true,
});
watch(saving, (value) => store.setNodeEditState({ saving: value }), {
  flush: "sync",
  immediate: true,
});

onBeforeUnmount(() => {
  requestSequence += 1;
  dataProductController?.abort();
  store.setNodeEditState({ dirty: false, saving: false });
});

function supports(field: LineageNodeEditField) {
  return capability.value.editableFields.includes(field);
}

function resetDraft(entity?: MetadataAsset) {
  detail.value = entity;
  const draft = createLineageNodeEditDraft(entity ?? { name: "" });
  displayNameDraft.value = draft.displayName;
  descriptionDraft.value = draft.description;
  ownerDraft.value = optionsFromReferences(draft.owners);
  domainDraft.value = optionsFromReferences(draft.domains, "fqn");
  tagDraft.value = tagOptionsFromLabels(draft.tags);
  glossaryDraft.value = tagOptionsFromLabels(draft.glossaryTerms);
  tierDraft.value = tagOptionsFromLabels(draft.tier ? [draft.tier] : [])[0] ?? null;
  dataProductDraft.value = optionsFromReferences(draft.dataProducts, "fqn");
  dataProductOptions.value = [...dataProductDraft.value];
}

async function loadDataProducts(sequence: number, query = "") {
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
    if (sequence !== requestSequence) {
      return;
    }
    const loaded = result.items.map(dataProductToOption);
    dataProductOptions.value = mergeReferenceOptions(loaded, dataProductDraft.value);
  } catch (error) {
    if (
      !(error instanceof DOMException && error.name === "AbortError") &&
      sequence === requestSequence
    ) {
      toast.error(error instanceof Error ? error.message : "数据产品列表加载失败");
    }
  } finally {
    if (sequence === requestSequence) {
      dataProductLoading.value = false;
    }
  }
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

async function save() {
  if (!detail.value?.id || saving.value || !canSave.value) {
    return;
  }
  if (
    capability.value.kind === "dataProduct" &&
    supports("domains") &&
    currentDraft.value.domains.length === 0
  ) {
    toast.error("数据产品必须至少关联一个域");
    return;
  }
  if (!patch.value.length) {
    store.clearSelection(true);
    return;
  }

  const identitySequence = requestSequence;
  saving.value = true;
  try {
    const saved = await patchLineageNode(capability.value, detail.value.id, patch.value);
    if (identitySequence !== requestSequence) {
      return;
    }
    let persisted = saved;
    if (saved.fullyQualifiedName && capability.value.detailSupported) {
      try {
        persisted = await loadLineageNodeDetail(capability.value, saved.fullyQualifiedName);
      } catch {
        persisted = saved;
      }
    }
    store.updatePersistedNodeEntity(persisted);
    toast.success("节点元数据已更新");
    store.clearSelection(true);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "节点元数据保存失败");
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <Drawer direction="right" v-model:open="open" :should-scale-background="false">
    <DrawerContent class="h-screen w-lg! max-w-[96vw] sm:max-w-lg!">
      <DrawerHeader class="shrink-0 flex-row items-start justify-between border-b">
        <div class="min-w-0">
          <DrawerTitle class="truncate text-base">{{ selectedEntity ? displayEntityName(selectedEntity) : "" }}</DrawerTitle>
          <DrawerDescription class="mt-1 truncate">
            {{ selectedEntity?.entityType || selectedEntity?.type }}
            · {{ selectedEntity?.fullyQualifiedName || "无路径" }}
            <span v-if="detail?.serviceType">
              ·
              <Badge class="h-6 px-2 leading-5 rounded-lg" >{{detail?.serviceType }}</Badge>
            </span>

          </DrawerDescription>
        </div>
        <Button size="icon" type="button" variant="ghost" :disabled="saving" @click="store.clearSelection()">
          <XIcon class="size-4" />
        </Button>
      </DrawerHeader>

      <div class="min-h-0 flex-1 overflow-y-auto" v-if="selectedEntity">
        <div class="flex min-h-40 items-center justify-center gap-2 text-sm text-muted-foreground" v-if="detailLoading">
          <Loader2Icon class="size-4 animate-spin" />
          正在加载完整实体详情...
        </div>

        <div class="space-y-6 p-5" v-else>
          <div class="flex gap-2 rounded-md border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-800" v-if="readOnlyReason">
            <AlertTriangleIcon class="mt-0.5 size-4 shrink-0" />
            <span>{{ readOnlyReason }}<template v-if="detailError">：{{ detailError }}</template></span>
          </div>

          <section class="grid gap-4 sm:grid-cols-1">

            <div class="grid gap-2" v-if="supports('displayName')">
              <Label>显示名称</Label>
              <Input placeholder="请输入显示名称" v-model="displayNameDraft" :disabled="!permissions.displayName || saving" />
            </div>
          </section>

          <section class="grid gap-2" v-if="supports('description')">
            <Label>描述</Label>
            <Textarea class="min-h-18 max-h-28" placeholder="请输入描述" v-model="descriptionDraft" :disabled="!permissions.description || saving" />
          </section>

          <section class="grid gap-2" v-if="supports('owners')">
            <Label>所有者</Label>
            <UserPicker multiple placeholder="选择所有者" v-model="ownerDraft" :disabled="!permissions.owners || saving" />
            <p class="text-xs text-muted-foreground" v-if="ownerDraft.some((option) => option.reference.type === 'team')">
              已有 Team Owner 会原样保留；当前选择器暂不支持新增 Team。
            </p>
          </section>

          <section class="grid gap-2" v-if="supports('domains')">
            <Label>域</Label>
            <DomainPicker multiple placeholder="选择域" v-model="domainDraft" :disabled="!permissions.domains || saving" />
          </section>

          <section class="grid gap-2" v-if="supports('tier')">
            <Label>分级</Label>
            <TierSelectPicker placeholder="选择分级" v-model="tierDraft" :disabled="!permissions.tier || saving" />
          </section>

          <section class="grid gap-2" v-if="supports('glossaryTerms')">
            <Label>术语</Label>
            <GlossaryTermPicker placeholder="选择术语" v-model="glossaryDraft" :disabled="!permissions.glossaryTerms || saving" />
          </section>

          <section class="grid gap-2" v-if="supports('tags')">
            <Label>标签</Label>
            <TagPicker placeholder="选择标签" v-model="tagDraft" :disabled="!permissions.tags || saving" />
          </section>

          <section class="grid gap-2" v-if="supports('dataProducts')">
            <Label>数据产品</Label>
            <UniversalSelect
              label-key="label"
              multiple
              placeholder="选择数据产品"
              value-key="value"
              v-model="dataProductDraft"
              :disabled="!permissions.dataProducts || saving"
              :loading="dataProductLoading"
              :options="dataProductOptions"
              @search="(query: string) => loadDataProducts(requestSequence, query)" />
          </section>

          <section v-if="children.length">
            <div class="text-xs font-medium uppercase text-muted-foreground">字段 / 子节点</div>
            <div class="mt-2 space-y-1">
              <div class="rounded border px-2 py-1.5" v-for="child in children" :key="child.fullyQualifiedName || child.name">
                <div class="font-medium">{{ child.displayName || child.name }}</div>
                <div class="mt-0.5 text-xs text-muted-foreground" v-if="child.description">{{ child.description }}</div>
              </div>
            </div>
          </section>

          <section v-if="detail?.tags?.length && !capability.editableFields.length">
            <div class="text-xs font-medium uppercase text-muted-foreground">Tags</div>
            <div class="mt-2 flex flex-wrap gap-1.5">
              <Badge variant="outline" v-for="tag in detail.tags" :key="tag.tagFQN">{{ tag.tagFQN }}</Badge>
            </div>
          </section>
        </div>
      </div>

      <div class="flex shrink-0 items-center justify-end gap-2 border-t px-5 py-4" v-if="selectedEntity">
        <Button type="button" variant="outline" :disabled="saving" @click="store.clearSelection()">取消</Button>
        <Button type="button" v-if="canSave" :disabled="saving || !dirty" @click="save">
          <Loader2Icon class="size-4 animate-spin" v-if="saving" />
          保存
        </Button>
      </div>
    </DrawerContent>
  </Drawer>
</template>
