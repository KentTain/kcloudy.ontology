import { describe, expect, it } from "vitest";

import type { ConnectionSchemaField } from "@/ontology/components/om/settings/services/connection-schema-utils";
import { getConnectionSchemaFields } from "@/ontology/components/om/settings/services/connection-schema-utils";
import { connectionDisplayRows } from "./connection-display-utils";

describe("connection-display-utils", () => {
  it("builds compact connection summary rows", () => {
    const fields = [
      field("scheme", "enum"),
      field("username", "string"),
      field("authType", "object", {
        oneOf: [
          {
            properties: {
              password: {
                description: "Password used for the source service.",
                format: "password",
                title: "Password",
                type: "string",
              },
            },
            type: "object",
          },
        ],
      }),
      field("hostPort", "string"),
      field("schemaFilterPattern", "object", {
        default: {
          excludes: ["^information_schema$", "^performance_schema$"],
          includes: [],
        },
      }),
      field("databaseName", "string"),
      field("useSlowLogs", "boolean", { default: false }),
    ] satisfies ConnectionSchemaField[];

    const rows = connectionDisplayRows(fields, {
      authType: { password: "not-for-display" },
      databaseName: "ignored",
      hostPort: "mysql.example.com:3306",
      scheme: "mysql+pymysql",
      username: "metadata",
    });

    expect(rows.map((row) => row.key)).toEqual([
      "scheme",
      "username",
      "password",
      "hostPort",
      "schemaFilterPattern",
      "useSlowLogs",
    ]);
    expect(rows.find((row) => row.key === "password")).toMatchObject({
      secret: true,
      value: "••••••••",
    });
    expect(rows.find((row) => row.key === "schemaFilterPattern")?.value).toBe(
      "Excludes:\n^information_schema$, ^performance_schema$"
    );
    expect(rows.find((row) => row.key === "useSlowLogs")?.value).toBe("false");
  });

  it("shows API REST schema fields without exposing secrets", () => {
    const fields = getConnectionSchemaFields("apiServices", "Rest", {
      includeFilterPatterns: true,
    });
    const rows = connectionDisplayRows(
      fields,
      {
        openAPISchemaConnection: {
          openAPISchemaURL: "https://example.com/openapi.json",
        },
        token: "secret-token",
      },
      { displayAllFields: true }
    );

    expect(rows.map((row) => row.key)).toContain("openAPISchemaConnection.openAPISchemaURL");
    expect(rows.map((row) => row.key)).toContain("apiCollectionFilterPattern.includes");
    expect(rows.map((row) => row.key)).not.toContain("databaseFilterPattern");
    expect(rows.find((row) => row.key === "token")).toMatchObject({
      secret: true,
      value: "••••••••",
    });
  });

  it("redacts sensitive keys in nested object fallback values", () => {
    const fields = [
      field("customConfig", "object", { additionalProperties: true }),
    ] satisfies ConnectionSchemaField[];

    const row = connectionDisplayRows(
      fields,
      {
        customConfig: {
          endpoint: "https://example.com",
          token: "secret-token",
        },
      },
      { displayAllFields: true }
    )[0];

    expect(row?.value).toContain("••••••••");
    expect(row?.value).not.toContain("secret-token");
    expect(row?.value).toContain("https://example.com");
  });
});

function field(
  key: string,
  type: ConnectionSchemaField["type"],
  schema: Partial<ConnectionSchemaField["schema"]> = {}
): ConnectionSchemaField {
  return {
    description: `${key} description`,
    key,
    label: key,
    path: [key],
    required: false,
    schema: {
      type: type === "enum" ? "string" : type,
      ...schema,
    },
    type,
  };
}
