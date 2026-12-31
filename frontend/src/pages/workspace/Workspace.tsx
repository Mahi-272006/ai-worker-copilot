import { useEffect, useRef, useState } from 'react';
import { ArrowLeft } from 'lucide-react';
import type { ChecklistReport, ProgressUpdate, TaskReport, UUID } from '../../backendTypes';
import { Empty, StatusBadge } from '../../components/ui';
import { ApiError } from '../../services/client';
import { taskApi } from '../../services/tasks';
import { useStore } from '../../state/store';
import { useLiveTasks } from '../../state/liveTasks';
import { isUuid } from '../../uuid';
import ReportChecklist from './ReportChecklist';
import EvidenceSection from './EvidenceSection';
import { SupervisorChat } from './Chat';

// Retained for the existing demo upload component.
export type UploadRequest = { requirementId?: string; prefer?: 'photo' | 'document' };

type WorkspaceResult = {
  assignmentId: UUID;
  workerId: UUID;
} & (
  | { report: TaskReport; checklist: ChecklistReport[]; error?: never }
  | { error: string; report?: never; checklist?: never }
);

async function loadWorkspace(assignmentId: UUID, workerId: UUID) {
  const [report, checklist] = await Promise.all([
    taskApi.report(assignmentId, workerId),
    taskApi.checklist(assignmentId, workerId),
  ]);
  return { assignmentId, workerId, report, checklist: checklist.checklist };
}

function progressError(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = error.detail;
    const blockers = detail && typeof detail === 'object' && 'blockers' in detail && Array.isArray(detail.blockers)
      ? detail.blockers.flatMap((blocker: unknown) =>
        blocker && typeof blocker === 'object' && 'message' in blocker && typeof blocker.message === 'string'
          ? [blocker.message] : [])
      : [];
    const validation = Array.isArray(detail)
      ? detail.flatMap((entry: unknown) =>
        entry && typeof entry === 'object' && 'msg' in entry && typeof entry.msg === 'string' ? [entry.msg] : [])
      : [];
    return [`${error.message} (HTTP ${error.status})`, ...blockers, ...validation].join(' ');
  }
  return error instanceof Error ? error.message : 'The request could not be completed.';
}

export default function Workspace({ taskId, workerId }: { taskId: UUID; workerId?: UUID }) {
  const { go } = useStore();
  const { refreshAfterChange } = useLiveTasks();
  const [result, setResult] = useState<WorkspaceResult | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [savingItemId, setSavingItemId] = useState<UUID | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [evidenceBusy, setEvidenceBusy] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submissionUncertain, setSubmissionUncertain] = useState(false);
  const [submissionNotice, setSubmissionNotice] = useState<{ text: string; error: boolean } | null>(null);
  const [notice, setNotice] = useState<{ message: string; offerRefresh: boolean } | null>(null);
  const inFlight = useRef(false);
  const validAssignment = isUuid(taskId);
  const validWorker = isUuid(workerId);

  useEffect(() => {
    if (!validAssignment || !workerId || !validWorker) return;
    let active = true;
    loadWorkspace(taskId, workerId).then(
      (loaded) => {
        if (active) setResult(loaded);
      },
      (error: unknown) => {
        if (!active) return;
        const message = error instanceof ApiError
          ? `${error.message} (HTTP ${error.status})`
          : error instanceof Error ? error.message : 'Could not load this task.';
        setResult({ assignmentId: taskId, workerId, error: message });
      },
    );
    return () => { active = false; };
  }, [taskId, workerId, validAssignment, validWorker, attempt]);

  const current = result?.assignmentId === taskId && result.workerId === workerId ? result : null;
  const retry = () => { setResult(null); setAttempt((n) => n + 1); };

  const refresh = async () => {
    if (!validAssignment || !workerId || !validWorker || inFlight.current) return false;
    inFlight.current = true;
    setRefreshing(true);
    try {
      setResult(await loadWorkspace(taskId, workerId));
      void refreshAfterChange();
      setSubmissionUncertain(false);
      setSubmissionNotice(null);
      setNotice(null);
      return true;
    } catch (error) {
      setNotice({ message: `Could not refresh the workspace. ${progressError(error)}`, offerRefresh: true });
      return false;
    } finally {
      inFlight.current = false;
      setRefreshing(false);
    }
  };

  const submitTask = async () => {
    if (!validAssignment || !workerId || !validWorker || !current?.report?.can_submit ||
        submissionUncertain || evidenceBusy || refreshing || inFlight.current) return;
    inFlight.current = true;
    setSubmitting(true);
    setSubmissionNotice(null);
    try {
      let shouldRefresh = true;
      try {
        const updated = await taskApi.submit(taskId, { worker_id: workerId });
        if (!updated || updated.assignment_id !== taskId || updated.worker_id !== workerId ||
            !['pending', 'in_progress', 'submitted', 'completed'].includes(updated.status) ||
            typeof updated.can_submit !== 'boolean' || !Array.isArray(updated.checklist) ||
            !Array.isArray(updated.blockers) || !Array.isArray(updated.evidence)) {
          throw new Error('The submission response was unexpected.');
        }
        setResult({ assignmentId: taskId, workerId, report: updated, checklist: updated.checklist });
        setSubmissionNotice({ text: 'Submission response received. Checking the latest task status.', error: false });
      } catch (error) {
        if (error instanceof ApiError && [400, 404, 422].includes(error.status)) {
          setSubmissionNotice({ text: progressError(error), error: true });
          shouldRefresh = false;
        } else if (error instanceof ApiError && error.status === 409) {
          setSubmissionNotice({ text: `Submission was not allowed. ${progressError(error)}`, error: true });
        } else {
          setSubmissionNotice({ text: `${error instanceof ApiError && error.status === 503 ? 'Service unavailable (HTTP 503). ' : ''}Submission could not be confirmed. Checking the latest task status before another attempt.`, error: true });
        }
      }
      if (shouldRefresh) {
        void refreshAfterChange();
        setSubmissionUncertain(true);
        try {
          setResult(await loadWorkspace(taskId, workerId));
          setSubmissionUncertain(false);
          setSubmissionNotice((previous) => previous?.error
            ? { ...previous, text: `${previous.text} Task status refreshed.` } : null);
        } catch (error) {
          setSubmissionNotice({ text: `Could not refresh the task. Refresh before submitting again. ${progressError(error)}`, error: true });
        }
      }
    } finally {
      inFlight.current = false;
      setSubmitting(false);
    }
  };

  const updateProgress = async (itemId: UUID, status: ProgressUpdate['status']) => {
    if (!validAssignment || !workerId || !validWorker || inFlight.current) return;
    inFlight.current = true;
    setSavingItemId(itemId);
    setNotice(null);
    try {
      let updated: TaskReport;
      try {
        updated = await taskApi.updateProgress(taskId, itemId, { worker_id: workerId, status });
      } catch (error) {
        const message = progressError(error);
        if (error instanceof ApiError && error.status === 409) {
          try {
            setResult(await loadWorkspace(taskId, workerId));
            setNotice({ message, offerRefresh: false });
          } catch (refreshError) {
            setNotice({ message: `${message} Could not refresh: ${progressError(refreshError)}`, offerRefresh: true });
          }
        } else {
          setNotice({ message, offerRefresh: true });
        }
        return;
      }
      // The write response is confirmed by the backend.
      void refreshAfterChange();
      setResult({ assignmentId: taskId, workerId, report: updated, checklist: updated.checklist });
      try {
        setResult(await loadWorkspace(taskId, workerId));
      } catch (error) {
        setNotice({ message: `Progress saved, but refresh failed. ${progressError(error)}`, offerRefresh: true });
      }
    } finally {
      inFlight.current = false;
      setSavingItemId(null);
    }
  };

  return (
    <section className="mx-auto max-w-3xl space-y-4 p-3 sm:p-5">
      <button type="button" className="btn-secondary" onClick={() => go('tasks')}>
        <ArrowLeft size={15} aria-hidden="true" /> Back to My Tasks
      </button>
      {!validAssignment ? (
        <Empty title="Invalid task ID" hint="This task link does not contain a valid assignment UUID." />
      ) : !validWorker ? (
        <Empty title="Worker identity unavailable" hint="A valid worker UUID is needed to load this task." />
      ) : !current ? (
        <div className="card p-4 text-[13px] text-muted" role="status" aria-busy="true">Loading task workspace…</div>
      ) : current.error !== undefined ? (
        <div className="card space-y-2 p-4" role="alert">
          <p className="font-medium">Could not load this task</p>
          <p className="text-[13px] text-muted">{current.error}</p>
          <button type="button" className="btn-secondary" onClick={retry}>Try again</button>
        </div>
      ) : (
        <>
          <header className="card space-y-2 p-4">
            <StatusBadge s={current.report.status} />
            <h2 className="text-xl font-semibold tracking-tight">{current.report.title}</h2>
            <p className="text-[13px] text-muted">{current.report.description}</p>
            <div className="border-t border-line pt-3">
              <p className="font-medium">{current.report.completed_items} of {current.report.total_items} checklist items complete</p>
              <p className="text-[13px] text-muted">{current.report.pending_items} pending · {current.report.attention_items} need attention</p>
            </div>
          </header>
          {workerId && <SupervisorChat key={`${taskId}-${workerId}`} assignmentId={taskId} workerId={workerId} />}
          <section className="card space-y-3 p-4">
            <h3 className="font-semibold">Checklist</h3>
            {notice && (
              <div className="space-y-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-[13px] text-amber-900" role="alert">
                <p>{notice.message}</p>
                {notice.offerRefresh && <button type="button" className="btn-secondary" disabled={refreshing || !!savingItemId}
                  onClick={refresh}>{refreshing ? 'Refreshing…' : 'Refresh checklist'}</button>}
              </div>
            )}
            <ReportChecklist items={current.checklist} nextItemId={current.report.next_item_id}
              editable={current.report.status === 'pending' || current.report.status === 'in_progress'}
              savingItemId={savingItemId} busy={!!savingItemId || refreshing || evidenceBusy || submitting || submissionUncertain} onUpdate={updateProgress} />
          </section>
          {workerId && (
            <EvidenceSection key={`${taskId}-${workerId}`} assignmentId={taskId}
              instanceId={current.report.instance_id} workerId={workerId} checklist={current.checklist}
              reports={current.report.evidence}
              editable={current.report.status === 'pending' || current.report.status === 'in_progress'}
              disabled={!!savingItemId || refreshing || submitting || submissionUncertain} onBusyChange={setEvidenceBusy}
              onChanged={async () => {
                if (!(await refresh())) throw new Error('The task report could not be refreshed.');
              }} />
          )}
          <section className="card space-y-2 p-4">
            <h3 className="font-semibold">Submission status</h3>
            <p className="text-[13px]">Task status: {current.report.status.replaceAll('_', ' ')}</p>
            <p className="text-[13px] text-muted">
              {current.report.status === 'completed' ? 'Completed'
                : current.report.status === 'submitted' ? 'Successfully submitted'
                  : submitting ? 'Submission in progress…'
                    : current.report.can_submit ? 'Ready for submission' : 'Not ready for submission'}
            </p>
            {current.report.submitted_at && <p className="text-[13px] text-muted">Submitted: <time dateTime={current.report.submitted_at}>{new Date(current.report.submitted_at).toLocaleString()}</time></p>}
            {current.report.completed_at && <p className="text-[13px] text-muted">Completed: <time dateTime={current.report.completed_at}>{new Date(current.report.completed_at).toLocaleString()}</time></p>}
            {current.report.requires_supervisor_review && (
              <p className="text-[13px] font-medium text-amber-800">Supervisor review required</p>
            )}
            {current.report.blockers.length > 0 && (
              <ul className="list-disc space-y-1 pl-5 text-[13px] text-muted">
                {current.report.blockers.map((blocker, index) => (
                  <li key={`${blocker.code}-${blocker.item_id}-${blocker.evidence_id}-${index}`}>{blocker.message}</li>
                ))}
              </ul>
            )}
            {submissionNotice && <p role={submissionNotice.error ? 'alert' : 'status'} className="text-[13px] text-amber-800">{submissionNotice.text}</p>}
            {submissionUncertain ? (
              <button type="button" className="btn-secondary" disabled={refreshing || submitting} onClick={refresh}>
                {refreshing ? 'Refreshing…' : 'Refresh task status'}
              </button>
            ) : current.report.can_submit && (
              <button type="button" className="btn-primary" disabled={submitting || refreshing || !!savingItemId || evidenceBusy}
                onClick={submitTask}>{submitting ? 'Submitting…' : 'Submit Task'}</button>
            )}
          </section>
        </>
      )}
    </section>
  );
}
