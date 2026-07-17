const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');

const { createPatchContext } = require('./patch-utils');

test('required replacements are idempotent when callers guard the inserted text', () => {
  const patcher = createPatchContext(process.cwd());
  const source = 'before marker after';
  const patched = patcher.replaceRequired(source, 'marker', 'inserted', 'fixture');

  assert.equal(patched, 'before inserted after');
  assert.equal(patched.includes('inserted'), true);
});

test('required replacements fail loudly when an upstream marker moves', () => {
  const patcher = createPatchContext(process.cwd());

  assert.throws(
    () => patcher.replaceRequired('changed upstream', 'missing', 'inserted', 'fixture'),
    /failed to patch fixture/,
  );
});

test('file patching reads and writes within the selected MFE root', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'estimated-time-patch-'));
  const target = path.join(root, 'fixture.js');
  fs.writeFileSync(target, 'original', 'utf8');
  const patcher = createPatchContext(root);

  assert.equal(patcher.read('fixture.js'), 'original');
  patcher.write('fixture.js', 'patched');
  assert.equal(fs.readFileSync(target, 'utf8'), 'patched');
});

test('missing patch targets fail instead of silently dropping integration', () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'estimated-time-patch-'));
  const patcher = createPatchContext(root);

  assert.throws(() => patcher.read('missing.js'), /patch target is missing/);
});
