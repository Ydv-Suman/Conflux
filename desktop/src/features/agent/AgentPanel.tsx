import { useCallback, useEffect, useState, useRef } from 'react';
import { PanelHeader } from '../../components/PanelHeader';
import {
  listAssistants,
  getAssistantConfig,
  updateAssistantConfig,
  deleteAssistant,
  type Assistant,
  type AgentTask,
  type AgentRun,
} from './api';
import {
  AddAgentForm,
  AgentConnectionList,
  loadConnections,
  saveConnections,
  removeAgentKey,
  type AgentConnection,
} from './AgentConnections';
import { AgentTerminal } from './AgentTerminal';
import { CreateTaskForm } from './CreateTaskForm';
import { TaskDetail } from './TaskDetail';
import { TaskList } from './TaskList';

// --- Shared Agent (backend-managed, admin/lead configures) ---

type SharedView =
  | { kind: 'loading' }
  | { kind: 'offline' }
  | { kind: 'unconfigured' }
  | { kind: 'configure' }
  | { kind: 'ready'; assistant: Assistant }
  | { kind: 'workspace'; assistant: Assistant }
  | { kind: 'create'; assistant: Assistant }
  | { kind: 'detail'; assistant: Assistant; task: AgentTask; history?: boolean; run?: AgentRun; autoStart?: boolean };

export const PROVIDERS = [
  { id: 'anthropic', name: 'Anthropic', cli: 'claude', envVar: 'ANTHROPIC_API_KEY', cliArgs: ['--bare'], isolateEnv: {} as Record<string, string> },
  { id: 'openai', name: 'OpenAI', cli: 'codex', envVar: 'OPENAI_API_KEY', cliArgs: [] as string[], isolateEnv: {} as Record<string, string> },
  { id: 'google', name: 'Google', cli: 'gemini', envVar: 'GOOGLE_API_KEY', cliArgs: [] as string[], isolateEnv: {} as Record<string, string> },
  { id: 'codex', name: 'Codex (Built-in)', cli: 'codex', envVar: 'OPENAI_API_KEY', cliArgs: [] as string[], isolateEnv: {} as Record<string, string> },
];

function ConfigureSharedAgent({ assistant, onDone, onCancel }: {
  assistant: Assistant | null;
  onDone: () => void;
  onCancel: () => void;
}) {
  const config = assistant?.configuration ?? {};
  const budgets = (config.budgets ?? {}) as Record<string, number>;
  const [provider, setProvider] = useState((config.provider as string) || '');
  const [apiKey, setApiKey] = useState('');
  const [perRun, setPerRun] = useState(String((budgets.per_run_micro_usd ?? 250_000) / 1_000_000));
  const [perTask, setPerTask] = useState(String((budgets.per_task_micro_usd ?? 2_000_000) / 1_000_000));
  const [perDay, setPerDay] = useState(String((budgets.per_team_day_micro_usd ?? 10_000_000) / 1_000_000));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!provider) return;
    if (!apiKey.trim() && !(config.api_key_set && config.provider === provider)) {
      setError('API key is required');
      return;
    }
    const runVal = parseFloat(perRun); const taskVal = parseFloat(perTask); const dayVal = parseFloat(perDay);
    if ([runVal, taskVal, dayVal].some((v) => isNaN(v) || v <= 0)) {
      setError('Budget values must be positive numbers');
      return;
    }
    if (!assistant) {
      setError('Unable to reach the agent service. Please try again later.');
      return;
    }
    setSaving(true); setError(null);
    try {
      const payload: Record<string, unknown> = {
        provider,
        budgets: {
          per_run_micro_usd: Math.round(runVal * 1_000_000),
          per_task_micro_usd: Math.round(taskVal * 1_000_000),
          per_team_day_micro_usd: Math.round(dayVal * 1_000_000),
        },
      };
      if (apiKey.trim()) payload.api_key = apiKey.trim();
      await updateAssistantConfig(assistant.id, payload);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save configuration');
    } finally { setSaving(false); }
  };

  return <div className="space-y-3">
    <h4 className="m-0 text-sm font-semibold">Configure Shared Agent</h4>

    <div>
      <label className="block text-xs font-medium mb-1" htmlFor="shared-provider">Provider</label>
      <select
        id="shared-provider"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm outline-none focus:border-[#6d716b]"
        value={provider}
        onChange={(e) => setProvider(e.target.value)}
      >
        <option value="">Select provider…</option>
        {PROVIDERS.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
    </div>

    {provider && <div>
      <label className="block text-xs font-medium mb-1" htmlFor="shared-key">API Key</label>
      <input
        id="shared-key"
        type="password"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm font-mono outline-none focus:border-[#6d716b]"
        placeholder={config.api_key_set ? '••••••• (already set)' : provider === 'anthropic' ? 'sk-ant-…' : provider === 'openai' ? 'sk-…' : 'API key'}
        value={apiKey}
        onChange={(e) => setApiKey(e.target.value)}
      />
    </div>}

    <div className="border-t border-[#d8d6ce] pt-3 mt-3">
      <h4 className="m-0 text-xs font-semibold mb-2">Budget Limits (USD)</h4>
      <div className="grid grid-cols-3 gap-2">
        <div>
          <label className="block text-[10px] text-[#6d716b] mb-1" htmlFor="budget-run">Per run</label>
          <div className="relative">
            <span className="absolute left-2 top-1/2 -translate-y-1/2 text-xs text-[#6d716b]">$</span>
            <input id="budget-run" type="number" step="0.01" min="0.01" className="w-full rounded border border-[#c7c5bd] bg-white pl-5 pr-2 py-1.5 text-xs outline-none focus:border-[#6d716b]" value={perRun} onChange={(e) => setPerRun(e.target.value)} />
          </div>
        </div>
        <div>
          <label className="block text-[10px] text-[#6d716b] mb-1" htmlFor="budget-task">Per task</label>
          <div className="relative">
            <span className="absolute left-2 top-1/2 -translate-y-1/2 text-xs text-[#6d716b]">$</span>
            <input id="budget-task" type="number" step="0.01" min="0.01" className="w-full rounded border border-[#c7c5bd] bg-white pl-5 pr-2 py-1.5 text-xs outline-none focus:border-[#6d716b]" value={perTask} onChange={(e) => setPerTask(e.target.value)} />
          </div>
        </div>
        <div>
          <label className="block text-[10px] text-[#6d716b] mb-1" htmlFor="budget-day">Team / day</label>
          <div className="relative">
            <span className="absolute left-2 top-1/2 -translate-y-1/2 text-xs text-[#6d716b]">$</span>
            <input id="budget-day" type="number" step="0.01" min="0.01" className="w-full rounded border border-[#c7c5bd] bg-white pl-5 pr-2 py-1.5 text-xs outline-none focus:border-[#6d716b]" value={perDay} onChange={(e) => setPerDay(e.target.value)} />
          </div>
        </div>
      </div>
    </div>

    {error && <p className="text-xs text-red-600 m-0" role="alert">{error}</p>}

    <div className="flex gap-2 justify-end pt-1">
      <button type="button" className="neutral-button text-xs" onClick={onCancel}>Cancel</button>
      <button type="button" className="neutral-button-filled text-xs" disabled={!provider || saving} onClick={() => void submit()}>
        {saving ? 'Saving…' : 'Save'}
      </button>
    </div>
  </div>;
}

function SharedAgentView({ teamId, projectId, workstreamId, currentUserId, canConfigure, cwd, pickerOpen, onPickerClose }: {
  teamId: string; projectId: string; workstreamId: string; currentUserId: string; canConfigure: boolean; cwd?: string;
  pickerOpen: boolean; onPickerClose: () => void;
}) {
  const [view, setView] = useState<SharedView>({ kind: 'loading' });
  const [sharedAssistant, setSharedAssistant] = useState<Assistant | null>(null);
  const [disconnecting, setDisconnecting] = useState(false);
  const [editMenuOpen, setEditMenuOpen] = useState(false);
  const [removeError, setRemoveError] = useState<string | null>(null);
  useEffect(() => {
    if (!pickerOpen) { setEditMenuOpen(false); return; }
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') onPickerClose(); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [pickerOpen, onPickerClose]);

  const loadShared = useCallback(async () => {
    try {
      const assistants = await listAssistants(teamId);
      const shared = assistants.find((a) => a.type === 'shared');
      if (!shared) { setSharedAssistant(null); setView({ kind: 'unconfigured' }); return; }
      setSharedAssistant(shared);
      const config = await getAssistantConfig(shared.id);
      setSharedAssistant({ ...shared, configuration: config });
      if (config.provider) {
        setView({ kind: 'ready', assistant: { ...shared, configuration: config } });
      } else {
        setView({ kind: 'unconfigured' });
      }
    } catch (e) {
      console.error('[AgentPanel] loadShared failed:', e);
      setView({ kind: 'offline' });
    }
  }, [teamId]);

  useEffect(() => { void loadShared(); }, [loadShared]);

  const renderContent = () => {
    if (view.kind === 'loading') return <p className="text-xs text-[#6d716b] text-center py-8">Loading…</p>;

    if (view.kind === 'offline') return <div className="text-center py-8">
      <p className="text-xs text-[#6d716b] mb-3">Unable to connect to the agent service.</p>
      <button type="button" className="neutral-button text-xs" onClick={() => { setView({ kind: 'loading' }); void loadShared(); }}>Retry</button>
    </div>;

    if (view.kind === 'unconfigured') return <div className="text-center py-8">
      <div className="flex items-center justify-center size-12 mx-auto mb-3 rounded-full bg-[#e8e6df]">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><rect x="4" y="4" width="16" height="12" rx="2" /><path d="M9 20h6M12 16v4" /><circle cx="9" cy="10" r="1" /><circle cx="15" cy="10" r="1" /></svg>
      </div>
      <p className="text-xs text-[#6d716b] mb-3">Shared agent not configured yet.</p>
      {canConfigure
        ? <button type="button" className="neutral-button-filled text-xs" onClick={() => setView({ kind: 'configure' })}>Configure Shared Agent</button>
        : <p className="text-[10px] text-[#6d716b]">Ask your admin or team lead to set it up.</p>
      }
    </div>;

    if (view.kind === 'configure') return <ConfigureSharedAgent
      assistant={sharedAssistant}
      onDone={() => void loadShared()}
      onCancel={() => void loadShared()}
    />;

    if (view.kind === 'ready') return <p className="text-xs text-[#6d716b] text-center py-6">Click Shared to view team tasks.</p>;
    if (view.kind === 'workspace') return <TaskList
      teamId={teamId} projectId={projectId} workstreamId={workstreamId}
      onSelect={(task, options) => setView({ kind: 'detail', assistant: view.assistant, task, history: options?.history, run: options?.run, autoStart: options?.autoStart })}
      canDelete={canConfigure}
      repositoryRoot={cwd}
      onCreate={() => setView({ kind: 'create', assistant: view.assistant })}
      useCliRunner={!!provider?.cli}
    />;


    if (view.kind === 'create') return <>
      <button
        type="button"
        className="flex items-center gap-1 text-xs text-[#6d716b] mb-3 hover:text-[#1d211e]"
        onClick={() => setView({ kind: 'workspace', assistant: view.assistant })}
      >
        <svg className="size-3.5 fill-none stroke-current stroke-[1.8]" viewBox="0 0 24 24" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
        Back
      </button>
      <CreateTaskForm
        teamId={teamId}
        projectId={projectId}
        workstreamId={workstreamId}
        onCreated={(task) => setView({ kind: 'detail', assistant: view.assistant, task })}
        onCancel={() => setView({ kind: 'workspace', assistant: view.assistant })}
      />
    </>;

    if (view.kind === 'detail') return <TaskDetail
      task={view.task}
      assistant={view.assistant}
      initialHistoryOpen={view.history}
      initialRun={view.run}
      autoStart={view.autoStart}
      onBack={() => setView({ kind: 'workspace', assistant: view.assistant })}
      currentUserId={currentUserId}
      repositoryRoot={cwd}
      canDelete={canConfigure}
    />;

    return null;
  };
  const provider = PROVIDERS.find((p) => p.id === sharedAssistant?.configuration.provider);
  const openView = (kind: 'workspace' | 'configure') => {
    if (!sharedAssistant) return;
    onPickerClose();
    setView(kind === 'configure' ? { kind } : { kind, assistant: sharedAssistant });
  };
  const remove = async () => {
    if (!sharedAssistant || !confirm('Delete shared agent? All team members will lose access until a new one is configured.')) return;
    setDisconnecting(true);
    setRemoveError(null);
    try {
      await deleteAssistant(sharedAssistant.id);
      onPickerClose();
      await loadShared();
    } catch (error) { setRemoveError(error instanceof Error ? error.message : 'Could not remove shared agent.'); }
    finally { setDisconnecting(false); }
  };
  return <div className="relative">
    {pickerOpen && <>
      <div className="fixed inset-0 z-40" onClick={onPickerClose} />
      <div role="dialog" aria-label="Shared agent" className="absolute left-1/2 -translate-x-1/2 top-0 w-56 z-50 rounded-xl border border-[#d8d6ce] bg-[#efede6] shadow-xl p-3 agent-panel">
        {sharedAssistant?.configuration.provider ? <>
          <div className="flex items-center gap-2 rounded-lg border border-[#d8d6ce] bg-white p-2">
            <span className="flex items-center justify-center size-6 rounded bg-[#f0eee7] text-xs shrink-0" aria-hidden="true">◈</span>
            <div className="min-w-0 flex-1">
              <strong className="text-xs block truncate">{sharedAssistant.display_name}</strong>
              <span className="text-[9px] text-[#6d716b]">{provider?.name ?? String(sharedAssistant.configuration.provider)}</span>
            </div>
            {canConfigure && <button type="button" aria-label="Edit or remove shared agent" aria-expanded={editMenuOpen} className="p-1 text-[#6d716b] hover:text-[#1d211e]" onClick={() => setEditMenuOpen(!editMenuOpen)}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="m16 3 5 5-12 12-6 1 1-6Z" /><path d="m14 5 5 5" /></svg>
            </button>}
          </div>
          {canConfigure && editMenuOpen && <div className="mt-1 rounded-lg border border-[#d8d6ce] bg-white p-1">
            <button type="button" className="block w-full text-left text-xs px-2 py-1.5 hover:bg-[#f0eee7]" disabled={disconnecting} onClick={() => openView('configure')}>Edit</button>
            <button type="button" className="block w-full text-left text-xs text-red-600 px-2 py-1.5 hover:bg-[#f0eee7]" disabled={disconnecting} onClick={() => void remove()}>{disconnecting ? 'Removing…' : 'Remove'}</button>
          </div>}
          {removeError && <p role="alert" className="text-xs text-red-600 mt-2">{removeError}</p>}
          <div className="space-y-2 mt-3">
            <button type="button" className="neutral-button text-xs w-full" disabled={disconnecting} onClick={() => openView('workspace')}>Tasks</button>
          </div>
        </> : <p className="text-xs text-[#6d716b] m-0">{view.kind === 'loading' ? 'Loading…' : view.kind === 'offline' ? 'Unable to connect to the agent service.' : 'Shared agent not configured yet.'}</p>}
      </div>
    </>}
    {renderContent()}
  </div>;
}


// --- Personal Agent ---

type PersonalView =
  | { kind: 'add' }
  | { kind: 'chat'; agent: AgentConnection }
  | { kind: 'local-setup'; agentId: string }
  | { kind: 'local-session'; agentId: string };

const LOCAL_AGENTS = [
  { id: 'claude-code', name: 'Claude Code', command: 'claude', icon: '◈', description: 'Anthropic CLI agent' },
  { id: 'codex-cli', name: 'Codex CLI', command: 'codex', icon: '⚙', description: 'OpenAI terminal agent' },
  { id: 'gemini-cli', name: 'Gemini CLI', command: 'gemini', icon: '◎', description: 'Google terminal agent' },
  { id: 'custom', name: 'Custom', command: '', icon: '▸', description: 'Any CLI agent' },
];

const LAST_PERSONAL_KEY = 'conflux-last-personal-agent';

type LastPersonal = { type: 'api'; connectionId: string } | { type: 'local'; agentId: string };

function saveLastPersonal(last: LastPersonal) {
  localStorage.setItem(LAST_PERSONAL_KEY, JSON.stringify(last));
}

function loadLastPersonal(): LastPersonal | null {
  try {
    const raw = localStorage.getItem(LAST_PERSONAL_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

function PersonalAgentView({ initialView, cwd, onDisconnect }: { initialView: PersonalView | null; cwd?: string; onDisconnect: () => void }) {
  const [connections, setConnections] = useState(loadConnections);
  const [view, setView] = useState<PersonalView | null>(initialView);
  const [customCommand, setCustomCommand] = useState('');

  const addConnection = (conn: AgentConnection) => {
    const updated = [...connections, conn];
    setConnections(updated);
    saveConnections(updated);
    saveLastPersonal({ type: 'api', connectionId: conn.id });
    setView({ kind: 'chat', agent: conn });
  };

  const removeConnection = (id: string) => {
    const updated = connections.filter((c) => c.id !== id);
    setConnections(updated);
    saveConnections(updated);
    removeAgentKey(id);
    const last = loadLastPersonal();
    if (last?.type === 'api' && last.connectionId === id) localStorage.removeItem(LAST_PERSONAL_KEY);
  };

  if (!view) return <p className="text-xs text-[#6d716b] text-center py-6">No agent selected. Click Personal to pick one.</p>;

  if (view.kind === 'add') return <AddAgentForm
    onAdd={addConnection}
    onCancel={() => setView(null)}
  />;

  if (view.kind === 'local-setup') {
    const agent = LOCAL_AGENTS.find((a) => a.id === view.agentId)!;
    return <div className="space-y-3">
      <button type="button" className="flex items-center gap-1 text-xs text-[#6d716b] mb-1 hover:text-[#1d211e]" onClick={() => setView(null)}>
        <svg className="size-3.5 fill-none stroke-current stroke-[1.8]" viewBox="0 0 24 24" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
        Back
      </button>
      <h4 className="m-0 text-sm font-semibold">{agent.name}</h4>
      <div>
        <label className="block text-xs font-medium mb-1" htmlFor="custom-cmd">Command</label>
        <input id="custom-cmd" type="text" className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm font-mono outline-none focus:border-[#6d716b]" placeholder="e.g. aider --model gpt-4o" value={customCommand} onChange={(e) => setCustomCommand(e.target.value)} />
      </div>
      <button type="button" className="neutral-button-filled text-xs w-full" disabled={!customCommand.trim()} onClick={() => { saveLastPersonal({ type: 'local', agentId: agent.id }); setView({ kind: 'local-session', agentId: agent.id }); }}>Connect</button>
    </div>;
  }

  if (view.kind === 'local-session') {
    const agent = LOCAL_AGENTS.find((a) => a.id === view.agentId)!;
    const cmd = agent.id === 'custom' ? customCommand : agent.command;
    return <div className="flex flex-col h-[calc(100vh-160px)]">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <span className="text-sm font-mono">{agent.icon}</span>
          <strong className="text-xs">{agent.name}</strong>
          {agent.id === 'custom' && <span className="text-[10px] text-[#6d716b] font-mono">{cmd}</span>}
        </div>
        <button type="button" className="text-[10px] text-[#6d716b] hover:text-red-600" onClick={onDisconnect}>Disconnect</button>
      </div>
      <div className="flex-1 rounded-lg overflow-hidden border border-[#2a2d31]">
        <AgentTerminal command={cmd} cwd={cwd} onExit={onDisconnect} />
      </div>
    </div>;
  }

  if (view.kind === 'chat') {
    const agent = view.agent;
    // API agents also get terminal experience — spawn provider CLI if available
    const providerCmd = agent.provider === 'anthropic' ? 'claude' : agent.provider === 'openai' ? 'codex' : null;
    return <div className="flex flex-col h-[calc(100vh-160px)]">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <strong className="text-xs">{agent.name}</strong>
          <span className="text-[10px] text-[#6d716b]">{agent.model}</span>
        </div>
        <button type="button" className="text-[10px] text-[#6d716b] hover:text-red-600" onClick={onDisconnect}>Disconnect</button>
      </div>
      <div className="flex-1 rounded-lg overflow-hidden border border-[#2a2d31]">
        {providerCmd
          ? <AgentTerminal command={providerCmd} cwd={cwd} onExit={onDisconnect} />
          : <div className="h-full bg-[#1a1b1e] flex items-center justify-center">
              <p className="text-xs text-[#6d716b]">No CLI available for {agent.provider}. Use terminal directly.</p>
            </div>
        }
      </div>
    </div>;
  }

  return null;
}

// --- Personal Agent Picker Popup ---

function PersonalPickerPopup({ connections, onSelectApi, onSelectLocal, onAddApi, onRemoveApi, onClose }: {
  connections: AgentConnection[];
  onSelectApi: (agent: AgentConnection) => void;
  onSelectLocal: (agentId: string) => void;
  onAddApi: () => void;
  onRemoveApi: (id: string) => void;
  onClose: () => void;
}) {
  return <><div className="fixed inset-0 z-40" onClick={onClose} />
    <div className="absolute left-1/2 -translate-x-1/2 top-full mt-2 w-56 z-50 rounded-xl border border-[#d8d6ce] bg-[#efede6] shadow-xl p-3 agent-panel" onClick={(e) => e.stopPropagation()}>
      {connections.length > 0 && <>
        <h4 className="m-0 text-[10px] font-semibold text-[#6d716b] uppercase tracking-wide mb-1.5">API Agents</h4>
        <div className="space-y-1 mb-3">
          {connections.map((conn) => (
            <div key={conn.id} className="flex items-center gap-2 rounded-lg border border-[#d8d6ce] bg-white p-2 hover:border-[#6d716b] transition-colors cursor-pointer group" onClick={() => onSelectApi(conn)}>
              <span className="flex items-center justify-center size-6 rounded bg-[#f0eee7] text-xs shrink-0">
                {conn.provider === 'anthropic' ? '◈' : conn.provider === 'openai' ? '◉' : conn.provider === 'google' ? '◎' : '⚙'}
              </span>
              <div className="min-w-0 flex-1">
                <strong className="text-xs block truncate">{conn.name}</strong>
                <span className="text-[9px] text-[#6d716b]">{conn.model}</span>
              </div>
              <button type="button" className="opacity-0 group-hover:opacity-100 text-[#6d716b] hover:text-red-600 text-xs px-1" onClick={(e) => { e.stopPropagation(); onRemoveApi(conn.id); }} aria-label={`Remove ${conn.name}`}>×</button>
            </div>
          ))}
        </div>
      </>}

      <h4 className="m-0 text-[10px] font-semibold text-[#6d716b] uppercase tracking-wide mb-1.5">Local / Terminal</h4>
      <div className="space-y-1 mb-3">
        {LOCAL_AGENTS.map((agent) => (
          <button key={agent.id} type="button" className="w-full flex items-center gap-2 rounded-lg border border-[#d8d6ce] bg-white p-2 hover:border-[#6d716b] transition-colors text-left" onClick={() => onSelectLocal(agent.id)}>
            <span className="flex items-center justify-center size-6 rounded bg-[#f0eee7] text-xs font-mono shrink-0">{agent.icon}</span>
            <div className="min-w-0">
              <strong className="text-xs block">{agent.name}</strong>
              <span className="text-[9px] text-[#6d716b]">{agent.description}</span>
            </div>
          </button>
        ))}
      </div>

      <button type="button" className="w-full text-center text-[10px] text-[#6d716b] hover:text-[#1d211e] py-1" onClick={onAddApi}>+ Add API agent</button>
    </div>
  </>;
}

// --- Main Panel ---

type AgentMode = 'shared' | 'personal';

export function AgentPanel({ teamId, projectId, workstreamId, currentUserId, canConfigure, cwd, onClose }: {
  teamId: string;
  projectId: string;
  workstreamId: string;
  currentUserId: string;
  canConfigure: boolean;
  cwd?: string;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<AgentMode>('shared');
  const [pickerOpen, setPickerOpen] = useState(false);
  const [sharedPickerOpen, setSharedPickerOpen] = useState(false);
  const [personalConnections, setPersonalConnections] = useState(loadConnections);
  const [personalView, setPersonalView] = useState<PersonalView | null>(() => {
    const last = loadLastPersonal();
    if (!last) return null;
    if (last.type === 'api') {
      const conns = loadConnections();
      const found = conns.find((c) => c.id === last.connectionId);
      return found ? { kind: 'chat', agent: found } : null;
    }
    return { kind: 'local-session', agentId: last.agentId };
  });

  const disconnectPersonal = () => {
    localStorage.removeItem(LAST_PERSONAL_KEY);
    setPersonalView(null);
    setPickerOpen(false);
  };

  const selectPersonalApi = (agent: AgentConnection) => {
    saveLastPersonal({ type: 'api', connectionId: agent.id });
    setPersonalView({ kind: 'chat', agent });
    setPickerOpen(false);
    setMode('personal');
  };

  const selectPersonalLocal = (agentId: string) => {
    const agent = LOCAL_AGENTS.find((a) => a.id === agentId)!;
    if (agent.id === 'custom') {
      setPersonalView({ kind: 'local-setup', agentId });
    } else {
      saveLastPersonal({ type: 'local', agentId });
      setPersonalView({ kind: 'local-session', agentId });
    }
    setPickerOpen(false);
    setMode('personal');
  };

  const removePersonalApi = (id: string) => {
    const updated = personalConnections.filter((c) => c.id !== id);
    setPersonalConnections(updated);
    saveConnections(updated);
    removeAgentKey(id);
    const last = loadLastPersonal();
    if (last?.type === 'api' && last.connectionId === id) {
      localStorage.removeItem(LAST_PERSONAL_KEY);
      if (personalView?.kind === 'chat' && personalView.agent.id === id) setPersonalView(null);
    }
  };

  return <div className="p-4">
    <div className="relative z-50 mb-4">
      <PanelHeader title="AI Agent" onClose={onClose} />
    </div>

    <div className="relative mb-4">
      <div className="flex rounded-lg border border-[#c7c5bd] overflow-hidden">
        <button
          type="button"
          className={`flex-1 px-3 py-1.5 text-xs font-medium transition-colors ${mode === 'shared' ? 'bg-[#1d211e] text-white' : 'bg-white text-[#6d716b] hover:bg-[#e8e6df]'}`}
          onClick={() => { setMode('shared'); setPickerOpen(false); setSharedPickerOpen(mode === 'shared' ? !sharedPickerOpen : true); }}
          aria-expanded={sharedPickerOpen}
        >Shared {mode === 'shared' && <span className="ml-1 text-[9px] opacity-70">▾</span>}</button>
        <button
          type="button"
          className={`flex-1 px-3 py-1.5 text-xs font-medium transition-colors ${mode === 'personal' ? 'bg-[#1d211e] text-white' : 'bg-white text-[#6d716b] hover:bg-[#e8e6df]'}`}
          onClick={() => {
            setSharedPickerOpen(false);
            if (mode === 'personal') { setPickerOpen(!pickerOpen); }
            else if (personalView) { setMode('personal'); }
            else { setMode('personal'); setPickerOpen(true); }
          }}
        >Personal {mode === 'personal' && <span className="ml-1 text-[9px] opacity-70">▾</span>}</button>
      </div>

    {pickerOpen && <PersonalPickerPopup
      connections={personalConnections}
      onSelectApi={selectPersonalApi}
      onSelectLocal={selectPersonalLocal}
      onAddApi={() => { setPickerOpen(false); setMode('personal'); setPersonalView({ kind: 'add' }); }}
      onRemoveApi={removePersonalApi}
      onClose={() => setPickerOpen(false)}
    />}
    </div>

    {mode === 'shared'
      ? <SharedAgentView teamId={teamId} projectId={projectId} workstreamId={workstreamId} currentUserId={currentUserId} canConfigure={canConfigure} cwd={cwd} pickerOpen={sharedPickerOpen} onPickerClose={() => setSharedPickerOpen(false)} />
      : <PersonalAgentView key={personalView ? JSON.stringify(personalView) : 'empty'} initialView={personalView} cwd={cwd} onDisconnect={disconnectPersonal} />
    }
  </div>;
}
