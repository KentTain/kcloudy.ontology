<script setup lang="ts">
/**
 * 行内编辑（概览区 description/owner/tags 三形态）：
 * 展示态 + 编辑入口（canEdit 门控，无写权限不渲染）；保存走实体
 * PATCH 通道（add 语义 upsert），成功后向父级抛 saved 携带新实体。
 */
import { Pencil, X } from "@lucide/vue";
import { computed, ref } from "vue";
import { Badge, Button, Input, PeopleSelect, Textarea } from "@/components";
import type { UserItem } from "@/components/common/feedback/people-select/types";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import { listTags, type Tag } from "@/ontology/api/governance/classification";
import { type OmEntityDetail, patchEntityByName } from "@/ontology/api/shared/entityEngine";

export interface InlineEditOwner {
  id: string;
  type?: string;
  name?: string;
}

export interface InlineEditTag {
  tagFQN: string;
}

const props = defineProps<{
  /** 实体集合（如 tables/topics），决定 PATCH 通道 */
  collection: string;
  /** 实体 FQN */
  fqn: string;
  field: "description" | "owner" | "tags";
  value?: string | InlineEditOwner | InlineEditTag[] | null;
  /** 写权限（与页面入口权限码一致）；false 不渲染编辑入口 */
  canEdit: boolean;
}>();

const emit = defineEmits<{ saved: [entity: OmEntityDetail] }>();

const editing = ref(false);
const saving = ref(false);

// ---------- 展示态 ----------

const ownerValue = computed(() =>
  props.field === "owner" ? (props.value as InlineEditOwner | null | undefined) : undefined
);
const tagValues = computed(() =>
  props.field === "tags" ? ((props.value as InlineEditTag[] | null | undefined) ?? []) : []
);
const descriptionValue = computed(() =>
  props.field === "description" ? ((props.value as string | null | undefined) ?? "") : ""
);

// ---------- 编辑态草稿 ----------

const draftDescription = ref("");
const draftOwner = ref<InlineEditOwner | null>(null);
const draftOwnerUserId = ref<string>("");
const draftTagFqns = ref<string[]>([]);
const draftTagKeyword = ref("");
const availableTags = ref<Tag[]>([]);
const loadingTags = ref(false);

const filteredTags = computed(() => {
  const keyword = draftTagKeyword.value.trim().toLowerCase();
  if (!keyword) return availableTags.value;
  return availableTags.value.filter((tag) =>
    tag.fullyQualifiedName.toLowerCase().includes(keyword)
  );
});

function startEdit() {
  if (props.field === "description") {
    draftDescription.value = descriptionValue.value;
  } else if (props.field === "owner") {
    draftOwner.value = ownerValue.value ?? null;
    draftOwnerUserId.value = ownerValue.value?.id ?? "";
  } else if (props.field === "tags") {
    draftTagFqns.value = tagValues.value.map((tag) => tag.tagFQN);
    void loadTags();
  }
  editing.value = true;
}

async function loadTags() {
  loadingTags.value = true;
  try {
    availableTags.value = await listTags();
  } catch (error) {
    notifyError(getErrorMessage(error, "标签列表加载失败"));
  } finally {
    loadingTags.value = false;
  }
}

function handleOwnerChange(userIds: string[], users: UserItem[]) {
  const user = users.find((item) => item.id === userIds[0]);
  draftOwnerUserId.value = user?.id ?? userIds[0] ?? "";
  draftOwner.value = user
    ? { id: user.id, type: "user", name: user.nickname || user.username }
    : null;
}

function toggleTag(fqn: string, checked: boolean) {
  if (checked && !draftTagFqns.value.includes(fqn)) {
    draftTagFqns.value = [...draftTagFqns.value, fqn];
  } else if (!checked) {
    draftTagFqns.value = draftTagFqns.value.filter((item) => item !== fqn);
  }
}

function cancelEdit() {
  editing.value = false;
}

async function saveDraft() {
  let value: unknown;
  if (props.field === "description") {
    value = draftDescription.value;
  } else if (props.field === "owner") {
    value = draftOwner.value;
  } else {
    value = draftTagFqns.value.map((tagFQN) => ({ tagFQN }));
  }
  saving.value = true;
  try {
    const entity = await patchEntityByName(props.collection, props.fqn, [
      { op: "add", path: `/${props.field}`, value },
    ]);
    notifySuccess("已保存");
    editing.value = false;
    emit("saved", entity);
  } catch (error) {
    notifyError(getErrorMessage(error, "保存失败"));
  } finally {
    saving.value = false;
  }
}

defineExpose({ saveDraft, startEdit, cancelEdit });
</script>

<template>
  <div class="group/inline flex min-w-0 items-start gap-2" :data-testid="`inline-edit-${field}`">
    <!-- 展示态 -->
    <template v-if="!editing">
      <div class="min-w-0 flex-1 text-sm">
        <template v-if="field === 'description'">
          <p v-if="descriptionValue" class="whitespace-pre-wrap">{{ descriptionValue }}</p>
          <p v-else class="text-muted-foreground">暂无描述</p>
        </template>
        <template v-else-if="field === 'owner'">
          <span v-if="ownerValue">{{ ownerValue.name || ownerValue.id }}</span>
          <span v-else class="text-muted-foreground">未设置</span>
        </template>
        <template v-else>
          <span v-if="!tagValues.length" class="text-muted-foreground">暂无标签</span>
          <span v-else class="flex flex-wrap gap-1">
            <Badge v-for="tag in tagValues" :key="tag.tagFQN" variant="secondary">{{ tag.tagFQN }}</Badge>
          </span>
        </template>
      </div>
      <Button
        v-if="canEdit"
        variant="ghost"
        size="sm"
        class="shrink-0 opacity-0 transition-opacity group-hover/inline:opacity-100"
        :data-testid="`inline-edit-trigger-${field}`"
        @click="startEdit"
      >
        <Pencil class="h-3.5 w-3.5" />
      </Button>
    </template>

    <!-- 编辑态 -->
    <template v-else>
      <div class="min-w-0 flex-1 space-y-2">
        <Textarea
          v-if="field === 'description'"
          v-model="draftDescription"
          class="min-h-20"
          :data-testid="`inline-edit-textarea-${field}`"
        />

        <div v-else-if="field === 'owner'" :data-testid="`inline-edit-owner-${field}`">
          <PeopleSelect
            :model-value="draftOwnerUserId"
            :multiple="false"
            placeholder="选择责任人（本租户用户）"
            @change="handleOwnerChange"
          />
        </div>

        <template v-else>
          <div class="flex items-center gap-2">
            <Input
              v-model="draftTagKeyword"
              class="w-56"
              placeholder="标签检索"
              :data-testid="`inline-edit-tag-search`"
            />
            <span class="text-xs text-muted-foreground">已选 {{ draftTagFqns.length }}</span>
          </div>
          <div class="max-h-48 overflow-auto rounded-lg ring-1 ring-foreground/10">
            <p v-if="loadingTags" class="px-3 py-2 text-xs text-muted-foreground">加载中…</p>
            <template v-else>
              <label
                v-for="tag in filteredTags"
                :key="tag.fullyQualifiedName"
                class="flex cursor-pointer items-center gap-2 px-3 py-1.5 text-sm hover:bg-muted/40"
                :data-testid="`inline-edit-tag-option-${tag.fullyQualifiedName}`"
              >
                <input
                  type="checkbox"
                  class="accent-primary"
                  :checked="draftTagFqns.includes(tag.fullyQualifiedName)"
                  @change="toggleTag(tag.fullyQualifiedName, ($event.target as HTMLInputElement).checked)"
                />
                <span>{{ tag.fullyQualifiedName }}</span>
              </label>
              <p v-if="!filteredTags.length" class="px-3 py-2 text-xs text-muted-foreground">无匹配标签</p>
            </template>
          </div>
        </template>

        <div class="flex items-center gap-2">
          <Button size="sm" :disabled="saving" :data-testid="`inline-edit-save-${field}`" @click="saveDraft">
            保存
          </Button>
          <Button variant="ghost" size="sm" :disabled="saving" :data-testid="`inline-edit-cancel-${field}`" @click="cancelEdit">
            <X class="mr-1 h-3.5 w-3.5" /> 取消
          </Button>
        </div>
      </div>
    </template>
  </div>
</template>
