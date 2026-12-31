import { useState } from 'react';
import { CheckCircle2, ChevronRight, Copy, FileText, Loader2, XCircle } from 'lucide-react';
import { useStore } from '../state/store';
import { Empty, Modal, ReviewBadge, Tabs } from '../components/ui';
import { stamp } from '../components/format';
import { EvidenceDetail } from './workspace/EvidenceDetail';
import type { Submission } from '../types';

type Tab = 'evidence' | 'validation' | 'dossier';

const dossierText = (s: Submission, worker: string) => [
  `INSPECTION DOSSIER ${s.id}`, `Task: ${s.taskTitle} (${s.taskId})`, `Worker: ${worker}`, `Submitted: ${stamp(s.submittedAt)}`, `Review status: ${s.review}`, '',
  'Evidence', ...s.evidence.map((e) => `- ${e.fileName}: ${e.fields.map((f) => `${f.label} = ${f.value}`).join('; ') || 'no extracted values'}`), '',
  'Validation', ...s.checks.map((c) => `- ${c.label}: ${c.result}`),
].join('\n');

function Detail({ s, onClose }: { s: Submission; onClose: () => void }) {
  const { data, go, toast } = useStore();
  const [tab, setTab] = useState<Tab>('evidence');
  const text = dossierText(s, data!.worker.name);
  const task = data!.tasks.find((t) => t.id === s.taskId);
  const copy = () => navigator.clipboard?.writeText(text).then(() => toast('Dossier copied'), () => toast('Copy was blocked. Select the text instead.', 'error'));
  return (
    <Modal title={`${s.id} · ${s.taskTitle}`} onClose={onClose} wide>
      <div className="mb-3 flex flex-wrap items-center gap-2"><ReviewBadge r={s.review} /><span className="text-xs text-muted">{s.taskId} · {stamp(s.submittedAt)}</span></div>
      {s.feedback && <p className="mb-3 rounded-lg bg-canvas p-2.5 text-[13px]"><strong>Admin feedback: </strong>{s.feedback}</p>}
      {s.corrections.length > 0 && (
        <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-[13px] text-amber-900">
          <strong>Correction requested</strong><ul className="list-disc pl-4">{s.corrections.map((c) => <li key={c}>{c}</li>)}</ul>
          {task?.status === 'in_progress' && <button className="btn-primary mt-2" onClick={() => go(`task-${s.taskId}`)}>Fix and resubmit</button>}
        </div>
      )}
      <Tabs value={tab} onChange={setTab} options={[{ id: 'evidence', label: 'Evidence', count: s.evidence.length }, { id: 'validation', label: 'Validation' }, { id: 'dossier', label: 'Dossier' }]} />
      <div className="mt-3">
        {tab === 'evidence' && (s.evidence.length ? <div className="space-y-4">{s.evidence.map((e) => <div key={e.id}><p className="mb-1 font-medium">{e.fileName}</p><EvidenceDetail e={e} /></div>)}</div> : <Empty title="No evidence" hint="Nothing was attached." />)}
        {tab === 'validation' && <ul className="space-y-2">{s.checks.map((c) => <li key={c.label} className="flex gap-2 text-[13px]">{c.result === 'Passed' ? <CheckCircle2 size={16} className="shrink-0 text-emerald-600" /> : <XCircle size={16} className="shrink-0 text-red-600" />}<span><span className="font-medium">{c.label}: {c.result}</span><span className="block text-xs text-muted">{c.detail}</span></span></li>)}</ul>}
        {tab === 'dossier' && (s.report === 'generating' ? <p className="flex items-center gap-2 py-6 text-[13px] text-muted"><Loader2 size={15} className="animate-spin" />Generating the dossier…</p>
          : <><button className="btn-secondary mb-2" onClick={copy}><Copy size={13} />Copy dossier</button><pre className="whitespace-pre-wrap rounded-lg border border-line bg-canvas p-3 font-sans text-xs leading-relaxed">{text}</pre></>)}
      </div>
    </Modal>
  );
}

export default function DemoSubmissions({ openId }: { openId?: string }) {
  const { data, go } = useStore();
  const [filter, setFilter] = useState('All');
  const list = data!.submissions.filter((s) => filter === 'All' || s.review === filter);
  const open = data!.submissions.find((s) => s.id === openId);
  return (
    <div className="mx-auto max-w-5xl space-y-3 p-3 sm:p-5">
      <Tabs value={filter} onChange={setFilter} options={['All', 'Under review', 'Approved', 'Correction requested'].map((x) => ({ id: x, label: x }))} />
      {list.length === 0 && <Empty title="No submissions here" hint="Submitted tasks with this review status will appear here." />}
      {list.map((s) => (
        <button key={s.id} className="card grid w-full gap-2 p-3.5 text-left hover:border-brand-500/40 md:grid-cols-[1fr_auto_auto_auto] md:items-center md:gap-5" onClick={() => go(`submissions-${s.id}`)}>
          <span className="min-w-0"><span className="block font-semibold">{s.taskTitle}</span><span className="text-xs text-muted">{s.taskId} · {s.id} · Submitted {stamp(s.submittedAt)}</span>
            {s.feedback && <span className="mt-1 block text-[13px] text-muted">Feedback: {s.feedback}</span>}
            {s.corrections.length > 0 && <span className="mt-1 block text-[13px] font-medium text-amber-800">{s.corrections.length} correction requested</span>}
          </span>
          <span><ReviewBadge r={s.review} /></span>
          <span className="flex items-center gap-1 text-xs text-muted">{s.report === 'ready' ? <><FileText size={13} />Report ready</> : <><Loader2 size={12} className="animate-spin" />Generating report</>}</span>
          <ChevronRight size={16} className="hidden text-muted md:block" />
        </button>
      ))}
      {open && <Detail s={open} onClose={() => go('submissions')} />}
    </div>
  );
}
