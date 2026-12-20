import type { OpenMetadataCsvExportResponse, SuccessExtra } from "./base";
import type { EntityReference } from "./explore";

export type CategoryProvider = "system" | "user" | "automation" | (string & {});

export interface AutoClassificationConfig {
  [key: string]: unknown;
}

export interface Recognizer {
  [key: string]: unknown;
}

export interface Classification {
  autoClassificationConfig?: AutoClassificationConfig;
  deleted?: boolean;
  description?: string;
  disabled?: boolean;
  displayName?: string;
  domains?: EntityReference[];
  fullyQualifiedName?: string;
  id?: string;
  mutuallyExclusive?: boolean;
  name: string;
  owners?: EntityReference[];
  provider?: CategoryProvider;
  reviewers?: EntityReference[];
  termCount?: number;
  updatedAt?: number;
  updatedBy?: string;
  usageCount?: number;
  version?: number;
}

export interface TagStyle {
  color?: string;
  iconURL?: string;
}

export interface TagAssetsPayload {
  assets: EntityReference[];
  dryRun?: boolean;
}

export interface Tag {
  autoClassificationEnabled?: boolean;
  autoClassificationPriority?: number;
  children?: EntityReference[];
  classification?: EntityReference | string;
  deleted?: boolean;
  deprecated?: boolean;
  description?: string;
  disabled?: boolean;
  displayName?: string;
  domains?: EntityReference[];
  fullyQualifiedName?: string;
  id?: string;
  mutuallyExclusive?: boolean;
  name: string;
  owners?: EntityReference[];
  parent?: EntityReference;
  provider?: CategoryProvider;
  recognizers?: Recognizer[];
  reviewers?: EntityReference[];
  style?: TagStyle;
  updatedAt?: number;
  updatedBy?: string;
  usageCount?: number;
  version?: number;
}

export interface CategoryPaging {
  after?: string;
  before?: string;
  total?: number;
}

export interface CategoryPagingResponse<T> {
  data?: T[];
  items?: T[];
  paging?: CategoryPaging;
  total?: number;
}

export interface ClassificationListParams {
  fields?: string | string[];
  limit?: number;
  signal?: AbortSignal;
}

export interface ClassificationDetailParams {
  fields?: string | string[];
  signal?: AbortSignal;
}

export interface TagListParams {
  after?: string;
  before?: string;
  disabled?: boolean;
  fields?: string | string[];
  limit?: number;
  offset?: number;
  page?: number;
  parent?: string;
  signal?: AbortSignal;
}

export interface CreateClassification {
  description: string;
  displayName?: string;
  domains?: string[];
  mutuallyExclusive?: boolean;
  name: string;
  owners?: EntityReference[];
}

export type UpdateClassification = Partial<
  Pick<
    Classification,
    "description" | "disabled" | "displayName" | "domains" | "mutuallyExclusive" | "owners"
  >
>;

export interface CreateTag {
  classification: string;
  description: string;
  displayName?: string;
  domains?: string[];
  name: string;
  owners?: EntityReference[];
  style?: TagStyle;
}

export type UpdateTag = Partial<
  Pick<Tag, "description" | "disabled" | "displayName" | "domains" | "owners" | "style">
>;

export type CategoryTableResult<T> = SuccessExtra<T[]>;
export type TagAssetsResponse = OpenMetadataCsvExportResponse | Tag;
