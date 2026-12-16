import type { RunEvent } from './api';

export type OutputLine = { text: string; tone: 'normal' | 'muted' | 'success' | 'error' };
const label = (value: string) => value.replace(/_/g, ' ');

export function formatRunEvent(event: RunEvent): OutputLine[] {
  const payload = event.payload;
  if (event.event_type === 'usage') return [];
  if (event.event_type === 'user_message') return [{ text: `You: ${String(payload.text ?? '')}`, tone: 'muted' }];
  // Lifecycle status is represented by the controls and final terminal event.
  // Keep substantive status messages, but omit repeated queued/running/completed lines.
  if (event.event_type === 'status' && (payload.message === 'Codex run started' || (!payload.message && ['queued', 'running', 'completed'].includes(String(payload.status))))) return [];
  const lines: OutputLine[] = [];
  const add = (text: string, tone: OutputLine['tone'] = 'normal') => lines.push({ text, tone });
  if (event.event_type === 'terminal') {
    if (typeof payload.error === 'string') add(payload.error, 'error');
    const status = String(payload.final_status ?? 'finished');
    add(`Run ${label(status)}.`, status === 'completed' ? 'success' : status === 'failed' || status === 'timed_out' ? 'error' : 'muted');
    return lines;
  }
  for (const field of ['message', 'text', 'output', 'summary', 'error']) {
    if (typeof payload[field] === 'string' && payload[field]) add(payload[field] as string, field === 'error' ? 'error' : 'normal');
  }
  if (!lines.length && typeof payload.status === 'string') add(`Run ${label(payload.status)}…`, 'muted');
  if (event.event_type === 'candidate_ready' && typeof payload.change_count === 'number') {
    add(`${payload.change_count} proposed change${payload.change_count === 1 ? '' : 's'} ready for review.`, 'success');
  }
  if (!lines.length) {
    add(label(event.event_type), 'muted');
    for (const [key, value] of Object.entries(payload)) {
      add(`${label(key)}: ${typeof value === 'object' ? JSON.stringify(value) : String(value)}`);
    }
  }
  return lines;
}
