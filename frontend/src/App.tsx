import { useState } from 'react';
import { useStore } from './state/store';
import { Layout } from './components/Layout';
import { Empty } from './components/ui';
import HomePage from './pages/Home';
import TasksPage from './pages/Tasks';
import Workspace from './pages/workspace/Workspace';
import Submissions from './pages/Submissions';
import Notifications from './pages/Notifications';
import SettingsPage from './pages/Settings';

export default function App() {
  const { data, loadError, route, reload, go } = useStore();
  const [signedOut, setSignedOut] = useState(false);

  if (signedOut)
    return (
      <div className="grid h-full place-items-center p-4"><div className="card w-full max-w-sm p-6 text-center">
        <h1 className="text-lg font-semibold">You are logged out</h1>
        <p className="mt-1 text-[13px] text-muted">Demo sign-in. Connect your identity provider here.</p>
        <button className="btn-primary mt-4 w-full" onClick={() => { setSignedOut(false); go('home'); }}>Sign in again</button>
      </div></div>
    );

  const page = () => {
    if (loadError) return <div className="p-4"><Empty title="Could not load your work" hint={loadError} action={<button className="btn-primary" onClick={reload}>Try again</button>} /></div>;
    if (!data)
      return <div className="space-y-3 p-4" aria-busy="true" aria-label="Loading">{[14, 24, 36, 36].map((h, i) => <div key={i} className="animate-pulse rounded-xl bg-slate-200/70" style={{ height: h * 4 }} />)}</div>;
    if (route.startsWith('task-')) return <Workspace key={route} taskId={route.slice(5)} />;
    if (route === 'assistant') {
      const current = data.tasks.find((t) => t.status === 'in_progress') ?? data.tasks.find((t) => t.status === 'pending');
      return current ? <Workspace key={current.id} taskId={current.id} /> : <div className="p-4"><Empty title="No open task" hint="The assistant works inside a task. New assignments will appear in My Tasks." /></div>;
    }
    if (route === 'tasks') return <TasksPage />;
    if (route.startsWith('submissions')) return <Submissions openId={route.startsWith('submissions-') ? route.slice(12) : undefined} />;
    if (route === 'notifications') return <Notifications />;
    if (route === 'profile') return <SettingsPage />;
    return <HomePage />;
  };

  return <Layout onLogout={() => setSignedOut(true)}>{page()}</Layout>;
}
