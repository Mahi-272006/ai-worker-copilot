import { useState } from 'react';
import { Bell, CheckCircle2, CircleDot, ClipboardList, Clock } from 'lucide-react';
import { useStore } from '../state/store';
import { TaskCard } from '../components/TaskCard';
import { Empty, Tabs } from '../components/ui';
import { relative } from '../components/format';

export type Filter = 'all' | 'pending' | 'in_progress' | 'submitted' | 'completed';
export const filters: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All' }, { id: 'pending', label: 'Pending' }, { id: 'in_progress', label: 'In Progress' }, { id: 'submitted', label: 'Submitted' }, { id: 'completed', label: 'Completed' },
];

export default function HomePage() {
  const { data, go } = useStore();
  const [filter, setFilter] = useState<Filter>('all');
  const { tasks, notices, worker } = data!;
  const count = (f: Filter) => (f === 'all' ? tasks.length : tasks.filter((t) => t.status === f).length);
  const shown = tasks.filter((t) => filter === 'all' || t.status === filter);
  const h = new Date().getHours();
  const greeting = h >= 5 && h < 12 ? 'Good morning' : h >= 12 && h < 17 ? 'Good afternoon' : 'Good evening';
  const stats = [
    { label: 'Assigned Tasks', value: tasks.length, icon: ClipboardList, to: 'all' as Filter },
    { label: 'Pending Tasks', value: count('pending'), icon: Clock, to: 'pending' as Filter },
    { label: 'In Progress', value: count('in_progress'), icon: CircleDot, to: 'in_progress' as Filter },
    { label: 'Completed Tasks', value: count('completed'), icon: CheckCircle2, to: 'completed' as Filter },
  ];
  return (
    <div className="mx-auto max-w-7xl space-y-4 p-3 sm:p-5">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div><h2 className="text-xl font-semibold tracking-tight">{greeting}, {worker.name.split(' ')[0]}</h2><p className="text-[13px] text-muted">Here is your work overview for today.</p></div>
        <p className="text-[13px] text-muted">{new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</p>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((s) => (
          <button key={s.label} className="card flex items-center justify-between p-3.5 text-left hover:border-brand-500/40" onClick={() => setFilter(s.to)}>
            <span><span className="block text-xs text-muted">{s.label}</span><span className="text-2xl font-semibold tabular-nums">{s.value}</span></span>
            <s.icon size={18} className="text-brand-500" />
          </button>
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
        <section className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">My Tasks</h3><Tabs value={filter} onChange={setFilter} options={filters.map((f) => ({ ...f, count: count(f.id) }))} /></div>
          {shown.length ? <div className="grid gap-3 md:grid-cols-2">{shown.map((t) => <TaskCard key={t.id} task={t} />)}</div>
            : <Empty title="Nothing here" hint="No tasks have this status right now." action={<button className="btn-secondary" onClick={() => setFilter('all')}>Show all tasks</button>} />}
        </section>
        <section className="card h-fit p-3.5">
          <h3 className="mb-1 font-semibold">Recent Activity</h3>
          <ul className="divide-y divide-line">
            {notices.slice(0, 6).map((n) => (
              <li key={n.id}>
                <button className="flex w-full gap-2.5 py-2.5 text-left" onClick={() => go(n.submissionId ? `submissions-${n.submissionId}` : n.taskId ? `task-${n.taskId}` : 'notifications')}>
                  <Bell size={14} className={`mt-0.5 shrink-0 ${n.read ? 'text-slate-400' : 'text-brand-600'}`} />
                  <span className="min-w-0"><span className="block text-[13px] font-medium">{n.title}</span><span className="block text-xs text-muted">{n.body}</span><span className="text-[11px] text-slate-500">{relative(n.at)}</span></span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
