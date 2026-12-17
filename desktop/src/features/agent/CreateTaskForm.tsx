import { useState } from 'react';
import { createTask, type AgentTask } from './api';

export function CreateTaskForm({ teamId, projectId, workstreamId, onCreated, onCancel }: {
  teamId: string;
  projectId: string;
  workstreamId: string;
  onCreated: (task: AgentTask) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState('');
  const [criteria, setCriteria] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    if (!title.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const task = await createTask({
        team_id: teamId,
        project_id: projectId,
        workstream_id: workstreamId,
        title: title.trim(),
        body: {},
        acceptance_criteria: criteria.trim(),
      });
      onCreated(task);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create task');
    } finally {
      setBusy(false);
    }
  };

  return <div className="space-y-3">
    <div>
      <label className="block text-xs font-medium mb-1" htmlFor="task-title">Title</label>
      <input
        id="task-title"
        type="text"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm outline-none focus:border-[#6d716b]"
        placeholder="What should the agent do?"
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && !busy && void submit()}
        maxLength={500}
        autoFocus
      />
    </div>

    <div>
      <label className="block text-xs font-medium mb-1" htmlFor="task-criteria">Acceptance criteria <span className="text-[#6d716b] font-normal">(optional)</span></label>
      <textarea
        id="task-criteria"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm outline-none focus:border-[#6d716b] resize-none"
        rows={3}
        placeholder="How do you know when it's done?"
        value={criteria}
        onChange={(e) => setCriteria(e.target.value)}
      />
    </div>

    {error && <p className="text-xs text-red-600" role="alert">{error}</p>}

    <div className="flex gap-2 justify-end">
      <button type="button" className="neutral-button text-xs" disabled={busy} onClick={onCancel}>Cancel</button>
      <button type="button" className="neutral-button-filled text-xs" disabled={busy || !title.trim()} onClick={() => void submit()}>
        {busy ? 'Creating…' : 'Create task'}
      </button>
    </div>
  </div>;
}
