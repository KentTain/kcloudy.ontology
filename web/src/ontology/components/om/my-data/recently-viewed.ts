import { getActivePinia } from "pinia";

import type { RecentlyViewedItem } from "@/ontology/api/om";
import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";

const LEGACY_STORAGE_KEY = "openmetadata_recently_viewed";
const STORAGE_PREFIX = "openmetadata_recently_viewed";
const MAX_ITEMS = 8;

type RawRecentlyViewedItem = Partial<RecentlyViewedItem> & {
  fqn?: string;
  timestamp?: number;
};

function canUseStorage(): boolean {
  return (
    typeof window !== "undefined" &&
    Boolean(window.localStorage) &&
    typeof window.localStorage.getItem === "function" &&
    typeof window.localStorage.setItem === "function" &&
    typeof window.localStorage.removeItem === "function"
  );
}

function getCurrentUserKey(): string {
  if (!getActivePinia()) {
    return "anonymous";
  }

  const user = useMetadataUserStore().user;
  return user?.name || user?.email || user?.id || "anonymous";
}

function getStorageKey(): string {
  return `${STORAGE_PREFIX}:${getCurrentUserKey()}`;
}

function normalizeItem(item: RawRecentlyViewedItem): RecentlyViewedItem | undefined {
  const entityType = item.entityType;
  const fullyQualifiedName = item.fullyQualifiedName || item.fqn;
  const name = item.name || item.displayName || fullyQualifiedName?.split(".").at(-1);
  const timestamp = item.updatedAt ?? item.timestamp ?? Date.now();
  if (!entityType || !fullyQualifiedName || !name) {
    return undefined;
  }

  return {
    ...item,
    displayName: item.displayName || name,
    entityType,
    fqn: fullyQualifiedName,
    fullyQualifiedName,
    name,
    timestamp,
    updatedAt: timestamp,
  };
}

function parseItems(raw: string | null): RecentlyViewedItem[] {
  if (!raw) {
    return [];
  }

  const parsed = JSON.parse(raw) as unknown;
  if (!Array.isArray(parsed)) {
    return [];
  }

  return parsed
    .map((item) => normalizeItem(item as RawRecentlyViewedItem))
    .filter((item): item is RecentlyViewedItem => Boolean(item))
    .sort((left, right) => (right.updatedAt ?? 0) - (left.updatedAt ?? 0))
    .slice(0, MAX_ITEMS);
}

export function getRecentlyViewedItems(): RecentlyViewedItem[] {
  if (!canUseStorage()) {
    return [];
  }

  try {
    const items = parseItems(window.localStorage.getItem(getStorageKey()));
    return items.length ? items : parseItems(window.localStorage.getItem(LEGACY_STORAGE_KEY));
  } catch {
    window.localStorage.removeItem(getStorageKey());
    return [];
  }
}

export function setRecentlyViewedItems(items: RawRecentlyViewedItem[]): void {
  if (!canUseStorage()) {
    return;
  }

  const normalizedItems = items
    .map(normalizeItem)
    .filter((item): item is RecentlyViewedItem => Boolean(item))
    .slice(0, MAX_ITEMS);

  window.localStorage.setItem(getStorageKey(), JSON.stringify(normalizedItems));
}

export function addRecentlyViewedItem(item: RecentlyViewedItem): void {
  const normalized = normalizeItem(item);
  if (!normalized) {
    return;
  }
  const key = `${normalized.entityType}:${normalized.fullyQualifiedName}`;
  const next = [
    normalized,
    ...getRecentlyViewedItems().filter(
      (current) => `${current.entityType}:${current.fullyQualifiedName}` !== key
    ),
  ];

  setRecentlyViewedItems(next);
}

export function clearRecentlyViewedItems(): void {
  if (canUseStorage()) {
    window.localStorage.removeItem(getStorageKey());
    window.localStorage.removeItem(LEGACY_STORAGE_KEY);
  }
}
