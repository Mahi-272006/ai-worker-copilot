import { useState } from 'react';
import { LayoutGrid, List, Search } from 'lucide-react';
import { useStore } from '../state/store';
import { TaskCard } from '../components/TaskCard';
import { Empty, Tabs } from '../components/ui';
import { filters, type Filter } from './Home';
import type { Task } from '../types';

const rank = { High: 0, Medium: 1, Low: 2 };
const sorts: Record<string, (a: Task, b: Task) => number> = {
  due: (a, b) => a.dueAt.localeCompare(b.dueAt), priority: (a, b) => rank[a.priority] - rank[b.priority], assigned: (a, b) => b.assignedAt.localeCompare(a.assignedAt),
};

export default function TasksPage() {
  const { data } = useStore();
  const [filter, setFilter] = useState<Filter>('all');
  const [q, setQ] = useState('');
  const [priority, setPriority] = useState('All');
  const [sort, setSort] = useState('due');
  const [view, setView] = useState<'list' | 'grid'>('list');
  const shown = data!.tasks
    .filter((t) => (filter === 'all' || t.status === filter) && (priority === 'All' || t.priority === priority) && `${t.id} ${t.title} ${t.location}`.toLowerCase().includes(q.toLowerCase()))
    .sort(sorts[sort]);
  return (
    <div className="mx-auto max-w-6xl space-y-3 p-3 sm:p-5">
      <div className="flex flex-wrap gap-2">
        <div className="relative min-w-[200px] flex-1"><Search size={14} className="absolute left-2.5 top-2.5 text-slate-400" /><input id="task-search" className="field !pl-8" placeholder="Search by name, ID or location" aria-label="Search tasks on this page" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <select id="priority" className="field !w-auto" aria-label="Priority" value={priority} onChange={(e) => setPriority(e.target.value)}>{['All', 'High', 'Medium', 'Low'].map((p) => <option key={p} value={p}>{p === 'All' ? 'All priorities' : `${p} priority`}</option>)}</select>
        <select id="sort" className="field !w-auto" aria-label="Sort by" value={sort} onChange={(e) => setSort(e.target.value)}><option value="due">Sort: deadline</option><option value="priority">Sort: priority</option><option value="assigned">Sort: newest</option></select>
        <div className="flex rounded-lg border border-line bg-white p-1">
          {([['list', List], ['grid', LayoutGrid]] as const).map(([v, Icon]) => (
            <button key={v} aria-label={`${v} view`} aria-pressed={view === v} onClick={() => setView(v)} className={`rounded-md px-2 ${view === v ? 'bg-brand-50 text-brand-700' : 'text-muted'}`}><Icon size={15} /></button>
          ))}
        </div>
      </div>
      <Tabs value={filter} onChange={setFilter} options={filters} />
      {shown.length ? (
        <div className={view === 'grid' ? 'grid gap-3 sm:grid-cols-2 xl:grid-cols-3' : 'space-y-2.5'}>{shown.map((t) => <TaskCard key={t.id} task={t} layout={view} />)}</div>
      ) : (
        <Empty title="No matching tasks" hint="Change the search or filters to see more." action={<button className="btn-secondary" onClick={() => { setQ(''); setPriority('All'); setFilter('all'); }}>Clear filters</button>} />
      )}
    </div>
  );
}
