import { ArrowRight } from 'lucide-react';
import type { TaskReport } from '../backendTypes';
import { Empty, StatusBadge } from '../components/ui';
import { useStore } from '../state/store';
import { useLiveTasks } from '../state/liveTasks';

export function TaskRow({ task, onOpen }: { task: TaskReport; onOpen: () => void }) {
  return (
    <button type="button" onClick={onOpen}
      className="card flex w-full items-center gap-4 p-4 text-left hover:border-brand-500/40">
      <span className="min-w-0 flex-1 space-y-2">
        <span className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{task.title}</span>
          <StatusBadge s={task.status} />
        </span>
        <span className="block text-[13px] text-muted">
          {task.total_items === 0 ? 'No checklist items' : `${task.completed_items} of ${task.total_items} checklist items complete`}
        </span>
        {task.total_items > 0 && (
          <span className="block h-1.5 max-w-sm overflow-hidden rounded-full bg-slate-100"
            role="progressbar" aria-label="Checklist progress" aria-valuemin={0}
            aria-valuemax={task.total_items} aria-valuenow={task.completed_items}>
            <span className="block h-full rounded-full bg-brand-500"
              style={{ width: `${task.completed_items / task.total_items * 100}%` }} />
          </span>
        )}
      </span>
      <ArrowRight size={17} className="shrink-0 text-muted" aria-hidden="true" />
    </button>
  );
}

export default function TasksPage({ purpose = 'tasks' }: { purpose?: 'tasks' | 'assistant' }) {
  const { go } = useStore();
  const live = useLiveTasks();

  return (
    <section className="mx-auto max-w-3xl space-y-4 p-3 sm:p-5">
      <h2 className="text-xl font-semibold tracking-tight">{purpose === 'assistant' ? 'AI Assistant' : 'My Tasks'}</h2>
      {purpose === 'assistant' && <p className="text-[13px] text-muted">Choose an assigned task to open its assistant.</p>}
      {live.status === 'unavailable' ? (
        <Empty title="Worker identity unavailable"
          hint="A valid worker UUID is needed to load assigned tasks." />
      ) : live.status === 'loading' ? (
        <div className="card p-4 text-[13px] text-muted" role="status" aria-busy="true">Loading assigned tasks…</div>
      ) : live.status === 'error' ? (
        <div className="card space-y-2 p-4" role="alert">
          <p className="font-medium">Could not load your tasks</p>
          <p className="text-[13px] text-muted">{live.error}</p>
          <button type="button" className="btn-secondary" onClick={() => void live.refreshTasks()}>Try again</button>
        </div>
      ) : live.tasks.length === 0 ? (
        <Empty title="No tasks assigned" hint="Your assigned tasks will appear here." />
      ) : (
        <div className="space-y-2.5">
          {live.tasks.map((task) => (
            <TaskRow key={task.assignment_id} task={task}
              onOpen={() => go(`task-${task.assignment_id}`)} />
          ))}
        </div>
      )}
    </section>
  );
}
