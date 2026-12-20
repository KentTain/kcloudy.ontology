import { describe, expect, it } from "vitest";

import {
  buildEditableConnectionConfig,
  stripConnectionFilterPatterns,
} from "./connection-config-utils";

describe("connection-config-utils", () => {
  it("preserves hidden connection fields and empty values while rebuilding filters", () => {
    const original = {
      apiCollectionFilterPattern: {
        excludes: ["^internal$"],
        includes: ["^orders$"],
      },
      emptyString: "",
      nested: {
        emptyString: "",
        keepFalse: false,
        keepNull: null,
      },
      token: "secret-token",
      type: "Rest",
      unknownFilterPattern: {
        includes: ["^keep-me$"],
      },
    };

    const editable = stripConnectionFilterPatterns(original, ["apiCollectionFilterPattern"]);
    const result = buildEditableConnectionConfig(
      editable,
      {
        "apiCollectionFilterPattern.excludes": [],
        "apiCollectionFilterPattern.includes": ["^public$"],
      },
      "Rest",
      ["apiCollectionFilterPattern"]
    );

    expect(result).toEqual({
      apiCollectionFilterPattern: {
        includes: ["^public$"],
      },
      emptyString: "",
      nested: {
        emptyString: "",
        keepFalse: false,
        keepNull: null,
      },
      token: "secret-token",
      type: "Rest",
      unknownFilterPattern: {
        includes: ["^keep-me$"],
      },
    });
    expect(original.apiCollectionFilterPattern).toEqual({
      excludes: ["^internal$"],
      includes: ["^orders$"],
    });
  });
});
