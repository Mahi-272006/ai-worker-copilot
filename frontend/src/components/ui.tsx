import { useEffect, useRef, type ReactNode } from 'react';
import { AlertTriangle, CheckCircle2, CircleDashed, HelpCircle, Inbox, Loader2, X } from 'lucide-react';
import type { Priority, ReviewStatus, TaskStatus } from '../types';

const tones = {
  green: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  amber: 'bg-amber-50 text-amber-800 ring-amber-600/25',
  red: 'bg-red-50 text-red-700 ring-red-600/20',
  blue: 'bg-brand-50 text-brand-700 ring-brand-600/20',
  gray: 'bg-slate-100 text-slate-600 ring-slate-500/20',
};
export type Tone = keyof typeof tones;

export const Badge = ({ tone = 'gray', children }: { tone?: Tone; children: ReactNode }) => (
  <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset ${tones[tone]}`}>{children}</span>
);

export const PriorityBadge = ({ p }: { p: Priority }) => <Badge tone={p === 'High' ? 'red' : p === 'Medium' ? 'amber' : 'gray'}>{p} priority</Badge>;

const statusMap: Record<TaskStatus, [string, Tone]> = { pending: ['Pending', 'gray'], in_progress: ['In progress', 'blue'], submitted: ['Submitted', 'amber'], completed: ['Completed', 'green'] };
export const statusLabel = (s: TaskStatus) => statusMap[s][0];
export const StatusBadge = ({ s }: { s: TaskStatus }) => <Badge tone={statusMap[s][1]}>{statusMap[s][0]}</Badge>;

export const ReviewBadge = ({ r }: { r: ReviewStatus }) => <Badge tone={r === 'Approved' ? 'green' : r === 'Rejected' ? 'red' : r === 'Under review' ? 'blue' : 'amber'}>{r}</Badge>;

const evMap = {
  verified: ['Verified', 'green', CheckCircle2], needs_review: ['Needs Review', 'amber', AlertTriangle], unclear: ['Unclear', 'amber', HelpCircle],
  missing: ['Missing', 'gray', CircleDashed], processing: ['Checking', 'blue', Loader2],
} as const;
export function EvidenceBadge({ s }: { s: keyof typeof evMap }) {
  const [label, tone, Icon] = evMap[s];
  return <Badge tone={tone}><Icon size={11} className={s === 'processing' ? 'animate-spin' : ''} />{label}</Badge>;
}

export const Progress = ({ value, label = 'Progress' }: { value: number; label?: string }) => (
  <div className="flex items-center gap-2">
    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={100}>
      <div className={`h-full rounded-full transition-all duration-500 ${value === 100 ? 'bg-emerald-500' : 'bg-brand-500'}`} style={{ width: `${value}%` }} />
    </div>
    <span className="w-9 text-right text-xs tabular-nums text-muted">{value}%</span>
  </div>
);

export const Empty = ({ title, hint, action }: { title: string; hint: string; action?: ReactNode }) => (
  <div className="flex flex-col items-center gap-1 rounded-xl border border-dashed border-line bg-white px-6 py-10 text-center">
    <Inbox size={22} className="text-slate-400" />
    <p className="mt-1 font-medium">{title}</p>
    <p className="max-w-xs text-[13px] text-muted">{hint}</p>
    {action && <div className="mt-3">{action}</div>}
  </div>
);

export function Tabs<T extends string>({ value, options, onChange }: { value: T; options: { id: T; label: string; count?: number }[]; onChange: (v: T) => void }) {
  return (
    <div className="flex max-w-full gap-1 overflow-x-auto rounded-lg border border-line bg-white p-1" role="tablist">
      {options.map((o) => (
        <button key={o.id} role="tab" aria-selected={value === o.id} onClick={() => onChange(o.id)}
          className={`whitespace-nowrap rounded-md px-2.5 py-1 text-[13px] font-medium ${value === o.id ? 'bg-brand-50 text-brand-700' : 'text-muted hover:text-ink'}`}>
          {o.label}{o.count !== undefined && <span className="ml-1.5 text-xs tabular-nums opacity-60">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    ref.current?.focus();
    return () => previous?.focus();
  }, []);
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-ink/40 sm:items-center sm:p-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} onKeyDown={(e) => e.key === 'Escape' && onClose()}
        className={`flex max-h-[90%] w-full flex-col rounded-t-2xl bg-white shadow-pop sm:rounded-2xl ${wide ? 'sm:max-w-2xl' : 'sm:max-w-md'}`}>
        <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 className="font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted hover:bg-slate-100"><X size={18} /></button>
        </div>
        <div className="overflow-y-auto p-4">{children}</div>
      </div>
    </div>
  );
}
