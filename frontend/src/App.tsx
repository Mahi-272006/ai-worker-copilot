import { useState } from 'react';
import { useStore } from './state/store';
import { Layout } from './components/Layout';
import { Empty } from './components/ui';
import HomePage from './pages/Home';
import TasksPage from './pages/Tasks';
import Workspace from './pages/workspace/Workspace';
import DemoWorkspace from './pages/workspace/DemoWorkspace';
import Submissions from './pages/Submissions';
import Notifications from './pages/Notifications';
import SettingsPage from './pages/Settings';
import type { UUID } from './backendTypes';
import { isUuid } from './uuid';
import { LiveTasksProvider } from './state/liveTasks';

export default function App({ workerId }: { workerId?: UUID }) {
  return <LiveTasksProvider key={workerId ?? 'unavailable'} workerId={workerId}><AppContent workerId={workerId} /></LiveTasksProvider>;
}

function AppContent({ workerId }: { workerId?: UUID }) {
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
    // My Tasks loads its own backend response independently of the demo snapshot.
    if (route === 'tasks') return <TasksPage />;
    if (route === 'assistant') return <TasksPage purpose="assistant" />;
    if (route === 'home') return <HomePage />;
    if (route === 'notifications') return <Notifications />;
    if (route === 'profile') return <SettingsPage />;
    if (route === 'submissions' || route.startsWith('submissions-')) {
      return <Submissions openId={route.startsWith('submissions-') ? route.slice(12) : undefined} />;
    }
    // Legacy workspace is available only through an explicitly named demo route.
    if (route.startsWith('demo-task-')) {
      const taskId = route.slice('demo-task-'.length);
      if (!import.meta.env.VITE_API_URL && !isUuid(taskId) && data?.tasks.some((task) => task.id === taskId)) {
        return <DemoWorkspace key={route} taskId={taskId} />;
      }
      return <div className="p-4"><Empty title="Demo task unavailable" hint="This demo task could not be found." /></div>;
    }
    if (route.startsWith('task-')) {
      const taskId = route.slice(5);
      return <Workspace key={route} taskId={taskId} workerId={workerId} />;
    }
    if (loadError) return <div className="p-4"><Empty title="Could not load your work" hint={loadError} action={<button className="btn-primary" onClick={reload}>Try again</button>} /></div>;
    if (!data)
      return <div className="space-y-3 p-4" aria-busy="true" aria-label="Loading">{[14, 24, 36, 36].map((h, i) => <div key={i} className="animate-pulse rounded-xl bg-slate-200/70" style={{ height: h * 4 }} />)}</div>;
    return <HomePage />;
  };

  return <Layout onLogout={() => setSignedOut(true)}>{page()}</Layout>;
}
