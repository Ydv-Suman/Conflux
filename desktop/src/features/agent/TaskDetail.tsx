import { useCallback, useEffect, useRef, useState } from 'react';
import type { AgentRun, AgentTask, Assistant } from './api';
import { acquireTaskControl, cancelRun, createRun, deleteRun, deleteTask, getAssistantKey, getRun, listRuns } from './api';
import { captureRepositoryContext } from './repositoryContext';
import { RunTimeline } from './RunTimeline';
import { AgentTerminal } from './AgentTerminal';
import { PROVIDERS } from './AgentPanel';

const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'timed_out']);

export function TaskDetail({ task, assistant, onBack, repositoryRoot, canDelete, initialHistoryOpen = false, initialRun = null, autoStart = false }: {
  task: AgentTask;
  assistant?: Assistant;
  onBack: () => void;
  currentUserId: string;
  repositoryRoot?: string;
  canDelete: boolean;
  initialHistoryOpen?: boolean;
  initialRun?: AgentRun | null;
  autoStart?: boolean;
}) {
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRun, setSelectedRun] = useState<AgentRun | null>(initialRun);
  const [prompt, setPrompt] = useState('');
  const [busy, setBusy] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(initialHistoryOpen);
  const autoStarted = useRef(false);
  const [sessionExited, setSessionExited] = useState(false);
  const [sessionAttempt, setSessionAttempt] = useState(0);
  const [sessionActive, setSessionActive] = useState(false);
  const [sessionEnv, setSessionEnv] = useState<Record<string, string> | undefined>(undefined);

  const [sessionStarting, setSessionStarting] = useState(autoStart);

  const providerConfig = assistant?.configuration as Record<string, unknown> | undefined;
  const providerInfo = PROVIDERS.find((p) => p.id === providerConfig?.provider);
  const cli = providerInfo?.cli;

  useEffect(() => {
    let active = true;
    setLoading(true);
    setSelectedRun(initialRun);
    setRuns([]);
    setError(null);
    void listRuns(task.id).then((page) => {
      if (!active) return;
      setRuns(page.items);
      setSelectedRun(initialRun ? page.items.find((run) => run.id === initialRun.id) ?? initialRun : page.items[0] ?? null);
    }).catch((err) => {
      if (active) setError(err instanceof Error ? err.message : 'Failed to load history');
    }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [task.id]);

  useEffect(() => {
    if (!historyOpen && !menuOpen) return;
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') { setHistoryOpen(false); setMenuOpen(false); } };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [historyOpen, menuOpen]);

  const updateRun = useCallback((updated: AgentRun) => {
    setRuns((prev) => prev.map((run) => run.id === updated.id ? updated : run));
    setSelectedRun((prev) => prev?.id === updated.id ? updated : prev);
  }, []);
  const activeRun = runs.find((run) => !TERMINAL.has(run.status));

  useEffect(() => {
    if (!activeRun || activeRun.id === selectedRun?.id) return;
    let active = true;
    const interval = setInterval(() => {
      void getRun(activeRun.id).then((updated) => { if (active) updateRun(updated); }).catch(() => {});
    }, 2000);
    return () => { active = false; clearInterval(interval); };
  }, [activeRun?.id, selectedRun?.id, updateRun]);

  const startSession = async () => {
    if (busy || !cli || !assistant || !providerInfo) return;
    setSessionStarting(true);
    setBusy(true);
    setError(null);
    try {
      const { key } = await getAssistantKey(assistant.id);
      if (!key) { setError('No API key configured. Ask an admin to set one.'); setBusy(false); return; }
      setSessionEnv({ ...providerInfo.isolateEnv, [providerInfo.envVar]: key });
      setSessionExited(false);
      setSessionAttempt((attempt) => attempt + 1);
      setSessionActive(true);
    } catch (err) {
      console.error('[TaskDetail] startSession failed:', err);
      setError(err instanceof Error ? err.message : 'Could not fetch credentials.');
    } finally { setBusy(false); setSessionStarting(false); }
  };

  useEffect(() => {
    if (autoStart && cli && assistant && !autoStarted.current) {
      autoStarted.current = true;
      void startSession();
    }
  }, [autoStart, cli, assistant?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const endSession = () => {
    setSessionActive(false);
    setSessionEnv(undefined);
  };

  // Fallback: backend-driven run (when no CLI available)
  const startRun = async () => {
    if (busy || activeRun || !task.current_specification_version || !repositoryRoot) return;
    setBusy(true);
    setError(null);
    setHistoryOpen(false);
    try {
      const inputs = await captureRepositoryContext(repositoryRoot);
      await acquireTaskControl(task.id);
      const run = await createRun(task.id, task.current_specification_version, inputs, prompt.trim() || undefined);
      setPrompt('');
      setRuns((prev) => [run, ...prev]);
      setSelectedRun(run);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start run');
    } finally { setBusy(false); }
  };

  const stopRun = async () => {
    if (!activeRun || busy) return;
    setBusy(true);
    setError(null);
    try { updateRun(await cancelRun(activeRun.id)); }
    catch (err) { setError(err instanceof Error ? err.message : 'Failed to cancel run'); }
    finally { setBusy(false); }
  };

  const removeHistory = async (run: AgentRun) => {
    if (!canDelete || busy || !TERMINAL.has(run.status)) return;
    if (!confirm('Delete this run from task history?')) return;
    setBusy(true);
    setError(null);
    try {
      await deleteRun(run.id);
      setRuns((previous) => previous.filter((item) => item.id !== run.id));
      setSelectedRun((previous) => previous?.id === run.id ? null : previous);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete history');
    } finally { setBusy(false); }
  };

  const removeTask = async () => {
    if (!canDelete || busy || activeRun) return;
    if (!confirm(`Delete task "${task.title}" and remove it from the task list?`)) return;
    setBusy(true);
    setError(null);
    try { await deleteTask(task.id); onBack(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Failed to delete task'); }
    finally { setBusy(false); setMenuOpen(false); }
  };

  // Interactive terminal session view
  if ((sessionActive || sessionStarting) && cli) {
    return <div className="flex flex-col h-[calc(100vh-160px)]">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <button type="button" aria-label="Back" className="text-[#6d716b] shrink-0" disabled={sessionStarting} onClick={endSession}>
            <svg className="size-4 fill-none stroke-current stroke-[1.8]" viewBox="0 0 24 24" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
          </button>
          <strong className="text-xs truncate">{task.title}</strong>
          <span className="text-[10px] text-[#6d716b]">{providerInfo?.name}</span>
        </div>
        <button type="button" className="text-[10px] text-[#6d716b] hover:text-red-600" disabled={sessionStarting} onClick={endSession}>Close</button>
        {sessionExited && !sessionStarting && <button type="button" className="neutral-button-filled text-xs" disabled={busy} onClick={() => void startSession()}>Retry</button>}
      </div>
      <div className="flex-1 rounded-lg overflow-hidden border border-[#2a2d31]">
        {sessionStarting ? <div role="status" className="h-full bg-[#1a1b1e] p-3 font-mono text-xs text-[#a3a6ad]">Starting agent…</div> : <AgentTerminal key={sessionAttempt} command={cli} args={[...(providerInfo?.cliArgs ?? []), task.title]} cwd={repositoryRoot} env={sessionEnv} isolateAuth onExit={() => setSessionExited(true)} onError={() => setSessionExited(true)} />}
      </div>
    </div>;
  }

  // Standard task detail view
  return <div>
    <div className="flex items-center gap-2 mb-3">
      <button type="button" aria-label="Back to tasks" title="Back to tasks" className="text-[#6d716b] shrink-0" onClick={onBack}>
        <svg className="size-4 fill-none stroke-current stroke-[1.8]" viewBox="0 0 24 24" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
      </button>
      <h3 className="m-0 text-sm font-semibold truncate flex-1" title={task.title}>{task.title}</h3>
      <div className="relative">
        <button type="button" aria-label="Task actions" className="neutral-button text-xs" aria-expanded={menuOpen || historyOpen} onClick={() => { setMenuOpen(!menuOpen); setHistoryOpen(false); }}>⋯</button>
        {menuOpen && <>
          <div className="fixed inset-0 z-40" onClick={() => setMenuOpen(false)} />
          <div role="dialog" aria-label="Task actions" className="absolute right-0 top-full mt-2 w-40 z-50 rounded-lg border border-[#d8d6ce] bg-[#efede6] shadow-xl p-1">
            <button type="button" className="block w-full text-left text-xs px-3 py-2 rounded hover:bg-white" onClick={() => { setMenuOpen(false); setHistoryOpen(true); }}>History</button>
            {canDelete && <button type="button" className="block w-full text-left text-xs text-red-600 px-3 py-2 rounded hover:bg-white disabled:opacity-50" disabled={busy || !!activeRun} title={activeRun ? 'Cancel the active run before deleting' : undefined} onClick={() => void removeTask()}>Delete task</button>}
          </div>
        </>}
        {historyOpen && <>
          <div className="fixed inset-0 z-40" onClick={() => setHistoryOpen(false)} />
          <div role="dialog" aria-label="Run history" className="absolute right-0 top-full mt-2 w-56 max-h-72 overflow-y-auto z-50 rounded-lg border border-[#d8d6ce] bg-[#efede6] shadow-xl p-2">
            {loading ? <p className="text-xs p-2">Loading…</p> : runs.length === 0 ? <p className="text-xs p-2">No runs yet.</p> : runs.map((run) => <div key={run.id} className="flex items-center gap-1">
              <button type="button" aria-current={selectedRun?.id === run.id ? 'true' : undefined}
              className={`block w-full text-left rounded p-2 text-xs hover:bg-white ${selectedRun?.id === run.id ? 'bg-white' : ''}`}
              onClick={() => { setSelectedRun(run); setHistoryOpen(false); }}
            >
              <span className="block">{run.status.replace(/_/g, ' ')}</span>
              <span className="text-[10px] text-[#6d716b]">{new Date(run.created_at).toLocaleString()}</span>
            </button>
              {canDelete && <button type="button" aria-label={`Delete run from ${new Date(run.created_at).toLocaleString()}`} className="shrink-0 rounded p-2 text-xs text-red-600 hover:bg-white disabled:opacity-50" disabled={busy || !TERMINAL.has(run.status)} title={!TERMINAL.has(run.status) ? 'Cancel the active run before deleting' : 'Delete history entry'} onClick={() => void removeHistory(run)}>Delete</button>}
            </div>)}
          </div>
        </>}
      </div>
      {activeRun ? <button type="button" className="danger-button danger-button-compact text-xs" disabled={busy} onClick={() => void stopRun()}>Cancel</button>
        : cli
          ? <button type="button" className="neutral-button-filled text-xs" disabled={busy || loading || !repositoryRoot} onClick={() => void startSession()}>{busy ? 'Starting…' : 'Run'}</button>
          : <button type="button" className="neutral-button-filled text-xs" disabled={busy || loading || !repositoryRoot || !task.current_specification_version} onClick={() => void startRun()}>{busy ? 'Starting…' : 'Run'}</button>}
    </div>
    {error && <div className="fixed bottom-4 right-4 z-50 max-w-xs rounded-lg border border-red-300 bg-red-50 px-4 py-3 shadow-lg animate-fade-in" role="alert">
      <div className="flex items-start gap-2">
        <p className="text-xs text-red-700 m-0 flex-1">{error}</p>
        <button type="button" className="text-red-400 hover:text-red-600 text-sm leading-none" onClick={() => setError(null)} aria-label="Dismiss">&times;</button>
      </div>
    </div>}
    {!repositoryRoot && <p className="text-xs text-[#6d716b]">Connect the repository to run this task.</p>}
    {cli
      ? <div className="rounded-lg border border-[#2a2d31] bg-[#1a1b1e] min-h-64 flex items-center justify-center p-3 font-mono text-xs text-[#a3a6ad]">{busy ? 'Starting agent…' : error ? 'Agent could not start. See the error above.' : 'Ready.'}</div>
      : <>
        {selectedRun ? <RunTimeline key={selectedRun.id} run={selectedRun} onUpdate={updateRun} />
          : <div className="rounded-lg border border-[#2a2d31] bg-[#1a1b1e] min-h-64 p-3 font-mono text-xs text-[#a3a6ad]">{loading ? 'Loading…' : 'Ask the shared agent about this repository.'}</div>}
        <form className="mt-2 flex items-end gap-2 rounded-lg border border-[#2a2d31] bg-[#1a1b1e] p-2" onSubmit={(event) => { event.preventDefault(); if (prompt.trim()) void startRun(); }}>
          <textarea
            aria-label="Message shared agent" placeholder="Ask the agent…"
            className="min-w-0 flex-1 resize-none border-0 bg-transparent p-1 font-mono text-xs text-[#e0e0e0] outline-none placeholder:text-[#8d929b]"
            rows={2} maxLength={16000} value={prompt} disabled={busy || !!activeRun || !repositoryRoot}
            onChange={(event) => setPrompt(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                if (prompt.trim() && !loading) void startRun();
              }
            }}
          />
          <button type="submit" aria-label="Send message" title="Send message" className="rounded px-2 py-1 text-[#e0e0e0] hover:bg-[#34373e] disabled:opacity-30" disabled={!prompt.trim() || busy || loading || !!activeRun || !repositoryRoot}>↑</button>
        </form>
      </>}
  </div>;
}
