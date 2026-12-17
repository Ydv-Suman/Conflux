const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');

const mod = { exports: {} };
const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../src/features/agent/runOutput.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;
new Function('module', 'exports', code)(mod, mod.exports);
const { formatRunEvent } = mod.exports;

test('task messages become readable terminal output', () => {
  assert.deepEqual(formatRunEvent({ event_type: 'progress', payload: { message: 'Analyzing repository' } }),
    [{ text: 'Analyzing repository', tone: 'normal' }]);
  assert.deepEqual(formatRunEvent({ event_type: 'status', payload: { status: 'waiting_for_input' } }),
    [{ text: 'Run waiting for input…', tone: 'muted' }]);
});

test('terminal failures retain the actual error and final status', () => {
  assert.deepEqual(formatRunEvent({ event_type: 'terminal', payload: { error: 'Provider unavailable', final_status: 'failed' } }), [
    { text: 'Provider unavailable', tone: 'error' }, { text: 'Run failed.', tone: 'error' },
  ]);
  assert.deepEqual(formatRunEvent({ event_type: 'terminal', payload: { final_status: 'completed' } }),
    [{ text: 'Run completed.', tone: 'success' }]);
});

test('tool output preserves line breaks and unknown events remain visible', () => {
  assert.equal(formatRunEvent({ event_type: 'tool_result', payload: { output: 'line one\nline two' } })[0].text, 'line one\nline two');
  assert.deepEqual(formatRunEvent({ event_type: 'new_event', payload: { count: 2 } }), [
    { text: 'new event', tone: 'muted' }, { text: 'count: 2', tone: 'normal' },
  ]);
});


test('repeated lifecycle chatter is omitted but useful result messages remain', () => {
  for (const status of ['queued', 'running', 'completed']) {
    assert.deepEqual(formatRunEvent({ event_type: 'status', payload: { status } }), []);
  }
  assert.deepEqual(formatRunEvent({ event_type: 'status', payload: { status: 'completed', message: 'No changes proposed' } }),
    [{ text: 'No changes proposed', tone: 'normal' }]);
});
