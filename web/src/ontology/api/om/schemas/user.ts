export interface OpenMetadataUser {
  defaultPersona?: {
    deleted?: boolean;
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
    type?: string;
  };
  deleted?: boolean;
  description?: string;
  displayName?: string;
  domains?: Array<{
    deleted?: boolean;
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
    type?: string;
  }>;
  email?: string;
  fullyQualifiedName?: string;
  id: string;
  inheritedPersonas?: Array<{
    deleted?: boolean;
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
    type?: string;
  }>;
  inheritedRoles?: Array<{
    deleted?: boolean;
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
    type?: string;
  }>;
  isAdmin?: boolean;
  isBot?: boolean;
  lastActivityTime?: number;
  lastLoginTime?: number;
  name: string;
  personas?: Array<{
    deleted?: boolean;
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
    type?: string;
  }>;
  profile?: {
    images?: {
      image?: string;
      image24?: string;
      image32?: string;
      image48?: string;
      image72?: string;
      image192?: string;
      image512?: string;
    };
  };
  roles?: Array<{
    deleted?: boolean;
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
    type?: string;
  }>;
  teams?: Array<{
    deleted?: boolean;
    displayName?: string;
    fullyQualifiedName?: string;
    id?: string;
    name?: string;
    type?: string;
  }>;
  timezone?: string;
}

export interface UserProfileUpdate {
  displayName?: string;
  email?: string;
}

export interface JsonPatchOperation {
  op: "add" | "remove" | "replace";
  path: string;
  value?: unknown;
}

export interface PersonalAccessToken {
  expiryDate: number;
  jwtToken?: string;
  token: string;
  tokenName?: string;
  tokenType?: string;
  userId: string;
}

export type PersonalAccessTokenExpiry = "1" | "30" | "60" | "7" | "90" | "OneHour";

export interface CreatePersonalAccessTokenRequest {
  JWTTokenExpiry: PersonalAccessTokenExpiry;
  tokenName: string;
}
