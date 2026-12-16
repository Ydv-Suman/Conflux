import { authenticatedServiceRequest } from '../auth/session';
import { AGENT_API_URL } from '../../config';

const AGENT_URL = AGENT_API_URL;

const agentGet = <T>(path: string) =>
  authenticatedServiceRequest<T>(AGENT_URL, path, 'GET');

const agentPost = <T>(path: string, body?: object) =>
  authenticatedServiceRequest<T>(AGENT_URL, path, 'POST', body);

const agentDelete = <T>(path: string) =>
  authenticatedServiceRequest<T>(AGENT_URL, path, 'DELETE');

// --- Types ---

export type Assistant = {
  id: string;
  type: 'personal' | 'shared';
  team_id: string;
  user_id: string | null;
  display_name: string;
  configuration: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type AgentTask = {
  id: string;
  team_id: string;
  project_id: string;
  workstream_id: string;
  owner_id: string;
  title: string;
  status: 'open' | 'in_progress' | 'in_review' | 'blocked' | 'changes_requested' | 'done' | 'cancelled';
  current_specification_version: number | null;
  control_holder_id: string | null;
  created_at: string;
  updated_at: string;
};

export type AgentRun = {
  id: string;
  task_id: string;
  status: 'queued' | 'running' | 'waiting_for_input' | 'completed' | 'failed' | 'cancelled' | 'timed_out';
  specification_version: number;
  initiator_id: string;
  created_at: string;
  completed_at: string | null;
};

export type RunEvent = {
  id: string;
  run_id: string;
  sequence: number;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
};

export type CursorPage<T> = {
  items: T[];
  next_cursor: string | null;
};

// --- Assistants ---

export const listAssistants = (teamId: string) =>
  agentGet<Assistant[]>(`/v1/assistants?team_id=${teamId}`);

export const getAssistant = (assistantId: string) =>
  agentGet<Assistant>(`/v1/assistants/${assistantId}`);

export const getAssistantConfig = (assistantId: string) =>
  agentGet<Record<string, unknown>>(`/v1/assistants/${assistantId}/configuration`);

export const updateAssistantConfig = (assistantId: string, config: Record<string, unknown>) =>
  agentPost<Assistant>(`/v1/assistants/${assistantId}/configuration`, { configuration: config });

export const clearAssistantConfig = (assistantId: string) =>
  updateAssistantConfig(assistantId, {});

export const deleteAssistant = (assistantId: string) =>
  agentDelete<void>(`/v1/assistants/${assistantId}`);

export const getAssistantKey = (assistantId: string) =>
  agentGet<{ key: string | null }>(`/v1/assistants/${assistantId}/key`);

// --- Tasks ---

export const createTask = (body: {
  team_id: string;
  project_id: string;
  workstream_id: string;
  title: string;
  body?: Record<string, unknown>;
  acceptance_criteria?: string;
}) => agentPost<AgentTask>('/v1/tasks', body);

export const listTasks = (teamId: string, projectId: string, workstreamId: string, cursor?: string | null) =>
  agentGet<CursorPage<AgentTask>>(`/v1/tasks?team_id=${teamId}&project_id=${projectId}&workstream_id=${workstreamId}${cursor ? `&cursor=${cursor}` : ''}`);

export const deleteTask = (taskId: string) => agentDelete<void>(`/v1/tasks/${taskId}`);

export const getTask = (taskId: string) =>
  agentGet<AgentTask>(`/v1/tasks/${taskId}`);

export const updateTaskStatus = (taskId: string, status: string) =>
  authenticatedServiceRequest<AgentTask>(AGENT_URL, `/v1/tasks/${taskId}/status`, 'PUT', { status });

// --- Runs ---

export type RunInputFile = { path: string; content: string; hash: string };

export const acquireTaskControl = (taskId: string) =>
  agentPost(`/v1/tasks/${taskId}/control`, { action: 'acquire' });

export const createRun = (taskId: string, specificationVersion: number, files: RunInputFile[], prompt?: string) =>
  agentPost<AgentRun>(`/v1/tasks/${taskId}/runs`, { specification_version: specificationVersion, files, ...(prompt ? { prompt } : {}) });

export const listRuns = (taskId: string, cursor?: string | null) =>
  agentGet<CursorPage<AgentRun>>(`/v1/tasks/${taskId}/runs${cursor ? `?cursor=${cursor}` : ''}`);

export const getRun = (runId: string) =>
  agentGet<AgentRun>(`/v1/runs/${runId}`);

export const deleteRun = (runId: string) => agentDelete<void>(`/v1/runs/${runId}`);

export const cancelRun = (runId: string) =>
  agentPost<AgentRun>(`/v1/runs/${runId}/cancel`);

export const getRunEvents = (runId: string, afterSequence = -1) =>
  agentGet<RunEvent[]>(`/v1/runs/${runId}/events?after_sequence=${afterSequence}`);

// --- SSE ---

export const streamRunEvents = (runId: string, lastEventId?: string): EventSource => {
  const url = `${AGENT_URL}/v1/runs/${runId}/stream`;
  const source = new EventSource(url);
  return source;
};

export const getTaskMessages = (taskId: string, throughRunId: string) =>
  agentGet<RunEvent[]>(`/v1/tasks/${taskId}/messages?through_run_id=${throughRunId}`);
