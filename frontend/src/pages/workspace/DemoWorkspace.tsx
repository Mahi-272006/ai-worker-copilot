import { useState } from 'react';
import { ArrowLeft, Bot, FileCheck2, ListChecks } from 'lucide-react';
import { useStore } from '../../state/store';
import { api, type UploadSource } from '../../services/api';
import { Empty } from '../../components/ui';
import Checklist from './Checklist';
import Chat from './Chat';
import EvidencePanel from './EvidencePanel';
import UploadModal from './UploadModal';

export type UploadRequest = { requirementId?: string; prefer?: 'photo' | 'document' };
type Pane = 'steps' | 'chat' | 'evidence';

export default function DemoWorkspace({ taskId }: { taskId: string }) {
  const { data, go, run, online } = useStore();
  const [pane, setPane] = useState<Pane>('chat');
  const [upload, setUpload] = useState<UploadRequest | null>(null);
  const [busy, setBusy] = useState<string | null>(null); // requirement being checked
  const task = data!.tasks.find((t) => t.id === taskId);
  if (!task) return <div className="p-4"><Empty title="Task not found" hint={`There is no task with ID ${taskId}.`} action={<button className="btn-primary" onClick={() => go('tasks')}>Go to My Tasks</button>} /></div>;

  const locked = task.status === 'submitted' || task.status === 'completed';
  const send = async (requirementId: string, source: UploadSource) => {
    setUpload(null);
    setBusy(requirementId);
    await run(() => api.uploadEvidence(task.id, requirementId, source), 'Upload received and checked');
    setBusy(null);
  };
  const panes = [['steps', 'Checklist', ListChecks], ['chat', 'Assistant', Bot], ['evidence', 'Evidence', FileCheck2]] as const;
  const show = (p: Pane) => `${pane === p ? 'flex' : 'hidden'} min-h-0 min-w-0 flex-col xl:flex`;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex shrink-0 items-center gap-2 border-b border-line bg-white px-3 py-2 xl:hidden">
        <button aria-label="Back to tasks" className="rounded-md p-1.5 hover:bg-slate-100" onClick={() => go('tasks')}><ArrowLeft size={16} /></button>
        <div className="grid flex-1 grid-cols-3 gap-1 rounded-lg bg-slate-100 p-1">
          {panes.map(([id, label, Icon]) => (
            <button key={id} aria-pressed={pane === id} onClick={() => setPane(id)} className={`flex items-center justify-center gap-1.5 rounded-md py-1.5 text-xs font-medium ${pane === id ? 'bg-white shadow-card' : 'text-muted'}`}>
              <Icon size={14} />{label}
              {id === 'evidence' && task.evaluation.issues.length > 0 && <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />}
            </button>
          ))}
        </div>
      </div>
      <div className="grid min-h-0 flex-1 grid-cols-1 grid-rows-1 xl:grid-cols-[280px_minmax(0,1fr)_340px]">
        <div className={`${show('steps')} border-r border-line bg-white`}><Checklist task={task} locked={locked} onUpload={(r) => setUpload({ requirementId: r })} /></div>
        <div className={show('chat')}><Chat task={task} locked={locked} online={online} onAttach={(prefer) => setUpload({ prefer })} /></div>
        <div className={`${show('evidence')} border-l border-line bg-white`}><EvidencePanel task={task} locked={locked} busy={busy} onUpload={(r) => setUpload({ requirementId: r })} /></div>
      </div>
      {upload && <UploadModal task={task} request={upload} onClose={() => setUpload(null)} onSend={send} />}
    </div>
  );
}
