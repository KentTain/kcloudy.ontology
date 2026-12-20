/**
 * 连接库右内容区行选中回调（provide/inject，CR-20261111-03）
 *
 * 骨架层（connections/index.vue）provide：嵌入详情内的列表行点击 →
 * 树内选中对应节点 + 右内容切换；inject 方未拿到回调（旧整页形态）时
 * 保持既有跳转行为。
 */

import type { InjectionKey } from "vue";

import type { SettingsServiceTab } from "@/ontology/api/om";
import type { ConnectionNodeKind } from "@/ontology/components/om/settings/services/connection-type-registry";

export type ConnectionSelectNodeFn = (
  kind: ConnectionNodeKind,
  fqn: string,
  typeTab: SettingsServiceTab
) => void;

export const CONNECTION_SELECT_NODE_KEY: InjectionKey<ConnectionSelectNodeFn> =
  Symbol("connection-select-node");
