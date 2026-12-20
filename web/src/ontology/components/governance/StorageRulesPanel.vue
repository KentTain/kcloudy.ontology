<script setup lang="ts">
/**
 * 存储规则工作台（T16）：工作区推理规则 CRUD + 试运行/执行。
 * 左列规则卡（语言/状态徽标），右列详情与操作：SPARQL(CONSTRUCT) 规则
 * 可试运行（差集预览）与执行（ACTIVE 门控，增量写回工作区图）；
 * JENARULE/SWRL 仅定义态存储，试运行/执行按钮禁用并提示引擎限制。
 */

import { Pencil, Play, Plus, RefreshCw, ScrollText, Search, Trash2 } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";

import { Badge, Button, Input } from "@/components";
import {
  confirmAction,
  getErrorMessage,
  notifyError,
  notifySuccess,
} from "@/framework/utils/feedback";
import {
  deleteWorkspaceRule,
  dryRunWorkspaceRule,
  executeWorkspaceRule,
  getWorkspaceRule,
  listWorkspaceRules,
  updateWorkspaceRule,
  type WorkspaceRule,
} from "@/ontology/api/governance/workspaceRules";
import RuleFormDialog from "@/ontology/components/governance/RuleFormDialog.vue";
import RuleRunReportDialog from "@/ontology/components/governance/RuleRunReportDialog.vue";
import type { RuleRunReport } from "@/ontology/components/governance/RuleRunReportDialog.vue";

const rules = ref<WorkspaceRule[]>([]);
const search = ref("");
const loading = ref(false);
const selectedId = ref<string | null>(null);
const detail = ref<WorkspaceRule | null>(null);
const detailLoading = ref(false);

const formOpen = ref(false);
const editingRule = ref<WorkspaceRule | null>(null);

const report = ref<RuleRunReport | null>(null);
const reportDialogRef = ref<InstanceType<typeof RuleRunReportDialog>>();
const busy = ref(false);
const actionError = ref("");

const executable = computed(() => detail.value?.language === "SPARQL");
const canExecute = computed(() => executable.value && detail.value?.status === "ACTIVE");

async function load(keepSelection = true) {
  loading.value = true;
  try {
    rules.value = await listWorkspaceRules(search.value.trim() || undefined);
    if (!keepSelection || !rules.value.some((r) => r.id === selectedId.value)) {
      selectedId.value = rules.value[0]?.id ?? null;
    }
    if (selectedId.value) {
      await select(selectedId.value);
    } else {
      detail.value = null;
    }
  } catch (error) {
    notifyError(getErrorMessage(error, "规则列表加载失败"));
  } finally {
    loading.value = false;
  }
}

async function select(id: string) {
  // 切换规则才清结果；执行成功后的列表重载重选同一 id 须保留执行结果展示
  const changed = selectedId.value !== id;
  selectedId.value = id;
  detailLoading.value = true;
  if (changed) {
    report.value = null;
    actionError.value = "";
  }
  try {
    detail.value = await getWorkspaceRule(id);
  } catch (error) {
    notifyError(getErrorMessage(error, "规则详情加载失败"));
  } finally {
    detailLoading.value = false;
  }
}

function openCreate() {
  editingRule.value = null;
  formOpen.value = true;
}

function openEdit() {
  if (!detail.value) return;
  editingRule.value = detail.value;
  formOpen.value = true;
}

async function toggleStatus() {
  const rule = detail.value;
  if (!rule) return;
  const next = rule.status === "ACTIVE" ? "DRAFT" : "ACTIVE";
  busy.value = true;
  actionError.value = "";
  try {
    detail.value = await updateWorkspaceRule(rule.id, {
      name: rule.name,
      language: rule.language,
      content: rule.content ?? "",
      description: rule.description,
      status: next,
      expectedVersion: rule.version,
    });
    notifySuccess(next === "ACTIVE" ? "规则已激活" : "规则已停用");
    await load();
  } catch (error) {
    actionError.value = getErrorMessage(error, "状态切换失败");
  } finally {
    busy.value = false;
  }
}

async function runDryRun() {
  const rule = detail.value;
  if (!rule) return;
  busy.value = true;
  actionError.value = "";
  // 运行失败不保留旧结果；失败也开报告弹窗展示错误（下载禁用）
  report.value = null;
  try {
    const result = await dryRunWorkspaceRule(rule.id);
    report.value = { kind: "dryRun", ruleName: rule.name, result };
  } catch (error) {
    actionError.value = getErrorMessage(error, "试运行失败");
    report.value = { kind: "dryRun", ruleName: rule.name, result: null, error: actionError.value };
  } finally {
    busy.value = false;
  }
  reportDialogRef.value?.openReport(report.value);
}

async function runExecute() {
  const rule = detail.value;
  if (!rule) return;
  const confirmed = await confirmAction({
    title: "执行规则",
    description: `将「${rule.name}」派生的新增三元组写入当前工作区图？建议先试运行确认差集。`,
  });
  if (!confirmed) return;
  busy.value = true;
  actionError.value = "";
  report.value = null;
  try {
    const result = await executeWorkspaceRule(rule.id);
    notifySuccess(`已写入 ${result.appliedTripleCount} 条派生三元组`);
    report.value = { kind: "execute", ruleName: rule.name, result };
    await load();
  } catch (error) {
    actionError.value = getErrorMessage(error, "执行失败");
    report.value = { kind: "execute", ruleName: rule.name, result: null, error: actionError.value };
  } finally {
    busy.value = false;
  }
  reportDialogRef.value?.openReport(report.value);
}

async function remove() {
  const rule = detail.value;
  if (!rule) return;
  const confirmed = await confirmAction({
    title: "删除规则",
    description: `确定删除规则「${rule.name}」？已写入的派生三元组不受影响。`,
  });
  if (!confirmed) return;
  busy.value = true;
  try {
    await deleteWorkspaceRule(rule.id);
    notifySuccess(`规则已删除: ${rule.name}`);
    selectedId.value = null;
    detail.value = null;
    await load(false);
  } catch (error) {
    actionError.value = getErrorMessage(error, "删除失败");
  } finally {
    busy.value = false;
  }
}

onMounted(() => void load(false));
</script>

<template>
  <div class="space-y-4">
    <!-- 工具条 -->
    <div class="flex flex-wrap items-center gap-3" data-testid="storage-toolbar">
      <div class="w-72">
        <Input
          :model-value="search"
          placeholder="按名称搜索规则"
          data-testid="storage-search"
          @update:model-value="(value) => (search = String(value))"
          @keydown.enter="load(false)"
        />
      </div>
      <Button size="sm" variant="outline" data-testid="storage-search-submit" @click="load(false)">
        <Search class="mr-1 h-4 w-4" /> 搜索
      </Button>
      <Button size="sm" data-testid="storage-create" @click="openCreate">
        <Plus class="mr-1 h-4 w-4" /> 新建规则
      </Button>
    </div>

    <div class="flex min-h-0 gap-4">
      <!-- 左：规则卡片 -->
      <div class="w-72 shrink-0 space-y-2 overflow-y-auto" data-testid="storage-rule-list">
        <p v-if="loading" class="text-sm text-muted-foreground">加载规则中...</p>
        <p v-else-if="!rules.length" class="text-sm text-muted-foreground" data-testid="storage-empty">
          暂无推理规则——点击「新建规则」创建。
        </p>
        <button
          v-for="rule in rules"
          :key="rule.id"
          type="button"
          class="w-full rounded-lg border p-3 text-left transition-colors"
          :class="selectedId === rule.id ? 'border-primary bg-accent' : 'hover:bg-accent/50'"
          :data-testid="`storage-rule-card-${rule.id}`"
          @click="select(rule.id)"
        >
          <div class="flex items-center justify-between gap-2">
            <span class="truncate text-sm font-medium" :data-testid="`storage-rule-name-${rule.id}`">
              {{ rule.name }}
            </span>
            <Badge :variant="rule.status === 'ACTIVE' ? 'default' : 'secondary'">
              {{ rule.status === "ACTIVE" ? "激活" : "草稿" }}
            </Badge>
          </div>
          <p class="mt-1 text-xs text-muted-foreground">
            {{ rule.language }} · v{{ rule.version }}
          </p>
        </button>
      </div>

      <!-- 右：详情与操作 -->
      <div class="flex min-w-0 flex-1 flex-col gap-4 overflow-y-auto">
        <p v-if="detailLoading" class="text-sm text-muted-foreground">加载详情中...</p>
        <template v-else-if="detail">
          <div class="rounded-lg border p-4" data-testid="storage-detail">
            <div class="flex flex-wrap items-center gap-2">
              <ScrollText class="h-4 w-4 text-muted-foreground" />
              <p class="text-sm font-medium">{{ detail.name }}</p>
              <Badge variant="outline">{{ detail.language }}</Badge>
              <Badge :variant="detail.status === 'ACTIVE' ? 'default' : 'secondary'">
                {{ detail.status === "ACTIVE" ? "激活" : "草稿" }}
              </Badge>
              <span class="text-xs text-muted-foreground">v{{ detail.version }}</span>
              <span v-if="detail.updatedAt" class="text-xs text-muted-foreground">
                {{ detail.updatedAt }}
              </span>
            </div>
            <p v-if="detail.description" class="mt-2 text-sm text-muted-foreground">
              {{ detail.description }}
            </p>
            <pre
              class="mt-3 max-h-48 overflow-auto rounded-md bg-muted p-3 font-mono text-xs"
              data-testid="storage-content"
              >{{ detail.content }}</pre
            >

            <div class="mt-3 flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" :disabled="busy" data-testid="storage-edit" @click="openEdit">
                <Pencil class="mr-1 h-4 w-4" /> 编辑
              </Button>
              <Button
                size="sm"
                variant="outline"
                :disabled="busy"
                data-testid="storage-toggle-status"
                @click="toggleStatus"
              >
                <RefreshCw class="mr-1 h-4 w-4" />
                {{ detail.status === "ACTIVE" ? "停用" : "激活" }}
              </Button>
              <Button
                size="sm"
                variant="outline"
                :disabled="busy || !executable"
                :title="executable ? '' : 'JENARULE/SWRL 需 Jena 进程内规则引擎，仅支持定义存储'"
                data-testid="storage-dryrun"
                @click="runDryRun"
              >
                <Play class="mr-1 h-4 w-4" /> 试运行
              </Button>
              <Button
                size="sm"
                :disabled="busy || !canExecute"
                :title="canExecute ? '' : '执行须为 ACTIVE 状态的 SPARQL 规则'"
                data-testid="storage-execute"
                @click="runExecute"
              >
                <Play class="mr-1 h-4 w-4" /> 执行写入
              </Button>
              <Button
                size="sm"
                variant="ghost"
                class="text-destructive"
                :disabled="busy"
                data-testid="storage-delete"
                @click="remove"
              >
                <Trash2 class="mr-1 h-4 w-4" /> 删除
              </Button>
            </div>
            <p v-if="actionError" class="mt-2 text-sm text-destructive" data-testid="storage-error">
              {{ actionError }}
            </p>
          </div>

        </template>
        <p v-else class="text-sm text-muted-foreground">选择左侧规则查看详情与操作。</p>
      </div>
    </div>

    <RuleFormDialog v-model:open="formOpen" :rule="editingRule" @changed="load()" />
    <RuleRunReportDialog ref="reportDialogRef" />
  </div>
</template>
