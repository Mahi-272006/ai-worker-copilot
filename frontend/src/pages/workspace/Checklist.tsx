import { useState } from 'react';
import { AlertTriangle, Check, ChevronDown, MapPin, Upload } from 'lucide-react';
import type { Task } from '../../types';
import { PriorityBadge, Progress, StatusBadge } from '../../components/ui';
import { dueLabel } from '../../components/format';

export default function Checklist({ task, locked, onUpload }: { task: Task; locked: boolean; onUpload: (requirementId: string) => void }) {
  const active = task.steps.find((s) => task.evaluation.steps[s.id] !== 'complete')?.id;
  const [toggled, setToggled] = useState<Record<string, boolean>>({});
  const done = task.steps.filter((s) => task.evaluation.steps[s.id] === 'complete').length;
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="border-b border-line p-3.5">
        <div className="flex flex-wrap gap-1.5"><StatusBadge s={task.status} /><PriorityBadge p={task.priority} /></div>
        <h2 className="mt-2 font-semibold">{task.title}</h2>
        <p className="mt-1 text-[13px] text-muted">{task.description}</p>
        <p className="mt-2 flex items-center gap-1 text-xs text-muted"><MapPin size={12} />{task.location}</p>
        <p className="text-xs text-muted">{task.id} · {dueLabel(task.dueAt).text}</p>
        <div className="mt-3"><p className="mb-1 text-xs font-medium">{done} of {task.steps.length} steps verified</p><Progress value={task.evaluation.progress} /></div>
      </div>
      <ol className="p-2">
        {task.steps.map((s, i) => {
          const state = task.evaluation.steps[s.id];
          const open = toggled[s.id] ?? s.id === active;
          return (
            <li key={s.id} className={`rounded-lg ${s.id === active ? 'bg-brand-50 ring-1 ring-brand-500/30' : ''}`}>
              <button className="flex w-full items-start gap-2.5 p-2.5 text-left" aria-expanded={open} onClick={() => setToggled({ ...toggled, [s.id]: !open })}>
                <span className={`grid h-5 w-5 shrink-0 place-items-center rounded-full text-[11px] font-semibold ${state === 'complete' ? 'bg-emerald-600 text-white' : state === 'attention' ? 'bg-amber-100 text-amber-800' : s.id === active ? 'bg-brand-600 text-white' : 'border border-slate-300 text-muted'}`}>
                  {state === 'complete' ? <Check size={12} /> : state === 'attention' ? <AlertTriangle size={11} /> : i + 1}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block text-[13px] font-medium">{s.title}</span>
                  <span className={`text-[11px] ${state === 'complete' ? 'text-emerald-700' : state === 'attention' ? 'text-amber-800' : 'text-muted'}`}>{state === 'complete' ? 'Completed' : state === 'attention' ? 'Needs attention' : s.id === active ? 'Current step' : 'Pending'}</span>
                </span>
                <ChevronDown size={14} className={`mt-1 shrink-0 text-muted transition ${open ? 'rotate-180' : ''}`} />
              </button>
              {open && (
                <div className="pb-3 pl-10 pr-3">
                  <ul className="list-disc space-y-1 pl-3.5 text-xs text-muted">{s.instructions.map((x) => <li key={x}>{x}</li>)}</ul>
                  {!locked && state !== 'complete' && <button className="btn-secondary mt-2 !py-1 !text-xs" onClick={() => onUpload(s.requirementId)}><Upload size={12} />Add evidence</button>}
                </div>
              )}
            </li>
          );
        })}
      </ol>
      <p className="px-4 pb-4 text-[11px] text-muted">Steps are ticked only after evidence passes validation.</p>
    </div>
  );
}
