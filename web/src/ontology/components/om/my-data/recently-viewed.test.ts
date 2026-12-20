import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useMetadataUserStore } from "@/ontology/stores/metadata-user.store";
import {
  addRecentlyViewedItem,
  clearRecentlyViewedItems,
  getRecentlyViewedItems,
  setRecentlyViewedItems,
} from "./recently-viewed";

describe("recently-viewed", () => {
  let storage: Map<string, string>;

  beforeEach(() => {
    storage = new Map<string, string>();
    setActivePinia(createPinia());
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => storage.get(key) ?? null,
      removeItem: (key: string) => storage.delete(key),
      setItem: (key: string, value: string) => storage.set(key, value),
    });
    clearRecentlyViewedItems();
  });

  it("stores recent items newest first and de-duplicates by entity", () => {
    addRecentlyViewedItem({
      entityType: "table",
      fullyQualifiedName: "service.db.schema.table",
      name: "table",
      updatedAt: 1,
    });
    addRecentlyViewedItem({
      displayName: "Table",
      entityType: "table",
      fullyQualifiedName: "service.db.schema.table",
      name: "table",
      updatedAt: 2,
    });

    const items = getRecentlyViewedItems();
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({
      displayName: "Table",
      entityType: "table",
      fullyQualifiedName: "service.db.schema.table",
      timestamp: 2,
      updatedAt: 2,
    });
  });

  it("reads source project fqn and timestamp fields", () => {
    setRecentlyViewedItems([
      {
        displayName: "Orders",
        entityType: "table",
        fqn: "service.db.schema.orders",
        id: "1",
        name: "orders",
        timestamp: 10,
      },
    ]);

    expect(getRecentlyViewedItems()[0]).toMatchObject({
      displayName: "Orders",
      fqn: "service.db.schema.orders",
      fullyQualifiedName: "service.db.schema.orders",
      timestamp: 10,
      updatedAt: 10,
    });
  });

  it("keeps the latest 8 items", () => {
    for (let index = 0; index < 10; index += 1) {
      addRecentlyViewedItem({
        entityType: "table",
        fullyQualifiedName: `service.db.schema.table_${index}`,
        name: `table_${index}`,
        updatedAt: index,
      });
    }

    const items = getRecentlyViewedItems();
    expect(items).toHaveLength(8);
    expect(items[0]?.fullyQualifiedName).toBe("service.db.schema.table_9");
    expect(items.at(-1)?.fullyQualifiedName).toBe("service.db.schema.table_2");
  });

  it("scopes history by current user", () => {
    const userStore = useMetadataUserStore();
    userStore.user = { id: "1", name: "alice" };
    addRecentlyViewedItem({
      entityType: "table",
      fullyQualifiedName: "service.db.schema.alice",
      name: "alice",
    });

    userStore.user = { id: "2", name: "bob" };
    addRecentlyViewedItem({
      entityType: "table",
      fullyQualifiedName: "service.db.schema.bob",
      name: "bob",
    });

    expect(getRecentlyViewedItems().map((item) => item.name)).toEqual(["bob"]);
    userStore.user = { id: "1", name: "alice" };
    expect(getRecentlyViewedItems().map((item) => item.name)).toEqual(["alice"]);
    expect(storage.size).toBe(2);
  });
});
