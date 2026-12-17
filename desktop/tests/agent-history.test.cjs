const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
function render(canDelete) {
  const runs = ['completed', 'failed', 'running'].map((status, i) => ({ id: `run-${i}`, status, created_at: '2026-12-16T10:00:00Z' }));
  const values = [runs, false, null, runs[0], '', false, false, true];
  const updates = [], deleted = [];
  let state = 0;
  const mod = { exports: {} };
  const code = ts.transpileModule(fs.readFileSync('src/features/agent/TaskDetail.tsx', 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  new Function('require', 'module', 'exports', code)((name) => {
    if (name === 'react') return {
      useState: (initial) => { const i = state++; return [i < values.length ? values[i] : initial, (v) => updates.push([i, v])]; },
      useRef: (initial) => ({ current: initial }), useCallback: (fn) => fn, useEffect: () => {},
    };
    if (name === './api') return { deleteRun: async (id) => deleted.push(id) };
    if (name === './AgentPanel') return { PROVIDERS: [] };
    if (['./repositoryContext', './RunTimeline', './AgentTerminal'].includes(name)) return {};
    return require(name);
  }, mod, mod.exports);
  const tree = mod.exports.TaskDetail({ task: { id: 'task', title: 'Project' }, canDelete, onBack: () => assert.fail('Must retain the task') });
  const buttons = [];
  function visit(node) {
    if (!node || typeof node !== 'object') return;
    if (node.type === 'button' && node.props.children === 'Delete') buttons.push(node);
    for (const child of [node.props?.children].flat(Infinity)) visit(child);
  }
  visit(tree);
  return { buttons, updates, deleted, runs };
}
test('history deletion is hidden for members and disabled for active runs', () => {
  assert.equal(render(false).buttons.length, 0);
  const { buttons } = render(true);
  assert.equal(buttons.length, 3);
  assert.equal(buttons[0].props.disabled, false);
  assert.equal(buttons[2].props.disabled, true);
});
test('deleting one entry retains the task and all other history', async () => {
  const { buttons, updates, deleted, runs } = render(true);
  const originalConfirm = global.confirm;
  global.confirm = () => true;
  try {
    buttons[0].props.onClick();
    await new Promise((resolve) => setImmediate(resolve));
    assert.deepEqual(deleted, ['run-0']);
    assert.deepEqual(updates.find(([i]) => i === 0)[1](runs).map((run) => run.id), ['run-1', 'run-2']);
    assert.equal(updates.find(([i]) => i === 3)[1](runs[0]), null);
  } finally { global.confirm = originalConfirm; }
});
