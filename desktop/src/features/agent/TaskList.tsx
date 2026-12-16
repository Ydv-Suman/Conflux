import { useEffect, useState } from 'react';
import type { AgentTask, AgentRun } from './api';
import { acquireTaskControl, createRun, deleteTask, listRuns, listTasks } from './api';
import { captureRepositoryContext } from './repositoryContext';

export function TaskList({ teamId, projectId, workstreamId, onSelect, onCreate, canDelete, repositoryRoot, useCliRunner }: {
  teamId: string;
  projectId: string;
  workstreamId: string;
  onSelect: (task: AgentTask, options?: { history?: boolean; run?: AgentRun; autoStart?: boolean }) => void;
  canDelete: boolean;
  repositoryRoot?: string;
  onCreate: () => void;
  useCliRunner?: boolean;
}) {
  const [menuTaskId, setMenuTaskId] = useState<string | null>(null);
  const [busyTaskId, setBusyTaskId] = useState<string | null>(null);
  const [tasks, setTasks] = useState<AgentTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);

  const load = async (nextCursor?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const page = await listTasks(teamId, projectId, workstreamId, nextCursor);
      setTasks(nextCursor ? (prev) => [...prev, ...page.items] : page.items);
      setCursor(page.next_cursor);
      setHasMore(!!page.next_cursor);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load tasks');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [teamId, projectId, workstreamId]);

  useEffect(() => {
    if (!menuTaskId) return;
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') setMenuTaskId(null); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [menuTaskId]);

  const runTask = async (task: AgentTask) => {
    if (busyTaskId || !repositoryRoot || !task.current_specification_version) return;
    setBusyTaskId(task.id);
    setError(null);
    try {
      const page = await listRuns(task.id);
      const active = page.items.find((run) => !['completed', 'failed', 'cancelled', 'timed_out'].includes(run.status));
      if (active) { onSelect(task, { run: active }); return; }
      const files = await captureRepositoryContext(repositoryRoot);
      await acquireTaskControl(task.id);
      const run = await createRun(task.id, task.current_specification_version, files);
      onSelect(task, { run });
    } catch (err) { setError(err instanceof Error ? err.message : 'Failed to start run'); }
    finally { setBusyTaskId(null); }
  };

  const removeTask = async (task: AgentTask) => {
    if (!canDelete || busyTaskId || !confirm(`Delete task “${task.title}”?`)) return;
    setBusyTaskId(task.id);
    setError(null);
    try {
      await deleteTask(task.id);
      setTasks((prev) => prev.filter((item) => item.id !== task.id));
      setMenuTaskId(null);
    } catch (err) { setError(err instanceof Error ? err.message : 'Failed to delete task'); }
    finally { setBusyTaskId(null); }
  };

  return <div>
    <div className="flex items-center justify-between mb-3">
      <h3 className="m-0 text-sm font-semibold">Tasks</h3>
      <button className="neutral-button-filled text-xs" type="button" onClick={onCreate}>New task</button>
    </div>

    {error && <div className="mb-2 rounded border border-[#c7c5bd] bg-[#f0eee7] p-3">
      <p className="text-xs text-[#6d716b] m-0">{error}</p>
      <button type="button" className="neutral-button text-xs mt-2" onClick={() => void load()}>Retry</button>
    </div>}

    {tasks.length === 0 && !loading && !error && (
      <p className="text-xs text-[#6d716b] py-4 text-center">No tasks yet. Create one to get started.</p>
    )}

    <div className="divide-y divide-[#d8d6ce]">
      {tasks.map((task) => (
        <div key={task.id} className="task-row flex items-center gap-2 w-full py-3 rounded px-2">
          <button type="button" className="min-w-0 flex-1 text-left" onClick={() => onSelect(task)}>
            <strong className="text-sm truncate block">{task.title}</strong>
          </button>
          <button type="button" className="neutral-button-filled text-xs shrink-0" disabled={!!busyTaskId || !repositoryRoot} title={!repositoryRoot ? 'Connect the repository to run this task' : undefined} onClick={() => useCliRunner ? onSelect(task, { autoStart: true }) : void runTask(task)}>{busyTaskId === task.id ? 'Working…' : 'Run'}</button>
          <div className="relative shrink-0">
            <button type="button" className="neutral-button text-xs" aria-label={`Actions for ${task.title}`} aria-expanded={menuTaskId === task.id} onClick={() => setMenuTaskId(menuTaskId === task.id ? null : task.id)}>⋯</button>
            {menuTaskId === task.id && <>
              <div className="fixed inset-0 z-40" onClick={() => setMenuTaskId(null)} />
              <div role="dialog" aria-label={`Actions for ${task.title}`} className="absolute right-0 top-full mt-1 w-40 z-50 rounded-lg border border-[#d8d6ce] bg-[#efede6] shadow-xl p-1">
                <button type="button" className="block w-full text-left text-xs px-3 py-2 rounded hover:bg-white" onClick={() => { setMenuTaskId(null); onSelect(task, { history: true }); }}>History</button>
                {canDelete && <button type="button" className="block w-full text-left text-xs text-red-600 px-3 py-2 rounded hover:bg-white" disabled={!!busyTaskId} onClick={() => void removeTask(task)}>Delete</button>}
              </div>
            </>}
          </div>
        </div>
      ))}
    </div>

    {loading && <p className="text-xs text-[#6d716b] py-2 text-center" role="status">Loading…</p>}

    {hasMore && !loading && (
      <button
        type="button"
        className="neutral-button w-full mt-2 text-xs"
        onClick={() => void load(cursor)}
      >
        Load more
      </button>
    )}
  </div>;
}
