import { useState } from 'react';
import { Upload } from 'lucide-react';
import type { Task } from '../../types';
import type { UploadSource } from '../../services/api';
import { EvidenceBadge, Modal } from '../../components/ui';
import type { UploadRequest } from './Workspace';

export default function UploadModal({ task, request, onClose, onSend }: { task: Task; request: UploadRequest; onClose: () => void; onSend: (requirementId: string, source: UploadSource) => void }) {
  const open = task.requirements.filter((r) => task.evaluation.requirements[r.id] !== 'verified');
  const first = request.requirementId ?? (open.find((r) => r.kind === request.prefer) ?? open[0] ?? task.requirements[0]).id;
  const [id, setId] = useState(first);
  const req = task.requirements.find((r) => r.id === id)!;
  const [file, setFile] = useState<File | null>(null);
  const invalid = file && (file.size > 10 * 1024 * 1024 ? 'File is larger than 10 MB.' : req.kind === 'photo' && !file.type.startsWith('image/') ? 'This step needs a photo.' : !file.type.startsWith('image/') && file.type !== 'application/pdf' ? 'Choose a photo or PDF.' : null);
  return (
    <Modal title="Add evidence" onClose={onClose}>
      <label className="text-xs font-medium" htmlFor="req">What is this for?</label>
      <select id="req" className="field mt-1" value={id} onChange={(e) => { setId(e.target.value); setFile(null); }}>
        {task.requirements.map((r) => <option key={r.id} value={r.id}>{r.label}</option>)}
      </select>
      <label className="mt-3 flex cursor-pointer flex-col items-center gap-1 rounded-xl border border-dashed border-slate-300 p-5 text-center hover:border-brand-500 focus-within:ring-2 focus-within:ring-brand-500">
        <Upload size={20} className="text-brand-600" />
        <span className="text-[13px] font-medium">{file ? file.name : req.kind === 'photo' ? 'Take or choose a photo' : 'Choose a PDF or photo'}</span>
        <span className="text-xs text-muted">Up to 10 MB</span>
        <input key={id} id="file" type="file" className="sr-only" accept={req.kind === 'photo' ? 'image/*' : 'application/pdf,image/*'} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </label>
      {invalid && <p className="mt-2 text-xs font-medium text-red-600" role="alert">{invalid}</p>}
      <button className="btn-primary mt-3 w-full" disabled={!file || !!invalid} onClick={() => onSend(id, { file: file! })}>Upload file</button>
      <div className="mt-4 border-t border-line pt-3">
        <p className="text-xs font-medium">Demo samples</p>
        <p className="text-[11px] text-muted">Scripted results to try each validation outcome. Your own files stay “Needs Review” until a real backend checks them.</p>
        <div className="mt-2 space-y-1.5">
          {req.samples.map((s) => <button key={s.id} className="btn-secondary w-full !justify-between" onClick={() => onSend(id, { sampleId: s.id })}>{s.label}<EvidenceBadge s={s.status} /></button>)}
        </div>
      </div>
    </Modal>
  );
}
