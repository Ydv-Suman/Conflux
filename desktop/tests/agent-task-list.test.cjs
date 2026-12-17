const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');

function renderList(canDelete, inspect) {
  let state = 0;
  const task = { id: 'task-one', title: 'About project', current_specification_version: 1 };
  const values = ['task-one', null, [task], false, null, null, false];
  const mod = { exports: {} };
  const code = ts.transpileModule(fs.readFileSync(path.join(__dirname, '../src/features/agent/TaskList.tsx'), 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText;
  new Function('require', 'module', 'exports', code)((name) => {
    if (name === 'react') return { useState: () => [values[state++], () => {}], useEffect: () => {} };
    if (name === './api' || name === './repositoryContext') return {};
    return require(name);
  }, mod, mod.exports);
  const element = mod.exports.TaskList({
    teamId: 'team', projectId: 'project', workstreamId: 'stream', repositoryRoot: '/repo',
    canDelete, useCliRunner: true, onSelect: inspect?.onSelect ?? (() => {}), onCreate: () => {},
  });
  return inspect ? element : renderToStaticMarkup(element);
}

test('task row exposes Run and its own actions menu', () => {
  const html = renderList(true);
  assert.match(html, />Run<\/button>/);
  assert.match(html, /aria-label="Actions for About project"/);
  assert.match(html, />History<\/button>/);
  assert.match(html, />Delete<\/button>/);
});

test('ordinary members see History but no Delete action', () => {
  const html = renderList(false);
  assert.match(html, />History<\/button>/);
  assert.doesNotMatch(html, />Delete<\/button>/);
});


test('first row Run click requests immediate CLI startup', () => {
  const calls = [];
  const tree = renderList(true, { onSelect: (...args) => calls.push(args) });
  function findRun(node) {
    if (!node || typeof node !== 'object') return null;
    if (node.type === 'button' && node.props.children === 'Run') return node;
    for (const child of [node.props?.children].flat(Infinity)) {
      const found = findRun(child);
      if (found) return found;
    }
    return null;
  }
  findRun(tree).props.onClick();
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0].id, 'task-one');
  assert.deepEqual(calls[0][1], { autoStart: true });
});
