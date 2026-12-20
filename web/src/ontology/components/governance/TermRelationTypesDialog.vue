<script setup lang="ts">
/**
 * 术语关系类型管理弹窗（C14 D2：注册表面）
 *
 * 列表含 provider 标识（system=系统种子禁删；custom=本租户自定义）与
 * 关系用量；新建自定义类型（code/displayName/描述/逆关系/RDF 谓词/对称
 * 特征）；删除在用类型 409 停留提示。changed 事件回传父页刷新。
 */

import { Trash2 } from "@lucide/vue";
import { ref, watch } from "vue";

import { Badge, Button, Input, Modal, Switch } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  createRelationType,
  deleteRelationType,
  listRelationTypes,
  type RelationTypeItem,
} from "@/ontology/api/governance/relationTypes";

const props = defineProps<{ open: boolean }>();

const emit = defineEmits<{
  (e: "update:open", value: boolean): void;
  (e: "changed"): void;
}>();

const types = ref<RelationTypeItem[]>([]);
const loading = ref(false);
const submitting = ref(false);
const actionError = ref("");

const form = ref({
  code: "",
  displayName: "",
  description: "",
  inverse: "",
  rdfPredicate: "",
  symmetric: false,
});

watch(
  () => props.open,
  (open) => {
    if (!open) return;
    actionError.value = "";
    void loadTypes();
  }
);

async function loadTypes() {
  loading.value = true;
  try {
    types.value = await listRelationTypes();
  } catch (error) {
    notifyError(getErrorMessage(error, "关系类型加载失败"));
  } finally {
    loading.value = false;
  }
}

async function handleCreate() {
  if (!form.value.code.trim() || !form.value.displayName.trim()) {
    actionError.value = "类型代码与展示名为必填";
    return;
  }
  submitting.value = true;
  actionError.value = "";
  try {
    await createRelationType({
      code: form.value.code.trim(),
      displayName: form.value.displayName.trim(),
      description: form.value.description.trim() || undefined,
      inverse: form.value.inverse.trim() || undefined,
      rdfPredicate: form.value.rdfPredicate.trim() || undefined,
      characteristics: { symmetric: form.value.symmetric },
    });
    notifySuccess(`关系类型已创建: ${form.value.code.trim()}`);
    form.value = {
      code: "",
      displayName: "",
      description: "",
      inverse: "",
      rdfPredicate: "",
      symmetric: false,
    };
    await loadTypes();
    emit("changed");
  } catch (error) {
    actionError.value = getErrorMessage(error, "创建失败");
  } finally {
    submitting.value = false;
  }
}

async function handleDelete(item: RelationTypeItem) {
  actionError.value = "";
  try {
    await deleteRelationType(item.code);
    notifySuccess(`关系类型已删除: ${item.code}`);
    await loadTypes();
    emit("changed");
  } catch (error) {
    // 关系在用 409 / 系统类型 400 停留展示
    actionError.value = getErrorMessage(error, "删除失败");
  }
}
</script>

<template>
  <Modal
    :model-value="open"
    title="术语关系类型"
    size="lg"
    @update:model-value="(value) => emit('update:open', value)"
  >
    <div class="space-y-4 py-2">
      <!-- 注册表列表 -->
      <div class="rounded-lg border" data-testid="relation-type-list">
        <div v-if="loading" class="px-4 py-6 text-center text-sm text-muted-foreground">加载中...</div>
        <div v-else class="max-h-56 divide-y overflow-auto">
          <div
            v-for="item in types"
            :key="item.code"
            class="flex items-center justify-between gap-2 px-4 py-2 text-sm"
            :data-testid="`relation-type-row-${item.code}`"
          >
            <span class="min-w-0">
              <span class="truncate">{{ item.displayName }}</span>
              <span class="ml-2 font-mono text-xs text-muted-foreground">{{ item.code }}</span>
              <Badge :variant="item.systemDefined ? 'secondary' : 'outline'" class="ml-2 text-xs">
                {{ item.provider }}
              </Badge>
              <span class="ml-2 text-xs text-muted-foreground">用量 {{ item.usageCount }}</span>
            </span>
            <Button
              variant="ghost"
              size="sm"
              class="shrink-0 text-destructive"
              :disabled="item.systemDefined"
              :data-testid="`relation-type-delete-${item.code}`"
              @click="handleDelete(item)"
            >
              <Trash2 class="mr-1 h-3.5" /> 删除
            </Button>
          </div>
        </div>
      </div>

      <!-- 新建自定义类型 -->
      <div class="space-y-2 rounded-lg border p-3" data-testid="relation-type-form">
        <div class="text-sm font-medium">新建自定义类型</div>
        <div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <div>
            <label class="mb-1 block text-xs font-medium">类型代码 *</label>
            <Input v-model="form.code" placeholder="worksIn" data-testid="relation-type-code" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">展示名 *</label>
            <Input v-model="form.displayName" placeholder="工作于" data-testid="relation-type-display" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">逆关系 code</label>
            <Input v-model="form.inverse" placeholder="hasWorker" data-testid="relation-type-inverse" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">RDF 谓词</label>
            <Input v-model="form.rdfPredicate" placeholder="https://…#worksIn" data-testid="relation-type-rdf" />
          </div>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">描述</label>
          <Input v-model="form.description" placeholder="类型语义说明" data-testid="relation-type-desc" />
        </div>
        <label class="flex items-center gap-2 text-sm" data-testid="relation-type-symmetric">
          <Switch v-model="form.symmetric" /> 对称关系（A→B 蕴含 B→A）
        </label>
        <p v-if="actionError" class="text-sm text-destructive" data-testid="relation-type-error">
          {{ actionError }}
        </p>
        <div class="flex justify-end">
          <Button
            size="sm"
            :disabled="submitting"
            data-testid="relation-type-create-button"
            @click="handleCreate"
          >
            {{ submitting ? "创建中..." : "创建类型" }}
          </Button>
        </div>
      </div>
    </div>
  </Modal>
</template>
