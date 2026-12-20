/**
 * workspace API 路径基座（双中心改造批 A6）
 *
 * 全部 /workspace/* 请求路径经 wsPath() 构造：自动拼当前应用段
 * /ontology/applications/{name}/workspace/...（与后端平移后路径对齐）。
 * 当前应用从 ontology-application store 读取；store 未激活（纯单测 mock
 * 等场景）回落 default，与后端缺省语义一致。
 */
import { useOntologyApplicationStore } from "@/ontology/stores/ontology-application";

export interface OntologyApplicationConfig {
  productDomains: string[];
  metadataSources: string[];
  linkedGlossaries: string[];
  /** 内置 lucide 图标键（P3-A 三态图标：iconFileId > iconKey > 首字占位） */
  iconKey?: string | null;
  /** 上传图标的个人文档库文件引用（document id） */
  iconFileId?: string | null;
}

function currentApplication(): string {
  try {
    return useOntologyApplicationStore().currentName || "default";
  } catch {
    return "default";
  }
}

export function wsPath(suffix: string, application?: string): string {
  const app = application ?? currentApplication();
  return `/ontology/api/v1/ontology/applications/${encodeURIComponent(app)}/workspace${suffix}`;
}
