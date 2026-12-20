export function buildEditableConnectionConfig(
  connectionConfig: Record<string, unknown>,
  filters: Record<string, unknown>,
  serviceType: string,
  filterPatternKeys: string[]
) {
  const config = cloneRecord(connectionConfig);
  config.type = serviceType;

  for (const key of filterPatternKeys) {
    deleteDottedValue(config, key);
  }

  for (const [key, value] of Object.entries(filters)) {
    const patterns = normalizePatterns(value);
    if (patterns.length) {
      setDottedValue(config, key, patterns);
    }
  }

  return config;
}

export function stripConnectionFilterPatterns(
  config: Record<string, unknown>,
  filterPatternKeys: string[]
) {
  const output = cloneRecord(config);
  for (const key of filterPatternKeys) {
    deleteDottedValue(output, key);
  }
  return output;
}

function deleteDottedValue(target: Record<string, unknown>, path: string) {
  const parts = path.split(".");
  let cursor: unknown = target;

  for (const part of parts.slice(0, -1)) {
    if (!cursor || typeof cursor !== "object") {
      return;
    }
    cursor = (cursor as Record<string, unknown>)[part];
  }

  if (cursor && typeof cursor === "object") {
    delete (cursor as Record<string, unknown>)[parts.at(-1) ?? path];
  }
}

function setDottedValue(target: Record<string, unknown>, path: string, value: unknown) {
  const parts = path.split(".");
  let cursor = target;

  for (const part of parts.slice(0, -1)) {
    if (!cursor[part] || typeof cursor[part] !== "object") {
      cursor[part] = {};
    }
    cursor = cursor[part] as Record<string, unknown>;
  }

  cursor[parts.at(-1) ?? path] = value;
}

function normalizePatterns(value: unknown) {
  if (Array.isArray(value)) {
    return value.map((item) => String(item).trim()).filter(Boolean);
  }
  return String(value ?? "")
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function cloneRecord(value: Record<string, unknown>) {
  return JSON.parse(JSON.stringify(value)) as Record<string, unknown>;
}
