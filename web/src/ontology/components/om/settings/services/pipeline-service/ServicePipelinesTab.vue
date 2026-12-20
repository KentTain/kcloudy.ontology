<template>
  <section class="flex h-full min-h-96 flex-col gap-4 overflow-hidden">
    <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
      <DataTable class="min-h-0 flex-1" :data-table="pipelinesTable" :fixed-layout="true" />
    </div>
  </section>
</template>

<script lang="ts" setup>
import type { ColumnDef } from "@tanstack/vue-table";
import { h, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { Badge, DataTable, useDataTable } from "@/components";
import {
  type IngestionPipelineEntity,
  type PipelineStatus,
  metadataClient,
  type ServiceEntity,
  type SuccessExtra,
} from "@/ontology/api/om";
import {
  INGESTION_PIPELINE_FIELDS,
  formatDateTime,
  rowKey,
  serviceDisplayName,
} from "../common/service-detail/service-detail-utils";
import type { ServiceDetailPermissions } from "../common/service-permissions";

const props = withDefaults(
  defineProps<{
    /** 嵌入交互形态（连接库右内容区）：行名点击不跳整页，改发 rowActivate 供树内选中 */
    interactive?: boolean;
    permissions: ServiceDetailPermissions;
    service: ServiceEntity;
  }>(),
  {
    interactive: false,
  }
);

const emit = defineEmits<{
  countChange: [count: number];
  rowActivate: [fqn: string];
}>();

const runHistories = ref(new Map<string, PipelineStatus[]>());
let runHistoryBatchId = 0;
/** OM 游标分页：顺序翻页消费上一页 after（use-data-table 按页顺序取数） */
const afterCursor = ref<string | undefined>();
const serviceFqn = () => props.service.fullyQualifiedName || props.service.name;

function renderNameCell(pipeline: IngestionPipelineEntity) {
  const name = serviceDisplayName(pipeline);
  const fqn = pipeline.fullyQualifiedName || pipeline.name;
  return h("div", { class: "flex min-w-0 flex-col" }, [
    props.interactive
      ? h(
          "button",
          {
            class: "block max-w-full truncate text-left font-medium hover:underline",
            title: name,
            type: "button",
            onClick: () => {
              if (fqn) {
                emit("rowActivate", fqn);
              }
            },
          },
          name
        )
      : fqn
        ? h(
            RouterLink,
            {
              class: "block max-w-full truncate font-medium hover:underline",
              title: name,
              to: `/ontology/pipelines/${encodeURIComponent(fqn)}`,
            },
            () => name
          )
        : h("span", { class: "truncate font-medium" }, name),
    h(
      "span",
      { class: "truncate text-xs text-muted-foreground", title: pipeline.name },
      pipeline.name
    ),
  ]);
}

const columns: ColumnDef<IngestionPipelineEntity>[] = [
  {
    cell: ({ row }) => renderNameCell(row.original),
    header: "名称",
    id: "name",
    size: 220,
  },
  {
    cell: ({ row }) => renderLatestStatusCell(row.original),
    header: "最近执行状态",
    id: "latestStatus",
    size: 140,
  },
  {
    cell: ({ row }) => renderLatestTimeCell(row.original),
    header: "最近执行时间",
    id: "latestTime",
    size: 160,
  },
];

const pipelinesTable = useDataTable<IngestionPipelineEntity>({
  columns,
  remoteFetchFn: fetchRows,
});

watch(
  serviceFqn,
  () => {
    afterCursor.value = undefined;
    void pipelinesTable.refresh(true);
  },
  { immediate: true }
);

async function fetchRows({
  page,
  page_size,
  signal,
}: {
  page: number;
  page_size: number;
  signal: AbortSignal;
}): Promise<SuccessExtra<IngestionPipelineEntity[]>> {
  const response = await metadataClient.api.settingsServices.listIngestionPipelines({
    after: page > 1 ? afterCursor.value : undefined,
    fields: INGESTION_PIPELINE_FIELDS,
    limit: page_size,
    service: serviceFqn(),
    serviceType: "pipelineService",
    signal,
  });
  afterCursor.value = response.paging?.after;
  emit("countChange", response.paging?.total ?? response.data.length);
  void loadRunHistories(response.data);
  return {
    data: response.data,
    page,
    page_size,
    total: response.paging?.total ?? response.data.length,
  };
}

async function loadRunHistories(pipelines: IngestionPipelineEntity[]) {
  const batchId = ++runHistoryBatchId;
  const next = new Map<string, PipelineStatus[]>();
  const results = await Promise.allSettled(
    pipelines
      .filter((pipeline) => pipeline.fullyQualifiedName)
      .map(async (pipeline) => {
        const response = await metadataClient.api.settingsServices.getPipelineRunHistory(
          pipeline.fullyQualifiedName ?? "",
          { limit: 5 }
        );
        return { key: rowKey(pipeline), runs: response.data ?? [] };
      })
  );
  for (const result of results) {
    if (result.status === "fulfilled") {
      next.set(result.value.key, result.value.runs);
    }
  }
  if (batchId !== runHistoryBatchId) {
    return;
  }
  runHistories.value = next;
}

function latestRun(pipeline: IngestionPipelineEntity): PipelineStatus | undefined {
  const runs = runHistories.value.get(rowKey(pipeline));
  if (runs?.length) {
    return [...runs]
      .sort((a, b) => (a.timestamp ?? a.startDate ?? 0) - (b.timestamp ?? b.startDate ?? 0))
      .at(-1);
  }
  // 运行记录缺失回退 payload.pipelineStatuses（fields 已随列表返回）
  return pipeline.pipelineStatuses;
}

function runState(run: PipelineStatus | undefined): string {
  if (!run) {
    return "";
  }
  if (typeof run.pipelineState === "string" && run.pipelineState) {
    return run.pipelineState;
  }
  const entries = run.executionStatus;
  if (Array.isArray(entries) && entries.length) {
    const last = entries.at(-1) as Record<string, unknown> | undefined;
    return String(last?.executionStatus ?? "");
  }
  return "";
}

function stateLabel(state: string) {
  const normalized = state.trim();
  if (!normalized) {
    return "未执行";
  }
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function pipelineStateClass(state: string) {
  switch (state.toLowerCase()) {
    case "success":
      return "border-transparent bg-emerald-600 text-white";
    case "failed":
      return "border-transparent bg-red-600 text-white";
    case "partialsuccess":
      return "border-transparent bg-amber-600 text-white";
    case "running":
      return "border-transparent bg-blue-600 text-white";
    default:
      return "border-transparent bg-muted text-muted-foreground";
  }
}

function renderLatestStatusCell(pipeline: IngestionPipelineEntity) {
  const state = runState(latestRun(pipeline));
  return h(
    Badge,
    {
      class: ["h-6 px-2 leading-5 rounded-lg", pipelineStateClass(state)],
      variant: "default",
    },
    () => stateLabel(state)
  );
}

function renderLatestTimeCell(pipeline: IngestionPipelineEntity) {
  const run = latestRun(pipeline);
  const time = run?.timestamp ?? run?.startDate ?? run?.endDate;
  return h("span", { class: "text-sm text-muted-foreground" }, formatDateTime(time));
}
</script>
