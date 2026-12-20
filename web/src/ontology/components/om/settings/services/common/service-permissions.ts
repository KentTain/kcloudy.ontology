import type {
  OpenMetadataUser,
  PipelineServiceStatus,
  ServiceCategory,
  ServiceEntity,
} from "@/ontology/api/om";
import { isAdminUser } from "@/ontology/components/om/settings/settings-navigation";

export interface ServiceDetailPermissions {
  createIngestion: boolean;
  delete: boolean;
  deleteIngestion: boolean;
  edit: boolean;
  editIngestion: boolean;
  exportCsv: boolean;
  importCsv: boolean;
  restore: boolean;
  testConnection: boolean;
  view: boolean;
  viewAgents: boolean;
  viewConnection: boolean;
  viewDeleted: boolean;
}

export function resolveServiceDetailPermissions(
  service: ServiceEntity | undefined,
  currentUser?: OpenMetadataUser
): ServiceDetailPermissions {
  const admin = isAdminUser(currentUser);
  const authenticated = Boolean(currentUser);

  return {
    createIngestion: admin,
    delete: admin && !service?.deleted,
    deleteIngestion: admin,
    edit: admin && !service?.deleted,
    editIngestion: admin,
    exportCsv: admin && !service?.deleted,
    importCsv: admin && !service?.deleted,
    restore: admin && Boolean(service?.deleted),
    testConnection: admin && !service?.deleted,
    view: authenticated,
    viewAgents: canViewAgentsTab(service, currentUser, admin),
    viewConnection: admin,
    viewDeleted: admin,
  };
}

export function canViewAgentsTab(
  service?: ServiceEntity,
  currentUser?: OpenMetadataUser,
  isAdmin = isAdminUser(currentUser)
) {
  if (!service || service.deleted) {
    return false;
  }
  if (isAdmin) {
    return true;
  }
  const owners = service.owners ?? [];
  const userId = currentUser?.id;
  const userName = currentUser?.name;
  const teamIds = new Set((currentUser?.teams ?? []).map((team) => team.id));
  const teamNames = new Set(
    (currentUser?.teams ?? []).map((team) => team.name ?? team.displayName)
  );

  return owners.some((owner) => {
    if (owner.type === "user") {
      return owner.id === userId || owner.name === userName;
    }
    if (owner.type === "team") {
      return teamIds.has(owner.id) || teamNames.has(owner.name);
    }
    return false;
  });
}

export function canCreateIngestion(
  permissions: ServiceDetailPermissions,
  airflowStatus?: PipelineServiceStatus
) {
  return (
    permissions.createIngestion &&
    String(airflowStatus?.platform ?? "").toLowerCase() !== "disabled"
  );
}

export function canViewConnectionTab(permissions: ServiceDetailPermissions) {
  return permissions.viewConnection;
}

export function canTestConnection(
  permissions: ServiceDetailPermissions,
  service?: ServiceEntity,
  serviceCategory?: ServiceCategory
) {
  const serviceType = service?.serviceType || "";
  if (serviceCategory === "apiServices" && !["Rest", "REST"].includes(serviceType)) {
    return false;
  }

  return permissions.testConnection && Boolean(service?.connection?.config) && Boolean(serviceType);
}
