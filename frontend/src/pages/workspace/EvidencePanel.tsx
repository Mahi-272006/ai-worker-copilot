import { useState } from 'react';
import { AlertTriangle, FileText, Image, Loader2, Lock, Send, ShieldCheck, Trash2, Upload } from 'lucide-react';
import type { Evidence, Task } from '../../types';
import { api } from '../../services/api';
import { useStore } from '../../state/store';
import { EvidenceBadge, Modal } from '../../components/ui';
import { EvidenceDetail } from './EvidenceDetail';

interface Props { task: Task; locked: boolean; busy: string | null; onUpload: (requirementId: string) => void }

export default function EvidencePanel({ task, locked, busy, onUpload }: Props) {
  const { run, go, online, data } = useStore();
  const [view, setView] = useState<Evidence | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [sending, setSending] = useState(false);
  const { evaluation } = task;
  const verified = task.requirements.filter((r) => evaluation.requirements[r.id] === 'verified').length;
  const submission = data!.submissions.find((s) => s.taskId === task.id);

  const submit = async () => {
    setSending(true);
    const ok = await run(() => api.submitTask(task.id), 'Task submitted for review');
    setSending(false);
    setConfirm(false);
    if (ok) go('submissions');
  };

  return (
    <>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="flex items-center justify-between border-b border-line px-3.5 py-3">
          <h2 className="font-semibold">Evidence</h2>
          <span className="text-xs tabular-nums text-muted">{verified}/{task.requirements.length} verified</span>
        </div>
        {evaluation.issues.length > 0 && (
          <div className="space-y-2 p-3 pb-0">
            {evaluation.issues.map((i) => (
              <div key={i.id} role="alert" className={`flex gap-2 rounded-lg border p-2.5 text-xs ${i.severity === 'error' ? 'border-red-200 bg-red-50 text-red-800' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
                <AlertTriangle size={14} className="mt-0.5 shrink-0" /><span><strong className="block font-semibold">{i.title}</strong>{i.detail}</span>
              </div>
            ))}
          </div>
        )}
        <ul className="space-y-2 p-3">
          {task.requirements.map((r) => {
            const e = [...task.evidence].reverse().find((x) => x.requirementId === r.id);
            const state = busy === r.id ? 'processing' : evaluation.requirements[r.id];
            const Icon = r.kind === 'photo' ? Image : FileText;
            return (
              <li key={r.id} className="rounded-xl border border-line p-2.5">
                <div className="flex items-start justify-between gap-2"><p className="text-[13px] font-medium">{r.label}</p><EvidenceBadge s={state} /></div>
                {state === 'processing' && <p className="mt-2 flex items-center gap-1.5 text-xs text-muted"><Loader2 size={12} className="animate-spin" />Reading and validating…</p>}
                {e && state !== 'processing' && (
                  <>
                    <div className="mt-2 flex items-center gap-2 rounded-lg bg-canvas p-1.5">
                      <button className="flex min-w-0 flex-1 items-center gap-2 text-left" onClick={() => setView(e)}>
                        {e.previewUrl ? <img src={e.previewUrl} alt="" className="h-9 w-9 rounded-md object-cover" /> : <span className="grid h-9 w-9 shrink-0 place-items-center rounded-md border border-line bg-white text-muted"><Icon size={15} /></span>}
                        <span className="min-w-0"><span className="block truncate text-xs font-medium">{e.fileName}</span><span className="text-[11px] text-brand-700">View details{e.isSample ? ' · demo sample' : ''}</span></span>
                      </button>
                      {!locked && <button aria-label={`Remove ${e.fileName}`} className="rounded-md p-1.5 text-muted hover:bg-white hover:text-red-600" onClick={() => run(() => api.removeEvidence(task.id, e.id), 'Evidence removed')}><Trash2 size={14} /></button>}
                    </div>
                    {e.confidence !== null && (
                      <div className="mt-2 flex items-center gap-2 text-[11px] text-muted">Confidence
                        <span className="h-1 flex-1 overflow-hidden rounded-full bg-slate-100"><span className={`block h-full ${e.confidence >= 0.8 ? 'bg-emerald-500' : 'bg-amber-500'}`} style={{ width: `${e.confidence * 100}%` }} /></span>
                        <span className="tabular-nums">{Math.round(e.confidence * 100)}%</span>
                      </div>
                    )}
                    {e.fields.length > 0 && <dl className="mt-2 space-y-0.5 text-xs">{e.fields.map((f) => <div key={f.label} className="flex justify-between gap-2"><dt className="text-muted">{f.label}</dt><dd className="text-right font-medium">{f.value}</dd></div>)}</dl>}
                    {e.note && <p className="mt-2 text-xs text-amber-800">{e.note}</p>}
                  </>
                )}
                {!locked && state !== 'verified' && state !== 'processing' && <button className="btn-secondary mt-2 w-full !py-1.5 !text-xs" onClick={() => onUpload(r.id)}><Upload size={12} />{e ? 'Upload again' : 'Upload'}</button>}
              </li>
            );
          })}
        </ul>
      </div>
      <div className="shrink-0 border-t border-line p-3">
        {locked ? (
          <button className="btn-secondary w-full !py-2.5" onClick={() => go(submission ? `submissions-${submission.id}` : 'submissions')}><ShieldCheck size={15} />View submission</button>
        ) : (
          <>
            <button className="btn-primary w-full !py-2.5" disabled={!evaluation.canSubmit || !online || busy !== null} aria-describedby="submit-hint" onClick={() => setConfirm(true)}>
              {evaluation.canSubmit ? <Send size={15} /> : <Lock size={15} />}Submit Task
            </button>
            <p id="submit-hint" className="mt-1.5 text-center text-[11px] text-muted">{evaluation.canSubmit ? 'All checks passed. A supervisor will review it.' : `${evaluation.blockers.length} requirement${evaluation.blockers.length > 1 ? 's' : ''} still to verify`}</p>
          </>
        )}
      </div>
      {view && <Modal title={view.fileName} onClose={() => setView(null)}><EvidenceDetail e={view} /></Modal>}
      {confirm && (
        <Modal title="Submit this task?" onClose={() => setConfirm(false)}>
          <p className="text-[13px] text-muted">{task.requirements.length} verified items will be sent for review. You cannot edit them after submitting.</p>
          <div className="mt-4 flex justify-end gap-2"><button className="btn-secondary" onClick={() => setConfirm(false)}>Keep editing</button><button className="btn-primary" disabled={sending} onClick={submit}>{sending && <Loader2 size={14} className="animate-spin" />}Submit Task</button></div>
        </Modal>
      )}
    </>
  );
}
