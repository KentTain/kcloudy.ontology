import { definition } from "./definition";

/** 与本项目 apiClient（axios 信封）隔离的 Metadata（OM 契约）API 客户端。 */
export const metadataClient = {
  api: definition,
};

export * from "./metadata-client";
export * from "./models/metadata-asset";
export * from "./schemas";
