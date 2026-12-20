import type {
  MetricGranularity,
  MetricLanguage,
  MetricType,
  UnitOfMeasurement,
} from "@/ontology/api/om";

export interface MetricOption<T extends string> {
  label: string;
  value: T;
}

export const metricGranularityOptions: MetricOption<MetricGranularity>[] = [
  { label: "秒", value: "SECOND" },
  { label: "分钟", value: "MINUTE" },
  { label: "小时", value: "HOUR" },
  { label: "天", value: "DAY" },
  { label: "周", value: "WEEK" },
  { label: "月", value: "MONTH" },
  { label: "季度", value: "QUARTER" },
  { label: "年", value: "YEAR" },
];

export const metricTypeOptions: MetricOption<MetricType>[] = [
  { label: "计数", value: "COUNT" },
  { label: "求和", value: "SUM" },
  { label: "平均值", value: "AVERAGE" },
  { label: "中位数", value: "MEDIAN" },
  { label: "最小值", value: "MIN" },
  { label: "最大值", value: "MAX" },
  { label: "众数", value: "MODE" },
  { label: "标准差", value: "STANDARD_DEVIATION" },
  { label: "方差", value: "VARIANCE" },
  { label: "比率", value: "RATIO" },
  { label: "百分比", value: "PERCENTAGE" },
  { label: "其他", value: "OTHER" },
];

export const metricLanguageOptions: MetricOption<MetricLanguage>[] = [
  { label: "SQL", value: "SQL" },
  { label: "Python", value: "Python" },
  { label: "Java", value: "Java" },
  { label: "JavaScript", value: "JavaScript" },
  { label: "External", value: "External" },
];

export const unitOfMeasurementOptions: MetricOption<UnitOfMeasurement>[] = [
  { label: "计数", value: "COUNT" },
  { label: "美元", value: "DOLLARS" },
  { label: "事件", value: "EVENTS" },
  { label: "请求", value: "REQUESTS" },
  { label: "大小", value: "SIZE" },
  { label: "时间戳", value: "TIMESTAMP" },
  { label: "交易", value: "TRANSACTIONS" },
  { label: "百分比", value: "PERCENTAGE" },
  { label: "其他", value: "OTHER" },
];

function labelFromOptions<T extends string>(value: T | undefined, options: MetricOption<T>[]) {
  return options.find((option) => option.value === value)?.label ?? value ?? "--";
}

export function getMetricGranularityLabel(value?: MetricGranularity) {
  return labelFromOptions(value, metricGranularityOptions);
}

export function getMetricTypeLabel(value?: MetricType) {
  return labelFromOptions(value, metricTypeOptions);
}

export function getMetricLanguageLabel(value?: MetricLanguage) {
  return labelFromOptions(value, metricLanguageOptions);
}

export function getUnitOfMeasurementLabel(value?: UnitOfMeasurement) {
  return labelFromOptions(value, unitOfMeasurementOptions);
}
