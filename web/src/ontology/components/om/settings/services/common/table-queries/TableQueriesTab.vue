<script lang="ts" setup>
import { parseDate } from "@internationalized/date";
import {
  CalendarDaysIcon,
  FilePlus2Icon,
  Loader2Icon,
  RefreshCwIcon,
  ShieldAlertIcon,
  SquarePenIcon,
  Trash2Icon,
  XIcon,
} from "lucide-vue-next";
import type { DateValue } from "reka-ui";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { CodeMirrorEditor, UniversalSelect } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import {
  metadataClient,
  type OpenMetadataTeam,
  type OpenMetadataUser,
  type SearchQueryFilter,
  type SuccessExtra,
  type TableDetailEntity,
  type TableQueryEntity,
} from "@/ontology/api/om";
import {
  normalizeListResponse,
  normalizeSearchResponse,
} from "@/ontology/components/om/common/member-options";
import TagPicker from "@/ontology/components/om/common/tag-picker/TagPicker.vue";
import type { TagLabelOption } from "@/ontology/components/om/common/tag-picker/tag-label-option";
import { useMessageBox } from "@/ontology/composables/useMessageBox";
import type { DatabaseTableDetailPermissions } from "../../database-service/database-table-details/database-table-detail-types";
import {
  databaseDisplayName,
  formatDateTime,
  stripHtml,
  tagLabel,
} from "../../database-service/database-table-details/database-table-detail-types";
import { isAbortError } from "../service-detail/service-detail-utils";
import TableQueryCreateDialog from "./TableQueryCreateDialog.vue";

interface QueryOwnerOption {
  fullyQualifiedName?: string;
  id: string;
  label: string;
  name?: string;
  type: "team" | "user";
}

interface QueryUsedInReference {
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name?: string;
  type?: string;
}

const props = defineProps<{
  permissions: DatabaseTableDetailPermissions;
  table: TableDetailEntity;
}>();

const emit = defineEmits<{
  countChange: [count: number];
}>();

const messageBox = useMessageBox();
const createDialogRef = ref<InstanceType<typeof TableQueryCreateDialog>>();
const queries = ref<TableQueryEntity[]>([]);
const listLoading = ref(false);
const loadingMore = ref(false);
const pageSize = ref(15);
const total = ref(0);
const sortField = ref("queryDate");
const sortOrder = ref<"asc" | "desc">("desc");
const selectedTags = ref<TagLabelOption[]>([]);
const selectedOwners = ref<QueryOwnerOption[]>([]);
const ownerOptions = ref<QueryOwnerOption[]>([]);
const ownerOptionsLoading = ref(false);
const startDate = ref("");
const endDate = ref("");
const startCalendarOpen = ref(false);
const endCalendarOpen = ref(false);
const deletingId = ref<string>();
let listController: AbortController | undefined;
let ownerOptionsController: AbortController | undefined;
let ownerSearchTimer: ReturnType<typeof setTimeout> | undefined;

const hasMoreQueries = computed(() => queries.value.length < total.value);
const startDateValue = computed(() => dateStringToValue(startDate.value));
const endDateValue = computed(() => dateStringToValue(endDate.value));
const hasFilters = computed(
  () =>
    selectedTags.value.length > 0 ||
    selectedOwners.value.length > 0 ||
    Boolean(startDate.value || endDate.value)
);

onMounted(() => {
  void loadOwnerOptions("");
});

watch(
  [
    () => props.table.id,
    () => props.table.fullyQualifiedName,
    () => props.permissions.ViewQueries,
    () => props.table.deleted,
  ],
  () => {
    void refreshQueries(true);
  },
  { immediate: true }
);

watch([sortField, sortOrder, selectedTags, selectedOwners, startDate, endDate], () => {
  void refreshQueries(true);
});

onBeforeUnmount(() => {
  listController?.abort();
  ownerOptionsController?.abort();
  if (ownerSearchTimer) {
    clearTimeout(ownerSearchTimer);
  }
});

async function fetchQueries(reset = true): Promise<SuccessExtra<TableQueryEntity[]>> {
  if (!props.permissions.ViewQueries || props.table.deleted) {
    if (reset) {
      queries.value = [];
      total.value = 0;
    }
    emit("countChange", 0);
    return {
      data: [],
      page: 1,
      page_size: pageSize.value,
      total: 0,
    };
  }

  listController?.abort();
  const controller = new AbortController();
  listController = controller;
  if (reset) {
    listLoading.value = true;
  } else {
    loadingMore.value = true;
  }

  try {
    const response = await metadataClient.api.table.listQueries({
      from: reset ? 0 : queries.value.length,
      limit: pageSize.value,
      query: "*",
      queryFilter: buildQueryFilter(),
      signal: controller.signal,
      sortField: sortField.value,
      sortOrder: sortOrder.value,
      tableFqn: props.table.fullyQualifiedName || props.table.name,
      tableId: props.table.id,
      trackTotalHits: true,
    });
    queries.value = reset ? response.data : [...queries.value, ...response.data];
    total.value = response.total;
    emit("countChange", response.total);
    return response;
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "查询列表加载失败");
    }
    return {
      data: [],
      page: 1,
      page_size: pageSize.value,
      total: total.value,
    };
  } finally {
    if (listController === controller) {
      if (reset) {
        listLoading.value = false;
      } else {
        loadingMore.value = false;
      }
    }
  }
}

async function refreshQueries(firstPage = false) {
  await fetchQueries(firstPage);
}

function buildQueryFilter(): SearchQueryFilter | undefined {
  const must: unknown[] = [];
  if (selectedTags.value.length) {
    must.push({
      bool: {
        should: selectedTags.value.map((option) => ({
          term: {
            "tags.tagFQN": option.value,
          },
        })),
      },
    });
  }
  if (selectedOwners.value.length) {
    must.push({
      nested: {
        path: "owners",
        query: {
          bool: {
            should: selectedOwners.value
              .map(ownerFilterValue)
              .filter(Boolean)
              .map((value) => ({
                term: {
                  "owners.name": value,
                },
              })),
          },
        },
      },
    });
  }
  const range = queryDateRange();
  if (range) {
    must.push({ range: { queryDate: range } });
  }

  return must.length
    ? {
        query: {
          bool: {
            must,
          },
        },
      }
    : undefined;
}

function ownerFilterValue(option: QueryOwnerOption) {
  return option.name || option.fullyQualifiedName || option.id;
}

function queryDateRange() {
  const range: { gte?: number; lte?: number } = {};
  if (startDate.value) {
    range.gte = startOfDay(startDate.value);
  }
  if (endDate.value) {
    range.lte = endOfDay(endDate.value);
  }
  return range.gte || range.lte ? range : undefined;
}

function startOfDay(value: string) {
  const date = new Date(`${value}T00:00:00`);
  return date.getTime();
}

function endOfDay(value: string) {
  const date = new Date(`${value}T23:59:59.999`);
  return date.getTime();
}

function dateStringToValue(value: string) {
  try {
    return value ? parseDate(value) : undefined;
  } catch {
    return undefined;
  }
}

function updateStartDate(value: DateValue | undefined) {
  startDate.value = value?.toString() ?? "";
  startCalendarOpen.value = false;
}

function updateEndDate(value: DateValue | undefined) {
  endDate.value = value?.toString() ?? "";
  endCalendarOpen.value = false;
}

function resetFilters() {
  selectedTags.value = [];
  selectedOwners.value = [];
  startDate.value = "";
  endDate.value = "";
  void refreshQueries(true);
}

function searchOwnerOptions(query: string) {
  if (ownerSearchTimer) {
    clearTimeout(ownerSearchTimer);
  }
  ownerSearchTimer = setTimeout(() => {
    void loadOwnerOptions(query);
  }, 300);
}

async function loadOwnerOptions(query: string) {
  ownerOptionsController?.abort();
  const controller = new AbortController();
  ownerOptionsController = controller;
  ownerOptionsLoading.value = true;

  try {
    const trimmed = query.trim();
    const options = trimmed
      ? await searchOwnerOptionsFromApi(trimmed, controller.signal)
      : await listOwnerOptionsFromApi(controller.signal);
    if (ownerOptionsController !== controller) {
      return;
    }
    ownerOptions.value = uniqueOwnerOptions([...selectedOwners.value, ...options]);
  } catch (error) {
    if (!isAbortError(error)) {
      toast.error(error instanceof Error ? error.message : "所有者列表加载失败");
    }
  } finally {
    if (ownerOptionsController === controller) {
      ownerOptionsLoading.value = false;
    }
  }
}

async function searchOwnerOptionsFromApi(query: string, signal: AbortSignal) {
  const [users, teams] = await Promise.all([
    metadataClient.api.members.searchEntities<OpenMetadataUser>(
      {
        deleted: false,
        limit: 15,
        query,
        queryFilter: {
          query: {
            bool: {
              must: [{ term: { isBot: false } }],
            },
          },
        },
        searchIndex: "USER",
      },
      { signal }
    ),
    metadataClient.api.members.searchEntities<OpenMetadataTeam>(
      {
        deleted: false,
        limit: 15,
        query,
        searchIndex: "TEAM",
      },
      { signal }
    ),
  ]);

  return uniqueOwnerOptions([
    ...normalizeSearchResponse(users).data.map(userToOwnerOption),
    ...normalizeSearchResponse(teams).data.map(teamToOwnerOption),
  ]);
}

async function listOwnerOptionsFromApi(signal: AbortSignal) {
  const [users, teams] = await Promise.all([
    metadataClient.api.members.listUsers(
      {
        fields: "profile,teams",
        include: "non-deleted",
        isBot: false,
        limit: 15,
      },
      { signal }
    ),
    metadataClient.api.members.listTeams(
      {
        fields: "profile,parents",
        include: "non-deleted",
        limit: 15,
      },
      { signal }
    ),
  ]);

  return uniqueOwnerOptions([
    ...normalizeListResponse(users, 1, 15).data.map(userToOwnerOption),
    ...normalizeListResponse(teams, 1, 15).data.map(teamToOwnerOption),
  ]);
}

function userToOwnerOption(user: OpenMetadataUser): QueryOwnerOption {
  return {
    fullyQualifiedName: user.fullyQualifiedName,
    id: user.id,
    label: user.displayName || user.name || user.email || "未命名用户",
    name: user.name,
    type: "user",
  };
}

function teamToOwnerOption(team: OpenMetadataTeam): QueryOwnerOption {
  return {
    fullyQualifiedName: team.fullyQualifiedName,
    id: team.id,
    label: team.displayName || team.name || "未命名团队",
    name: team.name,
    type: "team",
  };
}

function uniqueOwnerOptions(options: QueryOwnerOption[]) {
  const map = new Map<string, QueryOwnerOption>();
  for (const option of options) {
    if (option.id) {
      map.set(option.id, option);
    }
  }
  return [...map.values()];
}

function openCreateDialog() {
  if (!props.permissions.ViewQueries || props.table.deleted) {
    return;
  }
  createDialogRef.value?.openCreateDialog();
}

async function handleQueryCreated(query: TableQueryEntity) {
  const exists = queries.value.some((item) => item.id && item.id === query.id);
  if (exists) {
    queries.value = queries.value.map((item) =>
      item.id === query.id ? { ...item, ...query } : item
    );
    return;
  }
  await refreshQueries(true);
}

function openEditDialog(query: TableQueryEntity) {
  createDialogRef.value?.openEditDialog(query);
}

function confirmDelete(query: TableQueryEntity) {
  if (!query.id || deletingId.value) {
    return;
  }

  messageBox.value?.open({
    beforeClose(action, done) {
      if (action !== "confirm") {
        done();
        return;
      }
      deletingId.value = query.id;
      metadataClient.api.query
        .delete(query.id ?? "")
        .then(async () => {
          toast.success("查询已删除");
          await refreshQueries(true);
        })
        .catch((error: unknown) => {
          toast.error(error instanceof Error ? error.message : "查询删除失败");
        })
        .finally(() => {
          deletingId.value = undefined;
          done();
        });
    },
    confirmText: "删除",
    content: `确认删除当前查询？删除后不可恢复。`,
    title: "确认删除",
    type: "warning",
  });
}

function loadMoreQueries() {
  if (loadingMore.value || !hasMoreQueries.value) {
    return;
  }
  void fetchQueries(false);
}

function queryUsedInReferencesRaw(query: TableQueryEntity): QueryUsedInReference[] {
  return Array.isArray(query.queryUsedIn) ? (query.queryUsedIn as QueryUsedInReference[]) : [];
}

function referencesText(
  values?: Array<{
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
  }>
) {
  return values?.length ? values.map(databaseDisplayName).join(", ") : "-";
}

function queryDescription(query: TableQueryEntity) {
  return stripHtml(query.description) || "-";
}

function queryTags(query: TableQueryEntity) {
  return query.tags ?? [];
}

function formatDuration(value?: number) {
  if (typeof value !== "number") {
    return "-";
  }
  if (value >= 1000) {
    return `${(value / 1000).toFixed(1)}s`;
  }
  return `${Math.round(value)}ms`;
}
</script>

<template>
  <!-- h-[calc(100dvh-15rem)] -->
  <section class="flex  min-h-0 flex-col gap-4 overflow-hidden">
    <div class="flex shrink-0 flex-col gap-3 bg-background">
      <div class="flex flex-wrap items-center gap-2">
        <UniversalSelect
          class="w-full sm:w-64"
          clearable
          empty-text="暂无所有者"
          label-key="label"
          multiple
          placeholder="所有者"
          value-key="id"
          v-if="false"
          v-model="selectedOwners"
          :disabled="!permissions.ViewQueries || table.deleted"
          :loading="ownerOptionsLoading"
          :max-tag-count="1"
          :options="ownerOptions"
          @search="searchOwnerOptions">
          <template #option="{ option }">
            <div class="flex min-w-0 items-center justify-between gap-3 py-1">
              <span class="truncate text-sm font-medium text-foreground">{{ option.label }}</span>
              <span class="shrink-0 text-xs text-muted-foreground">{{ option.type === "team" ? "团队" : "用户" }}</span>
            </div>
          </template>
          <template #selected-option="{ option }">
            <span class="max-w-37.5 truncate">{{ option.label }}</span>
          </template>
        </UniversalSelect>
        <TagPicker class="w-full sm:w-64" placeholder="标签" v-if="false" v-model="selectedTags" :disabled="!permissions.ViewQueries || table.deleted" />
        <div class="flex flex-wrap items-center gap-2 rounded-md border bg-background px-2 py-0.75 shadow-xs">
          <CalendarDaysIcon class="size-4 text-muted-foreground" />
          <Popover v-model:open="startCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 px-2 font-normal" size="sm" type="button" variant="ghost" :disabled="!permissions.ViewQueries || table.deleted">
                {{ startDate || "开始日期" }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="startDateValue"
                :max-value="endDateValue"
                :model-value="startDateValue"
                @update:model-value="updateStartDate" />
            </PopoverContent>
          </Popover>
          <span class="text-muted-foreground">-</span>
          <Popover v-model:open="endCalendarOpen">
            <PopoverTrigger as-child>
              <Button class="h-7 px-2 font-normal" size="sm" type="button" variant="ghost" :disabled="!permissions.ViewQueries || table.deleted">
                {{ endDate || "结束日期" }}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" class="w-auto p-0">
              <Calendar
                layout="month-and-year"
                :default-placeholder="endDateValue"
                :min-value="startDateValue"
                :model-value="endDateValue"
                @update:model-value="updateEndDate" />
            </PopoverContent>
          </Popover>
        </div>
        <Select v-model="sortField" :disabled="!permissions.ViewQueries || table.deleted">
          <SelectTrigger class="w-36">
            <SelectValue placeholder="排序字段" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="queryDate">创建时间</SelectItem>
            <SelectItem value="updatedAt">最近更新</SelectItem>
            <SelectItem value="totalVotes">热度</SelectItem>
          </SelectContent>
        </Select>
        <Select v-model="sortOrder" :disabled="!permissions.ViewQueries || table.deleted">
          <SelectTrigger class="w-28">
            <SelectValue placeholder="顺序" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="desc">倒序</SelectItem>
            <SelectItem value="asc">升序</SelectItem>
          </SelectContent>
        </Select>
        <Button size="sm" type="button" variant="outline" :disabled="!permissions.ViewQueries || table.deleted || listLoading" @click="refreshQueries(true)">
          <RefreshCwIcon class="size-4" :class="listLoading && 'animate-spin'" />
          刷新
        </Button>
        <Button size="sm" type="button" variant="ghost" v-if="hasFilters" :disabled="listLoading" @click="resetFilters">
          <XIcon class="size-4" />
          清空
        </Button>
        <Button
          class="ml-auto mr-2"
          type="button"
          variant="outline"
          :disabled="!permissions.ViewQueries || table.deleted || !table.id"
          @click="openCreateDialog">
          <FilePlus2Icon class="size-4" />
          新增查询
        </Button>
      </div>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-if="!permissions.ViewQueries">
      <div class="grid max-w-md justify-items-center gap-3">
        <ShieldAlertIcon class="size-8 text-muted-foreground" />
        <div class="grid gap-1">
          <h3 class="text-sm font-semibold">无查询查看权限</h3>
          <p class="text-sm text-muted-foreground">当前用户没有 ViewQueries 权限。</p>
        </div>
      </div>
    </div>

    <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="table.deleted">
      <div class="grid max-w-md justify-items-center gap-2">
        <h3 class="text-sm font-semibold">已删除实体不可用</h3>
        <p class="text-sm text-muted-foreground">数据表已删除，查询列表不会继续加载。</p>
      </div>
    </div>

    <div class="flex min-h-0 flex-1 flex-col overflow-hidden" v-else>
      <div class="flex min-h-60 flex-1 items-center justify-center text-sm text-muted-foreground" v-if="listLoading && queries.length === 0">
        <Loader2Icon class="mr-2 size-4 animate-spin" />
        查询列表加载中...
      </div>

      <div class="flex min-h-60 flex-1 items-center justify-center rounded-md border border-dashed p-8 text-center" v-else-if="queries.length === 0">
        <div class="grid max-w-md justify-items-center gap-2">
          <h3 class="text-sm font-semibold">暂无查询</h3>
          <p class="text-sm text-muted-foreground">当前筛选条件下没有查询记录。</p>
        </div>
      </div>

      <div class="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1" v-else>
        <Card class="rounded-md py-0 pb-3 gap-3 shadow-none" v-for="query in queries" :key="query.id || query.fullyQualifiedName || query.queryDate">
          <CardHeader class="flex flex-row items-center justify-between gap-3 space-y-0 px-5 pt-3 ">
            <CardTitle class="min-w-0 text-sm font-medium">
              <span>{{ formatDateTime(query.queryDate) }}</span>
              <span class="ml-2 text-muted-foreground" v-if="formatDuration(query.duration) !== '-'">| {{ formatDuration(query.duration) }}</span>
              <div class="text-[13px] text-muted-foreground mt-1.5">描述：{{ queryDescription(query) }}</div>
            </CardTitle>
            <TooltipProvider>
              <div class="flex shrink-0 items-center gap-2">
                <Tooltip>
                  <TooltipTrigger as-child>
                    <Button class="size-8" size="icon" type="button" variant="secondary" :disabled="deletingId === query.id" @click="openEditDialog(query)">
                      <SquarePenIcon class="size-4" />
                      <span class="sr-only">编辑</span>
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>编辑</TooltipContent>
                </Tooltip>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <Button
                      class="size-8 text-destructive hover:text-destructive"
                      size="icon"
                      type="button"
                      variant="secondary"
                      :disabled="deletingId === query.id"
                      @click="confirmDelete(query)">
                      <Loader2Icon class="size-4 animate-spin" v-if="deletingId === query.id" />
                      <Trash2Icon class="size-4" v-else />
                      <span class="sr-only">删除</span>
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>删除</TooltipContent>
                </Tooltip>
              </div>
            </TooltipProvider>
          </CardHeader>

          <CardContent class="space-y-4 px-4">
            <CodeMirrorEditor height="auto" language="sql" mode="readonly" :line-wrapping="true" :model-value="query.query || ''" :show-copy="true" />
            <div class="grid gap-3 text-sm md:grid-cols-2">
              <div class="flex items-center gap-1">
                <span class="text-sm text-muted-foreground">标签</span>
                <div class="flex min-w-0 flex-wrap gap-2 font-medium" v-if="queryTags(query).length">
                  <Badge class="h-6 px-2 leading-5 rounded-lg" variant="outline" v-for="tag in queryTags(query)" :key="tag.tagFQN">
                    {{ tagLabel(tag) }}
                  </Badge>
                </div>
                <span class="text-muted-foreground" v-else>-</span>
              </div>
              <div class="flex items-center gap-2">
                <span class="text-sm text-muted-foreground">所有者：</span>
                <span class="truncate font-medium">{{ referencesText(query.owners ?? query.users) }}</span>
              </div>

              <div class="flex items-center gap-2">
                <span class="text-sm font-normal text-muted-foreground">被其他数据表使用的查询</span>
                <div class="flex min-w-0 flex-wrap gap-2" v-if="queryUsedInReferencesRaw(query).length">
                  <span
                    class="inline-flex max-w-64 items-center px-2 py-0.5 text-sm font-medium"
                    v-for="tableRef in queryUsedInReferencesRaw(query)"
                    :key="tableRef.id || tableRef.fullyQualifiedName || tableRef.name">
                    {{ databaseDisplayName(tableRef) }}
                  </span>
                </div>
                <span class="text-muted-foreground" v-else>-</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <div class="flex shrink-0 justify-center pt-3 pb-1" v-if="queries.length">
        <Button size="sm" type="button" variant="outline" v-if="hasMoreQueries" :disabled="loadingMore" @click="loadMoreQueries">
          <Loader2Icon class="size-4 animate-spin" v-if="loadingMore" />
          加载更多
        </Button>
        <p class="text-center text-xs text-muted-foreground" v-else>已展示 {{ queries.length }} / {{ total || queries.length }} 条</p>
      </div>
    </div>

    <TableQueryCreateDialog ref="createDialogRef" :table="table" @saved="handleQueryCreated" />
  </section>
</template>
