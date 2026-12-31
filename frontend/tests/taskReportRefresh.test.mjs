import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';

test('task report refresh can recover after evidence becomes terminal', async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom' });
  try {
    const { createTaskReportRefresher } = await server.ssrLoadModule('/src/pages/workspace/evidenceRecovery.ts');
    const refreshReport = createTaskReportRefresher();
    let evidence = 'processing';
    let report = 'processing';
    let fail = false;
    const refresh = async () => {
      if (fail) throw new Error('report unavailable');
      report = evidence;
    };
    evidence = 'processed';
    await refreshReport(refresh);
    assert.equal(report, 'processed');
    evidence = 'failed';
    fail = true;
    await assert.rejects(refreshReport(refresh), /report unavailable/);
    assert.equal(evidence, 'failed');
    assert.equal(report, 'processed');
    fail = false;
    await refreshReport(refresh);
    assert.equal(report, 'failed');
  } finally {
    await server.close();
  }
});

test('concurrent report refreshes share one request and can retry after failure', async () => {
  const server = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom' });
  try {
    const { createTaskReportRefresher } = await server.ssrLoadModule('/src/pages/workspace/evidenceRecovery.ts');
    const refreshReport = createTaskReportRefresher();
    let calls = 0;
    let reject;
    const request = () => { calls++; return new Promise((_, fail) => { reject = fail; }); };
    const first = refreshReport(request);
    const second = refreshReport(request);
    assert.equal(first, second);
    await Promise.resolve();
    assert.equal(calls, 1);
    reject(new Error('unavailable'));
    await assert.rejects(first, /unavailable/);
    await refreshReport(async () => { calls++; });
    assert.equal(calls, 2);
  } finally {
    await server.close();
  }
});
