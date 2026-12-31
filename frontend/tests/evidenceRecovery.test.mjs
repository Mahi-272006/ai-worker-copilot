import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { createServer } from 'vite';

test('worker recovery status, actions and refresh behavior', async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom' });
  try {
    const { default: Status } = await server.ssrLoadModule('/src/pages/workspace/EvidenceProcessingStatus.tsx');
    const { createEvidenceActionGate, performProcessingAction } =
      await server.ssrLoadModule('/src/pages/workspace/evidenceRecovery.ts');
    const render = (status, action, extra = {}, reason = 'Recovery is not available yet.') => renderToStaticMarkup(React.createElement(Status, {
      record: { processing_status: status, lifecycle_status: 'current', quality_flags: null, ...extra },
      eligibility: { action, reason: action ? null : reason },
      busy: false, editable: true, onAction() {},
    }));
    assert.match(render('pending', 'process'), /Process evidence/);
    assert.match(render('processing', null), /Recovery is not available yet/);
    assert.doesNotMatch(render('processing', null), /Recover processing/);
    assert.match(render('processing', 'recover'), /Recover processing/);
    assert.match(render('processed', null), /Validation is a separate step/);
    assert.match(render('failed', 'retry'), /Retry processing/);
    assert.match(render('failed', null), /Recovery is not available yet/);
    assert.match(render('failed', null, {}, 'The processing attempt limit has been reached.'), /attempt limit/);
    assert.doesNotMatch(render('failed', 'retry', { lifecycle_status: 'superseded' }), /Retry processing/);
    assert.match(render('failed', null, { quality_flags: { processing_error: 'Stored evidence file is missing.' } }),
      /stored file could not be found/);
    assert.doesNotMatch(render('failed', null, { quality_flags: { processing_error: 'private stack' } }), /private stack/);
    const gate = createEvidenceActionGate();
    assert.equal(gate.start(), true);
    assert.equal(gate.start(), false);
    gate.finish();
    assert.equal(gate.start(), true);
    gate.finish();
    for (const action of ['retry', 'recover']) {
      const calls = [];
      const outcome = await performProcessingAction(async (...args) => {
        calls.push(args);
        return { processing_status: 'processed' };
      }, 'evidence', 'worker', action, async (id) => { calls.push(['refresh', id]); });
      assert.equal(outcome.result.processing_status, 'processed');
      assert.deepEqual(calls, [['evidence', 'worker', action === 'recover'], ['refresh', 'evidence']]);
    }
    for (const failure of [new Error('failed'), Object.assign(new Error('conflict'), { status: 409 })]) {
      let refreshed = false;
      const outcome = await performProcessingAction(async () => { throw failure; }, 'e', 'w', 'recover',
        async () => { refreshed = true; });
      assert.equal(outcome.error, failure);
      assert.equal(refreshed, true);
    }
    const refreshFailure = new Error('refresh failed');
    const outcome = await performProcessingAction(async () => ({ processing_status: 'failed' }), 'e', 'w', 'retry',
      async () => { throw refreshFailure; });
    assert.equal(outcome.result.processing_status, 'failed');
    assert.equal(outcome.refreshError, refreshFailure);
    const originalFetch = globalThis.fetch;
    const requests = [];
    try {
      globalThis.fetch = async (url, init) => {
        requests.push({ url, init });
        return new Response(JSON.stringify({ processing_status: 'processed', action: 'recover' }), { status: 200 });
      };
      const { evidenceApi } = await server.ssrLoadModule('/src/services/evidence.ts');
      await evidenceApi.processingEligibility('e', 'w');
      await evidenceApi.process('e', 'w', true);
      await evidenceApi.process('e', 'w', false);
      assert.match(requests[0].url, /\/api\/evidence\/e\/processing-eligibility\?worker_id=w$/);
      assert.match(requests[1].url, /\/api\/evidence\/e\/process$/);
      assert.equal(requests[1].init.body.get('worker_id'), 'w');
      assert.equal(requests[1].init.body.get('recover_abandoned'), 'true');
      assert.equal(requests[2].init.body.has('recover_abandoned'), false);
    } finally {
      globalThis.fetch = originalFetch;
    }
  } finally {
    await server.close();
  }
});
