import { FileText, Image } from 'lucide-react';
import type { Evidence } from '../../types';
import { EvidenceBadge } from '../../components/ui';
import { stamp } from '../../components/format';

export function EvidenceDetail({ e }: { e: Evidence }) {
  const Icon = e.kind === 'photo' ? Image : FileText;
  return (
    <div className="space-y-3 text-[13px]">
      {e.previewUrl ? <img src={e.previewUrl} alt={e.fileName} className="max-h-72 w-full rounded-lg object-contain" />
        : <div className="grid h-32 place-items-center rounded-lg bg-canvas text-center text-xs text-muted"><span><Icon size={24} className="mx-auto mb-1" />{e.isSample ? 'Demo sample, no image attached' : 'Preview not available for this file type'}</span></div>}
      <div className="flex flex-wrap items-center gap-2"><EvidenceBadge s={e.status} /><span className="text-xs text-muted">Uploaded {stamp(e.uploadedAt)}</span></div>
      {e.conflict && <p className="text-red-700">{e.conflict}</p>}
      {e.note && <p className="text-amber-800">{e.note}</p>}
      {e.fields.length > 0 ? <dl className="divide-y divide-line">{e.fields.map((f) => <div key={f.label} className="flex justify-between gap-3 py-1.5"><dt className="text-muted">{f.label}</dt><dd className="font-medium">{f.value}</dd></div>)}</dl> : <p className="text-muted">No information was extracted.</p>}
    </div>
  );
}
