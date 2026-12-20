import type { JsonPatchOperation } from "./user";

export type CustomPropertyTypeCategory = "entity" | "field" | string;

export interface CustomPropertyEntityReference {
  deleted?: boolean;
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  href?: string;
  id: string;
  inherited?: boolean;
  name?: string;
  type: string;
}

export interface CustomPropertyConfigObject {
  columns?: string[];
  maxColumns?: number;
  minColumns?: number;
  multiSelect?: boolean;
  values?: string[];
  [key: string]: unknown;
}

export interface CustomPropertyConfig {
  config?: CustomPropertyConfigObject | string | string[];
}

export interface CustomProperty {
  customPropertyConfig?: CustomPropertyConfig;
  description: string;
  displayName?: string;
  name: string;
  propertyType: CustomPropertyEntityReference;
}

export interface CustomPropertyPayload {
  customPropertyConfig?: CustomPropertyConfig;
  description: string;
  displayName?: string;
  name: string;
  propertyType: {
    id: string;
    type: "type";
  };
}

export interface MetadataType {
  category?: CustomPropertyTypeCategory;
  customProperties?: CustomProperty[];
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  id?: string;
  name: string;
  schema?: string;
  updatedAt?: number;
  updatedBy?: string;
  version?: number;
}

export interface MetadataTypeListResponse {
  data: MetadataType[];
  paging?: {
    after?: string;
    before?: string;
    total?: number;
  };
}

export type MetadataTypePatch = JsonPatchOperation[];
