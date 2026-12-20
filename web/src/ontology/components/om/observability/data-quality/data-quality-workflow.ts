import {
  type CreateIngestionPipelinePayload,
  metadataClient,
  type TestSuite,
} from "@/ontology/api/om";

export type SchedulePeriod = "hour" | "day" | "week" | "month" | "custom";

export interface DataQualityWorkflowState {
  cron: string;
  dom: string;
  dow: string;
  enableDebugLog: boolean;
  enabled: boolean;
  hour: string;
  min: string;
  pipelineName: string;
  raiseOnError: boolean;
  selectedPeriod: SchedulePeriod;
}

export interface CreateTestSuitePipelineInput {
  testCases?: string[];
  testSuite: Pick<TestSuite, "fullyQualifiedName" | "id"> & { name?: string };
  workflow: DataQualityWorkflowState;
}

export const DEFAULT_TEST_SUITE_CRON = "0 0 * * *";

const CRON_COMBINATIONS: Record<Exclude<SchedulePeriod, "custom">, RegExp> = {
  day: /^(\d{1,2}\s){2}(\*\s){2}\*$/,
  hour: /^\d{1,2}\s(\*\s){3}\*$/,
  month: /^(\d{1,2}\s){3}\*\s\*$/,
  week: /^(\d{1,2}\s){2}(\*\s){2}\d{1,2}$/,
};

const MINUTE_PATTERN =
  /^(\*|\*\/\d+|([0-5]?\d)(-([0-5]?\d))?(\/\d+)?(,([0-5]?\d)(-([0-5]?\d))?(\/\d+)?)*)$/;
const HOUR_PATTERN =
  /^(\*|\*\/\d+|([01]?\d|2[0-3])(-([01]?\d|2[0-3]))?(\/\d+)?(,([01]?\d|2[0-3])(-([01]?\d|2[0-3]))?(\/\d+)?)*)$/;
const DAY_OF_MONTH_PATTERN =
  /^(\*|\*\/\d+|([1-9]|[12]\d|3[01])(-([1-9]|[12]\d|3[01]))?(\/\d+)?(,([1-9]|[12]\d|3[01])(-([1-9]|[12]\d|3[01]))?(\/\d+)?)*)$/;
const MONTH_PATTERN =
  /^(\*|\*\/\d+|([1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(-([1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC))?(\/\d+)?(,([1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)(-([1-9]|1[0-2]|JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC))?(\/\d+)?)*)$/i;
const DAY_OF_WEEK_PATTERN =
  /^(\*|\*\/\d+|([0-6]|SUN|MON|TUE|WED|THU|FRI|SAT)(-([0-6]|SUN|MON|TUE|WED|THU|FRI|SAT))?(\/\d+)?(,([0-6]|SUN|MON|TUE|WED|THU|FRI|SAT)(-([0-6]|SUN|MON|TUE|WED|THU|FRI|SAT))?(\/\d+)?)*)$/i;

export function createDefaultWorkflowState(enabled = false): DataQualityWorkflowState {
  return {
    cron: DEFAULT_TEST_SUITE_CRON,
    dom: "*",
    dow: "*",
    enableDebugLog: false,
    enabled,
    hour: "0",
    min: "0",
    pipelineName: "",
    raiseOnError: true,
    selectedPeriod: "day",
  };
}

export function getCronFromWorkflow(state: DataQualityWorkflowState) {
  switch (state.selectedPeriod) {
    case "hour":
      return `${state.min} * * * *`;
    case "day":
      return `${state.min} ${state.hour} * * *`;
    case "week":
      return `${state.min} ${state.hour} * * ${state.dow}`;
    case "month":
      return `${state.min} ${state.hour} ${state.dom} * *`;
    case "custom":
      return state.cron;
  }
}

export function getSchedulePeriod(cron: string): SchedulePeriod {
  for (const [period, pattern] of Object.entries(CRON_COMBINATIONS)) {
    if (pattern.test(cron)) {
      return period as SchedulePeriod;
    }
  }
  return "custom";
}

export function validateCron(value: string) {
  const trimmedValue = value.trim();
  if (!trimmedValue) return "Cron 为必填项";

  const cronParts = trimmedValue.split(/\s+/);
  if (cronParts.length !== 5) {
    return "Cron 表达式必须包含 5 个字段：分钟 小时 月内日期 月份 周内日期";
  }

  const [minute = "", hour = "", dayOfMonth = "", month = "", dayOfWeek = ""] = cronParts;
  if (!MINUTE_PATTERN.test(minute)) return "Cron 的分钟字段无效";
  if (!HOUR_PATTERN.test(hour)) return "Cron 的小时字段无效";
  if (!DAY_OF_MONTH_PATTERN.test(dayOfMonth)) return "Cron 的月内日期字段无效";
  if (!MONTH_PATTERN.test(month)) return "Cron 的月份字段无效";
  if (!DAY_OF_WEEK_PATTERN.test(dayOfWeek)) return "Cron 的周内日期字段无效";
  if (!/^\d{1,2}$/.test(minute)) {
    return "Cron 调度过于频繁，请选择至少 1 小时间隔";
  }

  return "";
}

export function describeCron(cron: string) {
  const parts = cron.trim().split(/\s+/);
  if (parts.length !== 5) return cron ? `Cron: ${cron}` : "";

  const [minute = "", hour = "", dom = "", month = "", dow = ""] = parts;
  if (!/^\d{1,2}$/.test(minute)) return `Cron: ${cron}`;

  const minuteLabel = `0${minute}`.slice(-2);
  if (hour === "*" && dom === "*" && month === "*" && dow === "*") {
    return `每小时第 ${minuteLabel} 分运行`;
  }
  if (/^\d{1,2}$/.test(hour) && dom === "*" && month === "*" && dow === "*") {
    return `每天 ${formatHour(hour)}:${minuteLabel} 运行`;
  }
  if (/^\d{1,2}$/.test(hour) && dom === "*" && month === "*" && /^\d$/.test(dow)) {
    return `每周${["日", "一", "二", "三", "四", "五", "六"][Number(dow)] ?? ""} ${formatHour(hour)}:${minuteLabel} 运行`;
  }
  if (/^\d{1,2}$/.test(hour) && /^\d{1,2}$/.test(dom) && month === "*" && dow === "*") {
    return `每月 ${dom} 日 ${formatHour(hour)}:${minuteLabel} 运行`;
  }

  return `Cron: ${cron}`;
}

export function normalizeWorkflowCronState(
  state: DataQualityWorkflowState,
  values: Partial<DataQualityWorkflowState>
) {
  const next = { ...state, ...values };
  const cronParts = next.cron?.trim().split(/\s+/);
  next.min = Number.isNaN(Number(next.min)) ? "0" : next.min;
  next.hour = Number.isNaN(Number(next.hour)) ? "0" : next.hour;

  if (next.selectedPeriod === "week") {
    next.dow = Number.isNaN(Number(next.dow)) ? "1" : next.dow;
    next.dom = "*";
  } else if (next.selectedPeriod === "month") {
    next.dom = Number.isNaN(Number(next.dom)) ? "1" : next.dom;
    next.dow = "*";
  } else if (next.selectedPeriod === "custom") {
    next.min = cronParts?.[0] ?? "0";
    next.hour = cronParts?.[1] ?? "0";
    next.dom = cronParts?.[2] ?? "*";
    next.dow = cronParts?.[4] ?? "*";
  }

  next.cron = getCronFromWorkflow(next);
  return next;
}

export async function hasTestSuitePipeline(testSuiteFqn?: string) {
  if (!testSuiteFqn) return false;
  const response = await metadataClient.api.settingsServices.listIngestionPipelines({
    limit: 1,
    pipelineType: ["TestSuite"],
    serviceType: "testSuite",
    testSuite: testSuiteFqn,
  });
  return (response.paging?.total ?? response.data.length) > 0;
}

export function buildTestSuitePipelinePayload({
  testCases,
  testSuite,
  workflow,
}: CreateTestSuitePipelineInput): CreateIngestionPipelinePayload {
  if (!testSuite.id) {
    throw new Error("测试集缺少 ID，无法创建工作流");
  }

  const testSuiteName = testSuite.fullyQualifiedName || testSuite.name || "";
  const fallbackName = getIngestionName(testSuiteName);
  const displayName = workflow.pipelineName.trim() || fallbackName;
  const config: Record<string, unknown> = {
    entityFullyQualifiedName: testSuiteName,
    type: "TestSuite",
  };
  if (testCases?.length) {
    config.testCases = testCases;
  }

  return {
    airflowConfig: {
      scheduleInterval: getCronFromWorkflow(workflow).trim(),
    },
    displayName,
    loggerLevel: workflow.enableDebugLog ? "DEBUG" : "INFO",
    name: generateUuid(),
    pipelineType: "TestSuite",
    raiseOnError: workflow.raiseOnError,
    service: {
      id: testSuite.id,
      type: "testSuite",
    },
    sourceConfig: {
      config,
    },
  };
}

export async function createAndDeployTestSuitePipeline(input: CreateTestSuitePipelineInput) {
  const pipeline = await metadataClient.api.settingsServices.createIngestionPipeline(
    buildTestSuitePipelinePayload(input)
  );

  try {
    const status = await metadataClient.api.settingsServices.getAirflowStatus();
    if (status.successful === false || status.status === "unavailable") {
      return { deployed: false, pipeline };
    }
    if (pipeline.id) {
      await metadataClient.api.settingsServices.deployIngestionPipeline(pipeline.id);
      return { deployed: true, pipeline };
    }
  } catch {
    return { deployed: false, pipeline };
  }

  return { deployed: false, pipeline };
}

export function validateWorkflow(state: DataQualityWorkflowState) {
  if (!state.enabled) return "";
  const cron = getCronFromWorkflow(state).trim();
  const cronError = validateCron(cron);
  if (cronError) return cronError;
  if (state.pipelineName.trim().length > 256) {
    return "工作流名称不能超过 256 个字符";
  }
  return "";
}

function formatHour(value: string) {
  return `0${value}`.slice(-2);
}

function getIngestionName(name: string) {
  return `${replaceAllSpecialCharWithUnderscore(name)}_test_suite`;
}

function replaceAllSpecialCharWithUnderscore(value: string) {
  return value.replace(/[^a-zA-Z0-9]+/g, "_").replace(/^_+|_+$/g, "");
}

function generateUuid() {
  if (globalThis.crypto?.randomUUID) {
    return globalThis.crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (char) => {
    const random = Math.floor(Math.random() * 16);
    const value = char === "x" ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
}
