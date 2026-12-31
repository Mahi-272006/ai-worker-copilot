import { useState } from 'react';
import { AlertCircle, CheckCheck, CheckCircle2, ClipboardList, Clock, MessageSquare, PackageCheck, XCircle } from 'lucide-react';
import { useStore } from '../state/store';
import { api } from '../services/api';
import { Empty, Tabs } from '../components/ui';
import { relative } from '../components/format';
import type { Notice } from '../types';

const icons = { assignment: ClipboardList, deadline: Clock, feedback: MessageSquare, evidence: AlertCircle, approval: CheckCircle2, rejection: XCircle, completion: PackageCheck };

export default function DemoNotifications() {
  const { data, run, go } = useStore();
  const [tab, setTab] = useState<'all' | 'unread'>('all');
  const unread = data!.notices.filter((n) => !n.read);
  const list = tab === 'all' ? data!.notices : unread;
  const open = (n: Notice) => {
    if (!n.read) run(() => api.markRead([n.id]));
    go(n.submissionId ? `submissions-${n.submissionId}` : n.taskId ? `task-${n.taskId}` : 'notifications');
  };
  return (
    <div className="mx-auto max-w-3xl space-y-3 p-3 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Tabs value={tab} onChange={setTab} options={[{ id: 'all', label: 'All', count: data!.notices.length }, { id: 'unread', label: 'Unread', count: unread.length }]} />
        <button className="btn-secondary" disabled={!unread.length} onClick={() => run(() => api.markRead(unread.map((n) => n.id)), 'All marked as read')}><CheckCheck size={14} />Mark all as read</button>
      </div>
      {list.length === 0 ? <Empty title="You are all caught up" hint="New assignments, deadlines and feedback will show here." /> : (
        <ul className="card divide-y divide-line overflow-hidden">
          {list.map((n) => {
            const Icon = icons[n.type];
            return (
              <li key={n.id} className={`flex gap-3 p-3.5 ${n.read ? '' : 'bg-brand-50/50'}`}>
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg border border-line bg-white text-brand-600"><Icon size={15} /></span>
                <button className="min-w-0 flex-1 text-left" onClick={() => open(n)}>
                  <span className={`block text-[13px] ${n.read ? 'font-medium' : 'font-semibold'}`}>{n.title}</span>
                  <span className="block text-[13px] text-muted">{n.body}</span>
                  <span className="text-[11px] text-slate-500">{relative(n.at)} · {n.read ? 'Read' : 'Unread'}</span>
                </button>
                {!n.read && <button className="self-center whitespace-nowrap text-xs font-medium text-brand-700 hover:underline" onClick={() => run(() => api.markRead([n.id]), 'Marked as read')}>Mark read</button>}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
