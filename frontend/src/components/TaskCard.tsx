import { ArrowRight, Calendar, MapPin } from 'lucide-react';
import type { Task } from '../types';
import { useStore } from '../state/store';
import { api } from '../services/api';
import { date, dueLabel } from './format';
import { PriorityBadge, Progress, StatusBadge } from './ui';

export function useOpenTask() {
  const { go, run } = useStore();
  return async (task: Task) => {
    if (task.status === 'pending' && !(await run(() => api.startTask(task.id), `Started ${task.id}`))) return;
    go(`task-${task.id}`);
  };
}

export const actionLabel = (t: Task) => (t.status === 'pending' ? 'Start Task' : t.status === 'in_progress' ? 'Continue Task' : 'View Task');

export function TaskCard({ task, layout = 'grid' }: { task: Task; layout?: 'grid' | 'list' }) {
  const open = useOpenTask();
  const { go } = useStore();
  const due = dueLabel(task.dueAt);
  const closed = task.status === 'completed' || task.status === 'submitted';
  const list = layout === 'list';
  return (
    <article className={`card flex gap-3 p-3.5 transition hover:border-brand-500/40 ${list ? 'flex-col lg:flex-row lg:items-center' : 'flex-col'}`}>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-medium tabular-nums text-muted">{task.id}</span>
          <StatusBadge s={task.status} /><PriorityBadge p={task.priority} />
        </div>
        <h3 className="mt-1.5 font-semibold"><button className="text-left hover:text-brand-600" onClick={() => go(`task-${task.id}`)}>{task.title}</button></h3>
        <p className="mt-0.5 text-[13px] text-muted">{task.description}</p>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          <span className={`flex items-center gap-1 ${due.urgent && !closed ? 'font-medium text-red-600' : ''}`}><Calendar size={12} />{closed ? `Due ${date(task.dueAt)}` : due.text}</span>
          <span className="flex items-center gap-1"><MapPin size={12} />{task.location}</span>
          <span>Assigned {date(task.assignedAt)}</span>
        </div>
      </div>
      <div className={list ? 'lg:w-44' : 'mt-auto'}><Progress value={task.evaluation.progress} /></div>
      <button className={`${closed ? 'btn-secondary' : 'btn-primary'} ${list ? 'lg:w-36' : 'w-full'}`} onClick={() => open(task)}>{actionLabel(task)}<ArrowRight size={14} /></button>
    </article>
  );
}
