import { request } from "../metadata-client";
import type {
  CreateTestDefinition,
  TestDefinition,
  TestDefinitionDeleteOptions,
  TestDefinitionListParams,
  TestDefinitionListResponse,
  TestDefinitionListResult,
  TestDefinitionPatchOperation,
  UpdateTestDefinition,
} from "../schemas";

const API_PREFIX = "/api/v1";
const DEFAULT_PAGE_SIZE = 10;
const TEST_DEFINITION_URL = `${API_PREFIX}/dataQuality/testDefinitions`;
const JSON_PATCH_HEADERS = {
  "Content-Type": "application/json-patch+json",
};

const PATCH_FIELDS: Array<keyof UpdateTestDefinition> = [
  "name",
  "displayName",
  "description",
  "sqlExpression",
  "entityType",
  "testPlatforms",
  "dataQualityDimension",
  "supportedDataTypes",
  "supportedServices",
  "parameterDefinition",
  "validatorClass",
  "enabled",
];

function buildListQuery(params: TestDefinitionListParams): string {
  const size = params.size ?? DEFAULT_PAGE_SIZE;
  const searchParams = new URLSearchParams();

  searchParams.set("limit", String(size));

  if (params.after) {
    searchParams.set("after", params.after);
  }
  if (params.before) {
    searchParams.set("before", params.before);
  }
  if (params.entityType) {
    searchParams.set("entityType", params.entityType);
  }
  if (params.testPlatform) {
    searchParams.set("testPlatform", params.testPlatform);
  }
  if (params.supportedDataType) {
    searchParams.set("supportedDataType", params.supportedDataType);
  }
  if (params.supportedService) {
    searchParams.set("supportedService", params.supportedService);
  }
  if (typeof params.enabled === "boolean") {
    searchParams.set("enabled", String(params.enabled));
  }

  return searchParams.toString();
}

function buildDeleteQuery(options: TestDefinitionDeleteOptions = {}): string {
  const searchParams = new URLSearchParams();

  searchParams.set("hardDelete", String(options.hardDelete ?? true));
  searchParams.set("recursive", String(options.recursive ?? true));

  return searchParams.toString();
}

function valuesEqual(left: unknown, right: unknown) {
  return JSON.stringify(left ?? null) === JSON.stringify(right ?? null);
}

function buildPatchOperations(
  original: TestDefinition,
  updates: UpdateTestDefinition
): TestDefinitionPatchOperation[] {
  const operations: TestDefinitionPatchOperation[] = [];
  const originalRecord = original as unknown as Record<string, unknown>;
  const updateRecord = updates as Record<string, unknown>;

  for (const field of PATCH_FIELDS) {
    if (!(field in updates)) {
      continue;
    }

    const nextValue = updateRecord[field];
    const currentValue = originalRecord[field];
    const path = `/${String(field)}`;

    if (nextValue === undefined || nextValue === null) {
      if (currentValue !== undefined && currentValue !== null) {
        operations.push({ op: "remove", path });
      }
      continue;
    }

    if (valuesEqual(currentValue, nextValue)) {
      continue;
    }

    operations.push({
      op: currentValue === undefined ? "add" : "replace",
      path,
      value: nextValue,
    });
  }

  return operations;
}

export const testLibrary = {
  createTestDefinition: (payload: CreateTestDefinition) =>
    request<TestDefinition>(TEST_DEFINITION_URL, {
      body: JSON.stringify(payload),
      method: "POST",
    }),
  deleteTestDefinitionByFqn: (fullyQualifiedName: string, options?: TestDefinitionDeleteOptions) =>
    request<TestDefinition | undefined>(
      `${TEST_DEFINITION_URL}/name/${encodeURIComponent(fullyQualifiedName)}?${buildDeleteQuery(options)}`,
      {
        method: "DELETE",
      }
    ),
  listTestDefinitions: async ({
    page = 1,
    signal,
    size = DEFAULT_PAGE_SIZE,
    ...params
  }: TestDefinitionListParams): Promise<TestDefinitionListResult> => {
    const response = await request<TestDefinitionListResponse>(
      `${TEST_DEFINITION_URL}?${buildListQuery({ ...params, page, size })}`,
      { signal }
    );

    return {
      items: response.data,
      page,
      paging: response.paging,
      size,
      total: response.paging.total,
    };
  },
  patchTestDefinition: (id: string, patch: TestDefinitionPatchOperation[]) =>
    request<TestDefinition>(`${TEST_DEFINITION_URL}/${encodeURIComponent(id)}`, {
      body: JSON.stringify(patch),
      headers: JSON_PATCH_HEADERS,
      method: "PATCH",
    }),
  setTestDefinitionEnabled: (
    original: TestDefinition,
    enabled: boolean
  ): Promise<TestDefinition> => {
    if (!original.id) {
      return Promise.reject(new Error("测试定义缺少 id，无法更新启用状态"));
    }

    const patch = buildPatchOperations(original, { enabled });
    if (patch.length === 0) {
      return Promise.resolve(original);
    }

    return testLibrary.patchTestDefinition(original.id, patch);
  },
  updateTestDefinition: (
    original: TestDefinition,
    payload: UpdateTestDefinition
  ): Promise<TestDefinition> => {
    if (!original.id) {
      return Promise.reject(new Error("测试定义缺少 id，无法更新"));
    }

    const patch = buildPatchOperations(original, payload);
    if (patch.length === 0) {
      return Promise.resolve(original);
    }

    return testLibrary.patchTestDefinition(original.id, patch);
  },
};
