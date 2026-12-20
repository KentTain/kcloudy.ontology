<script lang="ts" setup>
import {
  AlertTriangleIcon,
  BookOpenIcon,
  ChevronDownIcon,
  Code2Icon,
  DatabaseIcon,
  DownloadIcon,
  Edit3Icon,
  ExternalLinkIcon,
  FileCheck2Icon,
  FileTextIcon,
  FlagIcon,
  GaugeIcon,
  KeyRoundIcon,
  Loader2Icon,
  MoreHorizontalIcon,
  PlayCircleIcon,
  PlusIcon,
  ShieldCheckIcon,
  SparklesIcon,
  Trash2Icon,
  UploadIcon,
  UserIcon,
} from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { stringify as stringifyYaml } from "yaml";
import { CodeMirrorEditor } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  type DataContractColumn,
  type DataContractEntity,
  type DataContractQualityRule,
  metadataClient,
  type TableColumn,
} from "@/ontology/api/om";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import {
  entityReferencesText,
  formatDateTime,
  stripHtml,
} from "../../database-service/database-details/database-detail-types";
import EntityContractCreateDialog from "./EntityContractCreateDialog.vue";
import EntityContractImportDialog from "./EntityContractImportDialog.vue";

const props = defineProps<{
  canEdit: boolean;
  columns?: TableColumn[];
  entityFqn?: string;
  entityId?: string;
  entityName?: string;
  entityType: "database" | string;
}>();

type AddContractAction = "create" | "import-openmetadata" | "import-odcs";
type ContractViewMode = "ui" | "yaml";
type ContractActionLoading = "run" | "export" | "export-odcs" | "";

const messageBox = useMessageBox();
const loading = ref(false);
const error = ref("");
const contract = ref<DataContractEntity>();
const createDialogOpen = ref(false);
const editDialogOpen = ref(false);
const importOmDialogOpen = ref(false);
const importOdcsDialogOpen = ref(false);
const viewMode = ref<ContractViewMode>("ui");
const actionLoading = ref<ContractActionLoading>("");

const title = computed(() => contract.value?.displayName || contract.value?.name || "数据契约");
const statusText = computed(
  () => contract.value?.entityStatus || contract.value?.status || "Approved"
);
const ownersText = computed(() => entityReferencesText(contract.value?.owners));
const termsContent = computed(() => termsOfUseText(contract.value?.termsOfUse));
const schemaRows = computed(() => flattenColumns(contract.value?.schema ?? []));
const policies = computed(() => contract.value?.security?.policies ?? []);
const semantics = computed(() => contract.value?.semantics ?? []);
const qualityRules = computed(
  () => contract.value?.odcsQualityRules ?? ([] as DataContractQualityRule[])
);
const slaItems = computed(() => contractSlaItems(contract.value));
const contractYaml = computed(() =>
  contract.value ? stringifyYaml(contractExportPayload(contract.value)) : ""
);
const hasUiContent = computed(
  () =>
    Boolean(stripHtml(contract.value?.description)) ||
    Boolean(termsContent.value) ||
    slaItems.value.length > 0 ||
    schemaRows.value.length > 0 ||
    policies.value.length > 0 ||
    semantics.value.length > 0 ||
    qualityRules.value.length > 0
);

watch(
  () => props.entityFqn,
  () => {
    void loadContract();
  },
  { immediate: true }
);

async function loadContract() {
  if (!props.entityFqn) {
    contract.value = undefined;
    error.value = "";
    return;
  }

  loading.value = true;
  error.value = "";
  try {
    // 后端 GET /dataContracts/entity 仅收 entityFQN（OM 2.x 形态），按
    // FQN 查列表取首条（单实体视图；历史入参 entityId/entityType 会 400）
    const contracts = await metadataClient.api.database.listContractsByEntity(props.entityFqn);
    contract.value = contracts[0];
    viewMode.value = "ui";
  } catch (err) {
    contract.value = undefined;
    error.value = err instanceof Error ? err.message : "";
  } finally {
    loading.value = false;
  }
}

function handleAddContract(action: AddContractAction) {
  if (!props.canEdit) {
    toast.error("当前用户没有创建数据契约的权限");
    return;
  }

  if (!props.entityId) {
    toast.error("缺少实体 ID，无法添加数据契约");
    return;
  }

  if (action === "create") {
    createDialogOpen.value = true;
    return;
  }

  if (action === "import-openmetadata") {
    importOmDialogOpen.value = true;
    return;
  }

  importOdcsDialogOpen.value = true;
}

function handleEdit() {
  if (!props.canEdit) {
    return;
  }
  if (contract.value?.inherited) {
    createDialogOpen.value = true;
    return;
  }
  editDialogOpen.value = true;
}

async function handleRunNow() {
  if (!contract.value || actionLoading.value) {
    return;
  }

  actionLoading.value = "run";
  try {
    if (contract.value.inherited && contract.value.entity?.id && contract.value.entity?.type) {
      await metadataClient.api.database.validateContractByEntityId(
        contract.value.entity.id,
        contract.value.entity.type
      );
    } else if (contract.value.id) {
      await metadataClient.api.database.validateContractById(contract.value.id);
    }
    toast.success("数据契约校验已触发");
    await loadContract();
  } catch (err) {
    toast.error(err instanceof Error ? err.message : "数据契约校验触发失败");
  } finally {
    actionLoading.value = "";
  }
}

function handleExportContract() {
  if (!contract.value || actionLoading.value) {
    return;
  }
  actionLoading.value = "export";
  try {
    downloadFile(
      `${contract.value.name || "data-contract"}.yaml`,
      contractYaml.value,
      "application/yaml"
    );
    toast.success("数据契约已导出");
  } catch (err) {
    toast.error(err instanceof Error ? err.message : "数据契约导出失败");
  } finally {
    actionLoading.value = "";
  }
}

async function handleExportOdcsContract() {
  if (!contract.value?.id || actionLoading.value) {
    return;
  }

  actionLoading.value = "export-odcs";
  try {
    const yamlContent = await metadataClient.api.database.exportContractToOdcsYaml(
      contract.value.id
    );
    downloadFile(
      `${contract.value.name || "data-contract"}.odcs.yaml`,
      yamlContent,
      "application/yaml"
    );
    toast.success("ODCS 数据契约已导出");
  } catch (err) {
    toast.error(err instanceof Error ? err.message : "ODCS 数据契约导出失败");
  } finally {
    actionLoading.value = "";
  }
}

async function handleContractSaved() {
  await loadContract();
}

function confirmDelete() {
  if (!contract.value?.id || !props.canEdit || contract.value.inherited) {
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm" || !contract.value?.id) {
        done();
        return;
      }
      metadataClient.api.database
        .deleteContractById(contract.value.id)
        .then(async () => {
          toast.success("数据契约已删除");
          await loadContract();
        })
        .catch((err) => toast.error(err instanceof Error ? err.message : "数据契约删除失败"))
        .finally(() => done());
    },
    content: `确定删除 ${title.value} 吗？数据契约将硬删除，删除后不可恢复。`,
    title: "删除数据契约",
    type: "warning",
  });
}

function termsOfUseText(value: DataContractEntity["termsOfUse"]) {
  if (!value) {
    return "";
  }
  return typeof value === "string" ? value : (value.content ?? "");
}

function flattenColumns(
  columns: DataContractColumn[],
  depth = 0
): Array<{ column: DataContractColumn; depth: number }> {
  return columns.flatMap((column) => [
    { column, depth },
    ...flattenColumns(column.children ?? [], depth + 1),
  ]);
}

function contractSlaItems(value?: DataContractEntity) {
  const sla = value?.sla;
  if (!sla) {
    return [];
  }

  return [
    {
      label: "刷新频率",
      value:
        sla.refreshFrequency?.interval || sla.refreshFrequency?.unit
          ? `${sla.refreshFrequency?.interval ?? "-"} ${sla.refreshFrequency?.unit ?? ""}`.trim()
          : "",
    },
    {
      label: "最大延迟",
      value:
        sla.maxLatency?.value || sla.maxLatency?.unit
          ? `${sla.maxLatency?.value ?? "-"} ${sla.maxLatency?.unit ?? ""}`.trim()
          : "",
    },
    {
      label: "保留周期",
      value:
        sla.retention?.period || sla.retention?.unit
          ? `${sla.retention?.period ?? "-"} ${sla.retention?.unit ?? ""}`.trim()
          : "",
    },
    { label: "可用时间", value: sla.availabilityTime ?? "" },
    { label: "时区", value: sla.timezone ?? "" },
    { label: "关联字段", value: sla.columnName ?? "" },
  ].filter((item) => item.value);
}

function contractExportPayload(value: DataContractEntity) {
  const {
    changeDescription,
    createdAt,
    createdBy,
    deleted,
    fullyQualifiedName,
    href,
    id,
    incrementalChangeDescription,
    inherited,
    latestResult,
    testSuite,
    updatedAt,
    updatedBy,
    version,
    ...payload
  } = value;

  if (
    payload.termsOfUse &&
    typeof payload.termsOfUse === "object" &&
    "content" in payload.termsOfUse
  ) {
    payload.termsOfUse = payload.termsOfUse.content;
  }

  return payload;
}

function downloadFile(fileName: string, content: string, type: string) {
  const element = document.createElement("a");
  const file = new Blob([content], { type });
  element.href = URL.createObjectURL(file);
  element.download = fileName;
  document.body.appendChild(element);
  element.click();
  URL.revokeObjectURL(element.href);
  document.body.removeChild(element);
}

function statusBadgeVariant(status?: string) {
  const normalized = status?.toLowerCase();
  if (normalized === "rejected" || normalized === "failed") {
    return "destructive";
  }
  if (normalized === "draft" || normalized === "unprocessed") {
    return "outline";
  }
  if (normalized === "archived" || normalized === "deprecated") {
    return "secondary";
  }
  return "outline";
}

function statusBadgeClass(status?: string) {
  const normalized = status?.toLowerCase();
  if (normalized === "approved" || normalized === "passed") {
    return "border-transparent bg-emerald-600 text-white";
  }
  if (normalized === "in review" || normalized === "running") {
    return "border-transparent bg-blue-600 text-white";
  }
  return "";
}

function userInitials(value?: string) {
  return (value || "S").trim().slice(0, 1).toUpperCase();
}
</script>

<template>
  <section class="pb-4">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
      <div class="min-w-0 px-1">
        <h3 class="text-sm font-semibold">数据契约</h3>
        <p class="truncate text-sm text-muted-foreground">当前数据库实体的数据契约</p>
      </div>
      <Button size="sm" type="button" variant="outline" :disabled="loading || !entityFqn" @click="loadContract">
        <Loader2Icon class="size-4 animate-spin" v-if="loading" />
        <span v-else>刷新</span>
      </Button>
    </div>

    <div class="flex min-h-60 items-center justify-center" v-if="loading">
      <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
    </div>

    <div class="overflow-hidden rounded-md border bg-background" v-else-if="contract">
      <div class="flex flex-col gap-5 border-b px-5 py-5 lg:flex-row lg:items-start">
        <div class="min-w-0 flex-1 space-y-4">
          <div class="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
            <div class="min-w-0 space-y-2">
              <div class="flex min-w-0 flex-wrap items-center gap-2">
                <h2 class="truncate text-xl font-semibold tracking-normal text-foreground" :title="title">{{ title }}</h2>
                <Badge class="h-6 rounded-lg px-2 leading-5" variant="secondary" v-if="contract.inherited">继承</Badge>
              </div>
              <p class="break-all text-xs text-muted-foreground" v-if="contract.fullyQualifiedName || contract.id">
                {{ contract.fullyQualifiedName || contract.id }}
              </p>
            </div>

            <div class="flex shrink-0 items-center gap-2">
              <div class="flex gap-2">
                <Button title="查看契约内容" type="button" :variant="viewMode === 'ui' ? 'default' : 'outline'" @click="viewMode = 'ui'">
                  <BookOpenIcon class="size-4" />
                  内容
                </Button>
                <Button title="预览代码" type="button" :variant="viewMode === 'yaml' ? 'default' : 'outline'" @click="viewMode = 'yaml'">
                  <Code2Icon class="size-4" />
                  代码
                </Button>
              </div>

              <DropdownMenu>
                <DropdownMenuTrigger as-child>
                  <Button title="更多操作" type="button" variant="outline">
                    更多
                    <MoreHorizontalIcon class="size-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" class="w-42">
                  <DropdownMenuItem v-if="canEdit" @click="handleEdit">
                    <Edit3Icon class="mr-2 size-4" />
                    编辑
                  </DropdownMenuItem>
                  <DropdownMenuItem v-if="canEdit" :disabled="actionLoading === 'run'" @click="handleRunNow">
                    <Loader2Icon class="mr-2 size-4 animate-spin" v-if="actionLoading === 'run'" />
                    <PlayCircleIcon class="mr-2 size-4" v-else />
                    立即运行
                  </DropdownMenuItem>
                  <DropdownMenuItem v-if="canEdit" @click="handleAddContract('import-openmetadata')">
                    <UploadIcon class="mr-2 size-4" />
                    导入
                  </DropdownMenuItem>
                  <DropdownMenuItem v-if="canEdit" @click="handleAddContract('import-odcs')">
                    <UploadIcon class="mr-2 size-4" />
                    从 ODCS 导入
                  </DropdownMenuItem>
                  <DropdownMenuItem :disabled="actionLoading === 'export'" @click="handleExportContract">
                    <Loader2Icon class="mr-2 size-4 animate-spin" v-if="actionLoading === 'export'" />
                    <DownloadIcon class="mr-2 size-4" v-else />
                    导出
                  </DropdownMenuItem>
                  <DropdownMenuItem :disabled="actionLoading === 'export-odcs'" @click="handleExportOdcsContract">
                    <Loader2Icon class="mr-2 size-4 animate-spin" v-if="actionLoading === 'export-odcs'" />
                    <DownloadIcon class="mr-2 size-4" v-else />
                    导出为 ODCS
                  </DropdownMenuItem>
                  <DropdownMenuSeparator v-if="canEdit" />
                  <DropdownMenuItem
                    variant="destructive"
                    v-if="canEdit"
                    :disabled="contract.inherited"
                    :title="contract.inherited ? '继承契约不能直接删除' : undefined"
                    @click="confirmDelete">
                    <Trash2Icon class="mr-2 size-4" />
                    删除
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
            <div class="flex items-center gap-2" v-if="contract.createdBy">
              <span class="text-muted-foreground">创建者：</span>
              <span
                class="inline-flex size-7 items-center justify-center rounded-full border border-amber-300 bg-amber-50 text-xs font-semibold text-amber-700">
                {{ userInitials(contract.createdBy) }}
              </span>
              <span class="font-semibold">{{ contract.createdBy }}</span>
            </div>
            <div class="flex items-center gap-2" v-if="contract.createdAt">
              <span class="text-muted-foreground">创建于：</span>
              <span class="font-semibold">{{ formatDateTime(contract.createdAt) }}</span>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-muted-foreground">版本：</span>
              <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline">{{ contract.version ?? "-" }}</Badge>
            </div>
            <div class="flex items-center gap-2">
              <span class="text-muted-foreground">状态：</span>
              <Badge class="h-6 rounded-lg px-2 leading-5" :class="statusBadgeClass(statusText)" :variant="statusBadgeVariant(statusText)">
                <FlagIcon class="size-3.5" />
                {{ statusText }}
              </Badge>
            </div>
            <div class="flex min-w-0 items-center gap-2">
              <span class="text-muted-foreground">所有者：</span>
              <span class="truncate font-semibold" :title="ownersText">{{ ownersText || "没有所有者" }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="p-4" v-if="viewMode === 'yaml'">
        <CodeMirrorEditor height="auto" language="yaml" mode="readonly" :line-wrapping="true" :model-value="contractYaml" :show-copy="true" />
      </div>

      <div class="space-y-6 p-5" v-else>
        <div class="rounded-md border border-dashed px-4 py-10 text-center text-sm text-muted-foreground" v-if="!hasUiContent">
          当前契约没有可展示的详细内容，可通过编辑或导入补充 Schema、SLA、语义、质量和安全约束。
        </div>

        <section class="space-y-3" v-if="stripHtml(contract.description)">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <FileTextIcon class="size-4 text-muted-foreground" />
              描述
            </div>
          </div>
          <p class="whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{{ stripHtml(contract.description) }}</p>
        </section>

        <section class="space-y-3" v-if="termsContent">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <FileTextIcon class="size-4 text-muted-foreground" />
              服务条款
            </div>
          </div>
          <p class="whitespace-pre-wrap text-sm leading-6 text-muted-foreground">{{ stripHtml(termsContent) }}</p>
        </section>

        <section class="space-y-3" v-if="slaItems.length">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <GaugeIcon class="size-4 text-muted-foreground" />
              SLA
            </div>
          </div>
          <div class="grid gap-3 md:grid-cols-3">
            <div class="rounded-md border bg-muted/30 p-3" v-for="item in slaItems" :key="item.label">
              <p class="text-xs text-muted-foreground">{{ item.label }}</p>
              <p class="mt-1 break-all text-sm font-medium">{{ item.value }}</p>
            </div>
          </div>
        </section>

        <section class="space-y-3" v-if="schemaRows.length">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <DatabaseIcon class="size-4 text-muted-foreground" />
              数据模式
            </div>
          </div>
          <div class="overflow-hidden rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>名称</TableHead>
                  <TableHead>类型</TableHead>
                  <TableHead>约束类型</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <TableRow v-for="row in schemaRows" :key="row.column.fullyQualifiedName || row.column.name">
                  <TableCell class="font-medium">
                    <span :style="{ paddingLeft: `${row.depth * 14}px` }">{{ row.column.displayName || row.column.name }}</span>
                  </TableCell>
                  <TableCell>{{ row.column.dataTypeDisplay || row.column.dataType || "-" }}</TableCell>
                  <TableCell>{{ row.column.constraint || "-" }}</TableCell>
                </TableRow>
              </TableBody>
            </Table>
          </div>
        </section>

        <section class="space-y-3" v-if="policies.length">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <ShieldCheckIcon class="size-4 text-muted-foreground" />
              安全
            </div>
          </div>
          <div class="grid gap-3">
            <div class="rounded-md border p-3" v-for="(policy, index) in policies" :key="`${policy.accessPolicy}-${index}`">
              <div class="flex items-center gap-2 text-sm font-medium">
                <KeyRoundIcon class="size-4 text-muted-foreground" />
                {{ policy.accessPolicy || `策略 ${index + 1}` }}
              </div>
              <div class="mt-2 flex flex-wrap gap-2" v-if="policy.identities?.length">
                <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline" v-for="identity in policy.identities" :key="identity">
                  <UserIcon class="size-3.5" />
                  {{ identity }}
                </Badge>
              </div>
            </div>
          </div>
        </section>

        <section class="space-y-3" v-if="semantics.length">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <SparklesIcon class="size-4 text-muted-foreground" />
              语义
            </div>
          </div>
          <div class="grid gap-3 md:grid-cols-2">
            <div class="rounded-md border p-3" v-for="(rule, index) in semantics" :key="`${rule.name}-${index}`">
              <div class="flex items-center justify-between gap-2">
                <p class="truncate text-sm font-medium">{{ rule.name || `语义规则 ${index + 1}` }}</p>
                <Badge class="h-6 rounded-lg px-2 leading-5" :variant="rule.enabled === false ? 'secondary' : 'default'">
                  {{ rule.enabled === false ? "禁用" : "启用" }}
                </Badge>
              </div>
              <p class="mt-2 text-sm text-muted-foreground" v-if="rule.description">{{ stripHtml(rule.description) }}</p>
              <pre class="mt-3 max-h-36 overflow-auto rounded-md bg-muted p-3 text-xs" v-if="rule.rule">{{ rule.rule }}</pre>
            </div>
          </div>
        </section>

        <section class="space-y-3" v-if="qualityRules.length">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <FileCheck2Icon class="size-4 text-muted-foreground" />
              质控
            </div>
          </div>
          <div class="overflow-hidden rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>规则</TableHead>
                  <TableHead>字段</TableHead>
                  <TableHead>类型</TableHead>
                  <TableHead>调度</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <TableRow v-for="(rule, index) in qualityRules" :key="`${rule.id ?? rule.name}-${index}`">
                  <TableCell>
                    <div class="flex items-center gap-2 font-medium">
                      {{ rule.name || rule.rule || rule.id || `质量规则 ${index + 1}` }}
                      <span class="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground" v-if="rule.id">{{ rule.id }}</span>
                    </div>
                    <div class="mt-1 max-w-md truncate text-xs text-muted-foreground" v-if="rule.query" :title="rule.query">{{ rule.query }}</div>
                    <div class="mt-1 max-w-md truncate font-mono text-xs text-muted-foreground" v-if="rule.arguments && Object.keys(rule.arguments).length" :title="JSON.stringify(rule.arguments)">
                      arguments: {{ JSON.stringify(rule.arguments) }}
                    </div>
                  </TableCell>
                  <TableCell>{{ rule.column || "-" }}</TableCell>
                  <TableCell>{{ rule.type || rule.dimension || "-" }}</TableCell>
                  <TableCell>{{ rule.schedule || rule.scheduler || "-" }}</TableCell>
                </TableRow>
              </TableBody>
            </Table>
          </div>
        </section>

        <section class="space-y-3" v-if="contract.sourceUrl || contract.effectiveFrom || contract.effectiveUntil">
          <div class="flex items-center gap-3">
            <div class="flex items-center gap-2 text-sm font-semibold">
              <ExternalLinkIcon class="size-4 text-muted-foreground" />
              契约信息
            </div>
          </div>
          <div class="grid gap-3 md:grid-cols-3">
            <div class="rounded-md border bg-muted/30 p-3" v-if="contract.effectiveFrom">
              <p class="text-xs text-muted-foreground">生效开始</p>
              <p class="mt-1 text-sm font-medium">{{ contract.effectiveFrom }}</p>
            </div>
            <div class="rounded-md border bg-muted/30 p-3" v-if="contract.effectiveUntil">
              <p class="text-xs text-muted-foreground">生效结束</p>
              <p class="mt-1 text-sm font-medium">{{ contract.effectiveUntil }}</p>
            </div>
            <div class="rounded-md border bg-muted/30 p-3" v-if="contract.sourceUrl">
              <p class="text-xs text-muted-foreground">来源 URL</p>
              <a class="mt-1 block truncate text-sm font-medium text-primary hover:underline" rel="noreferrer" target="_blank" :href="contract.sourceUrl">
                {{ contract.sourceUrl }}
              </a>
            </div>
          </div>
        </section>
      </div>
    </div>

    <div class="flex min-h-60 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else>
      <div class="grid max-w-md justify-items-center gap-3">
        <div class="flex size-11 items-center justify-center rounded-md bg-muted text-muted-foreground">
          <AlertTriangleIcon class="size-5" />
        </div>
        <div class="grid gap-1">
          <h3 class="text-sm font-semibold">暂无数据契约</h3>
          <p class="text-sm text-muted-foreground">
            {{ "基于您为此实体获得的所有元数据创建契约" }}
          </p>
        </div>
        <DropdownMenu v-if="canEdit">
          <DropdownMenuTrigger as-child>
            <Button type="button" :disabled="!entityId">
              <PlusIcon class="size-4" />
              添加契约
              <ChevronDownIcon class="size-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="center" class="w-48">
            <DropdownMenuItem @click="handleAddContract('create')">
              <PlusIcon class="mr-2 size-4" />
              通过 UI 创建契约
            </DropdownMenuItem>
            <DropdownMenuItem @click="handleAddContract('import-openmetadata')">
              <UploadIcon class="mr-2 size-4" />
              导入 OM
            </DropdownMenuItem>
            <DropdownMenuItem @click="handleAddContract('import-odcs')"> <UploadIcon class="mr-2 size-4" />从 ODCS 导入 </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>

    <EntityContractCreateDialog
      v-model:open="createDialogOpen"
      :columns="columns"
      :entity-fqn="entityFqn"
      :entity-id="entityId"
      :entity-name="entityName"
      :entity-type="entityType"
      @saved="handleContractSaved" />
    <EntityContractCreateDialog
      v-model:open="editDialogOpen"
      :columns="columns"
      :entity-fqn="entityFqn"
      :entity-id="entityId"
      :entity-name="entityName"
      :entity-type="entityType"
      :existing-contract="contract"
      @saved="handleContractSaved" />
    <EntityContractImportDialog
      format="openmetadata"
      v-model:open="importOmDialogOpen"
      :entity-id="entityId"
      :entity-name="entityName"
      :entity-type="entityType"
      :existing-contract="contract"
      @imported="handleContractSaved" />
    <EntityContractImportDialog
      format="odcs"
      v-model:open="importOdcsDialogOpen"
      :entity-id="entityId"
      :entity-name="entityName"
      :entity-type="entityType"
      :existing-contract="contract"
      @imported="handleContractSaved" />
  </section>
</template>
