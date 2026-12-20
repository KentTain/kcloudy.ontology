import {
  ArchiveIcon,
  BrainCircuitIcon,
  FolderIcon,
  LayoutDashboardIcon,
  type LucideIcon,
  MessageSquareIcon,
  SearchIcon,
  ServerIcon,
  WorkflowIcon,
} from "lucide-vue-next";
import type { Component } from "vue";

import type { ServiceCategory, SettingsServiceTab } from "@/ontology/api/om";
import type { ServiceAssetTab } from "./common/service-detail/service-detail-utils";
import DashboardServiceDetailPage from "./dashboard-service/DashboardServiceDetailPage.vue";
import DriveServiceDetailPage from "./drive-service/DriveServiceDetailPage.vue";
import MetadataServiceDetailPage from "./metadata-service/MetadataServiceDetailPage.vue";
import StorageServiceDetailPage from "./storage-service/StorageServiceDetailPage.vue";
import MessagingServiceDetailPage from "./messaging-service/MessagingServiceDetailPage.vue";
import MlModelServiceDetailPage from "./ml-model-service/MlModelServiceDetailPage.vue";
import PipelineServiceDetailPage from "./pipeline-service/PipelineServiceDetailPage.vue";
import SearchServiceDetailPage from "./search-service/SearchServiceDetailPage.vue";

export interface ServiceDetailCategoryConfig {
  /** 搜索索引为空串时资产 tab 呈空态说明 */
  assetEmptyText?: string;
  assetEntityType: string;
  assetLabel: string;
  assetSearchIndex: string;
  assetTab: ServiceAssetTab;
  breadcrumbLabel: string;
  /** 专属详情页组件（注册后替代 GenericServiceDetailPage；databases/api 仍走硬编码分支） */
  detailComponent?: Component;
  icon: LucideIcon;
  serviceCategory: ServiceCategory;
  serviceType: string;
  tab: SettingsServiceTab;
}

export const serviceDetailCategoryConfigs: Partial<
  Record<SettingsServiceTab, ServiceDetailCategoryConfig>
> = {
  messaging: {
    assetEntityType: "topic",
    assetLabel: "主题",
    assetSearchIndex: "topic_search_index",
    assetTab: "topics",
    breadcrumbLabel: "消息队列",
    detailComponent: MessagingServiceDetailPage,
    icon: MessageSquareIcon,
    serviceCategory: "messagingServices",
    serviceType: "messagingService",
    tab: "messaging",
  },
  dashboards: {
    assetEntityType: "dashboard",
    assetLabel: "仪表板",
    assetSearchIndex: "dashboard_search_index",
    assetTab: "dashboards",
    breadcrumbLabel: "仪表板",
    detailComponent: DashboardServiceDetailPage,
    icon: LayoutDashboardIcon,
    serviceCategory: "dashboardServices",
    serviceType: "dashboardService",
    tab: "dashboards",
  },
  pipelines: {
    assetEntityType: "pipeline",
    assetLabel: "管线",
    assetSearchIndex: "pipeline_search_index",
    assetTab: "pipelines",
    breadcrumbLabel: "工作流",
    detailComponent: PipelineServiceDetailPage,
    icon: WorkflowIcon,
    serviceCategory: "pipelineServices",
    serviceType: "pipelineService",
    tab: "pipelines",
  },
  "ml-models": {
    assetEntityType: "mlModel",
    assetLabel: "模型",
    assetSearchIndex: "mlmodel_search_index",
    assetTab: "mlModels",
    breadcrumbLabel: "机器学习模型",
    detailComponent: MlModelServiceDetailPage,
    icon: BrainCircuitIcon,
    serviceCategory: "mlmodelServices",
    serviceType: "mlModelService",
    tab: "ml-models",
  },
  storages: {
    assetEntityType: "container",
    assetLabel: "容器",
    assetSearchIndex: "container_search_index",
    assetTab: "containers",
    breadcrumbLabel: "存储",
    detailComponent: StorageServiceDetailPage,
    icon: ArchiveIcon,
    serviceCategory: "storageServices",
    serviceType: "storageService",
    tab: "storages",
  },
  search: {
    assetEntityType: "searchIndex",
    assetLabel: "搜索索引",
    assetSearchIndex: "search_entity_search_index",
    assetTab: "searchIndexes",
    breadcrumbLabel: "搜索",
    detailComponent: SearchServiceDetailPage,
    icon: SearchIcon,
    serviceCategory: "searchServices",
    serviceType: "searchService",
    tab: "search",
  },
  metadata: {
    assetEmptyText:
      "元数据服务是外部元数据平台的同步通道，暂无独立资产面；同步的资产归属其来源服务。",
    assetEntityType: "",
    assetLabel: "同步资产",
    assetSearchIndex: "",
    assetTab: "syncAssets",
    breadcrumbLabel: "元数据",
    detailComponent: MetadataServiceDetailPage,
    icon: ServerIcon,
    serviceCategory: "metadataServices",
    serviceType: "metadataService",
    tab: "metadata",
  },
  drives: {
    assetEntityType: "directory",
    assetLabel: "目录",
    assetSearchIndex: "directory_search_index",
    assetTab: "directories",
    breadcrumbLabel: "驱动器",
    detailComponent: DriveServiceDetailPage,
    icon: FolderIcon,
    serviceCategory: "driveServices",
    serviceType: "driveService",
    tab: "drives",
  },
};
