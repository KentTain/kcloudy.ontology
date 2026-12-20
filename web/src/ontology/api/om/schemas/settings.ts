export interface SettingsDynamicMenuItem {
  description?: string;
  displayName?: string;
  fullyQualifiedName?: string;
  icon?: string;
  id?: string;
  name?: string;
  provider?: string;
  status?: string;
  type?: string;
}

export interface SettingsDynamicMenuResponse {
  data?: SettingsDynamicMenuItem[];
  items?: SettingsDynamicMenuItem[];
}

export interface SecurityConfiguration {
  authenticationConfiguration?: import("./auth").AuthenticationConfiguration;
  authorizerConfiguration?: Record<string, unknown>;
}

export interface GlossaryTermRelationSettings {
  relationTypes?: GlossaryTermRelationType[];
}

export interface GlossaryTermRelationSettingsResponse {
  config_value?: GlossaryTermRelationSettings;
}

export interface ResourceFeatureLimit {
  configuredLimit: {
    disableFields?: string[];
    disabledFields?: string[];
    limits?: {
      hardLimit?: number;
      softLimit?: number;
    };
    name?: string;
  };
  currentCount?: number;
  limitReached?: boolean;
  name?: string;
}

export interface ResourceFeatureLimitResponse {
  featureLimitStatuses?: ResourceFeatureLimit[];
}

export interface GlossaryTermRelationType {
  cardinality?: RelationCardinality;
  category: RelationCategory;
  color?: string;
  description?: string;
  displayName: string;
  inverseRelation?: string;
  isCrossGlossaryAllowed?: boolean;
  isSymmetric?: boolean;
  isSystemDefined?: boolean;
  isTransitive?: boolean;
  name: string;
  rdfPredicate?: string;
  sourceMax?: number | null;
  targetMax?: number | null;
}

export enum RelationCardinality {
  Custom = "CUSTOM",
  ManyToMany = "MANY_TO_MANY",
  ManyToOne = "MANY_TO_ONE",
  OneToMany = "ONE_TO_MANY",
  OneToOne = "ONE_TO_ONE",
}

export enum RelationCategory {
  Associative = "associative",
  Equivalence = "equivalence",
  Hierarchical = "hierarchical",
}
