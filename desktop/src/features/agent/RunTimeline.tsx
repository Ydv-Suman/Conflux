import { useEffect, useRef, useState } from 'react';
import type { AgentRun, RunEvent } from './api';
import { getRun, getRunEvents, getTaskMessages } from './api';
import { formatRunEvent } from './runOutput';

const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'timed_out']);
const POLL_INTERVAL = 2000;

export function RunTimeline({ run, onUpdate }: {
  run: AgentRun;
  onUpdate: (run: AgentRun) => void;
}) {
  const [history, setHistory] = useState<RunEvent[]>([]);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const lastSequence = useRef(-1);
  const outputRef = useRef<HTMLDivElement>(null);
  const followOutput = useRef(true);
  const [latestRun, setLatestRun] = useState(run);
  const currentRun = latestRun.id === run.id && !TERMINAL.has(run.status) ? latestRun : run;
  const isTerminal = TERMINAL.has(currentRun.status);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    lastSequence.current = -1;
    setEvents([]);
    setHistory([]);
    void getTaskMessages(run.task_id, run.id).then((messages) => {
      if (active) setHistory(messages.filter((message) => message.run_id !== run.id));
    }).catch(() => { if (active) setError('Could not load earlier messages.'); });
    followOutput.current = true;
    setError(null);
    setLatestRun(run);

    const poll = async () => {
      let done = false;
      try {
        const updated = await getRun(run.id);
        const newEvents = await getRunEvents(run.id, lastSequence.current);
        if (!active) return;
        setLatestRun(updated);
        onUpdate(updated);
        setError(null);
        if (newEvents.length > 0) {
          setEvents((prev) => [...prev, ...newEvents]);
          lastSequence.current = newEvents[newEvents.length - 1].sequence;
        }
        // Drain paginated events even when the run has finished.
        done = TERMINAL.has(updated.status) && newEvents.length < 128;
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : 'Failed to load events');
      }
      if (active && !done) timer = setTimeout(() => { void poll(); }, POLL_INTERVAL);
    };

    void poll();
    return () => { active = false; if (timer) clearTimeout(timer); };
  }, [run.id, onUpdate]);

  useEffect(() => {
    const output = outputRef.current;
    if (output && followOutput.current) output.scrollTop = output.scrollHeight;
  }, [events.length, history.length]);

  return <div className="rounded-lg overflow-hidden border border-[#2a2d31] bg-[#1a1b1e]">
      <div
        ref={outputRef}
        role="log"
        aria-label="Task output"
        aria-live="polite"
        tabIndex={0}
        onScroll={(event) => {
          const el = event.currentTarget;
          followOutput.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
        }}
        className="h-[calc(100vh-340px)] min-h-64 overflow-y-auto p-3 font-mono text-xs leading-relaxed text-[#e0e0e0] selection:bg-[#3a3d41]"
      >
        {[...history, ...events].map((event) => <div key={`${event.run_id}-${event.sequence}`} className="mb-1">
          {formatRunEvent(event).map((line, index) => <div key={index} className="flex items-start gap-2">
            <span aria-hidden="true" className="shrink-0 select-none text-[#7f8590]">{index === 0 ? '›' : ' '}</span>
            <span className={`whitespace-pre-wrap break-words min-w-0 ${line.tone === 'error' ? 'text-[#f48771]' : line.tone === 'success' ? 'text-[#89c57b]' : line.tone === 'muted' ? 'text-[#a3a6ad]' : 'text-[#e0e0e0]'}`}>{line.text}</span>
          </div>)}
        </div>)}
        {error && <p role="alert" className="text-[#f48771] whitespace-pre-wrap">{error} Retrying…</p>}
        {!isTerminal && !error && <p role="status" className="mt-3 text-[#a3a6ad]">
          {events.length ? 'Waiting for output' : 'Connecting to task'}<span aria-hidden="true" className="ml-2 animate-pulse">▍</span>
        </p>}
        {isTerminal && events.length === 0 && !error && <p className="text-[#a3a6ad]">No output was recorded for this run.</p>}
      </div>
  </div>;
}
