/**
 * 任务域 API（C10-B1）：任务 CRUD / resolve-close 状态机 / 任务评论
 *
 * 取数三形态：列表 body `{data, paging}` → 读 `.data ?? []`；
 * count 信封 `{"data": {状态桶}}` → 读 `.data`；单对象/创建/流转 → 裸体直用。
 */

import { apiClient } from "@/framework/api/client";

/** taskType 裁剪子集（OM 15 型裁剪，design D2） */
export type TaskType =
  | "DescriptionUpdate"
  | "TagUpdate"
  | "RequestApproval"
  | "GlossaryApproval"
  | "Generic";

/** 状态机：Open → resolve(Approved|Rejected) | close(Completed|Cancelled)，终态不可逆 */
export type TaskStatus = "Open" | "Approved" | "Rejected" | "Completed" | "Cancelled";

export type TaskPriority = "Critical" | "High" | "Medium" | "Low";

export interface TaskAssignee {
  id: string;
  name?: string;
}

/** 任务（TaskResource camelCase 契约） */
export interface OmTask {
  id: string;
  name: string;
  displayName?: string | null;
  description?: string | null;
  category: string;
  type: string;
  status: string;
  priority: string;
  about: string;
  entityType: string;
  entityId: string;
  entityFqn: string;
  assignees: TaskAssignee[];
  payload: Record<string, unknown>;
  resolution?: {
    type: string;
    resolvedBy?: string;
    resolvedAt?: string;
    comment?: string | null;
  } | null;
  dueDate?: string | null;
  commentCount: number;
  createdBy: string;
  updatedBy?: string | null;
  createdAt?: string | null;
  updatedAt?: string | null;
}

export interface TaskListParams {
  status?: string;
  type?: string;
  category?: string;
  assignee?: string;
  creator?: string;
  limit?: number;
  offset?: number;
}

/** count 端点五桶（Open + 四终态，后端缺桶补零） */
export interface TaskCountBuckets {
  Open: number;
  Approved: number;
  Rejected: number;
  Completed: number;
  Cancelled: number;
}

export interface TaskCreateInput {
  type: string;
  about: string;
  name?: string;
  displayName?: string;
  description?: string;
  priority?: string;
  assignees?: TaskAssignee[];
  payload?: Record<string, unknown>;
  dueDate?: string;
}

/** OM entityLink 形态（后端 parse_entity_link 同源） */
export function buildEntityLink(entityType: string, fqn: string): string {
  return `<#E::${entityType}::${fqn}>`;
}

export async function listTasks(params?: TaskListParams): Promise<OmTask[]> {
  const response = await apiClient.get<{ data: OmTask[] }, { data: OmTask[] }>(
    "/ontology/api/v1/tasks",
    {
      params,
    }
  );
  return response?.data ?? [];
}

/** 列表整页形态（页面 DataTable 需要 paging.total 时用，searchQuery 同式先例） */
export interface TaskPage {
  data: OmTask[];
  paging: { total: number; before?: string; after?: string };
}

export async function listTasksPage(params?: TaskListParams): Promise<TaskPage> {
  const response = await apiClient.get<TaskPage, TaskPage>("/ontology/api/v1/tasks", { params });
  return { data: response?.data ?? [], paging: response?.paging ?? { total: 0 } };
}

export async function countTasks(params?: {
  assignee?: string;
  creator?: string;
}): Promise<TaskCountBuckets> {
  const response = await apiClient.get<{ data: TaskCountBuckets }, { data: TaskCountBuckets }>(
    "/ontology/api/v1/tasks/count",
    {
      params,
    }
  );
  return response.data ?? { Open: 0, Approved: 0, Rejected: 0, Completed: 0, Cancelled: 0 };
}

export function getTask(taskId: string): Promise<OmTask> {
  return apiClient.get<OmTask, OmTask>(`/ontology/api/v1/tasks/${taskId}`);
}

export function createTask(input: TaskCreateInput): Promise<OmTask> {
  return apiClient.post<OmTask, OmTask>("/ontology/api/v1/tasks", input);
}

/** resolve：Approved 时按应用矩阵把建议值落到目标实体 */
export function resolveTask(
  taskId: string,
  body: { resolutionType: "Approved" | "Rejected"; comment?: string; newValue?: string }
): Promise<OmTask> {
  return apiClient.post<OmTask, OmTask>(`/ontology/api/v1/tasks/${taskId}/resolve`, body);
}

/** close：Completed/Cancelled，无实体副作用 */
export function closeTask(
  taskId: string,
  status: "Completed" | "Cancelled",
  comment?: string
): Promise<OmTask> {
  return apiClient.post<OmTask, OmTask>(`/ontology/api/v1/tasks/${taskId}/close`, {
    status,
    comment,
  });
}

// ========== 任务评论 ==========

export interface TaskComment {
  id: string;
  taskId: string;
  message: string;
  createdBy: string;
  createdAt?: string | null;
}

/** 评论列表（裸 list body） */
export async function listTaskComments(taskId: string): Promise<TaskComment[]> {
  const response = await apiClient.get<TaskComment[], TaskComment[]>(
    `/ontology/api/v1/tasks/${taskId}/comments`
  );
  return Array.isArray(response) ? response : [];
}

export function addTaskComment(taskId: string, message: string): Promise<TaskComment> {
  return apiClient.post<TaskComment, TaskComment>(`/ontology/api/v1/tasks/${taskId}/comments`, {
    message,
  });
}

export function updateTaskComment(commentId: string, message: string): Promise<TaskComment> {
  return apiClient.put<TaskComment, TaskComment>(`/ontology/api/v1/tasks/comments/${commentId}`, {
    message,
  });
}

export function deleteTaskComment(commentId: string): Promise<void> {
  return apiClient.delete<void, void>(`/ontology/api/v1/tasks/comments/${commentId}`);
}

// ========== 任务表单字段（C10 余项 B1 尾巴·IntakeForms 简化等价） ==========

/** 控件枚举（6 型，与后端 FIELD_CONTROLS 对齐） */
export type TaskFieldControl = "input" | "textarea" | "select" | "number" | "date" | "people";

/** 字段定义（管理面配置；RequestTaskDialog 据此动态渲染） */
export interface TaskFormField {
  id: string;
  taskType: string;
  name: string;
  label: string;
  control: TaskFieldControl;
  required: boolean;
  options: { label: string; value: string }[];
  sortOrder: number;
}

export interface TaskFormFieldInput {
  taskType: string;
  name: string;
  label: string;
  control?: string;
  required?: boolean;
  options?: { label: string; value: string }[];
  sortOrder?: number;
}

/** 按任务类型读取字段定义（裸数组端点；type 缺省后端返回空） */
export async function listTaskFormFields(taskType: string): Promise<TaskFormField[]> {
  const response = await apiClient.get<TaskFormField[], TaskFormField[]>(
    "/ontology/api/v1/tasks/form-fields",
    {
      params: { type: taskType },
    }
  );
  return Array.isArray(response) ? response : [];
}

export function createTaskFormField(input: TaskFormFieldInput): Promise<TaskFormField> {
  return apiClient.post<TaskFormField, TaskFormField>("/ontology/api/v1/tasks/form-fields", input);
}

export function updateTaskFormField(
  fieldId: string,
  changes: Partial<TaskFormFieldInput>
): Promise<TaskFormField> {
  return apiClient.put<TaskFormField, TaskFormField>(
    `/ontology/api/v1/tasks/form-fields/${fieldId}`,
    changes
  );
}

export function deleteTaskFormField(fieldId: string): Promise<void> {
  return apiClient.delete<void, void>(`/ontology/api/v1/tasks/form-fields/${fieldId}`);
}
