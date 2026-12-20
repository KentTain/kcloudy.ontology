<script lang="ts" setup>
import { ActivityIcon, Loader2Icon, RefreshCwIcon, ShieldAlertIcon } from "lucide-vue-next";
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  metadataClient,
  type TableColumn,
  type TableDetailEntity,
  type TableProfileEntry,
  type TestCase,
  type TestCaseResolutionStatus,
} from "@/ontology/api/om";
import type { DatabaseTableDetailPermissions } from "../../database-service/database-table-details/database-table-detail-types";
import {
  databaseDisplayName,
  formatDateTime,
} from "../../database-service/database-table-details/database-table-detail-types";

type ObservabilityTab = "table_profile" | "column_profile" | "data_quality" | "incidents";

interface ColumnOption {
  column: TableColumn;
  label: string;
  value: string;
}

const props = defineProps<{
  permissions: DatabaseTableDetailPermissions;
  table: TableDetailEntity;
}>();

const activeTab = ref<ObservabilityTab>("table_profile");
const loadingProfiles = ref(false);
const loadingColumnProfile = ref(false);
const loadingTests = ref(false);
const loadingIncidents = ref(false);
const profileError = ref("");
const columnProfileError = ref("");
const testsError = ref("");
const incidentsError = ref("");
const latestProfile = ref<TableProfileEntry[]>([]);
const tableProfile = ref<TableProfileEntry[]>([]);
const systemProfile = ref<TableProfileEntry[]>([]);
const columnProfile = ref<TableProfileEntry[]>([]);
const testCases = ref<TestCase[]>([]);
const incidents = ref<TestCaseResolutionStatus[]>([]);
const testCasesTotal = ref(0);
const incidentsTotal = ref(0);
const selectedColumnFqn = ref("");

const tableFqn = computed(() => props.table.fullyQualifiedName || props.table.name);
const columnOptions = computed(() => collectColumnOptions(props.table.columns));

watch(
  () => [props.table.id, tableFqn.value, props.permissions.ViewDataProfile, props.table.deleted],
  () => {
    selectedColumnFqn.value = columnOptions.value[0]?.value ?? "";
    void refreshAll();
  },
  { immediate: true }
);

watch(selectedColumnFqn, () => {
  void loadColumnProfile();
});

async function refreshAll() {
  if (!props.permissions.ViewDataProfile || props.table.deleted || !tableFqn.value) {
    resetData();
    return;
  }
  await Promise.all([loadProfiles(), loadColumnProfile(), loadTestCases(), loadIncidents()]);
}

async function loadProfiles() {
  loadingProfiles.value = true;
  profileError.value = "";
  try {
    const [latest, profile, system] = await Promise.allSettled([
      metadataClient.api.table.getProfileLatest(tableFqn.value),
      metadataClient.api.table.getTableProfile(tableFqn.value),
      metadataClient.api.table.getSystemProfile(tableFqn.value),
    ]);
    latestProfile.value = latest.status === "fulfilled" ? (latest.value.data ?? []) : [];
    tableProfile.value = profile.status === "fulfilled" ? (profile.value.data ?? []) : [];
    systemProfile.value = system.status === "fulfilled" ? (system.value.data ?? []) : [];
    const rejected = [latest, profile, system].find((result) => result.status === "rejected");
    profileError.value =
      rejected?.status === "rejected" && rejected.reason instanceof Error
        ? rejected.reason.message
        : "";
  } catch (error) {
    profileError.value = error instanceof Error ? error.message : "表画像加载失败";
    toast.error(profileError.value);
  } finally {
    loadingProfiles.value = false;
  }
}

async function loadColumnProfile() {
  if (!selectedColumnFqn.value || !props.permissions.ViewDataProfile || props.table.deleted) {
    columnProfile.value = [];
    columnProfileError.value = "";
    return;
  }
  loadingColumnProfile.value = true;
  columnProfileError.value = "";
  try {
    const response = await metadataClient.api.table.getColumnProfile(selectedColumnFqn.value);
    columnProfile.value = response.data ?? [];
  } catch (error) {
    columnProfile.value = [];
    columnProfileError.value = error instanceof Error ? error.message : "列画像加载失败";
  } finally {
    loadingColumnProfile.value = false;
  }
}

async function loadTestCases() {
  if (!props.table.testSuite?.id || !props.permissions.ViewTests) {
    testCases.value = [];
    testCasesTotal.value = 0;
    testsError.value = "";
    return;
  }
  loadingTests.value = true;
  testsError.value = "";
  try {
    const response = await metadataClient.api.dataQuality.listTestCases({
      fields: ["owners", "tags", "testSuite", "testDefinition"],
      page: 1,
      size: 20,
      testSuiteId: props.table.testSuite.id,
    });
    testCases.value = response.items;
    testCasesTotal.value = response.total;
  } catch (error) {
    testCases.value = [];
    testCasesTotal.value = 0;
    testsError.value = error instanceof Error ? error.message : "检查项列表加载失败";
  }
}

async function loadIncidents() {
  if (!tableFqn.value) {
    incidents.value = [];
    incidentsTotal.value = 0;
    incidentsError.value = "";
    return;
  }
  loadingIncidents.value = true;
  incidentsError.value = "";
  try {
    const response = await metadataClient.api.incidentManager.listTestCaseIncidentStatuses({
      include: "non-deleted",
      latest: true,
      originEntityFQN: tableFqn.value,
      page: 1,
      size: 20,
      sortField: "timestamp",
      sortType: "desc",
    });
    incidents.value = response.items;
    incidentsTotal.value = response.total;
  } catch (error) {
    incidents.value = [];
    incidentsTotal.value = 0;
    incidentsError.value = error instanceof Error ? error.message : "质量问题列表加载失败";
  }
}

function resetData() {
  latestProfile.value = [];
  tableProfile.value = [];
  systemProfile.value = [];
  columnProfile.value = [];
  testCases.value = [];
  incidents.value = [];
  testCasesTotal.value = 0;
  incidentsTotal.value = 0;
}

function collectColumnOptions(columns?: TableDetailEntity["columns"], parent = ""): ColumnOption[] {
  return (columns ?? []).flatMap((column) => {
    const label = parent ? `${parent}.${column.name}` : column.name;
    const value = column.fullyQualifiedName || `${tableFqn.value}.${label}`.replace(/\.\./g, ".");
    return [{ column, label, value }, ...collectColumnOptions(column.children, label)];
  });
}

function jsonPreview(value: unknown) {
  if (!value || (Array.isArray(value) && value.length === 0)) {
    return "-";
  }
  return JSON.stringify(value, null, 2);
}

void jsonPreview;

function statusLabel(testCase?: TestCase) {
  return testCase?.testCaseResult?.testCaseStatus || "-";
}

function statusVariant(status?: string) {
  const value = status?.toLowerCase();
  if (value === "success" || value === "resolved") {
    return "default";
  }
  if (value === "failed" || value === "new") {
    return "destructive";
  }
  return "secondary";
}
</script>

<template>
  <section class="flex h-full min-h-96 flex-col gap-4 overflow-hidden pb-4">
    <div class="flex shrink-0 flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div class="min-w-0 px-1">
        <h3 class="text-sm font-semibold">数据观测</h3>
        <p class="truncate text-xs text-muted-foreground">表画像、列画像、检查项和质量问题状态</p>
      </div>
      <Button size="sm" type="button" variant="outline" :disabled="table.deleted || !permissions.ViewDataProfile" @click="refreshAll">
        <RefreshCwIcon class="size-4" />
        刷新
      </Button>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-if="!permissions.ViewDataProfile">
      <div class="grid max-w-md justify-items-center gap-3">
        <ShieldAlertIcon class="size-8 text-muted-foreground" />
        <div class="grid gap-1">
          <h3 class="text-sm font-semibold">无数据观测查看权限</h3>
          <p class="text-sm text-muted-foreground">当前用户没有 ViewDataProfile 权限。</p>
        </div>
      </div>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="table.deleted">
      <div class="grid max-w-md justify-items-center gap-2">
        <ActivityIcon class="size-8 text-muted-foreground" />
        <h3 class="text-sm font-semibold">已删除实体不可用</h3>
        <p class="text-sm text-muted-foreground">数据表已删除，数据观测不会继续加载。</p>
      </div>
    </div>

    <Tabs class="flex min-h-0 flex-1 flex-col gap-4" v-else v-model="activeTab">
      <TabsList class="w-fit max-w-full overflow-x-auto overflow-y-clip">
        <TabsTrigger value="table_profile">表画像</TabsTrigger>
        <TabsTrigger value="column_profile">列画像</TabsTrigger>
        <TabsTrigger value="data_quality">
          数据质量
          <Badge class="ml-1 rounded-lg" variant="secondary">{{ testCasesTotal }}</Badge>
        </TabsTrigger>
        <TabsTrigger value="incidents">
          质量问题
          <Badge class="ml-1 rounded-lg" variant="secondary">{{ incidentsTotal }}</Badge>
        </TabsTrigger>
      </TabsList>

      <TabsContent class="mt-0 min-h-0 flex-1" value="table_profile">
        <div class="flex min-h-60 items-center justify-center" v-if="loadingProfiles">
          <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
        </div>
        <ScrollArea class="h-full rounded-md border bg-background" v-else>
          <div class="space-y-4 p-4">
            <div class="grid gap-3 md:grid-cols-3">
              <div class="rounded-md bg-muted/60 p-3">
                <p class="text-xs text-muted-foreground">最新画像条目</p>
                <p class="mt-1 text-lg font-semibold">{{ latestProfile.length }}</p>
              </div>
              <div class="rounded-md bg-muted/60 p-3">
                <p class="text-xs text-muted-foreground">表画像历史</p>
                <p class="mt-1 text-lg font-semibold">{{ tableProfile.length }}</p>
              </div>
              <div class="rounded-md bg-muted/60 p-3">
                <p class="text-xs text-muted-foreground">系统画像</p>
                <p class="mt-1 text-lg font-semibold">{{ systemProfile.length }}</p>
              </div>
            </div>
            <p class="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" v-if="profileError">{{ profileError }}</p>
            <section>
              <h4 class="mb-2 text-sm font-medium">最新表画像</h4>
              <pre class="max-h-80 overflow-auto rounded-md bg-muted/60 p-4 text-xs leading-6">{{ jsonPreview(latestProfile) }}</pre>
            </section>
            <section>
              <h4 class="mb-2 text-sm font-medium">表画像历史</h4>
              <pre class="max-h-80 overflow-auto rounded-md bg-muted/60 p-4 text-xs leading-6">{{ jsonPreview(tableProfile) }}</pre>
            </section>
            <section>
              <h4 class="mb-2 text-sm font-medium">系统画像</h4>
              <pre class="max-h-80 overflow-auto rounded-md bg-muted/60 p-4 text-xs leading-6">{{ jsonPreview(systemProfile) }}</pre>
            </section>
          </div>
        </ScrollArea>
      </TabsContent>

      <TabsContent class="mt-0 min-h-0 flex-1" value="column_profile">
        <div class="mb-3 flex items-center justify-between gap-3">
          <Select v-model="selectedColumnFqn" :disabled="columnOptions.length === 0">
            <SelectTrigger class="w-full max-w-md">
              <SelectValue placeholder="选择列" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem v-for="option in columnOptions" :key="option.value" :value="option.value">
                {{ option.label }}
              </SelectItem>
            </SelectContent>
          </Select>
          <Button size="sm" type="button" variant="outline" :disabled="!selectedColumnFqn || loadingColumnProfile" @click="loadColumnProfile">
            <RefreshCwIcon class="size-4" />
            刷新
          </Button>
        </div>
        <div class="flex min-h-60 items-center justify-center" v-if="loadingColumnProfile">
          <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
        </div>
        <pre
          class="h-full max-h-full min-h-60 overflow-auto rounded-md border bg-muted/60 p-4 text-xs leading-6"
          v-else>{{ columnProfileError || jsonPreview(columnProfile) }}</pre>
      </TabsContent>

      <TabsContent class="mt-0 min-h-0 flex-1 overflow-hidden" value="data_quality">
        <div class="flex min-h-60 items-center justify-center" v-if="loadingTests">
          <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
        </div>
        <div class="flex min-h-60 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="!table.testSuite?.id">
          <div class="grid max-w-md justify-items-center gap-2">
            <h3 class="text-sm font-semibold">未关联检查组</h3>
            <p class="text-sm text-muted-foreground">当前数据表没有返回 testSuite 引用。</p>
          </div>
        </div>
        <div class="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" v-else-if="testsError">{{ testsError }}</div>
        <ScrollArea class="h-full rounded-md border bg-background" v-else>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>检查项</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>类型</TableHead>
                <TableHead>更新时间</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="testCase in testCases" :key="testCase.id || testCase.fullyQualifiedName || testCase.name">
                <TableCell>
                  <div class="grid gap-0.5">
                    <span class="font-medium">{{ databaseDisplayName(testCase) }}</span>
                    <span class="break-all text-xs text-muted-foreground">{{ testCase.fullyQualifiedName }}</span>
                  </div>
                </TableCell>
                <TableCell>
                  <Badge :variant="statusVariant(statusLabel(testCase))">{{ statusLabel(testCase) }}</Badge>
                </TableCell>
                <TableCell>{{ testCase.testDefinition?.name || testCase.testType || "-" }}</TableCell>
                <TableCell>{{ formatDateTime(testCase.updatedAt) }}</TableCell>
              </TableRow>
              <TableRow v-if="testCases.length === 0">
                <TableCell class="h-24 text-center text-muted-foreground" colspan="4">暂无检查项</TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </ScrollArea>
      </TabsContent>

      <TabsContent class="mt-0 min-h-0 flex-1 overflow-hidden" value="incidents">
        <div class="flex min-h-60 items-center justify-center" v-if="loadingIncidents">
          <Loader2Icon class="size-6 animate-spin text-muted-foreground" />
        </div>
        <div class="rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive" v-else-if="incidentsError">
          {{ incidentsError }}
        </div>
        <ScrollArea class="h-full rounded-md border bg-background" v-else>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>检查项</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>严重程度</TableHead>
                <TableHead>更新时间</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow v-for="incident in incidents" :key="incident.id || incident.stateId">
                <TableCell>{{ databaseDisplayName(incident.testCaseReference) }}</TableCell>
                <TableCell>
                  <Badge :variant="statusVariant(incident.testCaseResolutionStatusType)">{{ incident.testCaseResolutionStatusType }}</Badge>
                </TableCell>
                <TableCell>{{ incident.severity || "-" }}</TableCell>
                <TableCell>{{ formatDateTime(incident.updatedAt || incident.timestamp) }}</TableCell>
              </TableRow>
              <TableRow v-if="incidents.length === 0">
                <TableCell class="h-24 text-center text-muted-foreground" colspan="4">暂无质量问题</TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </ScrollArea>
      </TabsContent>
    </Tabs>
  </section>
</template>
