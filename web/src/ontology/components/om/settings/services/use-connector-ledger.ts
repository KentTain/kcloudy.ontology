import { ref } from "vue";

import { type ConnectorStatus, listConnectors } from "@/ontology/api/catalog/pipeline";

const connectors = ref<ConnectorStatus[]>([]);
let ledgerPromise: Promise<void> | undefined;

export function connectorNameForServiceType(serviceType?: string) {
  return serviceType?.trim().toLowerCase() || undefined;
}

export function statusFor(serviceType?: string): ConnectorStatus | undefined {
  const name = connectorNameForServiceType(serviceType);
  if (!name) {
    return undefined;
  }
  return connectors.value.find((item) => item.name === name);
}

/** 添加服务门禁：与 ConnectorStatusBadge 同源（ledger 探测依赖可导入性）；台账未覆盖视同就绪（与后端 require_connector 放行语义一致） */
export function isConnectorReady(
  serviceType: string | undefined,
  ledger: ConnectorStatus[]
): boolean {
  if (!serviceType?.trim()) {
    return false;
  }
  if (serviceType.startsWith("Custom")) {
    return true;
  }
  const status = ledger.find((item) => item.name === connectorNameForServiceType(serviceType));
  return status ? status.status === "ready" : true;
}

export function useConnectorLedger() {
  if (!ledgerPromise) {
    ledgerPromise = listConnectors()
      .then((items) => {
        connectors.value = items;
      })
      .catch(() => {
        connectors.value = [];
      });
  }
  return { connectors };
}
