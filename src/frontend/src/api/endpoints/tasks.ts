import { tenantClient as client } from '../client';
import { fetchAllPages, MAX_PAGE_SIZE } from '../paginate';
import type {
  BatchResponse,
  HSTValidationResult,
  TaskPhoto,
  TaskAuditEntry,
  TaskCloneRequest,
  TaskComment,
  TaskCompleteRequest,
  TaskItem,
  TaskItemCreate,
  TaskItemUpdate,
  TaskOrigin,
  TaskTemplate,
  TaskTemplateCreate,
  TaskTemplateUpdate,
  WorkflowAddTaskRequest,
  WorkflowExecution,
  WorkflowInstantiateRequest,
  WorkflowPhase,
  WorkflowPhaseCreate,
  WorkflowPhaseSuggestion,
  WorkflowPhaseUpdate,
  WorkflowTargetType,
  WorkflowTemplate,
  WorkflowTemplateCreate,
  WorkflowTemplateUpdate,
} from '../types';

const BASE = '/tasks';

// -- Workflow Templates --

export async function listWorkflows(
  offset = 0,
  limit = 50,
  speciesKey?: string,
  targetEntityType?: WorkflowTargetType,
): Promise<WorkflowTemplate[]> {
  const params: Record<string, unknown> = { offset, limit };
  if (speciesKey) params.species_key = speciesKey;
  if (targetEntityType) params.target_entity_type = targetEntityType;
  const { data } = await client.get<WorkflowTemplate[]>(
    `${BASE}/workflows`,
    { params },
  );
  return data;
}

/** Every workflow template, page by page (#3015): the template list searches and sorts client-side. */
export async function listAllWorkflows(speciesKey?: string, pageSize = MAX_PAGE_SIZE): Promise<WorkflowTemplate[]> {
  return fetchAllPages((offset, limit) => listWorkflows(offset, limit, speciesKey), pageSize);
}

export async function createWorkflow(
  payload: WorkflowTemplateCreate,
): Promise<WorkflowTemplate> {
  const { data } = await client.post<WorkflowTemplate>(
    `${BASE}/workflows`,
    payload,
  );
  return data;
}

export async function getWorkflow(key: string): Promise<WorkflowTemplate> {
  const { data } = await client.get<WorkflowTemplate>(
    `${BASE}/workflows/${key}`,
  );
  return data;
}

export async function updateWorkflow(
  key: string,
  payload: WorkflowTemplateUpdate,
): Promise<WorkflowTemplate> {
  const { data } = await client.put<WorkflowTemplate>(
    `${BASE}/workflows/${key}`,
    payload,
  );
  return data;
}

export async function deleteWorkflow(key: string): Promise<void> {
  await client.delete(`${BASE}/workflows/${key}`);
}

export async function duplicateWorkflow(key: string, name: string): Promise<WorkflowTemplate> {
  const { data } = await client.post<WorkflowTemplate>(
    `${BASE}/workflows/${key}/duplicate`,
    null,
    { params: { name } },
  );
  return data;
}

export interface WorkflowExecutionEnriched {
  key: string;
  entity_key: string;
  entity_type: string;
  entity_name: string;
  plant_removed: boolean;
  species_name: string;
  completion_percentage: number;
  on_schedule: boolean;
  started_at: string | null;
  completed_at: string | null;
}

/**
 * Every execution of a workflow template, newest first. The route returns one bounded page since MT-035 (#2131); every
 * page is read so the execution list stays complete.
 */
export async function listWorkflowExecutions(
  key: string,
): Promise<WorkflowExecutionEnriched[]> {
  return fetchAllPages(async (offset, limit) => {
    const { data } = await client.get<WorkflowExecutionEnriched[]>(
      `${BASE}/workflows/${key}/executions`,
      { params: { offset, limit } },
    );
    return data;
  });
}

export async function instantiateWorkflow(
  key: string,
  payload: WorkflowInstantiateRequest,
): Promise<WorkflowExecution> {
  const { data } = await client.post<WorkflowExecution>(
    `${BASE}/workflows/${key}/instantiate`,
    payload,
  );
  return data;
}

// -- Workflow Phases --

export async function listWorkflowPhases(
  wfKey: string,
): Promise<WorkflowPhase[]> {
  const { data } = await client.get<WorkflowPhase[]>(
    `${BASE}/workflows/${wfKey}/phases`,
  );
  return data;
}

export async function createWorkflowPhase(
  wfKey: string,
  payload: WorkflowPhaseCreate,
): Promise<WorkflowPhase> {
  const { data } = await client.post<WorkflowPhase>(
    `${BASE}/workflows/${wfKey}/phases`,
    payload,
  );
  return data;
}

export async function updateWorkflowPhase(
  key: string,
  payload: WorkflowPhaseUpdate,
): Promise<WorkflowPhase> {
  const { data } = await client.put<WorkflowPhase>(
    `${BASE}/phases/${key}`,
    payload,
  );
  return data;
}

export async function deleteWorkflowPhase(key: string): Promise<void> {
  await client.delete(`${BASE}/phases/${key}`);
}

export async function reorderPhases(
  phases: { key: string; phase_order: number }[],
): Promise<WorkflowPhase[]> {
  const { data } = await client.put<WorkflowPhase[]>(
    `${BASE}/phases/reorder`,
    { phases },
  );
  return data;
}

export async function listPhaseSuggestions(): Promise<WorkflowPhaseSuggestion[]> {
  const { data } = await client.get<WorkflowPhaseSuggestion[]>(
    `${BASE}/phases/suggestions`,
  );
  return data;
}

// -- Task Templates --

export async function listTaskTemplates(
  workflowKey: string,
): Promise<TaskTemplate[]> {
  const { data } = await client.get<TaskTemplate[]>(
    `${BASE}/workflows/${workflowKey}/templates`,
  );
  return data;
}

export async function createTaskTemplate(
  payload: TaskTemplateCreate,
): Promise<TaskTemplate> {
  const { data } = await client.post<TaskTemplate>(
    `${BASE}/templates`,
    payload,
  );
  return data;
}

export async function getTaskTemplate(key: string): Promise<TaskTemplate> {
  const { data } = await client.get<TaskTemplate>(`${BASE}/templates/${key}`);
  return data;
}

export async function updateTaskTemplate(
  key: string,
  payload: TaskTemplateUpdate,
): Promise<TaskTemplate> {
  const { data } = await client.put<TaskTemplate>(
    `${BASE}/templates/${key}`,
    payload,
  );
  return data;
}

export async function deleteTaskTemplate(key: string): Promise<void> {
  await client.delete(`${BASE}/templates/${key}`);
}

// -- Tasks --

export async function listTasks(
  offset = 0,
  limit = 50,
  filters?: {
    status?: string;
    category?: string;
    entity_type?: string;
    entity_key?: string;
    /** Provenances to keep (repeated `origin` parameter). Omit for every origin. */
    origin?: readonly TaskOrigin[];
  },
): Promise<TaskItem[]> {
  const params: Record<string, string | number | readonly string[]> = { offset, limit };
  if (filters?.status) params.status = filters.status;
  if (filters?.category) params.category = filters.category;
  if (filters?.entity_type) params.entity_type = filters.entity_type;
  if (filters?.entity_key) params.entity_key = filters.entity_key;
  // A *present but empty* list would mean "no origin matches" server-side, which
  // no caller wants; "every origin" is the absent parameter (#1503).
  if (filters?.origin?.length) params.origin = filters.origin;
  const { data } = await client.get<TaskItem[]>(BASE, {
    params,
    // axios serialises `origin: ['a','b']` as `origin[]=a` by default; FastAPI
    // expects the parameter repeated without brackets.
    paramsSerializer: { indexes: null },
  });
  return data;
}

/**
 * Every task matching the filters, paged until a short page (#3015). `listTasks` returns one bounded page; the tasks
 * of a run or plant listed from it lose every task past it.
 */
export async function listAllTasks(
  filters?: Parameters<typeof listTasks>[2],
  pageSize = MAX_PAGE_SIZE,
): Promise<TaskItem[]> {
  return fetchAllPages((offset, limit) => listTasks(offset, limit, filters), pageSize);
}

export async function createTask(payload: TaskItemCreate): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(BASE, payload);
  return data;
}

export async function getTask(key: string): Promise<TaskItem> {
  const { data } = await client.get<TaskItem>(`${BASE}/${key}`);
  return data;
}

export async function updateTask(
  key: string,
  payload: TaskItemUpdate,
): Promise<TaskItem> {
  const { data } = await client.put<TaskItem>(`${BASE}/${key}`, payload);
  return data;
}

export async function deleteTask(key: string): Promise<void> {
  await client.delete(`${BASE}/${key}`);
}

/**
 * Upload a photo for a task and return its attachment (REQ-006).
 *
 * The photo is *not* attached to the task here: the completion form stages the
 * returned `attachment_id` values and submits them with `completeTask`, which is
 * what writes `photo_refs` and what the `requires_photo` gate reads. Until #1339
 * the backend served no route at all for this, so a task with `requires_photo`
 * could not be completed.
 */
export async function uploadTaskPhoto(
  key: string,
  file: File,
): Promise<TaskPhoto> {
  const formData = new FormData();
  formData.append('file', file);
  const { data } = await client.post<TaskPhoto>(
    `${BASE}/${key}/photos`,
    formData,
    { headers: { 'Content-Type': 'multipart/form-data' } },
  );
  return data;
}

/**
 * Delete a task photo, storage object and thumbnails included (#1393).
 *
 * The remove button used to drop the reference from local state and issue no
 * request, because there was no route to issue one to — a control that looked like
 * a delete while the bytes stayed, counting against the tenant's storage quota with
 * no surface that reached them.
 *
 * Idempotent server-side: removing an id that is already gone answers 204, so a
 * double click or a race with the nightly orphan sweep is not an error.
 */
export async function deleteTaskPhoto(key: string, attachmentId: string): Promise<void> {
  await client.delete(`${BASE}/${key}/photos/${attachmentId}`);
}

export async function startTask(key: string): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(`${BASE}/${key}/start`);
  return data;
}

export async function completeTask(
  key: string,
  payload: TaskCompleteRequest,
): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(
    `${BASE}/${key}/complete`,
    payload,
  );
  return data;
}

export async function skipTask(key: string): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(`${BASE}/${key}/skip`);
  return data;
}

/** Take a deferred watering reminder back: due on its original date again, not deferred again today (F-30). */
export async function restoreDeferral(key: string): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(`${BASE}/${key}/restore-deferral`);
  return data;
}

// -- Specialized queries --

/**
 * What the queue is asked for. Every field is a **query** parameter, never a
 * post-filter: the endpoint answers at most 200 rows, so a narrowing applied to
 * the answer can only ever see what the cap already let through (#1484, #1503).
 */
export interface TaskQueueQuery {
  /** Restrict to one plant instance. */
  plantKey?: string | null;
  /** Restrict to one task category. */
  category?: string | null;
  /** Provenances to keep (repeated `origin` parameter). Omit for every origin. */
  origin?: readonly TaskOrigin[];
}

export async function getTaskQueue(query: TaskQueueQuery = {}): Promise<TaskItem[]> {
  const params: Record<string, string | readonly string[]> = {};
  if (query.plantKey) params.plant_key = query.plantKey;
  if (query.category) params.category = query.category;
  if (query.origin?.length) params.origin = query.origin;
  const { data } = await client.get<TaskItem[]>(`${BASE}/queue`, {
    params,
    paramsSerializer: { indexes: null },
  });
  return data;
}

export async function getOverdueTasks(): Promise<TaskItem[]> {
  const { data } = await client.get<TaskItem[]>(`${BASE}/overdue`);
  return data;
}

export async function generateCareReminders(): Promise<{ created: number; skipped: number }> {
  const { data } = await client.post<{ created: number; skipped: number }>(`${BASE}/generate-care-reminders`);
  return data;
}

/**
 * Every task of a plant, by due date. The route returns one bounded page since MT-035 (#2131); every page is read so
 * the list this feeds stays complete.
 */
export async function getTasksForPlant(
  plantKey: string,
  status?: string,
): Promise<TaskItem[]> {
  return fetchAllPages(async (offset, limit) => {
    const params: Record<string, string | number> = { offset, limit };
    if (status) params.status = status;
    const { data } = await client.get<TaskItem[]>(
      `${BASE}/plants/${plantKey}`,
      { params },
    );
    return data;
  });
}

// -- HST Validation --

export async function validateHST(payload: {
  task_name: string;
  current_phase: string;
  recent_hst_tasks?: Record<string, unknown>[];
  species_name?: string;
}): Promise<HSTValidationResult> {
  const { data } = await client.post<HSTValidationResult>(
    `${BASE}/validate-hst`,
    payload,
  );
  return data;
}

// -- Clone & Reopen --

export async function cloneTask(
  key: string,
  payload: TaskCloneRequest = {},
): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(
    `${BASE}/${key}/clone`,
    payload,
  );
  return data;
}

export async function reopenTask(key: string): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(`${BASE}/${key}/reopen`, {});
  return data;
}

// -- Batch Operations --

/**
 * Task keys one batch request may carry: the backend refuses a longer `task_keys` with 422
 * (`MAX_BATCH_TASK_KEYS` in `src/backend/app/api/v1/tasks/schemas.py`, = `MAX_BATCH_COMPLETION`, #2757 SEC-004).
 * A larger selection ("select all" on the task queue) is sent in blocks of this size, one after another, and the
 * per-key results are merged.
 */
export const MAX_BATCH_TASK_KEYS = 200;

/** Split `keys` into blocks of at most {@link MAX_BATCH_TASK_KEYS}. */
export function chunkTaskKeys(keys: readonly string[]): string[][] {
  const chunks: string[][] = [];
  for (let i = 0; i < keys.length; i += MAX_BATCH_TASK_KEYS)
    chunks.push(keys.slice(i, i + MAX_BATCH_TASK_KEYS));
  return chunks;
}

/**
 * Send one batch per block, sequentially, and merge the per-key results in key order.
 * Each caller keeps its literal `client.post` path so the endpoint join
 * (`test_frontend_endpoints_are_served.py`) can resolve the call site.
 */
async function sendInChunks(
  taskKeys: readonly string[],
  send: (chunk: string[]) => Promise<{ data: BatchResponse }>,
): Promise<BatchResponse> {
  const merged: BatchResponse = { succeeded: [], failed: [] };
  for (const chunk of chunkTaskKeys(taskKeys)) {
    const { data } = await send(chunk);
    merged.succeeded.push(...data.succeeded);
    merged.failed.push(...data.failed);
  }
  return merged;
}

export async function batchStatusChange(
  taskKeys: string[],
  action: 'start' | 'complete' | 'skip',
  completionNotes?: string,
): Promise<BatchResponse> {
  return sendInChunks(taskKeys, (chunk) =>
    client.post<BatchResponse>(`${BASE}/batch/status`, {
      task_keys: chunk,
      action,
      completion_notes: completionNotes,
    }),
  );
}

export async function batchDelete(taskKeys: string[]): Promise<BatchResponse> {
  return sendInChunks(taskKeys, (chunk) =>
    client.post<BatchResponse>(`${BASE}/batch/delete`, { task_keys: chunk }),
  );
}

export async function batchAssign(
  taskKeys: string[],
  assignedToUserKey: string,
): Promise<BatchResponse> {
  return sendInChunks(taskKeys, (chunk) =>
    client.post<BatchResponse>(`${BASE}/batch/assign`, {
      task_keys: chunk,
      assigned_to_user_key: assignedToUserKey,
    }),
  );
}

// -- Comments --

export async function listTaskComments(
  taskKey: string,
): Promise<TaskComment[]> {
  const { data } = await client.get<TaskComment[]>(
    `${BASE}/${taskKey}/comments`,
  );
  return data;
}

export async function createTaskComment(
  taskKey: string,
  commentText: string,
): Promise<TaskComment> {
  const { data } = await client.post<TaskComment>(
    `${BASE}/${taskKey}/comments`,
    { comment_text: commentText },
  );
  return data;
}

export async function updateTaskComment(
  taskKey: string,
  commentKey: string,
  commentText: string,
): Promise<TaskComment> {
  const { data } = await client.put<TaskComment>(
    `${BASE}/${taskKey}/comments/${commentKey}`,
    { comment_text: commentText },
  );
  return data;
}

export async function deleteTaskComment(
  taskKey: string,
  commentKey: string,
): Promise<void> {
  await client.delete(`${BASE}/${taskKey}/comments/${commentKey}`);
}

// -- Audit / History --

export async function getTaskHistory(
  taskKey: string,
): Promise<TaskAuditEntry[]> {
  const { data } = await client.get<TaskAuditEntry[]>(
    `${BASE}/${taskKey}/history`,
  );
  return data;
}

// -- Workflow Executions --

export async function getWorkflowExecution(
  key: string,
): Promise<WorkflowExecution> {
  const { data } = await client.get<WorkflowExecution>(
    `${BASE}/executions/${key}`,
  );
  return data;
}

export async function addTaskToWorkflow(
  executionKey: string,
  payload: WorkflowAddTaskRequest,
): Promise<TaskItem> {
  const { data } = await client.post<TaskItem>(
    `${BASE}/executions/${executionKey}/tasks`,
    payload,
  );
  return data;
}
