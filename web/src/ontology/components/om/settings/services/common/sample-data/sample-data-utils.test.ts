import { describe, expect, it } from "vitest";

import {
  buildSampleDataCsv,
  normalizeSampleDataColumns,
  sampleDataCellValue,
} from "./sample-data-utils";

describe("sample-data-utils", () => {
  it("normalizes string and object columns", () => {
    expect(normalizeSampleDataColumns(["name", { dataType: "int", name: "age" }])).toEqual([
      { name: "name" },
      { dataType: "int", name: "age" },
    ]);
  });

  it("formats sample data values and escapes csv cells", () => {
    expect(sampleDataCellValue({ a: 1 })).toBe(JSON.stringify({ a: 1 }));
    expect(
      buildSampleDataCsv([{ name: "name" }, { name: "note" }], [["Alice", 'hello,"world"\nnext']])
    ).toBe('name,note\nAlice,"hello,""world""\nnext"');
  });
});
