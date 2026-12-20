<script lang="ts" setup>
/**
 * 连接库右内容区分发：按树选中节点类型渲染（CR-20261111-02 全类型）
 * - type:: / 非法节点 → 类型页（SettingsServicesPage）
 * - service:: → 按类型分发服务详情（databases→专属 / api→专属 / 其余→Generic config 驱动）
 * - 资产节点（database/databaseSchema/table）→ 各自专属详情面板
 * - 其余资产节点（topic/pipeline/…）→ 通用资产轻面板（概要 + 整页打开）
 */
import { computed } from "vue";

import type { SettingsServiceTab } from "@/ontology/api/om";
import EntityAssetPanel from "@/ontology/components/om/connections/EntityAssetPanel.vue";
import ApiServiceDetailPage from "@/ontology/components/om/settings/services/api-service/ApiServiceDetailPage.vue";
import GenericServiceDetailPage from "@/ontology/components/om/settings/services/common/service-detail/GenericServiceDetailPage.vue";
import { type ParsedConnectionNode } from "@/ontology/components/om/settings/services/connection-type-registry";
import DatabaseServiceDetailPage from "@/ontology/components/om/settings/services/database-service/DatabaseServiceDetailPage.vue";
import DatabaseDetailPage from "@/ontology/components/om/settings/services/database-service/database-details/DatabaseDetailPage.vue";
import DatabaseSchemaDetailPage from "@/ontology/components/om/settings/services/database-service/database-schema-details/DatabaseSchemaDetailPage.vue";
import DatabaseTableDetailPanel from "@/ontology/components/om/settings/services/database-service/database-table-details/DatabaseTableDetailPanel.vue";
import SettingsServicesPage from "@/ontology/components/om/settings/services/SettingsServicesPage.vue";
import { serviceDetailCategoryConfigs } from "@/ontology/components/om/settings/services/service-detail-category-configs";
import PipelineDetailPage from "@/ontology/components/om/settings/services/pipeline-service/PipelineDetailPage.vue";
import DashboardDetailPage from "@/ontology/components/om/settings/services/dashboard-service/DashboardDetailPage.vue";
import ContainerDetailPage from "@/ontology/components/om/settings/services/storage-service/ContainerDetailPage.vue";
import SearchIndexDetailPage from "@/ontology/components/om/settings/services/search-service/SearchIndexDetailPage.vue";
import MlModelDetailPage from "@/ontology/components/om/settings/services/ml-model-service/MlModelDetailPage.vue";
import TopicDetailPage from "@/ontology/components/om/settings/services/messaging-service/TopicDetailPage.vue";

const props = defineProps<{
  /** 节点层页签回退（?type= 同源） */
  fallbackTab: SettingsServiceTab;
  /** 当前选中节点（?node= 解析结果） */
  node: ParsedConnectionNode | null;
}>();

const contentTab = computed<SettingsServiceTab>(() => props.node?.tab ?? props.fallbackTab);
/** 服务节点详情页：databases/api 硬编码专属，注册 detailComponent 的类别走专属组件，其余 Generic（缺失回落类型页） */
const genericConfig = computed(() =>
  props.node?.kind === "service"
    ? (serviceDetailCategoryConfigs[contentTab.value] ?? undefined)
    : undefined
);
const showTypePage = computed(
  () =>
    !props.node ||
    props.node.kind === "type" ||
    (props.node.kind === "service" &&
      contentTab.value !== "databases" &&
      contentTab.value !== "api" &&
      !genericConfig.value)
);
</script>

<template>
  <SettingsServicesPage v-if="showTypePage" :tab="contentTab" embedded />
  <DatabaseServiceDetailPage v-else-if="node?.kind === 'service' && contentTab === 'databases'" :fqn="node.fqn ?? ''" embedded />
  <ApiServiceDetailPage v-else-if="node?.kind === 'service' && contentTab === 'api'" :fqn="node.fqn ?? ''" embedded />
  <component
    :is="genericConfig?.detailComponent"
    v-else-if="node?.kind === 'service' && genericConfig?.detailComponent"
    :fqn="node.fqn ?? ''"
    embedded />
  <GenericServiceDetailPage
    v-else-if="node?.kind === 'service' && genericConfig"
    :config="genericConfig"
    :fqn="node.fqn ?? ''"
    embedded />
  <DatabaseDetailPage v-else-if="node?.kind === 'database'" :fqn="node.fqn ?? ''" embedded />
  <DatabaseSchemaDetailPage v-else-if="node?.kind === 'databaseSchema'" :fqn="node.fqn ?? ''" embedded />
  <DatabaseTableDetailPanel v-else-if="node?.kind === 'table'" :fqn="node.fqn ?? ''" embedded />
  <!-- 工作流详情（元数据中心服务详情页族批 B3）：服务资产页签行点击 selectNode 进入 -->
  <PipelineDetailPage v-else-if="node?.kind === 'pipeline'" :fqn="node.fqn ?? ''" embedded />
  <!-- 主题详情（元数据中心服务详情页族批 C3）：服务资产页签行点击 selectNode 进入 -->
  <TopicDetailPage v-else-if="node?.kind === 'topic'" :fqn="node.fqn ?? ''" embedded />
  <!-- 仪表板详情（元数据中心详情页族第二批 批 A）：服务资产页签行点击 selectNode 进入 -->
  <DashboardDetailPage v-else-if="node?.kind === 'dashboard'" :fqn="node.fqn ?? ''" embedded />
  <!-- 模型详情（元数据中心详情页族第二批 批 B）：服务资产页签行点击 selectNode 进入 -->
  <MlModelDetailPage v-else-if="node?.kind === 'mlmodel'" :fqn="node.fqn ?? ''" embedded />
  <!-- 容器详情（元数据中心详情页族第三批 批 A）：服务资产页签行点击 selectNode 进入 -->
  <ContainerDetailPage v-else-if="node?.kind === 'container'" :fqn="node.fqn ?? ''" embedded />
  <!-- 搜索索引详情（元数据中心详情页族第三批 批 B）：服务资产页签行点击 selectNode 进入 -->
  <SearchIndexDetailPage v-else-if="node?.kind === 'searchIndex'" :fqn="node.fqn ?? ''" embedded />
  <EntityAssetPanel v-else-if="node?.entityType" :entity-type="node.entityType" :fqn="node.fqn ?? ''" />
  <SettingsServicesPage v-else :tab="contentTab" embedded />
</template>
