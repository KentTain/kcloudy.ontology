<script lang="ts" setup>
import { Loader2Icon } from "lucide-vue-next";
import { computed, reactive, ref, watch } from "vue";
import { toast } from "vue-sonner";
import { Steps } from "@/components";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  type CreateIngestionPipelinePayload,
  type IngestionPipelineEntity,
  metadataClient,
  type PipelineType,
  type ServiceCategory,
  type ServiceEntity,
  type SettingsEntityReference,
} from "@/ontology/api/om";
import { buildJsonPatch } from "@/ontology/components/om/common/user-detail-utils";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import { getConnectionSchema } from "../../connection-schema-utils";
import { pipelineTypeDisplayName } from "../../services-options";
import { serviceEntityTypeForCategory } from "../service-detail/service-detail-utils";
import AgentExtractionForm from "./AgentExtractionForm.vue";
import AgentScheduleForm from "./AgentScheduleForm.vue";

type AgentStep = 1 | 2;
type FieldKind = "boolean" | "json" | "list" | "number" | "select" | "text" | "textarea";
type FilterSide = "excludes" | "includes";
type ScheduleMode = "on-demand" | "schedule";
type SchedulePeriod = "custom" | "day" | "hour" | "month" | "week";
type TagInputValue = string[] | string;
type WorkflowType =
  | "AutoClassification"
  | "ApiMetadata"
  | "DBT"
  | "DatabaseLineage"
  | "DatabaseMetadata"
  | "DatabaseUsage"
  | "Profiler";

interface WorkflowField {
  description?: string;
  key: string;
  kind: FieldKind;
  label: string;
  max?: number;
  min?: number;
  options?: SelectOption[];
  placeholder?: string;
  required?: boolean;
}

interface WorkflowFieldGroup {
  fields: WorkflowField[];
  title: string;
}

interface SelectOption {
  label: string;
  value: string;
}

interface FilterField {
  key: string;
  label: string;
}

interface ScheduleState {
  cron?: string;
  dom: string;
  dow: string;
  hour: string;
  min: string;
  selectedPeriod: SchedulePeriod;
}

interface WorkflowDraft {
  botPat: string;
  displayName: string;
  enableDebugLog: boolean;
  name: string;
  rootProcessingEngine?: Record<string, unknown>;
  sourceConfig: Record<string, unknown>;
}

const props = defineProps<{
  open: boolean;
  pipeline?: IngestionPipelineEntity;
  pipelineType: PipelineType | string;
  service: ServiceEntity;
  serviceCategory?: ServiceCategory;
}>();

const emit = defineEmits<{
  "update:open": [value: boolean];
  success: [];
}>();

const DEFAULT_SCHEDULE_CRON_DAILY = "0 0 * * *";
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

const userStore = useMetadataUserStore();
const activeStep = ref<AgentStep>(1);
const extractionFormRef = ref<InstanceType<typeof AgentExtractionForm>>();
const scheduleFormRef = ref<InstanceType<typeof AgentScheduleForm>>();
const saving = ref(false);
const workflowError = ref("");
const scheduleError = ref("");
const scheduleMode = ref<ScheduleMode>("schedule");
const retries = ref(0);
const raiseOnError = ref(true);
const workflowDraft = reactive<WorkflowDraft>({
  botPat: "",
  displayName: "",
  enableDebugLog: false,
  name: "",
  rootProcessingEngine: undefined,
  sourceConfig: {},
});
const jsonDrafts = reactive<Record<string, string>>({});
const jsonErrors = reactive<Record<string, string>>({});
const scheduleState = reactive<ScheduleState>({
  cron: DEFAULT_SCHEDULE_CRON_DAILY,
  dom: "*",
  dow: "*",
  hour: "0",
  min: "0",
  selectedPeriod: "day",
});

const normalizedPipelineType = computed(() => normalizePipelineType(props.pipelineType));
const isEdit = computed(() => Boolean(props.pipeline));
/** 响应面 botPat 掩码占位（后端 mask_pipeline_botpat）——存在即视为已配置 */
const botPatConfigured = computed(() => props.pipeline?.botPat === "******");
const pipelineTypeLabel = computed(() => pipelineTypeDisplayName(normalizedPipelineType.value));
const workflowType = computed(() =>
  workflowTypeForPipelineType(
    normalizedPipelineType.value,
    props.serviceCategory ?? "databaseServices"
  )
);
const isApiService = computed(
  () => (props.serviceCategory ?? "databaseServices") === "apiServices"
);
const isDbtPipeline = computed(() => normalizedPipelineType.value === "dbt");
const workflowFieldGroups = computed(() =>
  normalizeWorkflowFieldGroups(
    isApiService.value && normalizedPipelineType.value === "metadata"
      ? apiMetadataGroups
      : (workflowGroupsByType[normalizedPipelineType.value] ?? metadataGroups)
  )
);
const filterFields = computed(() =>
  filterFieldsForPipeline(normalizedPipelineType.value, props.serviceCategory ?? "databaseServices")
);
const currentCron = computed(() => getCron(scheduleState)?.trim() ?? "");
const cronPreview = computed(() => describeCron(currentCron.value));
const showMinuteSelect = computed(() =>
  ["hour", "day", "week", "month"].includes(scheduleState.selectedPeriod)
);
const showHourSelect = computed(() =>
  ["day", "week", "month"].includes(scheduleState.selectedPeriod)
);
const showWeekSelect = computed(() => scheduleState.selectedPeriod === "week");
const showMonthSelect = computed(() => scheduleState.selectedPeriod === "month");
const showCustomCron = computed(() => scheduleState.selectedPeriod === "custom");
const dbtConfigType = computed(() => {
  const source = workflowDraft.sourceConfig.dbtConfigSource;
  return isRecord(source) && typeof source.dbtConfigType === "string"
    ? source.dbtConfigType
    : "local";
});

const periodOptions: SelectOption[] = [
  { label: "小时", value: "hour" },
  { label: "日", value: "day" },
  { label: "周", value: "week" },
  { label: "月", value: "month" },
  { label: "自定义", value: "custom" },
];
const minuteOptions = rangeOptions(60);
const hourOptions = rangeOptions(24);
const dayInMonthOptions = Array.from({ length: 31 }, (_, index) => ({
  label: String(index + 1),
  value: String(index + 1),
}));
const weekOptions = [
  { label: "日", name: "周日", value: "0" },
  { label: "一", name: "周一", value: "1" },
  { label: "二", name: "周二", value: "2" },
  { label: "三", name: "周三", value: "3" },
  { label: "四", name: "周四", value: "4" },
  { label: "五", name: "周五", value: "5" },
  { label: "六", name: "周六", value: "6" },
];
const schedulerModes: Array<{
  description: string;
  title: string;
  value: ScheduleMode;
}> = [
  {
    description: "按固定周期自动运行代理。",
    title: "任务调度",
    value: "schedule" satisfies ScheduleMode,
  },
  {
    description: "不保存 cron，只通过手动触发运行。",
    title: "即时",
    value: "on-demand" satisfies ScheduleMode,
  },
];
const dbtConfigTypeOptions = [
  { label: "DBT Local", value: "local" },
  { label: "DBT HTTP", value: "http" },
  { label: "DBT Cloud", value: "cloud" },
  { label: "DBT S3", value: "s3" },
  { label: "DBT GCS", value: "gcs" },
  { label: "DBT Azure", value: "azure" },
];
const classificationLanguageOptions: SelectOption[] = [
  { label: "Any", value: "any" },
  { label: "English", value: "en" },
  { label: "Chinese", value: "zh" },
  { label: "Japanese", value: "ja" },
  { label: "Korean", value: "ko" },
  { label: "French", value: "fr" },
  { label: "German", value: "de" },
  { label: "Spanish", value: "es" },
  { label: "Russian", value: "ru" },
  { label: "Portuguese", value: "pt" },
  { label: "Italian", value: "it" },
  { label: "Dutch", value: "nl" },
  { label: "Swedish", value: "sv" },
  { label: "Danish", value: "da" },
  { label: "Finnish", value: "fi" },
  { label: "Norwegian", value: "no" },
];
const steps = [
  { title: "配置提取", description: "Workflow schema 参数" },
  { title: "任务调度时间间隔", description: "Cron、重试与错误策略" },
];
const extractionValues = computed(() => ({
  botPat: workflowDraft.botPat,
  displayName: workflowDraft.displayName,
  enableDebugLog: workflowDraft.enableDebugLog,
  name: workflowDraft.name,
}));
const scheduleValues = computed(() => ({
  raiseOnError: raiseOnError.value,
  retries: retries.value,
}));

function resetDialog() {
  activeStep.value = 1;
  workflowError.value = "";
  scheduleError.value = "";
  clearRecord(jsonErrors);
  clearRecord(jsonDrafts);

  const sourceConfig = props.pipeline?.sourceConfig?.config;
  const defaultSource = defaultWorkflowConfig(
    normalizedPipelineType.value,
    props.serviceCategory ?? "databaseServices"
  );
  workflowDraft.sourceConfig = cleanWorkflowData(
    normalizeSourceConfigForCapabilities({
      ...defaultSource,
      ...(isRecord(sourceConfig) ? sourceConfig : inheritedFilterConfig()),
      type: workflowType.value,
    })
  );
  const baseName = `${props.service.name}_${normalizedPipelineType.value}`.replace(
    /[^a-zA-Z0-9_]/g,
    "_"
  );
  workflowDraft.name = props.pipeline?.name || baseName;
  workflowDraft.displayName = props.pipeline?.displayName || baseName;
  workflowDraft.enableDebugLog = props.pipeline?.loggerLevel === "DEBUG";
  workflowDraft.rootProcessingEngine = props.pipeline?.processingEngine;
  workflowDraft.botPat = props.pipeline?.botPat ?? "";

  syncAllJsonDrafts();
  retries.value = props.pipeline?.airflowConfig?.retries ?? 0;
  raiseOnError.value = props.pipeline?.raiseOnError ?? true;
  const cron = props.pipeline
    ? props.pipeline.airflowConfig?.scheduleInterval
    : DEFAULT_SCHEDULE_CRON_DAILY;
  scheduleMode.value = cron ? "schedule" : "on-demand";
  applyScheduleState(getStateValue(cron || undefined, DEFAULT_SCHEDULE_CRON_DAILY));
}

async function nextStep() {
  if (!(await validateExtractionStep())) {
    return;
  }
  activeStep.value = 2;
}

function prevStep() {
  activeStep.value = 1;
}

function handleStepSelect(value: number) {
  if (value === 1) {
    activeStep.value = 1;
    return;
  }
  void nextStep();
}

async function saveAgent() {
  if (!(await validateExtractionStep()) || !(await validateScheduleForm())) {
    return;
  }
  if (!props.service.id) {
    toast.error("服务 ID 不存在，无法创建代理");
    return;
  }

  const sourceConfig = cleanWorkflowData(
    normalizeSourceConfigForCapabilities(workflowDraft.sourceConfig)
  );
  const scheduleInterval = scheduleMode.value === "schedule" ? currentCron.value : undefined;
  const airflowConfig = cleanObject({
    ...props.pipeline?.airflowConfig,
    retries: retries.value,
    scheduleInterval,
    startDate: props.pipeline?.airflowConfig?.startDate ?? yesterdayUtcStart(),
  });
  const rootProcessingEngine = workflowDraft.rootProcessingEngine;

  saving.value = true;
  try {
    if (props.pipeline?.id) {
      const originalId = props.pipeline.id;
      const updated: IngestionPipelineEntity = {
        ...props.pipeline,
        airflowConfig,
        displayName: workflowDraft.displayName.trim(),
        loggerLevel: workflowDraft.enableDebugLog ? "DEBUG" : "INFO",
        processingEngine: rootProcessingEngine,
        raiseOnError: raiseOnError.value,
        sourceConfig: {
          config: sourceConfig,
        },
        // 仅显式换凭证才产生 replace op；留空掩码值（未改动）无 diff，不会
        // 把 "******" 写回污染真值；清空字段 = 显式移除凭证
        ...(workflowDraft.botPat ? { botPat: workflowDraft.botPat } : { botPat: undefined }),
      };
      const patch = buildJsonPatch(
        props.pipeline as unknown as Record<string, unknown>,
        updated as unknown as Record<string, unknown>
      );
      if (patch.length) {
        await metadataClient.api.settingsServices.updateIngestionPipeline(originalId, patch);
      }
      await metadataClient.api.settingsServices.deployIngestionPipeline(originalId);
      toast.success("代理已更新并部署");
    } else {
      const created = await metadataClient.api.settingsServices.createIngestionPipeline({
        airflowConfig,
        displayName: workflowDraft.displayName.trim(),
        loggerLevel: workflowDraft.enableDebugLog ? "DEBUG" : "INFO",
        name: workflowDraft.name.trim(),
        owners: defaultOwners(),
        pipelineType: normalizedPipelineType.value,
        processingEngine: rootProcessingEngine,
        raiseOnError: raiseOnError.value,
        service: {
          id: props.service.id,
          type: serviceEntityTypeForCategory(props.serviceCategory ?? "databaseServices"),
        },
        sourceConfig: {
          config: sourceConfig,
        },
        ...(workflowDraft.botPat ? { botPat: workflowDraft.botPat } : {}),
      } satisfies CreateIngestionPipelinePayload);
      if (created.id) {
        await metadataClient.api.settingsServices.deployIngestionPipeline(created.id);
      }
      toast.success("代理已创建并部署");
    }
    emit("success");
    emit("update:open", false);
  } catch (error) {
    toast.error(error instanceof Error ? error.message : "代理保存失败");
  } finally {
    saving.value = false;
  }
}

async function validateExtractionStep() {
  const formValid = (await extractionFormRef.value?.validateForm()) ?? true;
  return formValid && validateWorkflowStep();
}

async function validateScheduleForm() {
  const formValid = (await scheduleFormRef.value?.validateForm()) ?? true;
  return formValid && validateScheduleStep();
}

function updateExtractionValues(values: {
  botPat: string;
  displayName: string;
  enableDebugLog: boolean;
  name: string;
}) {
  workflowDraft.botPat = values.botPat;
  workflowDraft.name = values.name;
  workflowDraft.displayName = values.displayName;
  workflowDraft.enableDebugLog = values.enableDebugLog;
}

function updateScheduleValues(values: { raiseOnError: boolean; retries: number }) {
  retries.value = values.retries;
  raiseOnError.value = values.raiseOnError;
}

function validateWorkflowStep() {
  workflowError.value = "";
  clearRecord(jsonErrors);

  if (!workflowDraft.name.trim()) {
    workflowError.value = "名称为必填项";
    return false;
  }
  if (!workflowDraft.displayName.trim()) {
    workflowError.value = "显示名称为必填项";
    return false;
  }
  if (!applyJsonDrafts()) {
    return false;
  }
  const numberError = validateNumberFields();
  if (numberError) {
    workflowError.value = numberError;
    return false;
  }
  if (isDbtPipeline.value) {
    const source = workflowDraft.sourceConfig.dbtConfigSource;
    if (!isRecord(source) || typeof source.dbtConfigType !== "string") {
      jsonErrors.dbtConfigSource = "dbtConfigSource 必须包含 dbtConfigType";
      return false;
    }
  }
  return true;
}

function validateScheduleStep() {
  scheduleError.value = "";
  if (retries.value < 0 || !Number.isInteger(Number(retries.value))) {
    scheduleError.value = "重试次数必须是大于等于 0 的整数";
    return false;
  }
  if (scheduleMode.value === "on-demand") {
    return true;
  }
  const error = validateCron(currentCron.value);
  if (error) {
    scheduleError.value = error;
    return false;
  }
  return true;
}

function handleOpenChange(value: boolean) {
  if (!saving.value) {
    emit("update:open", value);
  }
}

function defaultOwners(): SettingsEntityReference[] | undefined {
  const user = userStore.user;
  if (!user?.id) {
    return undefined;
  }
  return [
    {
      displayName: user.displayName,
      fullyQualifiedName: user.fullyQualifiedName,
      id: user.id,
      name: user.name,
      type: "user",
    },
  ];
}

function workflowTypeForPipelineType(
  pipelineType: string,
  serviceCategory: ServiceCategory
): WorkflowType {
  if (serviceCategory === "apiServices" && pipelineType === "metadata") {
    return "ApiMetadata";
  }

  switch (pipelineType) {
    case "usage":
      return "DatabaseUsage";
    case "lineage":
      return "DatabaseLineage";
    case "profiler":
      return "Profiler";
    case "autoClassification":
      return "AutoClassification";
    case "dbt":
      return "DBT";
    default:
      return "DatabaseMetadata";
  }
}

function normalizePipelineType(value: PipelineType | string) {
  if (value === "AutoClassification") {
    return "autoClassification";
  }
  if (value === "Application") {
    return "application";
  }
  return String(value);
}

function defaultWorkflowConfig(
  pipelineType: string,
  serviceCategory: ServiceCategory
): Record<string, unknown> {
  if (serviceCategory === "apiServices" && pipelineType === "metadata") {
    return {
      apiCollectionFilterPattern: {
        excludes: [],
        includes: [],
      },
      apiEndpointFilterPattern: {
        excludes: [],
        includes: [],
      },
      markDeletedApiCollections: true,
      overrideMetadata: false,
      type: "ApiMetadata",
    };
  }

  switch (pipelineType) {
    case "usage":
      return {
        processQueryCostAnalysis: true,
        queryLogDuration: 1,
        resultLimit: 1000,
        stageFileLocation: "/tmp/query_log",
        type: "DatabaseUsage",
      };
    case "lineage":
      return {
        crossDatabaseServiceNames: [],
        enableTempTableLineage: false,
        incrementalLineageProcessing: true,
        overrideViewLineage: false,
        parsingTimeoutLimit: 300,
        processCrossDatabaseLineage: false,
        processQueryLineage: true,
        processStoredProcedureLineage: true,
        processViewLineage: true,
        queryLogDuration: 1,
        queryParserConfig: { type: "Auto" },
        resultLimit: 1000,
        threads: 1,
        type: "DatabaseLineage",
      };
    case "profiler":
      return {
        computeColumnMetrics: true,
        computeTableMetrics: true,
        includeViews: false,
        metrics: defaultProfilerMetrics,
        randomizedSample: false,
        timeoutSeconds: 43200,
        type: "Profiler",
        useFqnForFiltering: false,
        useStatistics: false,
      };
    case "autoClassification":
      return {
        classificationLanguage: "en",
        confidence: 80,
        enableAutoClassification: true,
        includeViews: true,
        sampleDataCount: 50,
        storeSampleData: false,
        type: "AutoClassification",
        useFqnForFiltering: false,
      };
    case "dbt":
      return {
        dbtClassificationName: "dbtTags",
        dbtConfigSource: { dbtConfigType: "local" },
        dbtUpdateDescriptions: false,
        dbtUpdateOwners: false,
        includeTags: true,
        overrideLineage: false,
        parsingTimeoutLimit: 300,
        searchAcrossDatabases: false,
        type: "DBT",
      };
    default:
      return {
        extractJsonSchema: false,
        includeDDL: false,
        includeOwners: false,
        includeStoredProcedures: true,
        includeTables: true,
        includeTags: true,
        includeViews: true,
        incremental: {
          enabled: false,
          lookbackDays: 7,
          safetyMarginDays: 1,
        },
        jsonSchemaSampleSize: 10,
        markDeletedDatabases: false,
        markDeletedSchemas: false,
        markDeletedStoredProcedures: true,
        markDeletedTables: true,
        overrideMetadata: false,
        queryLogDuration: 1,
        queryParsingTimeoutLimit: 300,
        threads: 1,
        type: "DatabaseMetadata",
        useFqnForFiltering: false,
      };
  }
}

function inheritedFilterConfig() {
  const config = props.service.connection?.config ?? {};
  const supported = new Set(filterFields.value.map((field) => field.key));
  return Object.fromEntries(
    Object.entries(config).filter(([key, value]) => supported.has(key) && value !== undefined)
  );
}

function filterFieldsForPipeline(
  pipelineType: string,
  serviceCategory: ServiceCategory
): FilterField[] {
  if (serviceCategory === "apiServices" && pipelineType === "metadata") {
    return [
      { key: "apiCollectionFilterPattern", label: "API Collection 过滤" },
      { key: "apiEndpointFilterPattern", label: "API Endpoint 过滤" },
    ];
  }

  switch (pipelineType) {
    case "usage":
      return [];
    case "profiler":
    case "autoClassification":
      return [
        { key: "classificationFilterPattern", label: "分类过滤" },
        { key: "databaseFilterPattern", label: "数据库过滤" },
        { key: "schemaFilterPattern", label: "Schema 过滤" },
        { key: "tableFilterPattern", label: "表过滤" },
      ];
    case "dbt":
      return [
        { key: "databaseFilterPattern", label: "数据库过滤" },
        { key: "schemaFilterPattern", label: "Schema 过滤" },
        { key: "tableFilterPattern", label: "表过滤" },
        { key: "tagFilterPattern", label: "标签过滤" },
      ];
    default:
      return [
        { key: "databaseFilterPattern", label: "数据库过滤" },
        { key: "schemaFilterPattern", label: "Schema 过滤" },
        { key: "tableFilterPattern", label: "表过滤" },
        { key: "storedProcedureFilterPattern", label: "存储过程过滤" },
      ];
  }
}

function getBooleanField(key: string) {
  return workflowDraft.sourceConfig[key] === true;
}

function setBooleanField(key: string, value: boolean) {
  workflowDraft.sourceConfig = {
    ...workflowDraft.sourceConfig,
    [key]: value,
  };
}

function getNumberField(key: string) {
  const value = workflowDraft.sourceConfig[key];
  return typeof value === "number" ? value : "";
}

function setNumberField(key: string, value: string | number) {
  workflowDraft.sourceConfig = {
    ...workflowDraft.sourceConfig,
    [key]: toOptionalNumber(value),
  };
}

function getTextField(key: string) {
  if (key === "queryParserConfig.type") {
    const parser = workflowDraft.sourceConfig.queryParserConfig;
    return isRecord(parser) && typeof parser.type === "string" ? parser.type : "Auto";
  }
  const value = workflowDraft.sourceConfig[key];
  return typeof value === "string" ? value : "";
}

function setTextField(key: string, value: string) {
  if (key === "queryParserConfig.type") {
    workflowDraft.sourceConfig = {
      ...workflowDraft.sourceConfig,
      queryParserConfig: {
        ...(isRecord(workflowDraft.sourceConfig.queryParserConfig)
          ? workflowDraft.sourceConfig.queryParserConfig
          : {}),
        type: value,
      },
    };
    return;
  }
  workflowDraft.sourceConfig = {
    ...workflowDraft.sourceConfig,
    [key]: value,
  };
}

function getListField(key: string) {
  const value = workflowDraft.sourceConfig[key];
  return Array.isArray(value) ? value.filter(isString).join("\n") : "";
}

function setListField(key: string, value: TagInputValue) {
  workflowDraft.sourceConfig = {
    ...workflowDraft.sourceConfig,
    [key]: splitList(value),
  };
}

function getFilterText(key: string, side: FilterSide) {
  const value = workflowDraft.sourceConfig[key];
  if (!isRecord(value)) {
    return "";
  }
  const list = value[side];
  return Array.isArray(list) ? list.filter(isString).join("\n") : "";
}

function setFilterText(key: string, side: FilterSide, value: TagInputValue) {
  const current = workflowDraft.sourceConfig[key];
  workflowDraft.sourceConfig = {
    ...workflowDraft.sourceConfig,
    [key]: {
      ...(isRecord(current) ? current : {}),
      [side]: splitList(value),
    },
  };
}

function jsonKeyForField(key: string) {
  return key === "rootProcessingEngine" ? "rootProcessingEngine" : key;
}

function getJsonDraft(key: string) {
  return jsonDrafts[jsonKeyForField(key)] ?? "";
}

function setJsonDraft(key: string, value: string | number) {
  jsonDrafts[jsonKeyForField(key)] = String(value);
}

function syncAllJsonDrafts() {
  for (const group of workflowFieldGroups.value) {
    for (const field of group.fields) {
      if (field.kind !== "json") {
        continue;
      }
      const key = jsonKeyForField(field.key);
      const value =
        field.key === "rootProcessingEngine"
          ? workflowDraft.rootProcessingEngine
          : workflowDraft.sourceConfig[field.key];
      jsonDrafts[key] = stringifyJson(value);
    }
  }
}

function applyJsonDrafts() {
  for (const group of workflowFieldGroups.value) {
    for (const field of group.fields) {
      if (field.kind !== "json") {
        continue;
      }
      const key = jsonKeyForField(field.key);
      const draft = jsonDrafts[key];
      const parsed = parseJsonObject(draft);
      if (draft?.trim() && !parsed) {
        jsonErrors[key] = `${field.label} 必须是合法 JSON 对象`;
        return false;
      }
      if (field.key === "rootProcessingEngine") {
        workflowDraft.rootProcessingEngine = parsed;
      } else {
        workflowDraft.sourceConfig = {
          ...workflowDraft.sourceConfig,
          [field.key]: parsed,
        };
      }
    }
  }
  return true;
}

function handleDbtConfigTypeChange(value: string | number | null) {
  const dbtConfigType = String(value || "local");
  const current = isRecord(workflowDraft.sourceConfig.dbtConfigSource)
    ? workflowDraft.sourceConfig.dbtConfigSource
    : {};
  workflowDraft.sourceConfig = {
    ...workflowDraft.sourceConfig,
    dbtConfigSource: {
      ...current,
      dbtConfigType,
    },
  };
  jsonDrafts.dbtConfigSource = stringifyJson(workflowDraft.sourceConfig.dbtConfigSource);
}

function updateMode(value: ScheduleMode) {
  scheduleMode.value = value;
  scheduleError.value = "";
  if (value === "on-demand") {
    scheduleState.cron = undefined;
    return;
  }
  applyScheduleState(
    getStateValue(currentCron.value || DEFAULT_SCHEDULE_CRON_DAILY, DEFAULT_SCHEDULE_CRON_DAILY)
  );
}

function updateScheduleState(values: Partial<ScheduleState>) {
  const nextState = normalizeScheduleState({ ...scheduleState, ...values });
  nextState.cron = getCron(nextState);
  applyScheduleState(nextState);
  if (showCustomCron.value) {
    scheduleError.value = validateCron(scheduleState.cron ?? "");
  } else {
    scheduleError.value = "";
  }
}

function applyScheduleState(nextState: ScheduleState) {
  scheduleState.selectedPeriod = nextState.selectedPeriod;
  scheduleState.min = nextState.min;
  scheduleState.hour = nextState.hour;
  scheduleState.dow = nextState.dow;
  scheduleState.dom = nextState.dom;
  scheduleState.cron = nextState.cron;
}

function getStateValue(value?: string, defaultValue = DEFAULT_SCHEDULE_CRON_DAILY): ScheduleState {
  const cronParts = value?.trim() ? value.trim().split(/\s+/) : undefined;
  const defaultParts = defaultValue.trim().split(/\s+/);
  const parts = cronParts ?? defaultParts;
  return {
    cron: value?.trim() || defaultValue,
    dom: parts[2] ?? "*",
    dow: parts[4] ?? "*",
    hour: parts[1] ?? "0",
    min: parts[0] ?? "0",
    selectedPeriod: getCronType(value?.trim() || defaultValue),
  };
}

function getCronType(cron: string): SchedulePeriod {
  if (/^\d{1,2}\s(\*\s){3}\*$/.test(cron)) {
    return "hour";
  }
  if (/^(\d{1,2}\s){2}(\*\s){2}\*$/.test(cron)) {
    return "day";
  }
  if (/^(\d{1,2}\s){2}(\*\s){2}\d{1,2}$/.test(cron)) {
    return "week";
  }
  if (/^(\d{1,2}\s){3}\*\s\*$/.test(cron)) {
    return "month";
  }
  return "custom";
}

function normalizeScheduleState(nextState: ScheduleState) {
  let { dom, dow, hour, min } = nextState;
  const cronParts = nextState.cron?.trim().split(/\s+/);
  min = Number.isNaN(Number(min)) ? "0" : min;
  hour = Number.isNaN(Number(hour)) ? "0" : hour;
  switch (nextState.selectedPeriod) {
    case "week":
      dow = Number.isNaN(Number(dow)) ? "1" : dow;
      dom = "*";
      break;
    case "month":
      dom = Number.isNaN(Number(dom)) ? "1" : dom;
      dow = "*";
      break;
    case "custom":
      min = cronParts?.[0] ?? "0";
      hour = cronParts?.[1] ?? "0";
      dom = cronParts?.[2] ?? "*";
      dow = cronParts?.[4] ?? "*";
      break;
  }
  return { ...nextState, dom, dow, hour, min };
}

function getCron(value: ScheduleState) {
  switch (value.selectedPeriod) {
    case "hour":
      return `${value.min} * * * *`;
    case "day":
      return `${value.min} ${value.hour} * * *`;
    case "week":
      return `${value.min} ${value.hour} * * ${value.dow}`;
    case "month":
      return `${value.min} ${value.hour} ${value.dom} * *`;
    case "custom":
      return value.cron;
  }
}

function validateCron(value: string) {
  const trimmed = value.trim();
  if (!trimmed) {
    return "Cron 为必填项。";
  }
  const parts = trimmed.split(/\s+/);
  if (parts.length !== 5) {
    return "Cron 表达式必须包含 5 个字段：分钟 小时 月内日期 月份 周内日期。";
  }
  if (!MINUTE_PATTERN.test(parts[0] ?? "")) {
    return "Cron 的分钟字段无效。";
  }
  if (!HOUR_PATTERN.test(parts[1] ?? "")) {
    return "Cron 的小时字段无效。";
  }
  if (!DAY_OF_MONTH_PATTERN.test(parts[2] ?? "")) {
    return "Cron 的月内日期字段无效。";
  }
  if (!MONTH_PATTERN.test(parts[3] ?? "")) {
    return "Cron 的月份字段无效。";
  }
  if (!DAY_OF_WEEK_PATTERN.test(parts[4] ?? "")) {
    return "Cron 的周内日期字段无效。";
  }
  if (!/^\d{1,2}$/.test(parts[0] ?? "")) {
    return "Cron 调度过于频繁，请选择至少 1 小时间隔。";
  }
  return "";
}

function describeCron(cron: string) {
  if (!cron) {
    return "";
  }
  const parts = cron.split(/\s+/);
  if (parts.length !== 5 || !/^\d{1,2}$/.test(parts[0] ?? "")) {
    return `Cron: ${cron}`;
  }
  const minute = `0${parts[0]}`.slice(-2);
  const hour = parts[1] ?? "";
  const dom = parts[2] ?? "";
  const month = parts[3] ?? "";
  const dow = parts[4] ?? "";
  if (hour === "*" && dom === "*" && month === "*" && dow === "*") {
    return `每小时第 ${minute} 分运行`;
  }
  if (/^\d{1,2}$/.test(hour) && dom === "*" && month === "*" && dow === "*") {
    return `每天 ${formatHour(hour)}:${minute} 运行`;
  }
  if (/^\d{1,2}$/.test(hour) && dom === "*" && month === "*" && /^\d$/.test(dow)) {
    return `每${weekOptions.find((option) => option.value === dow)?.name ?? "周"} ${formatHour(hour)}:${minute} 运行`;
  }
  if (/^\d{1,2}$/.test(hour) && /^\d{1,2}$/.test(dom) && month === "*" && dow === "*") {
    return `每月 ${dom} 日 ${formatHour(hour)}:${minute} 运行`;
  }
  return `Cron: ${cron}`;
}

function formatHour(value: string) {
  return `0${value}`.slice(-2);
}

function rangeOptions(size: number) {
  return Array.from({ length: size }, (_, value) => ({
    label: `0${value}`.slice(-2),
    value: String(value),
  }));
}

function cleanWorkflowData(data: Record<string, unknown>) {
  const cleaned = cleanObject(data);
  for (const key of Object.keys(cleaned)) {
    const value = cleaned[key];
    if (!isRecord(value)) {
      continue;
    }
    if (
      Array.isArray(value.includes) &&
      value.includes.length === 0 &&
      Array.isArray(value.excludes) &&
      value.excludes.length === 0
    ) {
      delete cleaned[key];
    }
  }
  return cleaned;
}

function cleanObject<T extends Record<string, unknown>>(data: T) {
  const cleaned: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(data)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    if (Array.isArray(value)) {
      if (value.length > 0) {
        cleaned[key] = value;
      }
      continue;
    }
    if (isRecord(value)) {
      const nested = cleanObject(value);
      if (Object.keys(nested).length > 0) {
        cleaned[key] = nested;
      }
      continue;
    }
    cleaned[key] = value;
  }
  return cleaned as T;
}

function clearRecord(record: Record<string, string>) {
  for (const key of Object.keys(record)) {
    delete record[key];
  }
}

function parseJsonObject(value?: string) {
  if (!value?.trim()) {
    return undefined;
  }
  try {
    const parsed = JSON.parse(value) as unknown;
    return isRecord(parsed) ? parsed : undefined;
  } catch {
    return undefined;
  }
}

function stringifyJson(value: unknown) {
  return isRecord(value) ? JSON.stringify(value, null, 2) : "";
}

function splitList(value: TagInputValue) {
  const source = Array.isArray(value) ? value : value.split(/[\n,]/);
  return source.map((item) => item.trim()).filter(Boolean);
}

function validateNumberFields() {
  for (const group of workflowFieldGroups.value) {
    for (const field of group.fields) {
      if (field.kind !== "number") {
        continue;
      }
      const value = workflowDraft.sourceConfig[field.key];
      if (value === undefined || value === null || value === "") {
        continue;
      }
      if (typeof value !== "number" || !Number.isFinite(value)) {
        return `${field.label} 必须是数字`;
      }
      if (typeof field.min === "number" && value < field.min) {
        return `${field.label} 不能小于 ${field.min}`;
      }
      if (typeof field.max === "number" && value > field.max) {
        return `${field.label} 不能大于 ${field.max}`;
      }
    }
  }
  return "";
}

function normalizeSourceConfigForCapabilities(data: Record<string, unknown>) {
  const normalized = { ...data };
  if (isApiService.value && normalizedPipelineType.value === "metadata") {
    const allowedKeys = new Set([
      "apiCollectionFilterPattern",
      "apiEndpointFilterPattern",
      "markDeletedApiCollections",
      "overrideMetadata",
      "type",
    ]);
    for (const key of Object.keys(normalized)) {
      if (!allowedKeys.has(key)) {
        delete normalized[key];
      }
    }
    normalized.type = "ApiMetadata";
    return normalized;
  }

  if (
    normalizedPipelineType.value === "metadata" &&
    !supportsServiceCapability("supportsIncrementalMetadataExtraction")
  ) {
    delete normalized.incremental;
  }
  return normalized;
}

function normalizeWorkflowFieldGroups(groups: WorkflowFieldGroup[]) {
  if (
    normalizedPipelineType.value !== "metadata" ||
    supportsServiceCapability("supportsIncrementalMetadataExtraction")
  ) {
    return groups;
  }
  return groups
    .map((group) => ({
      ...group,
      fields: group.fields.filter((field) => field.key !== "incremental"),
    }))
    .filter((group) => group.fields.length > 0);
}

function supportsServiceCapability(key: string) {
  const connectionValue = props.service.connection?.config?.[key];
  if (typeof connectionValue === "boolean") {
    return connectionValue;
  }
  if (!props.service.serviceType) {
    return true;
  }
  const schema = getConnectionSchema(
    props.serviceCategory ?? "databaseServices",
    props.service.serviceType
  );
  if (!schema) {
    return true;
  }
  const property = schema.properties?.[key];
  return property?.default === true || property?.const === true || property?.type === "boolean";
}

function toOptionalNumber(value: string | number) {
  if (value === "") {
    return undefined;
  }
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : undefined;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function isString(value: unknown): value is string {
  return typeof value === "string";
}

function yesterdayUtcStart() {
  const now = new Date();
  return Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - 1);
}

const metadataGroups: WorkflowFieldGroup[] = [
  {
    fields: [
      { key: "includeTables", kind: "boolean", label: "包含表" },
      { key: "includeViews", kind: "boolean", label: "包含视图" },
      { key: "includeTags", kind: "boolean", label: "包含标签" },
      { key: "includeOwners", kind: "boolean", label: "包含所有者" },
      {
        key: "includeStoredProcedures",
        kind: "boolean",
        label: "包含存储过程",
      },
      { key: "includeDDL", kind: "boolean", label: "包含 DDL" },
      { key: "overrideMetadata", kind: "boolean", label: "覆盖元数据" },
      { key: "useFqnForFiltering", kind: "boolean", label: "使用路径过滤" },
    ],
    title: "基础提取",
  },
  {
    fields: [
      { key: "markDeletedTables", kind: "boolean", label: "标记已删除表" },
      {
        key: "markDeletedStoredProcedures",
        kind: "boolean",
        label: "标记已删除存储过程",
      },
      {
        key: "markDeletedSchemas",
        kind: "boolean",
        label: "标记已删除 Schema",
      },
      {
        key: "markDeletedDatabases",
        kind: "boolean",
        label: "标记已删除数据库",
      },
    ],
    title: "删除同步",
  },
  {
    fields: [
      {
        key: "queryLogDuration",
        kind: "number",
        label: "查询日志天数",
        min: 1,
      },
      {
        key: "queryParsingTimeoutLimit",
        kind: "number",
        label: "查询解析超时秒",
        min: 0,
      },
      { key: "threads", kind: "number", label: "线程数", min: 1 },
      { key: "extractJsonSchema", kind: "boolean", label: "提取 JSON Schema" },
      {
        key: "jsonSchemaSampleSize",
        kind: "number",
        label: "JSON Schema 样本数",
        max: 1000,
        min: 1,
      },
      { key: "incremental", kind: "json", label: "增量提取配置" },
      { key: "ownerConfig", kind: "json", label: "层级所有者配置" },
    ],
    title: "高级提取",
  },
];

const apiMetadataGroups: WorkflowFieldGroup[] = [
  {
    fields: [
      {
        key: "markDeletedApiCollections",
        kind: "boolean",
        label: "标记已删除 API Collection",
      },
      { key: "overrideMetadata", kind: "boolean", label: "覆盖元数据" },
    ],
    title: "API 元数据提取",
  },
];

const usageGroups: WorkflowFieldGroup[] = [
  {
    fields: [
      {
        key: "queryLogDuration",
        kind: "number",
        label: "查询日志天数",
        min: 1,
      },
      { key: "stageFileLocation", kind: "text", label: "临时文件路径" },
      { key: "filterCondition", kind: "textarea", label: "过滤条件" },
      { key: "resultLimit", kind: "number", label: "结果条数", min: 1 },
      { key: "queryLogFilePath", kind: "text", label: "查询日志文件路径" },
      {
        key: "processQueryCostAnalysis",
        kind: "boolean",
        label: "处理查询成本分析",
      },
    ],
    title: "Query Usage",
  },
];

const lineageGroups: WorkflowFieldGroup[] = [
  {
    fields: [
      {
        key: "queryLogDuration",
        kind: "number",
        label: "查询日志天数",
        min: 1,
      },
      { key: "queryLogFilePath", kind: "text", label: "查询日志文件路径" },
      { key: "resultLimit", kind: "number", label: "结果条数", min: 1 },
      {
        key: "parsingTimeoutLimit",
        kind: "number",
        label: "SQL 解析超时秒",
        min: 0,
      },
      {
        key: "queryParserConfig.type",
        kind: "select",
        label: "SQL Parser",
        options: [
          { label: "Auto", value: "Auto" },
          { label: "SqlGlot", value: "SqlGlot" },
          { label: "SqlFluff", value: "SqlFluff" },
        ],
      },
      { key: "filterCondition", kind: "textarea", label: "过滤条件" },
      { key: "threads", kind: "number", label: "线程数", min: 1 },
      {
        key: "crossDatabaseServiceNames",
        kind: "list",
        label: "跨库服务名称",
        placeholder: "每行一个服务名称",
      },
    ],
    title: "Query Lineage",
  },
  {
    fields: [
      { key: "overrideViewLineage", kind: "boolean", label: "覆盖视图血缘" },
      { key: "processViewLineage", kind: "boolean", label: "处理视图血缘" },
      { key: "processQueryLineage", kind: "boolean", label: "处理查询血缘" },
      {
        key: "processStoredProcedureLineage",
        kind: "boolean",
        label: "处理存储过程血缘",
      },
      {
        key: "processCrossDatabaseLineage",
        kind: "boolean",
        label: "处理跨库血缘",
      },
      {
        key: "enableTempTableLineage",
        kind: "boolean",
        label: "启用临时表血缘",
      },
      {
        key: "incrementalLineageProcessing",
        kind: "boolean",
        label: "增量血缘处理",
      },
    ],
    title: "处理选项",
  },
];

const profilerGroups: WorkflowFieldGroup[] = [
  {
    fields: [
      { key: "includeViews", kind: "boolean", label: "包含视图" },
      { key: "useFqnForFiltering", kind: "boolean", label: "使用路径过滤" },
      { key: "computeTableMetrics", kind: "boolean", label: "计算表指标" },
      { key: "computeColumnMetrics", kind: "boolean", label: "计算列指标" },
      { key: "useStatistics", kind: "boolean", label: "使用系统表统计" },
      { key: "randomizedSample", kind: "boolean", label: "随机采样" },
      { key: "threadCount", kind: "number", label: "线程数", min: 1 },
      { key: "timeoutSeconds", kind: "number", label: "超时秒数", min: 0 },
      {
        description: "为空表示计算全部；支持输入 OpenMetadata schema 允许的任意指标名。",
        key: "metrics",
        kind: "list",
        label: "指标列表",
        placeholder: "输入指标名后按回车",
      },
      { key: "profileSampleConfig", kind: "json", label: "采样配置" },
      { key: "rootProcessingEngine", kind: "json", label: "处理引擎" },
    ],
    title: "Profiler",
  },
];

const autoClassificationGroups: WorkflowFieldGroup[] = [
  {
    fields: [
      { key: "includeViews", kind: "boolean", label: "包含视图" },
      { key: "useFqnForFiltering", kind: "boolean", label: "使用路径过滤" },
      { key: "storeSampleData", kind: "boolean", label: "存储样本数据" },
      {
        key: "enableAutoClassification",
        kind: "boolean",
        label: "启用自动分类",
      },
      { key: "confidence", kind: "number", label: "置信度", max: 100, min: 0 },
      { key: "sampleDataCount", kind: "number", label: "样本行数", min: 1 },
      {
        key: "classificationLanguage",
        kind: "select",
        label: "识别语言",
        options: classificationLanguageOptions,
      },
    ],
    title: "Auto Classification",
  },
];

const dbtGroups: WorkflowFieldGroup[] = [
  {
    fields: [
      { key: "searchAcrossDatabases", kind: "boolean", label: "跨数据库搜索" },
      { key: "dbtUpdateDescriptions", kind: "boolean", label: "更新描述" },
      { key: "dbtUpdateOwners", kind: "boolean", label: "更新所有者" },
      { key: "includeTags", kind: "boolean", label: "包含标签" },
      { key: "overrideLineage", kind: "boolean", label: "覆盖血缘" },
      { key: "dbtClassificationName", kind: "text", label: "DBT 分类名称" },
      {
        key: "parsingTimeoutLimit",
        kind: "number",
        label: "解析超时秒",
        min: 0,
      },
      {
        key: "dbtConfigSource",
        kind: "json",
        label: "DBT 配置源",
        required: true,
      },
    ],
    title: "DBT",
  },
];

const workflowGroupsByType: Record<string, WorkflowFieldGroup[]> = {
  autoClassification: autoClassificationGroups,
  dbt: dbtGroups,
  lineage: lineageGroups,
  metadata: metadataGroups,
  profiler: profilerGroups,
  usage: usageGroups,
};

const defaultProfilerMetrics = [
  "mean",
  "valuesCount",
  "columnCount",
  "distinctCount",
  "distinctProportion",
  "max",
  "min",
  "nullCount",
  "rowCount",
  "stddev",
  "sum",
  "uniqueCount",
  "uniqueProportion",
  "columnNames",
  "nullProportion",
  "median",
  "firstQuartile",
  "thirdQuartile",
  "interQuartileRange",
  "nonParametricSkew",
];

watch(
  () => [props.open, props.pipeline?.id, props.pipelineType, props.service.name] as const,
  () => {
    if (props.open) {
      resetDialog();
    }
  },
  { immediate: true }
);

void [
  Loader2Icon,
  AgentExtractionForm,
  AgentScheduleForm,
  Badge,
  Button,
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  activeStep,
  extractionFormRef,
  scheduleFormRef,
  saving,
  workflowError,
  scheduleError,
  scheduleMode,
  retries,
  raiseOnError,
  workflowDraft,
  jsonDrafts,
  jsonErrors,
  scheduleState,
  isEdit,
  pipelineTypeLabel,
  workflowType,
  isDbtPipeline,
  workflowFieldGroups,
  filterFields,
  currentCron,
  cronPreview,
  showMinuteSelect,
  showHourSelect,
  showWeekSelect,
  showMonthSelect,
  showCustomCron,
  dbtConfigType,
  periodOptions,
  minuteOptions,
  hourOptions,
  dayInMonthOptions,
  weekOptions,
  schedulerModes,
  dbtConfigTypeOptions,
  steps,
  extractionValues,
  scheduleValues,
  nextStep,
  prevStep,
  saveAgent,
  handleOpenChange,
  getBooleanField,
  setBooleanField,
  getNumberField,
  setNumberField,
  getTextField,
  setTextField,
  getListField,
  setListField,
  getFilterText,
  setFilterText,
  getJsonDraft,
  setJsonDraft,
  handleDbtConfigTypeChange,
  updateMode,
  updateScheduleState,
  validateExtractionStep,
  validateScheduleForm,
  updateExtractionValues,
  updateScheduleValues,
];
</script>

<template>
  <Dialog :open="open" @update:open="handleOpenChange">
    <DialogContent class="flex max-h-[82vh] min-h-[82vh] max-w-5xl flex-col gap-0 p-0 sm:max-w-5xl">
      <DialogHeader class="shrink-0 border-b px-6 pt-6 pb-4">
        <div class="flex flex-wrap items-center gap-3">
          <DialogTitle>{{ isEdit ? `编辑 ${pipelineTypeLabel} 代理` : `添加 ${pipelineTypeLabel} 代理` }}</DialogTitle>
          <Badge class="h-6 rounded-lg px-2 leading-5" variant="outline">{{ workflowType }}</Badge>
        </div>
      </DialogHeader>

      <div class="flex min-h-0 flex-1 overflow-hidden">
        <aside class="w-64 shrink-0 border-r bg-muted/10 px-6 py-5">
          <Steps
            orientation="vertical"
            clickable
            :steps="steps"
            :model-value="activeStep"
            @select="handleStepSelect" />
        </aside>

        <div class="flex min-h-0 flex-1 flex-col">
          <div class="min-h-0 flex-1 overflow-y-auto px-5 py-5">
            <AgentExtractionForm
              v-if="activeStep === 1"
              ref="extractionFormRef"
              :bot-pat-configured="botPatConfigured"
              :dbt-config-type="dbtConfigType"
              :dbt-config-type-options="dbtConfigTypeOptions"
              :filter-fields="filterFields"
              :get-boolean-field="getBooleanField"
              :get-filter-text="getFilterText"
              :get-json-draft="getJsonDraft"
              :get-list-field="getListField"
              :get-number-field="getNumberField"
              :get-text-field="getTextField"
              :is-edit="isEdit"
              :json-errors="jsonErrors"
              :model-value="extractionValues"
              :saving="saving"
              :set-boolean-field="setBooleanField"
              :set-filter-text="setFilterText"
              :set-json-draft="setJsonDraft"
              :set-list-field="setListField"
              :set-number-field="setNumberField"
              :set-text-field="setTextField"
              :workflow-error="workflowError"
              :workflow-field-groups="workflowFieldGroups"
              @dbt-config-type-change="handleDbtConfigTypeChange"
              @update:model-value="updateExtractionValues" />
            <AgentScheduleForm
              v-else
              ref="scheduleFormRef"
              :cron-preview="cronPreview"
              :day-in-month-options="dayInMonthOptions"
              :hour-options="hourOptions"
              :minute-options="minuteOptions"
              :model-value="scheduleValues"
              :period-options="periodOptions"
              :saving="saving"
              :schedule-error="scheduleError"
              :schedule-mode="scheduleMode"
              :schedule-state="scheduleState"
              :scheduler-modes="schedulerModes"
              :show-custom-cron="showCustomCron"
              :show-hour-select="showHourSelect"
              :show-minute-select="showMinuteSelect"
              :show-month-select="showMonthSelect"
              :show-week-select="showWeekSelect"
              :week-options="weekOptions"
              @update-mode="updateMode"
              @update-schedule-state="updateScheduleState"
              @update:model-value="updateScheduleValues" />
          </div>

          <DialogFooter class="m-0 shrink-0 border-t px-6 py-4">
            <Button type="button" variant="outline" :disabled="saving" @click="handleOpenChange(false)">取消</Button>
            <Button type="button" variant="outline" v-if="activeStep === 2" :disabled="saving" @click="prevStep">上一步</Button>
            <Button type="button" v-if="activeStep === 1" :disabled="saving" @click="nextStep">下一步</Button>
            <Button type="button" v-else :disabled="saving" @click="saveAgent">
              <Loader2Icon class="size-4 animate-spin" v-if="saving" />
              保存并部署
            </Button>
          </DialogFooter>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>
