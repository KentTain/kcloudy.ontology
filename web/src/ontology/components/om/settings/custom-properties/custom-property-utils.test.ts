import { describe, expect, it } from "vitest";

import type { CustomProperty, MetadataType } from "@/ontology/api/om";
import { customPropertyEntityOptions } from "./custom-property-options";
import {
  buildCustomPropertyPayload,
  buildReplaceCustomPropertiesPatch,
  CUSTOM_PROPERTY_NAME_REGEX,
  formatCustomPropertyConfig,
  formatSchema,
  mergeExistingEntityReferenceConfig,
  removeCustomProperty,
} from "./custom-property-utils";

describe("custom-property-options", () => {
  it("covers all custom property routes", () => {
    expect(customPropertyEntityOptions).toHaveLength(23);
    expect(customPropertyEntityOptions.map((option) => option.tabKey)).toEqual([
      "api-collections",
      "api-endpoints",
      "data-product",
      "dashboard-data-model",
      "database",
      "database-schema",
      "metric",
      "table",
      "stored-procedures",
      "dashboard",
      "pipeline",
      "topic",
      "container",
      "ml-model",
      "search-index",
      "column",
      "glossary-term",
      "domain",
      "chart",
      "directory",
      "file",
      "spreadsheet",
      "worksheet",
    ]);
  });
});

describe("formatCustomPropertyConfig", () => {
  it("formats empty config", () => {
    expect(formatCustomPropertyConfig()).toBe("--");
  });

  it("formats string config", () => {
    expect(formatCustomPropertyConfig({ config: "yyyy-MM-dd" })).toBe("yyyy-MM-dd");
  });

  it("formats array config", () => {
    expect(formatCustomPropertyConfig({ config: ["table", "dashboard"] })).toBe(
      '["table","dashboard"]'
    );
  });

  it("formats enum config", () => {
    expect(
      formatCustomPropertyConfig({
        config: { multiSelect: true, values: ["P0", "P1"] },
      })
    ).toBe('["P0","P1"]\n多选：是');
  });

  it("formats table columns config", () => {
    expect(formatCustomPropertyConfig({ config: { columns: ["name", "value"] } })).toBe(
      "列：name、value"
    );
  });
});

describe("buildCustomPropertyPayload", () => {
  it("omits config for normal types", () => {
    expect(
      buildCustomPropertyPayload({
        description: "desc",
        name: "owner",
        propertyType: "type-id",
        propertyTypeName: "string",
      })
    ).toEqual({
      description: "desc",
      name: "owner",
      propertyType: { id: "type-id", type: "type" },
    });
  });

  it("builds enum config", () => {
    expect(
      buildCustomPropertyPayload({
        description: "desc",
        enumConfig: ["A", "A", " B "],
        multiSelect: true,
        name: "level",
        propertyType: "enum-id",
        propertyTypeName: "enum",
      }).customPropertyConfig
    ).toEqual({
      config: {
        multiSelect: true,
        values: ["A", "B"],
      },
    });
  });

  it("builds format config", () => {
    expect(
      buildCustomPropertyPayload({
        description: "desc",
        formatConfig: "yyyy-MM-dd",
        name: "date",
        propertyType: "date-id",
        propertyTypeName: "date-cp",
      }).customPropertyConfig
    ).toEqual({ config: "yyyy-MM-dd" });
  });

  it("builds entity reference config", () => {
    expect(
      buildCustomPropertyPayload({
        description: "desc",
        entityReferenceConfig: ["table", "dashboard"],
        name: "ref",
        propertyType: "ref-id",
        propertyTypeName: "entityReference",
      }).customPropertyConfig
    ).toEqual({ config: ["table", "dashboard"] });
  });

  it("builds table-cp config", () => {
    expect(
      buildCustomPropertyPayload({
        columns: ["name", "value"],
        description: "desc",
        name: "tableProp",
        propertyType: "table-id",
        propertyTypeName: "table-cp",
      }).customPropertyConfig
    ).toEqual({ config: { columns: ["name", "value"] } });
  });
});

describe("custom property mutations", () => {
  const properties: CustomProperty[] = [property("first"), property("second"), property("third")];
  const typeDetail: MetadataType = {
    customProperties: properties,
    id: "type-id",
    name: "table",
  };

  it("builds replace patch for customProperties", () => {
    expect(buildReplaceCustomPropertiesPatch(properties)).toEqual([
      {
        op: "replace",
        path: "/customProperties",
        value: properties,
      },
    ]);
  });

  it("removes only the selected property", () => {
    expect(removeCustomProperty(typeDetail, "second").map((item) => item.name)).toEqual([
      "first",
      "third",
    ]);
  });

  it("keeps existing entity reference config while appending new values", () => {
    expect(mergeExistingEntityReferenceConfig(["dashboard"], ["table", "topic"])).toEqual([
      "dashboard",
      "table",
      "topic",
    ]);
  });
});

describe("validation helpers", () => {
  it("accepts OpenMetadata custom property names", () => {
    expect(CUSTOM_PROPERTY_NAME_REGEX.test("Owner_1, Level")).toBe(true);
  });

  it("rejects JSON pointer unsafe characters", () => {
    expect(CUSTOM_PROPERTY_NAME_REGEX.test("Owner/Level")).toBe(false);
    expect(CUSTOM_PROPERTY_NAME_REGEX.test("Owner~Level")).toBe(false);
  });

  it("formats valid schema json", () => {
    expect(formatSchema('{"type":"object"}')).toEqual({
      content: '{\n  "type": "object"\n}',
      parseError: false,
    });
  });

  it("returns raw schema on parse failure", () => {
    expect(formatSchema("{bad")).toEqual({
      content: "{bad",
      parseError: true,
    });
  });
});

function property(name: string): CustomProperty {
  return {
    description: `${name} description`,
    name,
    propertyType: {
      id: "type-id",
      name: "string",
      type: "type",
    },
  };
}
