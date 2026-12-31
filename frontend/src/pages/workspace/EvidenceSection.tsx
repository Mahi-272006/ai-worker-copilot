import { useEffect, useRef, useState, type FormEvent } from 'react';
import type { ChecklistReport, EvidenceOut, EvidenceProcessingAction, EvidenceProcessingEligibility, EvidenceReport, EvidenceType, UUID } from '../../backendTypes';
import { ApiError } from '../../services/client';
import { evidenceApi } from '../../services/evidence';
import { taskApi } from '../../services/tasks';
import EvidenceLifecycle from './EvidenceLifecycle';
import EvidenceProcessingStatus from './EvidenceProcessingStatus';
import { createEvidenceActionGate, createTaskReportRefresher, performProcessingAction } from './evidenceRecovery';

// Match the MIME types and limit enforced by evidence_storage.py.
const mimeTypes: Record<EvidenceType, string[]> = {
  image: ['image/jpeg', 'image/png', 'image/webp'],
  audio: ['audio/wav', 'audio/mpeg', 'audio/mp4', 'audio/webm', 'audio/ogg'],
  document: ['application/pdf', 'text/plain'],
};
const maxBytes = 20 * 1024 * 1024;
const validationLabels: Record<string, string> = {
  pending: 'Pending', accepted: 'Accepted', needs_clarification: 'Needs clarification',
  needs_more_evidence: 'Needs more evidence', rejected: 'Rejected',
  requires_supervisor_review: 'Requires supervisor review',
};

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    const details = Array.isArray(error.detail)
      ? error.detail.flatMap((entry: unknown) =>
        entry && typeof entry === 'object' && 'msg' in entry && typeof entry.msg === 'string' ? [entry.msg] : [])
      : [];
    const prefix = error.status === 413 ? 'The file exceeds the upload limit. '
      : error.status === 422 ? 'The request was not valid. ' : '';
    return `${prefix}${error.message} (HTTP ${error.status}) ${details.join(' ')}`.trim();
  }
  return error instanceof Error ? error.message : 'The evidence request failed.';
}

interface Props {
  assignmentId: UUID;
  instanceId: UUID;
  workerId: UUID;
  checklist: ChecklistReport[];
  reports: EvidenceReport[];
  editable: boolean;
  disabled: boolean;
  onBusyChange: (busy: boolean) => void;
  onChanged: () => Promise<void>;
}

export default function EvidenceSection({
  assignmentId, instanceId, workerId, checklist, reports, editable, disabled, onBusyChange, onChanged,
}: Props) {
  const [records, setRecords] = useState<EvidenceOut[] | null>(null);
  const [eligibility, setEligibility] = useState<Record<UUID, EvidenceProcessingEligibility>>({});
  const [type, setType] = useState<EvidenceType>('image');
  const [itemId, setItemId] = useState<UUID | ''>('');
  const [replacesId, setReplacesId] = useState<UUID | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [operation, setOperation] = useState<string | null>(null);
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [reportError, setReportError] = useState(false);
  const [clarifying, setClarifying] = useState<UUID | null>(null);
  const [drafts, setDrafts] = useState<Record<UUID, string>>({});
  const [confirmSnapshot, setConfirmSnapshot] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const gate = useRef(createEvidenceActionGate());
  const reportRefresher = useRef(createTaskReportRefresher());
  const changedRef = useRef(onChanged);
  changedRef.current = onChanged;

  const syncReport = async () => {
    try {
      await reportRefresher.current(() => changedRef.current());
      setReportError(false);
      return true;
    } catch {
      setReportError(true);
      return false;
    }
  };

  useEffect(() => {
    let active = true;
    setRecords(null);
    setEligibility({});
    setListError(null);
    evidenceApi.listForTask(assignmentId, workerId).then(
      (result) => { if (active) setRecords(result.evidence.filter((e) => e.task_instance_id === instanceId)); },
      (error: unknown) => { if (active) setListError(describeError(error)); },
    );
    return () => { active = false; };
  }, [assignmentId, instanceId, workerId]);

  useEffect(() => {
    let active = true;
    setEligibility({});
    const candidates = records?.filter((record) => record.lifecycle_status !== 'superseded'
      && record.processing_status !== 'processed') ?? [];
    for (const record of candidates) {
      void evidenceApi.processingEligibility(record.id, workerId).then(
        (result) => { if (active) setEligibility((previous) => ({ ...previous, [record.id]: result })); },
        () => { if (active) setEligibility((previous) => ({ ...previous, [record.id]: {
          action: null, reason: 'Availability could not be checked. Refresh evidence to try again.',
        } })); },
      );
    }
    return () => { active = false; };
  }, [records, workerId]);

  useEffect(() => {
    if (!records?.some((record) => record.processing_status === 'processing') || operation) return;
    let active = true;
    let polling = false;
    const timer = window.setInterval(() => {
      if (polling || gate.current.isRunning()) return;
      polling = true;
      void evidenceApi.listForTask(assignmentId, workerId).then(async (list) => {
        if (!active || gate.current.isRunning()) return;
        setRecords(list.evidence.filter((record) => record.task_instance_id === instanceId));
        await syncReport();
      }).catch(() => { /* Manual refresh remains available. */ }).finally(() => { polling = false; });
    }, 15000);
    return () => { active = false; window.clearInterval(timer); };
  }, [records, operation, assignmentId, instanceId, workerId]);

  const refresh = async (evidenceId?: UUID) => {
    const [list, detail] = await Promise.all([
      evidenceApi.listForTask(assignmentId, workerId),
      evidenceId ? evidenceApi.get(evidenceId, workerId) : Promise.resolve(null),
    ]);
    setRecords(list.evidence.filter((e) => e.task_instance_id === instanceId)
      .map((e) => detail?.id === e.id ? detail : e));
    setListError(null);
    setNeedsRefresh(false);
    await syncReport();
  };

  const run = async (name: string, action: () => Promise<void>) => {
    if (disabled || !gate.current.start()) return;
    onBusyChange(true);
    setOperation(name);
    setMessage(null);
    try { await action(); }
    finally {
      gate.current.finish();
      setOperation(null);
      onBusyChange(false);
    }
  };

  const upload = (event: FormEvent) => {
    event.preventDefault();
    if (!file || needsRefresh) return;
    if (file.size > maxBytes || !mimeTypes[type].includes(file.type) || !itemId) {
      setMessage({ text: file.size > maxBytes ? 'The file exceeds the 20 MiB limit.'
        : !mimeTypes[type].includes(file.type) ? 'This file type is not accepted for the selected evidence type.'
          : 'Select a checklist item before uploading evidence.', error: true });
      return;
    }
    void run('upload', async () => {
      try {
        const receipt = await evidenceApi.upload({
          worker_id: workerId, assignment_id: assignmentId, task_instance_id: instanceId,
          checklist_item_id: itemId, evidence_type: type, file,
          replaces_evidence_id: replacesId,
        });
        setFile(null);
        setReplacesId(null);
        if (input.current) input.current.value = '';
        setMessage({ text: `Upload confirmed: ${receipt.original_filename}.`, error: false });
        try { await refresh(receipt.evidence_id); }
        catch (error) {
          setNeedsRefresh(true);
          setMessage({ text: `Upload confirmed. Refresh failed: ${describeError(error)}`, error: true });
        }
      } catch (error) {
        const conflict = error instanceof ApiError && error.status === 409;
        const rejected = error instanceof ApiError && [400, 404, 413, 422].includes(error.status);
        setMessage({ text: error instanceof ApiError && error.status === 404 && error.message.includes('Checklist item')
          ? 'This checklist item does not belong to the selected task. Refresh and select an item from this task.'
          : rejected || conflict ? describeError(error)
          : `Upload could not be confirmed. Refresh evidence before uploading again. ${describeError(error)}`, error: true });
        if (conflict) {
          try { await refresh(); } catch { setNeedsRefresh(true); }
        } else if (!rejected) setNeedsRefresh(true);
      }
    });
  };

  const act = (id: UUID, kind: EvidenceProcessingAction | 'validate') => void run(`${kind}-${id}`, async () => {
    if (kind !== 'validate') {
      const outcome = await performProcessingAction(evidenceApi.process, id, workerId, kind, refresh);
      if (outcome.refreshError) setNeedsRefresh(true);
      if (outcome.error) {
        setMessage({ text: describeError(outcome.error) + (outcome.refreshError ? ' Refresh evidence before trying again.' : ''), error: true });
      } else if (outcome.result) {
        setMessage({ text: outcome.refreshError ? 'Processing returned. Refresh evidence to see the latest status.'
          : outcome.result.processing_status === 'failed' ? 'Processing failed.' : 'Processing completed. Validation is a separate step.',
        error: !!outcome.refreshError || outcome.result.processing_status === 'failed' });
      }
      return;
    }
    try {
      const result = await evidenceApi.validate(id, workerId);
      setMessage({ text: `Validation status: ${validationLabels[result.validation_status] ?? result.validation_status}.`,
        error: false });
      try { await refresh(id); }
      catch (error) {
        setNeedsRefresh(true);
        setMessage({ text: `Operation returned. Refresh failed: ${describeError(error)}`, error: true });
      }
    } catch (error) {
      setMessage({ text: describeError(error), error: true });
      try { await refresh(id); }
      catch { setNeedsRefresh(true); }
    }
  });

  const submitClarification = (event: FormEvent, id: UUID, requestId: UUID, snapshot: boolean) => {
    event.preventDefault();
    const explanation = snapshot ? 'I confirm the displayed extraction.' : (drafts[id] ?? '').trim();
    if (!explanation || explanation.length > 4000 || needsRefresh) return;
    void run(`clarify-${id}`, async () => {
      try {
        await taskApi.clarify(assignmentId, id, {
          worker_id: workerId, message: explanation,
          ...(snapshot ? { confirmed_validation_id: requestId } : { requested_validation_id: requestId }),
        });
        setDrafts((previous) => ({ ...previous, [id]: '' }));
        setClarifying(null);
        setConfirmSnapshot(false);
        setMessage({ text: 'Clarification recorded. Evidence approval still depends on validation and review.', error: false });
        try { await refresh(id); }
        catch (error) {
          setNeedsRefresh(true);
          setMessage({ text: `Clarification recorded. Refresh failed: ${describeError(error)}`, error: true });
        }
      } catch (error) {
        const conflict = error instanceof ApiError && error.status === 409;
        const rejected = error instanceof ApiError && [400, 404, 409, 413, 422].includes(error.status);
        setMessage({ text: rejected ? describeError(error)
          : `${error instanceof ApiError && error.status === 503 ? 'Service unavailable. ' : ''}Clarification could not be confirmed. Refresh before trying again. ${describeError(error)}`, error: true });
        if (conflict) {
          try { await refresh(id); } catch { setNeedsRefresh(true); }
        } else if (!rejected) setNeedsRefresh(true);
      }
    });
  };

  const retryRefresh = () => void run('refresh', async () => {
    try {
      await refresh();
      setMessage(null);
    } catch (error) {
      setListError(describeError(error));
    }
  });
  const busy = !!operation || disabled;
  const fileError = file && (file.size > maxBytes ? 'The file exceeds the 20 MiB limit.'
    : !mimeTypes[type].includes(file.type) ? 'This file type is not accepted for the selected evidence type.' : null);

  return (
    <section className="card space-y-4 p-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">Evidence</h3>
        <button type="button" className="btn-secondary" disabled={!!operation || disabled}
          onClick={retryRefresh}>{operation === 'refresh' ? 'Refreshing…' : 'Refresh'}</button>
      </div>
      {message && <p role={message.error ? 'alert' : 'status'} className={`text-[13px] ${message.error ? 'text-amber-800' : 'text-muted'}`}>{message.text}</p>}
      {reportError && <div className="space-y-2" role="alert">
        <p className="text-[13px] text-amber-800">Evidence is up to date, but the task report could not be refreshed.</p>
        <button type="button" className="btn-secondary" disabled={!!operation || disabled}
          onClick={() => void run('refresh-report', async () => { await syncReport(); })}>
          {operation === 'refresh-report' ? 'Refreshing…' : 'Refresh task report'}
        </button>
      </div>}
      {operation && /^(process|retry|recover)-/.test(operation) &&
        <p role="status" className="text-muted">Processing your evidence...</p>}
      {(needsRefresh || listError) && (
        <div className="space-y-2">
          {listError && <p className="text-[13px] text-amber-800" role="alert">{listError}</p>}
          <button type="button" className="btn-secondary" disabled={busy} onClick={retryRefresh}>Refresh evidence</button>
        </div>
      )}
      {editable && (
        <form className="space-y-3 border-y border-line py-3" onSubmit={upload}>
          {replacesId && <div className="space-y-1 text-[13px]">
            <p>Uploading a replacement for {records?.find((r) => r.id === replacesId)?.original_filename ?? 'selected evidence'}.</p>
            <p className="text-muted">The original remains current until the replacement passes validation.</p>
            <button type="button" className="btn-secondary" disabled={busy}
              onClick={() => { setReplacesId(null); setFile(null); if (input.current) input.current.value = ''; }}>
              Cancel replacement
            </button>
          </div>}
          <label className="block text-[13px] font-medium">Evidence type
            <select className="field mt-1" value={type} disabled={busy}
              onChange={(e) => {
                setType(e.target.value as EvidenceType);
                setFile(null);
                if (input.current) input.current.value = '';
              }}>
              <option value="image">Image</option>
              <option value="audio">Audio</option>
              <option value="document">Document</option>
            </select>
          </label>
          <label className="block text-[13px] font-medium">Checklist item (required)
            <select className="field mt-1" value={itemId} disabled={busy || !!replacesId}
              onChange={(e) => setItemId(e.target.value)}>
              <option value="">Select an item</option>
              {[...checklist].sort((a, b) => a.position - b.position).map((item) =>
                <option key={item.item_id} value={item.item_id}>{item.title}</option>)}
            </select>
          </label>
          <label className="block text-[13px] font-medium">Choose file
            <input ref={input} type="file" accept={mimeTypes[type].join(',')} disabled={busy}
              className="field mt-1" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <p className="text-xs text-muted">Up to 20 MiB. {mimeTypes[type].join(', ')}</p>
          {file && <p className="break-all text-[13px]">Selected: {file.name}</p>}
          {fileError && <p className="text-[13px] text-amber-800" role="alert">{fileError}</p>}
          <button type="submit" className="btn-primary" disabled={busy || !file || !!fileError || needsRefresh || !itemId}>
            {operation === 'upload' ? 'Uploading…' : 'Upload evidence'}
          </button>
        </form>
      )}
      {records === null && !listError ? <p role="status" className="text-[13px] text-muted">Loading evidence…</p>
        : records?.length === 0 ? <p className="text-[13px] text-muted">No evidence uploaded for this task.</p> : null}
      <ul className="space-y-2">
        {records?.map((record) => {
          const report = reports.find((r) => r.evidence_id === record.id);
          const item = checklist.find((i) => i.item_id === record.checklist_item_id);
          const canConfirmSnapshot = !!report && report.requires_worker_confirmation && !report.requires_supervisor_review &&
            report.validation_status === 'needs_clarification' && report.issues.length > 0 &&
            report.issues.every((issue) => issue.field === 'confidence' && issue.issue === 'Evidence confidence score is unavailable.') &&
            record.confidence == null && record.processing_status === 'processed' && !!record.extracted_information;
          const needsClarification = !!report && (report.requires_worker_confirmation || report.validation_status === 'needs_clarification');
          const pendingSnapshot = record.lifecycle_status === 'replacement_pending' && canConfirmSnapshot &&
            reports.some((r) => r.evidence_id === record.replaces_evidence_id && r.is_active);
          return (
            <li key={record.id} className="space-y-1.5 rounded-lg border border-line p-3 text-[13px]">
              <p className="break-all font-medium">{record.original_filename}</p>
              <EvidenceLifecycle record={record} records={records} isActive={report?.is_active} />
              <p className="text-muted">Type: {record.evidence_type} · {item?.title ??
                (record.checklist_item_id ? 'Checklist item unavailable' : 'No checklist item')}</p>
              <EvidenceProcessingStatus record={record} eligibility={eligibility[record.id]}
                busy={busy || needsRefresh} editable={editable}
                onAction={() => { const action = eligibility[record.id]?.action; if (action) act(record.id, action); }} />
              {report && <p>Validation: {validationLabels[report.validation_status] ?? report.validation_status}</p>}
              {report?.requires_worker_confirmation && <p className="text-amber-800">Worker confirmation required</p>}
              {report?.requires_supervisor_review && <p className="text-amber-800">Supervisor review required</p>}
              <p className="text-xs text-muted">Extraction confidence: {record.confidence == null ? 'Unknown' : record.confidence}</p>
              {report?.issues.map((issue, index) => typeof issue.issue === 'string'
                ? <p key={index} className="text-amber-800">{issue.issue}</p> : null)}
              {report?.clarifications.map((entry) => <p key={entry.id} className="break-words text-muted">
                Clarification recorded: {entry.message}
              </p>)}
              {editable && (report?.is_active || pendingSnapshot) && !report?.requires_supervisor_review && report?.latest_validation_id && needsClarification && (clarifying === record.id ? (
                <div className="space-y-2 border-t border-line pt-2">
                <p className="text-muted">Request {report.latest_validation_id}</p>
                {report.issues.map((issue, index) => typeof issue.suggested_question === 'string' && issue.suggested_question
                  ? <p key={index} className="font-medium">{issue.suggested_question}</p> : null)}
                {report.is_active && <form className="space-y-2" onSubmit={(event) => submitClarification(event, record.id, report.latest_validation_id!, false)}>
                  <label className="block font-medium">Your explanation
                    <textarea className="field mt-1" required maxLength={4000} value={drafts[record.id] ?? ''}
                      disabled={busy} onChange={(event) => setDrafts((previous) => ({ ...previous, [record.id]: event.target.value }))} />
                  </label>
                  <p className="text-xs text-muted">A clarification does not approve evidence or clear supervisor review.</p>
                  <div className="flex flex-wrap gap-2">
                    <button type="submit" className="btn-primary" disabled={busy || needsRefresh || !(drafts[record.id] ?? '').trim()}>
                      {operation === `clarify-${record.id}` ? 'Sending…' : 'Submit clarification'}
                    </button>
                    <button type="button" className="btn-secondary" disabled={busy}
                      onClick={() => { setClarifying(null); setConfirmSnapshot(false); }}>Cancel</button>
                  </div>
                </form>}
                {canConfirmSnapshot && <form className="space-y-2"
                  onSubmit={(event) => submitClarification(event, record.id, report.latest_validation_id!, true)}>
                  <p className="text-muted">Extracted information</p>
                  <pre className="max-h-48 overflow-auto whitespace-pre-wrap break-words text-xs">{JSON.stringify(record.extracted_information, null, 2)}</pre>
                  <label className="flex items-start gap-2">
                    <input type="checkbox" checked={confirmSnapshot} disabled={busy}
                      onChange={(event) => setConfirmSnapshot(event.target.checked)} />
                    I have checked and confirm this extracted information.
                  </label>
                  <button type="submit" className="btn-primary" disabled={busy || needsRefresh || !confirmSnapshot}>Confirm extraction</button>
                </form>}
                </div>
              ) : <button type="button" className="btn-secondary" disabled={busy || needsRefresh}
                onClick={() => { setClarifying(record.id); setConfirmSnapshot(false); setMessage(null); }}>{pendingSnapshot ? 'Review extraction' : 'Add clarification'}</button>)}
              {editable && <div className="flex flex-wrap gap-2">
                {record.lifecycle_status === 'current' && report?.is_active && record.checklist_item_id && <button type="button"
                  className="btn-secondary" disabled={busy || needsRefresh}
                  onClick={() => {
                    setReplacesId(record.id); setItemId(record.checklist_item_id!); setType(record.evidence_type);
                    setFile(null);
                    if (input.current) {
                      input.current.value = '';
                      // Apply the new type before opening the picker, ahead of the React render.
                      input.current.accept = mimeTypes[record.evidence_type].join(',');
                    }
                    input.current?.click();
                    setMessage({ text: 'Choose the replacement file in the upload form above.', error: false });
                  }}>Upload replacement</button>}
                {record.lifecycle_status !== 'superseded' && record.processing_status === 'processed' && <button type="button" className="btn-secondary"
                  disabled={busy || needsRefresh} onClick={() => act(record.id, 'validate')}>
                  {operation === `validate-${record.id}` ? 'Validating…' : 'Request validation'}
                </button>}
              </div>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
