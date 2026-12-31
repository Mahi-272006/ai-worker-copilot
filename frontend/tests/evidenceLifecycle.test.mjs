import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

test('shows current, pending and superseded evidence with replacement links', async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom' });
  try {
    const { default: Lifecycle } = await server.ssrLoadModule('/src/pages/workspace/EvidenceLifecycle.tsx');
    const original = { id: 'a', original_filename: 'old.pdf', lifecycle_status: 'superseded' };
    const replacement = { id: 'b', original_filename: 'new.pdf', lifecycle_status: 'current',
      replaces_evidence_id: 'a', replacement_activated_at: '2026-01-01' };
    const pending = { id: 'c', original_filename: 'pending.pdf', lifecycle_status: 'replacement_pending',
      replaces_evidence_id: 'b' };
    const records = [original, replacement, pending];
    const render = (record) => renderToStaticMarkup(React.createElement(Lifecycle, { record, records }));
    assert.match(render(original), /Superseded/);
    assert.match(render(original), /new.pdf/);
    assert.match(render(replacement), /Current evidence/);
    assert.match(render(replacement), /old.pdf/);
    assert.match(render(pending), /Replacement awaiting acceptance/);
  } finally {
    await server.close();
  }
});
