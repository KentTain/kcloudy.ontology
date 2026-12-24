<script setup lang="ts">
/**
 * 通知模板页（三期 6.2）：模板列表 + 编辑（校验/渲染预览）+ 重置默认。
 */

import { Plus, Save } from "@lucide/vue";
import type { ColumnDef } from "@/components";
import { h, onMounted, ref } from "vue";

import {
  Badge,
  Button,
  DataTable,
  Input,
  Modal,
  RowActions,
  Textarea,
  useDataTable,
} from "@/components";
import type { RowAction } from "@/components";
import { getErrorMessage, notifyError, notifySuccess } from "@/framework/utils/feedback";
import {
  createNotificationTemplate,
  listNotificationTemplates,
  type NotificationTemplate,
  renderTemplate,
  resetNotificationTemplate,
  updateNotificationTemplate,
} from "@/ontology/api/catalog/subdomains";

const templates = ref<NotificationTemplate[]>([]);

async function loadTemplates() {
  try {
    templates.value = await listNotificationTemplates();
    templateTable.refresh(true);
  } catch (error) {
    notifyError(getErrorMessage(error, "模板加载失败"));
  }
}

onMounted(loadTemplates);

const columns: ColumnDef<NotificationTemplate>[] = [
  {
    accessorKey: "name",
    header: "模板",
    size: 280,
    cell: ({ row }) =>
      h("div", { class: "flex flex-col" }, [
        h("span", { class: "font-medium" }, row.original.displayName || row.original.name),
        h(
          "span",
          { class: "text-muted-foreground font-mono text-xs" },
          row.original.fullyQualifiedName
        ),
      ]),
  },
  {
    accessorKey: "isDefault",
    header: "内置",
    size: 80,
    cell: ({ row }) =>
      row.original.isDefault
        ? h(Badge, { variant: "secondary" }, () => "默认")
        : h("span", { class: "text-muted-foreground" }, "-"),
  },
  {
    accessorKey: "templateBody",
    header: "正文",
    size: 300,
    cell: ({ row }) =>
      h(
        "span",
        { class: "block max-w-[300px] truncate text-muted-foreground" },
        row.original.templateBody || "-"
      ),
  },
  {
    id: "actions",
    header: "操作",
    size: 140,
    cell: ({ row }) =>
      h(RowActions, {
        actions: [
          { key: "edit", label: "编辑", onClick: () => openEditor(row.original) },
          { key: "reset", label: "重置", onClick: () => handleReset(row.original) },
        ],
      }),
  },
];

const templateTable = useDataTable<NotificationTemplate>({
  columns,
  initialState: { columnPinning: { start: [], end: ["actions"] } },
  remoteFetchFn: async ({ page, page_size }) => {
    const start = (page - 1) * page_size;
    return {
      data: templates.value.slice(start, start + page_size),
      total: templates.value.length,
    };
  },
});

// ========== 编辑器 ==========

const editorOpen = ref(false);
const saving = ref(false);
const formError = ref("");
const editingId = ref<string | null>(null);
const form = ref({ name: "", displayName: "", templateBody: "" });
const rendered = ref("");

/** 编辑态样例上下文（与后端 DEFAULT_SAMPLE_EVENT 同构） */
const SAMPLE_EVENT = {
  eventType: "entityUpdated",
  entityType: "table",
  entityFQN: "pg.crm.public.orders",
  userName: "admin",
  version: "0.2",
};

/** Jinja 占位符示例（模板内联会被 Vue 插值解析截断） */
const SYNTAX_HINT = "{{ entityFQN }}";

function openEditor(template?: NotificationTemplate) {
  formError.value = "";
  rendered.value = "";
  if (template) {
    editingId.value = template.id;
    form.value = {
      name: template.name,
      displayName: template.displayName || "",
      templateBody: template.templateBody || "",
    };
  } else {
    editingId.value = null;
    form.value = { name: "", displayName: "", templateBody: "" };
  }
  editorOpen.value = true;
}

async function handlePreview() {
  rendered.value = "";
  try {
    const response = await renderTemplate(form.value.templateBody, SAMPLE_EVENT);
    rendered.value = response.data?.rendered ?? "";
  } catch (error) {
    notifyError(getErrorMessage(error, "渲染失败（模板语法或变量错误）"));
  }
}

async function handleSave() {
  const name = form.value.name.trim();
  if (!editingId.value && !name) {
    formError.value = "模板名称为必填";
    return;
  }
  if (!form.value.templateBody.trim()) {
    formError.value = "模板正文为必填";
    return;
  }
  saving.value = true;
  try {
    if (editingId.value) {
      await updateNotificationTemplate(editingId.value, {
        templateBody: form.value.templateBody,
      });
      notifySuccess("模板已更新");
    } else {
      await createNotificationTemplate({
        name,
        displayName: form.value.displayName.trim() || undefined,
        templateBody: form.value.templateBody,
      });
      notifySuccess(`模板已创建: ${name}`);
    }
    editorOpen.value = false;
    await loadTemplates();
  } catch (error) {
    formError.value = getErrorMessage(error, "保存失败");
  } finally {
    saving.value = false;
  }
}

async function handleReset(template: NotificationTemplate) {
  try {
    await resetNotificationTemplate(template.id);
    notifySuccess(`已恢复默认: ${template.name}`);
    await loadTemplates();
  } catch (error) {
    notifyError(getErrorMessage(error, "重置失败"));
  }
}
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-4 p-4">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h2 class="text-xl font-semibold" data-testid="page-title">通知模板</h2>
        <p class="mt-1 text-sm text-muted-foreground">
          Jinja2 沙箱模板（变量穿越被拒绝），渲染上下文为变更事件字段。
        </p>
      </div>
      <Button variant="outline" data-testid="create-template-button" @click="openEditor()">
        <Plus class="mr-1 h-4 w-4" /> 新建模板
      </Button>
    </div>

    <div class="ring-foreground/10 bg-card rounded-xl text-sm ring-1 shadow-sm flex min-h-0 flex-1 flex-col overflow-hidden">
      <div class="flex min-h-0 flex-1 flex-col px-5 pt-4">
        <DataTable :data-table="templateTable" :fixed-layout="true" />
      </div>
    </div>

    <Modal v-model="editorOpen" :title="editingId ? '编辑模板' : '新建模板'" size="lg">
      <div class="space-y-3 py-2">
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="mb-1 block text-xs font-medium">名称 {{ editingId ? "" : "*" }}</label>
            <Input v-model="form.name" :disabled="!!editingId" placeholder="如 entity_change_notice" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-medium">显示名</label>
            <Input v-model="form.displayName" placeholder="如 实体变更通知" />
          </div>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium">模板正文 *（Jinja2，如 {{ SYNTAX_HINT }}）</label>
          <Textarea
            v-model="form.templateBody"
            rows="5"
            placeholder='[{{ eventType }}] {{ entityType }} "{{ entityFQN }}" 已被更新（版本 {{ version }}）。'
          />
        </div>
        <div v-if="rendered" class="rounded-md border bg-muted/40 p-3 text-sm" data-testid="render-preview">
          <div class="mb-1 text-xs text-muted-foreground">渲染预览</div>
          {{ rendered }}
        </div>
        <p v-if="formError" class="text-xs text-destructive">{{ formError }}</p>
      </div>
      <template #footer>
        <Button variant="outline" @click="editorOpen = false">取消</Button>
        <Button variant="outline" :disabled="!form.templateBody" data-testid="preview-button" @click="handlePreview">
          渲染预览
        </Button>
        <Button :disabled="saving" data-testid="save-template-button" @click="handleSave">
          <Save class="mr-1 h-4 w-4" /> 保存
        </Button>
      </template>
    </Modal>
  </div>
</template>
