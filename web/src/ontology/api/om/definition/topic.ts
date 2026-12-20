import { request } from "../metadata-client";
import type {
  TopicDetailParams,
  TopicSampleDataResponse,
} from "../schemas";

const API_PREFIX = "/api/v1";
const TOPIC_DETAIL_FIELDS = "owners,tags,domains,followers";

function encodeFqn(fqn: string) {
  return encodeURIComponent(fqn);
}

/**
 * 主题客户端（元数据中心服务详情页族批 C）。
 * by-name 详情 payload 直出 schema/config（OM 原生字段不在保留键/重字段
 * 清单，批 A2 核对结论）；样本数据走既有 topics/{id}/sampleData 只读面。
 */
export const topic = {
  getTopicByFqn: (fqn: string, params: TopicDetailParams = {}) =>
    request<Record<string, unknown>>(
      `${API_PREFIX}/topics/name/${encodeFqn(fqn)}?fields=${encodeURIComponent(
        params.fields ?? TOPIC_DETAIL_FIELDS
      )}&include=all&includeRelations=owners:non-deleted`,
      { signal: params.signal }
    ),
  getTopicSampleData: (id: string, params: { rowLimit?: number; signal?: AbortSignal } = {}) =>
    request<TopicSampleDataResponse>(
      `${API_PREFIX}/topics/${encodeURIComponent(id)}/sampleData?rowLimit=${params.rowLimit ?? 25}`,
      { signal: params.signal }
    ),
};
