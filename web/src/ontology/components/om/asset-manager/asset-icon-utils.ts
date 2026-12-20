import { getAssetEntityConfig } from "./asset-manager-config";
import type { AssetEntityType } from "./asset-manager-types";

export const assetIconModules = import.meta.glob("../../../assets/entity/*.{png,svg}", {
  eager: true,
  import: "default",
}) as Record<string, string>;

export const governanceAssetIconClassMap: Partial<Record<AssetEntityType, string>> = {
  dataProduct: "text-orange-600",
  domain: "text-emerald-600",
  glossary: "text-teal-600",
  glossaryTerm: "text-teal-600",
  metric: "text-amber-600",
  tag: "text-cyan-600",
};

export function getGovernanceAssetIconClass(entityType?: string) {
  return entityType
    ? (governanceAssetIconClassMap[entityType as AssetEntityType] ?? "text-muted-foreground")
    : "text-muted-foreground";
}

export function getAssetEntityIconSrc(entityType: AssetEntityType) {
  const icon = getAssetEntityConfig(entityType)?.icon;

  return icon ? assetIconModules[`../../../assets/entity/${icon}`] : undefined;
}
