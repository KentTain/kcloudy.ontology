import type {
  CustomProperty,
  CustomPropertyConfig,
  CustomPropertyConfigObject,
  CustomPropertyPayload,
  JsonPatchOperation,
  MetadataType,
} from "@/ontology/api/om";
import {
  PROPERTY_TYPES_WITH_ENTITY_REFERENCE,
  PROPERTY_TYPES_WITH_FORMAT,
  TABLE_TYPE_CUSTOM_PROPERTY,
} from "./custom-property-options";

export const CUSTOM_PROPERTY_NAME_REGEX = /^[A-Za-z0-9][A-Za-z0-9 _\-.,;%#@!'(){}[\]|=+?`]*$/;

export interface CustomPropertyFormSubmitValues {
  columns?: string[];
  description: string;
  displayName?: string;
  entityReferenceConfig?: string[];
  enumConfig?: string[];
  formatConfig?: string;
  multiSelect?: boolean;
  name: string;
  propertyType: string;
  propertyTypeName?: string;
}

export function customPropertyDisplayName(property: CustomProperty) {
  return property.displayName?.trim() || property.name;
}

export function propertyTypeDisplayName(name?: string) {
  if (!name) {
    return "--";
  }

  return startCase(name.replaceAll("-cp", ""));
}

export function isEnumPropertyType(propertyTypeName?: string) {
  return propertyTypeName === "enum";
}

export function hasFormatConfig(propertyTypeName?: string) {
  return Boolean(propertyTypeName && PROPERTY_TYPES_WITH_FORMAT.includes(propertyTypeName));
}

export function hasEntityReferenceConfig(propertyTypeName?: string) {
  return Boolean(
    propertyTypeName && PROPERTY_TYPES_WITH_ENTITY_REFERENCE.includes(propertyTypeName)
  );
}

export function hasTableColumnsConfig(propertyTypeName?: string) {
  return propertyTypeName === TABLE_TYPE_CUSTOM_PROPERTY;
}

export function buildCustomPropertyPayload(
  values: CustomPropertyFormSubmitValues
): CustomPropertyPayload {
  const customPropertyConfig = buildCustomPropertyConfig(values);
  const displayName = values.displayName?.trim();

  return omitUndefined({
    customPropertyConfig,
    description: values.description.trim(),
    displayName: displayName || undefined,
    name: values.name.trim(),
    propertyType: {
      id: values.propertyType,
      type: "type" as const,
    },
  });
}

export function buildEditedCustomProperty(
  original: CustomProperty,
  values: CustomPropertyFormSubmitValues
): CustomProperty {
  const propertyTypeName = original.propertyType.name;
  const nextConfig = buildCustomPropertyConfig({
    ...values,
    propertyTypeName,
  });
  const displayName = values.displayName?.trim();

  return omitUndefined({
    ...original,
    customPropertyConfig: nextConfig ?? original.customPropertyConfig,
    description: values.description.trim(),
    displayName: displayName || undefined,
  });
}

export function buildCustomPropertyConfig(
  values: CustomPropertyFormSubmitValues
): CustomPropertyConfig | undefined {
  if (isEnumPropertyType(values.propertyTypeName)) {
    return {
      config: {
        multiSelect: Boolean(values.multiSelect),
        values: uniqueTrimmed(values.enumConfig ?? []),
      },
    };
  }

  if (hasFormatConfig(values.propertyTypeName) && values.formatConfig) {
    return {
      config: values.formatConfig,
    };
  }

  if (hasEntityReferenceConfig(values.propertyTypeName)) {
    return {
      config: uniqueTrimmed(values.entityReferenceConfig ?? []),
    };
  }

  if (hasTableColumnsConfig(values.propertyTypeName)) {
    return {
      config: {
        columns: uniqueTrimmed(values.columns ?? []),
      },
    };
  }

  return undefined;
}

export function buildReplaceCustomPropertiesPatch(
  customProperties: CustomProperty[]
): JsonPatchOperation[] {
  return [
    {
      op: "replace",
      path: "/customProperties",
      value: customProperties,
    },
  ];
}

export function replaceCustomProperty(
  typeDetail: MetadataType,
  propertyName: string,
  nextProperty: CustomProperty
) {
  return (typeDetail.customProperties ?? []).map((property) =>
    property.name === propertyName ? nextProperty : property
  );
}

export function removeCustomProperty(typeDetail: MetadataType, propertyName: string) {
  return (typeDetail.customProperties ?? []).filter((property) => property.name !== propertyName);
}

export function mergeExistingEntityReferenceConfig(nextValues: string[], existingValues: unknown) {
  return uniqueTrimmed([...nextValues, ...(Array.isArray(existingValues) ? existingValues : [])]);
}

export function formatCustomPropertyConfig(config?: CustomPropertyConfig) {
  if (!config || config.config === undefined || config.config === null) {
    return "--";
  }

  const value = config.config;
  if (typeof value === "string") {
    return value || "--";
  }

  if (Array.isArray(value)) {
    return value.length ? JSON.stringify(value) : "--";
  }

  if (isRecord(value)) {
    if (Array.isArray(value.columns)) {
      return value.columns.length ? `列：${value.columns.join("、")}` : "--";
    }

    if (Array.isArray(value.values) || "multiSelect" in value) {
      return [JSON.stringify(value.values ?? []), `多选：${value.multiSelect ? "是" : "否"}`].join(
        "\n"
      );
    }

    return JSON.stringify(value, null, 2);
  }

  return String(value);
}

export function formatSchema(schema?: string) {
  if (!schema?.trim()) {
    return {
      content: "{}",
      parseError: false,
    };
  }

  try {
    return {
      content: JSON.stringify(JSON.parse(schema), null, 2),
      parseError: false,
    };
  } catch {
    return {
      content: schema,
      parseError: true,
    };
  }
}

export function uniqueTrimmed(values: string[]) {
  const seen = new Set<string>();
  const result: string[] = [];

  for (const value of values) {
    const trimmed = value.trim();
    if (!trimmed || seen.has(trimmed)) {
      continue;
    }
    seen.add(trimmed);
    result.push(trimmed);
  }

  return result;
}

export function escapeTooltipContent(text: string) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function omitUndefined<T extends Record<string, unknown>>(value: T) {
  return Object.fromEntries(Object.entries(value).filter(([, item]) => item !== undefined)) as T;
}

function isRecord(value: unknown): value is CustomPropertyConfigObject {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function startCase(value: string) {
  return value
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\w\S*/g, (word) => word.charAt(0).toUpperCase() + word.slice(1));
}
