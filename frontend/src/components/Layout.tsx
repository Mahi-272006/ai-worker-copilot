import { useState, type ReactNode } from 'react';
import { Bell, Bot, CheckCircle2, ChevronRight, ClipboardList, FileCheck2, Home, LogOut, Menu, Search, Settings, ShieldCheck, Wifi, WifiOff, X, XCircle } from 'lucide-react';
import { useStore } from '../state/store';
import { Modal } from './ui';

const nav = [
  { id: 'home', label: 'Home', icon: Home }, { id: 'tasks', label: 'My Tasks', icon: ClipboardList }, { id: 'assistant', label: 'AI Assistant', icon: Bot },
  { id: 'submissions', label: 'My Submissions', icon: FileCheck2 }, { id: 'notifications', label: 'Notifications', icon: Bell },
];
const initials = (n: string) => n.split(' ').map((p) => p[0]).join('');

export function Layout({ children, onLogout }: { children: ReactNode; onLogout: () => void }) {
  const { data, route, go, online, toasts } = useStore();
  const [menu, setMenu] = useState(false);
  const [confirmOut, setConfirmOut] = useState(false);
  const [q, setQ] = useState('');
  const unread = data?.notices.filter((n) => !n.read).length ?? 0;
  const worker = data?.worker;
  const taskId = route.startsWith('task-') ? route.slice(5) : null;
  const section = taskId ? 'assistant' : route.split('-')[0];
  const title = [...nav, { id: 'profile', label: 'Settings' }].find((n) => n.id === section)?.label ?? 'Home';
  const hits = q.trim() ? (data?.tasks ?? []).filter((t) => `${t.id} ${t.title} ${t.location}`.toLowerCase().includes(q.trim().toLowerCase())) : [];
  const to = (r: string) => { go(r); setMenu(false); };

  const item = (id: string, label: string, Icon: typeof Home, onClick = () => to(id)) => (
    <button key={id} onClick={onClick} aria-current={section === id ? 'page' : undefined} title={label}
      className={`relative flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium ${section === id ? 'bg-brand-50 text-brand-700' : 'text-muted hover:bg-slate-100 hover:text-ink'}`}>
      <Icon size={17} className="shrink-0" /><span className="md:hidden lg:inline">{label}</span>
      {id === 'notifications' && unread > 0 && <span className="ml-auto rounded-full bg-brand-600 px-1.5 text-[10px] text-white md:absolute md:right-1 md:top-1 lg:static">{unread}</span>}
    </button>
  );

  return (
    <div className="flex h-full overflow-hidden">
      {menu && <div className="fixed inset-0 z-20 bg-ink/40 md:hidden" onClick={() => setMenu(false)} />}
      <aside className={`fixed inset-y-0 left-0 z-30 flex w-60 flex-col border-r border-line bg-white p-3 transition-transform md:static md:w-16 md:translate-x-0 lg:w-56 ${menu ? 'translate-x-0' : 'invisible -translate-x-full md:visible'}`}>
        <div className="mb-4 flex items-center gap-2 px-1.5 py-1">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-brand-600 text-white"><ShieldCheck size={16} /></span>
          <span className="text-[13px] font-semibold leading-tight md:hidden lg:inline">AI for Every Worker</span>
          <button className="ml-auto md:hidden" aria-label="Close menu" onClick={() => setMenu(false)}><X size={18} /></button>
        </div>
        <nav className="space-y-0.5">{nav.map((n) => item(n.id, n.label, n.icon))}</nav>
        <div className="mt-auto space-y-0.5 border-t border-line pt-3">
          {worker && (
            <div className="mb-1 flex items-center gap-2 px-1.5">
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-ink text-xs font-semibold text-white">{initials(worker.name)}</span>
              <span className="min-w-0 md:hidden lg:block"><span className="block truncate text-[13px] font-medium">{worker.name}</span><span className="block truncate text-xs text-muted">{worker.role}</span></span>
            </div>
          )}
          {item('profile', 'Settings', Settings)}
          {item('logout', 'Log out', LogOut, () => setConfirmOut(true))}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line bg-white px-3 sm:gap-3 sm:px-4">
          <button className="rounded-md p-1.5 md:hidden" aria-label="Open menu" onClick={() => setMenu(true)}><Menu size={18} /></button>
          <div className="min-w-0 flex-1">
            <div className="hidden items-center gap-1 text-[11px] text-muted sm:flex">Worker Portal<ChevronRight size={11} />{title}{taskId && <><ChevronRight size={11} />{taskId}</>}</div>
            <h1 className="truncate text-sm font-semibold">{taskId ? 'Task Workspace' : title}</h1>
          </div>
          <div className="relative w-9 sm:w-56 lg:w-72" onKeyDown={(e) => e.key === 'Escape' && setQ('')}>
            <Search size={14} className="pointer-events-none absolute left-2.5 top-2.5 text-slate-400" />
            <input id="global-search" className="field !pl-8 max-sm:focus:absolute max-sm:focus:right-0 max-sm:focus:top-0 max-sm:focus:w-60" placeholder="Search tasks" aria-label="Search tasks" value={q} onChange={(e) => setQ(e.target.value)} />
            {q.trim() && (
              <div className="absolute right-0 top-11 z-30 w-72 rounded-xl border border-line bg-white p-1 shadow-pop">
                {hits.length === 0 && <p className="p-3 text-[13px] text-muted">No task matches “{q}”.</p>}
                {hits.map((t) => (
                  <button key={t.id} className="block w-full rounded-lg px-3 py-2 text-left hover:bg-slate-50" onClick={() => { setQ(''); to(`task-${t.id}`); }}>
                    <span className="block text-[13px] font-medium">{t.title}</span><span className="text-xs text-muted">{t.id} · {t.location}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <span className={`flex items-center gap-1 text-xs font-medium ${online ? 'text-emerald-700' : 'text-red-600'}`} role="status">
            {online ? <Wifi size={15} /> : <WifiOff size={15} />}<span className="hidden lg:inline">{online ? 'Online' : 'Offline'}</span>
          </span>
          <button className="relative rounded-md p-1.5 hover:bg-slate-100" aria-label={`Notifications, ${unread} unread`} onClick={() => to('notifications')}>
            <Bell size={18} />{unread > 0 && <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-red-500 ring-2 ring-white" />}
          </button>
          {worker && (
            <button className="flex items-center gap-2" onClick={() => to('profile')} aria-label="Your profile">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-ink text-xs font-semibold text-white">{initials(worker.name)}</span>
              <span className="hidden text-[13px] font-medium xl:inline">{worker.name}</span>
            </button>
          )}
        </header>
        {!online && <div className="bg-amber-100 px-4 py-1.5 text-xs font-medium text-amber-900">You are offline. Uploads, messages and submission will work again after you reconnect.</div>}
        <main id="main" className="min-h-0 flex-1 overflow-y-auto">{children}</main>
      </div>

      <div className="pointer-events-none fixed left-1/2 top-16 z-50 -translate-x-1/2 flex w-72 max-w-[85%] flex-col gap-2" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className="flex items-start gap-2 rounded-xl border border-line bg-white p-3 text-[13px] shadow-pop">
            {t.tone === 'success' ? <CheckCircle2 size={16} className="shrink-0 text-emerald-600" /> : <XCircle size={16} className="shrink-0 text-red-600" />}{t.text}
          </div>
        ))}
      </div>

      {confirmOut && (
        <Modal title="Log out?" onClose={() => setConfirmOut(false)}>
          <p className="text-[13px] text-muted">You will need to sign in again to continue your tasks.</p>
          <div className="mt-4 flex justify-end gap-2"><button className="btn-secondary" onClick={() => setConfirmOut(false)}>Stay signed in</button><button className="btn-primary" onClick={onLogout}>Log out</button></div>
        </Modal>
      )}
    </div>
  );
}
