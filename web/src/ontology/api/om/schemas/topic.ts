/** 主题详情投影类型（元数据中心服务详情页族 批 C：schema 字段/config 载荷/样本数据） */

/** schema 字段条目（OM 2.0.7 Topic.fields 元素） */
export interface TopicSchemaField {
  dataType?: string;
  description?: string;
  displayName?: string;
  name: string;
  [key: string]: unknown;
}

/** 样本数据（OM 2.0.7 TopicSampleData：本地样本消息字符串数组） */
export interface TopicSampleData {
  messages?: string[];
}

export interface TopicSampleDataResponse {
  sampleData?: TopicSampleData;
}

export interface TopicDetailParams {
  fields?: string;
  signal?: AbortSignal;
}
