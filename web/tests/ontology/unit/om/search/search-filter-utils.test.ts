import { describe, expect, it } from "vitest";

import { mergeSearchQueryFilters } from "@/ontology/components/om/search/search-filter-utils";

describe("mergeSearchQueryFilters", () => {
  const domainFilter = {
    query: {
      bool: {
        must: [
          {
            bool: {
              should: [
                { term: { "domains.fullyQualifiedName": "HR" } },
                { prefix: { "domains.fullyQualifiedName": "HR." } },
              ],
            },
          },
        ],
        must_not: [{ terms: { entityType: ["dataProduct", "tableColumn"] } }],
      },
    },
  };

  it("单过滤器直传时保留 must_not（域资产页签排除 dataProduct 依赖此语义）", () => {
    const merged = mergeSearchQueryFilters(domainFilter as never);
    expect((merged?.query as { bool: { must_not?: unknown[] } }).bool.must_not).toEqual(
      domainFilter.query.bool.must_not
    );
  });

  it("合并时 must 与 must_not 均拼接", () => {
    const quickFilter = {
      query: {
        bool: {
          must: [{ term: { "tags.tagFQN": "PII" } }],
          must_not: [{ terms: { entityType: ["query"] } }],
        },
      },
    };
    const merged = mergeSearchQueryFilters(domainFilter as never, quickFilter as never);
    expect((merged?.query as { bool: { must?: unknown[] } }).bool.must).toHaveLength(2);
    expect((merged?.query as { bool: { must_not?: unknown[] } }).bool.must_not).toEqual([
      { terms: { entityType: ["dataProduct", "tableColumn"] } },
      { terms: { entityType: ["query"] } },
    ]);
  });

  it("第二个过滤器缺 must_not 时保留第一个的 must_not", () => {
    const merged = mergeSearchQueryFilters(domainFilter as never, undefined);
    expect((merged?.query as { bool: { must?: unknown[] } }).bool.must).toHaveLength(1);
    expect((merged?.query as { bool: { must_not?: unknown[] } }).bool.must_not).toEqual(
      domainFilter.query.bool.must_not
    );
  });

  it("仅 must_not 无 must 时仍返回有效信封", () => {
    const onlyNot = {
      query: {
        bool: {
          must_not: [{ terms: { entityType: ["dataProduct"] } }],
        },
      },
    };
    const merged = mergeSearchQueryFilters(onlyNot as never);
    expect((merged?.query as { bool: { must?: unknown[] } }).bool.must).toBeUndefined();
    expect((merged?.query as { bool: { must_not?: unknown[] } }).bool.must_not).toEqual(
      onlyNot.query.bool.must_not
    );
  });

  it("全空入参返回 undefined", () => {
    expect(mergeSearchQueryFilters(undefined, undefined)).toBeUndefined();
  });
});
