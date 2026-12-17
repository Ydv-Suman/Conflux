const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
function config(endpoint) {
  const source = fs.readFileSync(path.join(__dirname, '../src/config.ts'), 'utf8')
    .replace(/import\.meta\.env\.VITE_GATEWAY_API_URL/g, JSON.stringify(endpoint) ?? 'undefined');
  const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
  const mod = { exports: {} };
  new Function('module', 'exports', code)(mod, mod.exports);
  return mod.exports;
}
test('all desktop service URLs derive from one gateway with matching secure WebSockets', () => {
  for (const endpoint of [undefined, 'https://conflux.example/']) {
    const result = config(endpoint);
    const base = endpoint ? 'https://conflux.example' : 'http://localhost:9090';
    assert.equal(result.API_URL, base);
    assert.equal(result.WORKSPACE_API_URL, `${base}/workspace`);
    assert.equal(result.AGENT_API_URL, `${base}/agent`);
    assert.equal(result.COLLABORATION_WS_URL, `${base.replace(/^http/, 'ws')}/collaboration`);
    assert.equal(result.OAUTH_PATH, '/oauth2/authorization');
  }
});
