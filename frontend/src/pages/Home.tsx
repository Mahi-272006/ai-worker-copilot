import { useState } from 'react';
import { CheckCircle2, CircleDot, ClipboardList, Clock } from 'lucide-react';
import type { TaskStatus } from '../backendTypes';
import { Empty, Tabs } from '../components/ui';
import { useLiveTasks } from '../state/liveTasks';
import { useStore } from '../state/store';
import { TaskRow } from './Tasks';

type Filter = 'all' | TaskStatus;
const filters: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All' }, { id: 'pending', label: 'Pending' },
  { id: 'in_progress', label: 'In Progress' }, { id: 'submitted', label: 'Submitted' },
  { id: 'completed', label: 'Completed' },
];

export default function HomePage() {
  const live = useLiveTasks();
  const { go } = useStore();
  const [filter, setFilter] = useState<Filter>('all');
  const count = (f: Filter) => f === 'all' ? live.tasks.length : live.tasks.filter((t) => t.status === f).length;
  const shown = live.tasks.filter((t) => filter === 'all' || t.status === filter);
  const stats = [
    { label: 'Assigned Tasks', to: 'all' as Filter, icon: ClipboardList },
    { label: 'Pending Tasks', to: 'pending' as Filter, icon: Clock },
    { label: 'In Progress', to: 'in_progress' as Filter, icon: CircleDot },
    { label: 'Completed Tasks', to: 'completed' as Filter, icon: CheckCircle2 },
  ];
  return (
    <div className="mx-auto max-w-7xl space-y-4 p-3 sm:p-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div><h2 className="text-xl font-semibold tracking-tight">Home</h2><p className="text-[13px] text-muted">Your work overview.</p></div>
        <p className="text-[13px] text-muted">{new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</p>
      </div>
      {live.status === 'unavailable' ? <Empty title="Worker identity unavailable" hint="A valid worker UUID is needed to load your tasks." />
        : live.status === 'loading' ? <p className="card p-4 text-sm text-muted" role="status">Loading assigned tasks…</p>
          : live.status === 'error' ? <div className="card space-y-2 p-4" role="alert">
            <p className="font-medium">Could not load your tasks</p><p className="text-sm text-muted">{live.error}</p>
            <button type="button" className="btn-secondary" onClick={() => void live.refreshTasks()}>Try again</button>
          </div> : <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {stats.map(({ label, to, icon: Icon }) => <button key={label} type="button"
                className="card flex items-center justify-between p-3.5 text-left hover:border-brand-500/40" onClick={() => setFilter(to)}>
                <span><span className="block text-xs text-muted">{label}</span><span className="text-2xl font-semibold tabular-nums">{count(to)}</span></span>
                <Icon size={18} className="text-brand-500" />
              </button>)}
            </div>
            <section className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">My Tasks</h3>
                <Tabs value={filter} onChange={setFilter} options={filters.map((f) => ({ ...f, count: count(f.id) }))} />
              </div>
              {shown.length ? <div className="grid gap-3 md:grid-cols-2">{shown.map((task) =>
                <TaskRow key={task.assignment_id} task={task} onOpen={() => go(`task-${task.assignment_id}`)} />)}</div>
                : <Empty title={live.tasks.length ? 'Nothing here' : 'No tasks assigned'}
                  hint={live.tasks.length ? 'No tasks have this status right now.' : 'Your assigned tasks will appear here.'}
                  action={filter !== 'all' && live.tasks.length > 0 ? <button className="btn-secondary" onClick={() => setFilter('all')}>Show all tasks</button> : undefined} />}
            </section>
          </>}
    </div>
  );
}
