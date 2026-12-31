import { useState } from 'react';
import { ChevronRight } from 'lucide-react';
import type { TaskReport, TaskStatus, UUID } from '../backendTypes';
import { stamp } from '../components/format';
import { Empty, Modal, StatusBadge, Tabs } from '../components/ui';
import { useLiveTasks } from '../state/liveTasks';
import { useStore } from '../state/store';

type Filter = 'all' | Extract<TaskStatus, 'submitted' | 'completed'>;
const filters: { id: Filter; label: string }[] = [
  { id: 'all', label: 'All' }, { id: 'submitted', label: 'Submitted' }, { id: 'completed', label: 'Completed' },
];

function ReportDetail({ task, onClose }: { task: TaskReport; onClose: () => void }) {
  const { go } = useStore();
  return (
    <Modal title={task.title} onClose={onClose} wide>
      <div className="space-y-3 text-[13px]">
        <StatusBadge s={task.status} />
        <p>{task.description}</p>
        {task.submitted_at && <p>Submitted {stamp(task.submitted_at)}</p>}
        {task.completed_at && <p>Completed {stamp(task.completed_at)}</p>}
        <p>{task.completed_items} of {task.total_items} checklist items complete</p>
        {task.requires_supervisor_review && <p className="font-medium text-amber-800">Supervisor review required</p>}
        {task.blockers.length > 0 && <section><h3 className="font-semibold">Report issues</h3>
          <ul className="list-disc pl-5">{task.blockers.map((b, i) => <li key={`${b.code}-${i}`}>{b.message}</li>)}</ul>
        </section>}
        {task.checklist.length > 0 && <section><h3 className="font-semibold">Checklist</h3>
          <ul className="space-y-1">{task.checklist.map((item) => <li key={item.item_id}>{item.title} · {item.status}</li>)}</ul>
        </section>}
        <section><h3 className="font-semibold">Evidence</h3>
          {task.evidence.length ? <ul className="space-y-1">{task.evidence.map((e) => <li key={e.evidence_id}>
            {e.evidence_type} · {e.processing_status.replaceAll('_', ' ')} · {e.validation_status.replaceAll('_', ' ')}
            {e.requires_supervisor_review && ' · Supervisor review required'}
          </li>)}</ul> : <p className="text-muted">No evidence in this report.</p>}
        </section>
        <button type="button" className="btn-secondary" onClick={() => go(`task-${task.assignment_id}`)}>Open task workspace</button>
      </div>
    </Modal>
  );
}

export default function Submissions({ openId }: { openId?: UUID }) {
  const live = useLiveTasks();
  const { go } = useStore();
  const [filter, setFilter] = useState<Filter>('all');
  const submitted = live.tasks.filter((t) => t.status === 'submitted' || t.status === 'completed');
  const shown = submitted.filter((t) => filter === 'all' || t.status === filter);
  const open = submitted.find((t) => t.assignment_id === openId);
  return (
    <div className="mx-auto max-w-5xl space-y-3 p-3 sm:p-5">
      <h2 className="text-xl font-semibold tracking-tight">My Submissions</h2>
      {live.status === 'unavailable' ? <Empty title="Worker identity unavailable" hint="A valid worker UUID is needed to load submitted tasks." />
        : live.status === 'loading' ? <p className="card p-4 text-sm text-muted" role="status">Loading submitted tasks…</p>
          : live.status === 'error' ? <div className="card space-y-2 p-4" role="alert">
            <p>Could not load submitted tasks. {live.error}</p>
            <button type="button" className="btn-secondary" onClick={() => void live.refreshTasks()}>Try again</button>
          </div> : <>
            <Tabs value={filter} onChange={setFilter} options={filters} />
            {!shown.length && <Empty title="No submissions here" hint="Submitted and completed tasks will appear here." />}
            {shown.map((task) => <button key={task.assignment_id} type="button"
              className="card grid w-full gap-2 p-3.5 text-left hover:border-brand-500/40 md:grid-cols-[1fr_auto_auto] md:items-center"
              onClick={() => go(`submissions-${task.assignment_id}`)}>
              <span className="min-w-0"><span className="block font-semibold">{task.title}</span>
                {task.submitted_at && <span className="block text-xs text-muted">Submitted {stamp(task.submitted_at)}</span>}
                {task.completed_at && <span className="block text-xs text-muted">Completed {stamp(task.completed_at)}</span>}
                {task.requires_supervisor_review && <span className="block text-xs text-amber-800">Supervisor review required</span>}
              </span>
              <StatusBadge s={task.status} /><ChevronRight size={16} className="hidden text-muted md:block" />
            </button>)}
            {open && <ReportDetail task={open} onClose={() => go('submissions')} />}
            {openId && !open && <p className="text-sm text-muted" role="status">This submitted task is unavailable.</p>}
          </>}
      <p className="text-xs text-muted">This list shows the current task instance for each assignment. Separate submission history is unavailable.</p>
    </div>
  );
}
