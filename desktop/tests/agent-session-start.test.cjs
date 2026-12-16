const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');

test('task auto-start fetches credentials once even when mount effects are replayed', async () => {
  const effects = [];
  const updates = [];
  let credentialRequests = 0;
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../src/features/agent/TaskDetail.tsx'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  const mod = { exports: {} };
  new Function('require', 'module', 'exports', code)((name) => {
    if (name === 'react') return {
      useState: (initial) => [initial, (value) => updates.push(value)],
      useRef: (initial) => ({ current: initial }), useCallback: (fn) => fn,
      useEffect: (fn) => effects.push(fn),
    };
    if (name === './api') return {
      listRuns: async () => ({ items: [] }),
      getAssistantKey: async () => { credentialRequests++; return { key: 'synthetic-test-key' }; },
    };
    if (name === './AgentPanel') return { PROVIDERS: [{ id: 'openai', cli: 'codex', envVar: 'OPENAI_API_KEY', isolateEnv: {} }] };
    if (['./repositoryContext', './RunTimeline', './AgentTerminal'].includes(name)) return {};
    return require(name);
  }, mod, mod.exports);
  const tree = mod.exports.TaskDetail({ task: { id: 'task', title: 'About project' }, assistant: { id: 'agent', configuration: { provider: 'openai' } },
    repositoryRoot: '/repo', autoStart: true, canDelete: false, onBack: () => {} });
  const html = require('react-dom/server').renderToStaticMarkup(tree);
  assert.match(html, /Starting agent/);
  assert.doesNotMatch(html, /Ready\.|>Run<|Task actions/);
  for (const effect of effects) effect()?.();
  for (const effect of effects) effect();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(credentialRequests, 1);
  assert.ok(updates.some((value) => value?.OPENAI_API_KEY === 'synthetic-test-key'));
});
