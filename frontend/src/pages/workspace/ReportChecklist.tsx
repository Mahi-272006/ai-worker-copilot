import { Check } from 'lucide-react';
import type { ChecklistReport, ProgressUpdate, UUID } from '../../backendTypes';

export default function ReportChecklist({ items, nextItemId, editable, savingItemId, busy, onUpdate }: {
  items: ChecklistReport[];
  nextItemId: UUID | null;
  editable: boolean;
  savingItemId: UUID | null;
  busy: boolean;
  onUpdate: (itemId: UUID, status: ProgressUpdate['status']) => void;
}) {
  if (!items.length) return <p className="text-[13px] text-muted">No checklist items are available.</p>;

  return (
    <ol className="space-y-2">
      {[...items].sort((a, b) => a.position - b.position).map((item) => {
        const isNext = item.item_id === nextItemId;
        const status = item.status === 'complete' ? 'Complete'
          : item.status === 'attention' ? 'Needs attention' : 'Pending';
        return (
          <li key={item.item_id}
            className={`rounded-lg border p-3 ${isNext ? 'border-brand-500/40 bg-brand-50' : 'border-line'}`}>
            <div className="flex items-start gap-2.5">
              <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs font-semibold
                ${item.status === 'complete' ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-muted'}`}
                aria-hidden="true">
                {item.status === 'complete' ? <Check size={14} /> : item.position + 1}
              </span>
              <div className="min-w-0">
                <p className="font-medium">{item.title}</p>
                <p className="text-xs text-muted">{status}{isNext ? ' · Current next item' : ''}</p>
                {item.instructions && <p className="mt-1 text-[13px] text-muted">{item.instructions}</p>}
                {item.requires_evidence && <p className="mt-1 text-xs font-medium">Evidence required</p>}
                {editable && isNext && item.status !== 'complete' && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button type="button" className="btn-primary" disabled={busy}
                      onClick={() => onUpdate(item.item_id, 'complete')}>
                      Mark complete
                    </button>
                    {item.status !== 'attention' && (
                      <button type="button" className="btn-secondary" disabled={busy}
                        onClick={() => onUpdate(item.item_id, 'attention')}>Needs attention</button>
                    )}
                  </div>
                )}
                {savingItemId === item.item_id && <p className="mt-2 text-xs text-muted" role="status">Saving and refreshing…</p>}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
