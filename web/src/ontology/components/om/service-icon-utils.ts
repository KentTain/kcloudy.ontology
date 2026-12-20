const serviceIconModules = import.meta.glob("../../assets/service/service-icon-*.{png,svg}", {
  eager: true,
  import: "default",
}) as Record<string, string>;

const serviceIconMap = buildServiceIconMap();

const serviceIconAliases: Record<string, string[]> = {
  amazons3: ["amazon-s3"],
  azuresql: ["azuresql", "ms-azure"],
  bigquery: ["query", "sql"],
  databricks: ["databrick"],
  delta: ["delta-lake"],
  deltalake: ["delta-lake"],
  googlecloudstorage: ["gcs"],
  mysql: ["sql"],
  postgres: ["post"],
  postgresql: ["post"],
  powerbi: ["power-bi"],
  qliksense: ["qlik-sense"],
  s3: ["amazon-s3"],
  saperp: ["sap-erp"],
  saphana: ["sap-hana"],
  snowflake: ["snowflakes"],
};

export function getServiceIconSrc(serviceType?: string): string | undefined {
  if (!serviceType) {
    return serviceIconMap.generic;
  }

  const normalized = normalizeServiceIconKey(serviceType);
  const normalizedCompact = normalized.replaceAll("-", "");
  const candidates = [
    normalized,
    normalizedCompact,
    ...(serviceIconAliases[normalizedCompact] ?? []),
    "generic",
  ];

  return candidates.map((candidate) => serviceIconMap[candidate]).find(Boolean);
}

function buildServiceIconMap(): Record<string, string> {
  return Object.fromEntries(
    Object.entries(serviceIconModules).map(([path, url]) => [
      path
        .split("/")
        .at(-1)
        ?.replace(/^service-icon-/, "")
        .replace(/\.(png|svg)$/i, "") ?? "",
      url,
    ])
  );
}

function normalizeServiceIconKey(value: string): string {
  return value
    .trim()
    .replace(/([a-z0-9])([A-Z])/g, "$1-$2")
    .replace(/[\s_]+/g, "-")
    .replace(/[^a-zA-Z0-9-]/g, "")
    .toLowerCase();
}
