import type { EvidenceProcessingAction, UUID } from '../../backendTypes';

export function createTaskReportRefresher() {
  let pending: Promise<void> | null = null;
  return (refresh: () => Promise<void>) => {
    if (!pending) {
      pending = Promise.resolve().then(refresh).finally(() => { pending = null; });
    }
    return pending;
  };
}

export function createEvidenceActionGate() {
  let running = false;
  return {
    start() {
      if (running) return false;
      running = true;
      return true;
    },
    isRunning() { return running; },
    finish() { running = false; },
  };
}

export async function performProcessingAction<T>(
  process: (id: UUID, workerId: UUID, recoverAbandoned?: boolean) => Promise<T>,
  id: UUID, workerId: UUID, action: EvidenceProcessingAction, refresh: (id: UUID) => Promise<void>,
) {
  let result: T | undefined;
  let error: unknown;
  let refreshError: unknown;
  try { result = await requestEvidenceProcessing(process, id, workerId, action); }
  catch (caught) { error = caught; }
  try { await refresh(id); }
  catch (caught) { refreshError = caught; }
  return { result, error, refreshError };
}

export function requestEvidenceProcessing<T>(
  process: (id: UUID, workerId: UUID, recoverAbandoned?: boolean) => Promise<T>,
  id: UUID, workerId: UUID, action: EvidenceProcessingAction,
) {
  return process(id, workerId, action === 'recover');
}
