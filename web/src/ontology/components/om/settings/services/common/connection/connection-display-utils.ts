import type { ConnectionSchemaField } from "@/ontology/components/om/settings/services/connection-schema-utils";
import {
  getValueByPath,
  schemaToFields,
  selectedOneOfSchema,
} from "@/ontology/components/om/settings/services/connection-schema-utils";

export interface ConnectionDisplayRow {
  description?: string;
  key: string;
  label: string;
  secret: boolean;
  value: string;
}

interface ConnectionDisplayOptions {
  displayAllFields?: boolean;
}

const connectionSummaryKeys = [
  "scheme",
  "username",
  "password",
  "hostPort",
  "schemaFilterPattern",
  "useSlowLogs",
];

export function connectionDisplayRows(
  fields: ConnectionSchemaField[],
  config: Record<string, unknown>,
  options: ConnectionDisplayOptions = {}
) {
  if (options.displayAllFields) {
    return flattenDisplayFields(fields, config).map((field) => {
      const value = getValueByPath(config, field.path);
      const formattedValue = formatConnectionValue(
        value ?? field.schema.default,
        field.type,
        field.key
      );
      const secret = isSecretField(field.key, field) && formattedValue !== "-";

      return {
        description: field.description,
        key: field.path.join("."),
        label: field.label,
        secret,
        value: secret ? "••••••••" : formattedValue,
      };
    });
  }

  const fieldByKey = new Map(fields.map((field) => [field.key, field]));

  return connectionSummaryKeys.flatMap((key) => {
    const field = fieldByKey.get(key) ?? findNestedField(fields, key);
    const value = connectionSummaryValue(key, field, config);

    if (!field && value === undefined) {
      return [];
    }

    const formattedValue = formatConnectionValue(
      value ?? field?.schema.default,
      field?.type ?? inferConnectionValueType(key, value),
      key
    );
    const secret = isSecretField(key, field) && formattedValue !== "-";

    return [
      {
        description: field?.description,
        key,
        label: key,
        secret,
        value: secret ? "••••••••" : formattedValue,
      },
    ];
  });
}

function flattenDisplayFields(
  fields: ConnectionSchemaField[],
  config: Record<string, unknown>
): ConnectionSchemaField[] {
  return fields.flatMap((field) => {
    if (field.oneOfOptions?.length) {
      const value = getValueByPath(config, field.path);
      const selectedSchema = selectedOneOfSchema(field.schema, value);
      const selectedFields = selectedSchema ? schemaToFields(selectedSchema, field.path) : [];
      return selectedFields.length ? flattenDisplayFields(selectedFields, config) : [field];
    }

    if (field.type === "object" && field.schema.properties) {
      const childFields = schemaToFields(field.schema, field.path);
      return childFields.length ? flattenDisplayFields(childFields, config) : [field];
    }

    return [field];
  });
}

function formatConnectionValue(value: unknown, type: ConnectionSchemaField["type"], key: string) {
  if (value === undefined || value === null || value === "") {
    return "-";
  }
  if (type === "password" || /password|secret|token|key/i.test(key)) {
    return "••••••••";
  }
  if (key === "schemaFilterPattern") {
    return formatFilterPattern(value);
  }
  if (typeof value === "boolean") {
    return value ? "true" : "false";
  }
  if (Array.isArray(value)) {
    return value.length ? value.map(String).join(", ") : "-";
  }
  if (typeof value === "object") {
    return JSON.stringify(redactSensitiveValue(value), null, 2);
  }
  return String(value);
}

function connectionSummaryValue(
  key: string,
  field: ConnectionSchemaField | undefined,
  config: Record<string, unknown>
) {
  if (key === "password") {
    return getValueByPath(config, ["password"]) ?? getNestedValue(config, key);
  }

  if (field) {
    return getValueByPath(config, field.path);
  }

  return getValueByPath(config, [key]);
}

function findNestedField(fields: ConnectionSchemaField[], key: string) {
  for (const field of fields) {
    const nestedSchema = findNestedSchema(field.schema, key);
    if (nestedSchema) {
      return {
        ...field,
        description: nestedSchema.description,
        key,
        label: nestedSchema.title || key,
        path: [...field.path, key],
        schema: nestedSchema,
        type: nestedSchema.format === "password" || nestedSchema.mask ? "password" : field.type,
      } satisfies ConnectionSchemaField;
    }
  }

  return undefined;
}

function findNestedSchema(
  schema: ConnectionSchemaField["schema"],
  key: string
): ConnectionSchemaField["schema"] | undefined {
  if (schema.properties?.[key]) {
    return schema.properties[key];
  }

  for (const option of schema.oneOf ?? []) {
    const match = findNestedSchema(option, key);
    if (match) {
      return match;
    }
  }

  for (const childSchema of Object.values(schema.properties ?? {})) {
    const match = findNestedSchema(childSchema, key);
    if (match) {
      return match;
    }
  }

  return undefined;
}

function getNestedValue(value: unknown, key: string): unknown {
  if (!value || typeof value !== "object") {
    return undefined;
  }

  if (Object.hasOwn(value, key)) {
    return (value as Record<string, unknown>)[key];
  }

  for (const child of Object.values(value as Record<string, unknown>)) {
    const nestedValue = getNestedValue(child, key);
    if (nestedValue !== undefined) {
      return nestedValue;
    }
  }

  return undefined;
}

function inferConnectionValueType(key: string, value: unknown): ConnectionSchemaField["type"] {
  if (/password|secret|token|key/i.test(key)) {
    return "password";
  }
  if (typeof value === "boolean") {
    return "boolean";
  }
  if (typeof value === "number") {
    return "number";
  }
  if (Array.isArray(value)) {
    return "array";
  }
  if (value && typeof value === "object") {
    return "object";
  }
  return "string";
}

function isSecretField(key: string, field: ConnectionSchemaField | undefined) {
  return (
    field?.type === "password" ||
    field?.schema.format === "password" ||
    field?.schema.mask === true ||
    isSensitiveKey(key)
  );
}

function isSensitiveKey(key: string) {
  return /password|secret|token|key/i.test(key);
}

function redactSensitiveValue(value: unknown): unknown {
  if (Array.isArray(value)) {
    return value.map(redactSensitiveValue);
  }
  if (!value || typeof value !== "object") {
    return value;
  }

  return Object.fromEntries(
    Object.entries(value).map(([key, child]) => [
      key,
      isSensitiveKey(key) ? "••••••••" : redactSensitiveValue(child),
    ])
  );
}

function formatFilterPattern(value: unknown) {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    return String(value);
  }

  const pattern = value as Record<string, unknown>;
  const includes = formatPatternList(pattern.includes);
  const excludes = formatPatternList(pattern.excludes);
  const lines: string[] = [];

  if (includes) {
    lines.push(`Includes:\n${includes}`);
  }
  if (excludes) {
    lines.push(`Excludes:\n${excludes}`);
  }

  return lines.length ? lines.join("\n") : "-";
}

function formatPatternList(value: unknown) {
  if (!Array.isArray(value) || !value.length) {
    return "";
  }

  return value.map((item) => String(item)).join(", ");
}
