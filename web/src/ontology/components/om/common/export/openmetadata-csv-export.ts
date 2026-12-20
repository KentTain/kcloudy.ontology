import type { OpenMetadataCsvExportResponse } from "@/ontology/api/om";

/**
 * OM CSV 导出（Alon 移植 · 去 socket 化适配）。
 *
 * 源实现经 Socket.IO（/api/v1/push/feed 的 csvExportChannel）接收异步导出
 * 进度并下载；本项目后端 exportAsync 为**同步等价端点**（直接返回 CSV 文本，
 * 见迁移记录阶段 1 降级台账），无需实时通道——导出统一走
 * {@link runCsvExportSync}：拉取即下载。
 *
 * `createOpenMetadataCsvExportSocket` 保留签名但为立即就绪的桩（消费方
 * 详情页族随批 1 迁移时改用 runCsvExportSync，桩仅兜底编译期兼容）。
 */

const DEFAULT_CONNECT_TIMEOUT_MS = 8000;

export function createOpenMetadataCsvExportSocket({
  onMessage,
}: {
  onMessage: (message: OpenMetadataCsvExportResponse) => void;
  userId: string;
}) {
  void onMessage; // 桩：同步后端无通道消息
  return {
    close() {},
    isConnected() {
      return true;
    },
    socket: undefined,
    waitUntilConnected(_timeoutMs = DEFAULT_CONNECT_TIMEOUT_MS) {
      return Promise.resolve();
    },
  };
}

export function defaultOpenMetadataExportFileName(value: string) {
  return `${safeExportFileName(value)}_${currentIsoDateForFileName()}`;
}

export function downloadCsv(content: string, fileName: string) {
  const blob = new Blob([content], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.style.visibility = "hidden";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

/**
 * 同步导出：拉取 exportAsync 文本响应并直接下载。
 *
 * @param fetchCsv 返回 CSV 文本的请求（后端 exportAsync 同步等价端点）
 * @param fileName 不含扩展名的导出基底名（自动补日期与 .csv）
 */
export async function runCsvExportSync(options: {
  fetchCsv: () => Promise<string>;
  fileName: string;
  onStart?: () => void;
  onDone?: () => void;
}) {
  const { fetchCsv, fileName, onStart, onDone } = options;
  onStart?.();
  try {
    const content = await fetchCsv();
    if (!content || typeof content !== "string") {
      throw new Error("导出响应为空或非文本");
    }
    downloadCsv(content, `${defaultOpenMetadataExportFileName(fileName)}.csv`);
    return content;
  } finally {
    onDone?.();
  }
}

export function safeExportFileName(value: string) {
  return (value || "export")
    .trim()
    .replace(/[\\/:*?"<>|]+/g, "_")
    .replace(/\s+/g, "_");
}

function currentIsoDateForFileName() {
  return new Date()
    .toISOString()
    .replaceAll(":", "-")
    .replace(/\.\d{3}Z$/, "Z");
}
