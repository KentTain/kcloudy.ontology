<script setup lang="ts">
/**
 * 摄取管线 tab（服务详情系）：按 D5 核对结论前端过滤——list 端点无
 * service 参数，拉全量后按 payload service 引用匹配本服务。tab 内只读 +
 * 运维面板跳转定位（deploy/trigger/kill/日志运维动作留在 PipelinePage）。
 */
import { ExternalLink } from "@lucide/vue";
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";

import { Badge, Button } from "@/components";
import {
  type ConnectorStatus,
  type IngestionPipeline,
  listConnectors,
  listIngestionPipelines,
} from "@/ontology/api/catalog/pipeline";
import ConnectorStatusBadge from "@/ontology/components/catalog/ConnectorStatusBadge.vue";

const props = defineProps<{
  entityType: string;
  fqn: string;
  entity: Record<string, unknown>;
}>();

const loading = ref(true);
const pipelines = ref<IngestionPipeline[]>([]);
const connectors = ref<ConnectorStatus[]>([]);

/** 管线 payload 的服务引用名（service.name/fqn 优先，兼容 sourceConfig.serviceName） */
function serviceRefName(pipeline: IngestionPipeline): string | undefined {
  return (
    pipeline.service?.name ??
    pipeline.service?.fullyQualifiedName ??
    ((pipeline.sourceConfig?.config as Record<string, unknown> | undefined)?.serviceName as
      | string
      | undefined)
  );
}

/** 管线连接器目录名（sourceConfig.config.type） */
function pipelineConnector(pipeline: IngestionPipeline): string | undefined {
  const config = pipeline.sourceConfig?.config as Record<string, unknown> | undefined;
  return typeof config?.type === "string" ? config.type : undefined;
}

const refCandidates = computed(() => [props.fqn, String(props.entity.name ?? "")].filter(Boolean));

async function loadPipelines() {
  try {
    const all = await listIngestionPipelines();
    pipelines.value = all.filter((pipeline) => {
      const refName = serviceRefName(pipeline);
      return refName ? refCandidates.value.includes(refName) : false;
    });
  } catch {
    pipelines.value = [];
  } finally {
    loading.value = false;
  }
}

/** 连接器台账失败静默（徽标降级「未知」） */
async function loadConnectors() {
  try {
    connectors.value = await listConnectors();
  } catch {
    connectors.value = [];
  }
}

onMounted(() => {
  void loadPipelines();
  void loadConnectors();
});

function latestState(pipeline: IngestionPipeline): string {
  return pipeline.pipelineStatuses?.[0]?.state ?? "-";
}

function opsRoute(pipeline: IngestionPipeline): string {
  return `/ontology/pipelines?focus=${encodeURIComponent(pipeline.fullyQualifiedName || pipeline.name)}`;
}
</script>

<template>
  <div class="rounded-xl bg-card ring-1 ring-foreground/10 shadow-sm" data-testid="ingestion-tab">
    <div class="flex items-center justify-between border-b px-5 py-3 text-sm font-medium">
      <span>采集任务</span>
      <span class="text-xs font-normal text-muted-foreground">只读概览；运维动作在采集任务页执行</span>
    </div>

    <div class="px-5 py-4">
      <p v-if="loading" class="text-sm text-muted-foreground">采集任务列表加载中…</p>

      <p v-else-if="!pipelines.length" class="py-6 text-center text-sm text-muted-foreground" data-testid="ingestion-empty">
        该服务暂无关联采集任务；可在采集任务页新建并关联本服务
      </p>

      <template v-else>
        <ul class="divide-y text-sm" data-testid="ingestion-list">
          <li
            v-for="pipeline in pipelines"
            :key="pipeline.id"
            class="flex items-center justify-between gap-3 py-2"
            :data-testid="`ingestion-row-${pipeline.name}`"
          >
            <div class="min-w-0">
              <p class="truncate font-medium">{{ pipeline.displayName || pipeline.name }}</p>
              <p class="truncate text-xs text-muted-foreground">{{ pipeline.fullyQualifiedName }}</p>
            </div>
            <div class="flex shrink-0 items-center gap-2">
              <Badge variant="outline" class="h-6 px-2 leading-5 rounded-lg">
                {{ pipeline.pipelineType || "-" }}
              </Badge>
              <ConnectorStatusBadge
                :connector="pipelineConnector(pipeline)"
                :connectors="connectors"
              />
              <Badge
                variant="secondary"
                class="h-6 px-2 leading-5 rounded-lg"
                :data-testid="`ingestion-state-${pipeline.name}`"
              >
                {{ latestState(pipeline) }}
              </Badge>
              <RouterLink :to="opsRoute(pipeline)" :data-testid="`ingestion-open-${pipeline.name}`">
                <Button variant="ghost" size="sm">
                  <ExternalLink class="mr-1 h-4 w-4" /> 运维面板
                </Button>
              </RouterLink>
            </div>
          </li>
        </ul>
      </template>
    </div>
  </div>
</template>
