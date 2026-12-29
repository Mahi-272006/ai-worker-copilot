import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Bot, Camera, FileText, Mic, Paperclip, Send, Square, X } from 'lucide-react';
import type { Task } from '../../types';
import { api } from '../../services/api';
import { useStore } from '../../state/store';
import { time } from '../../components/format';

interface Props { task: Task; locked: boolean; online: boolean; onAttach: (prefer: 'photo' | 'document') => void }

export default function Chat({ task, locked, online, onAttach }: Props) {
  const { run, toast, data } = useStore();
  const [text, setText] = useState('');
  const [via, setVia] = useState<'text' | 'voice'>('text');
  const [pending, setPending] = useState(false);
  const [seconds, setSeconds] = useState<number | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const recording = seconds !== null;

  useEffect(() => {
    const box = end.current?.parentElement;
    box?.scrollTo({ top: box.scrollHeight });
  }, [task.messages.length, pending]);
  useEffect(() => {
    if (!recording) return;
    const t = setInterval(() => setSeconds((s) => (s ?? 0) + 1), 1000);
    return () => clearInterval(t);
  }, [recording]);

  const send = async (value: string, how: 'text' | 'voice' = 'text') => {
    if (!value.trim() || pending) return;
    setPending(true);
    setText('');
    const ok = await run(() => api.sendMessage(task.id, value.trim(), how));
    if (!ok) setText(value);
    setVia('text');
    setPending(false);
  };
  const submit = (e: FormEvent) => { e.preventDefault(); send(text, via); };
  const stopRecording = () => {
    setSeconds(null);
    setText('Step ho gaya, mark kar do.');
    setVia('voice');
    toast('Demo transcript added. Edit it, then send.');
  };

  const welcome = `Namaste ${data!.worker.name.split(' ')[0]} ji. Aapka task hai “${task.title}” at ${task.location}. Isme ${task.steps.length} steps hain. Pehla step: ${task.steps[0].title}. Hindi, English ya Hinglish mein pooch sakte hain.`;
  const last = task.messages[task.messages.length - 1];
  const chips = last?.from === 'worker' ? [] : last?.suggestions ?? ['How do I do this step?', 'Kya baaki hai?'];

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 items-center gap-2.5 border-b border-line bg-white px-4 py-2.5">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-50 text-brand-600"><Bot size={17} /></span>
        <div className="min-w-0"><p className="text-[13px] font-semibold">AI Assistant</p><p className="truncate text-xs text-muted">Helping with {task.id} using approved instructions</p></div>
      </div>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3 sm:p-4" aria-live="polite">
        {(task.messages.length ? task.messages : [{ id: 'w', from: 'assistant' as const, text: welcome, at: task.assignedAt, via: undefined }]).map((m) => {
          const mine = m.from === 'worker';
          const Icon = m.via === 'voice' ? Mic : m.via === 'file' ? Paperclip : null;
          return (
            <div key={m.id} className={`flex gap-2 ${mine ? 'justify-end' : ''}`}>
              {!mine && <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-md bg-brand-50 text-brand-600"><Bot size={13} /></span>}
              <div className={`max-w-[85%] ${mine ? 'text-right' : ''}`}>
                <div className={`whitespace-pre-line break-words rounded-2xl px-3 py-2 text-left text-[13px] leading-relaxed ${mine ? 'rounded-br-md bg-brand-600 text-white' : 'rounded-tl-md border border-line bg-white shadow-card'}`}>{m.text}</div>
                <p className="mt-1 flex items-center gap-1 text-[11px] text-slate-500" style={{ justifyContent: mine ? 'flex-end' : 'flex-start' }}>{Icon && <Icon size={11} />}{mine ? 'You' : 'Assistant'} · {time(m.at)}</p>
              </div>
            </div>
          );
        })}
        {pending && <div className="ml-8 flex w-fit gap-1 rounded-2xl border border-line bg-white px-3 py-3" aria-label="Assistant is typing">{[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400" style={{ animationDelay: `${i * 0.15}s` }} />)}</div>}
        <div ref={end} />
      </div>
      <div className="shrink-0 border-t border-line bg-white p-2.5 sm:p-3">
        {!locked && !recording && (
          <div className="mb-2 flex gap-1.5 overflow-x-auto">{chips.map((c) => <button key={c} disabled={pending || !online} onClick={() => send(c)} className="whitespace-nowrap rounded-full border border-line px-2.5 py-1 text-xs text-muted hover:border-brand-500 hover:text-brand-700 disabled:opacity-50">{c}</button>)}</div>
        )}
        {recording ? (
          <div className="flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2" role="status">
            <span className="flex h-5 items-center gap-0.5">{[0, 1, 2, 3, 4].map((i) => <span key={i} className="wave h-full w-1 rounded-full bg-red-500" style={{ animationDelay: `${i * 0.12}s` }} />)}</span>
            <span className="flex-1 text-[13px] font-medium text-red-700">Listening… 0:{String(seconds % 60).padStart(2, '0')}<span className="block text-[11px] font-normal">Simulated in this prototype</span></span>
            <button className="btn-secondary" aria-label="Cancel recording" onClick={() => setSeconds(null)}><X size={14} /></button>
            <button className="btn-primary" onClick={stopRecording}><Square size={12} />Stop</button>
          </div>
        ) : (
          <form onSubmit={submit} className="rounded-xl border border-line focus-within:border-brand-500 focus-within:ring-2 focus-within:ring-brand-100">
            <textarea id="chat-input" rows={2} aria-label="Message the assistant" placeholder="Type in Hindi, English or Hinglish…" value={text} onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e); }}
              className="block w-full resize-none rounded-t-xl bg-transparent px-3 pt-2 text-[13px] focus:outline-none" />
            <div className="flex items-center gap-1 p-1.5">
              {([['Record voice', Mic, () => setSeconds(0), false], ['Add photo', Camera, () => onAttach('photo'), locked], ['Add document or PDF', FileText, () => onAttach('document'), locked]] as const).map(([label, Icon, onClick, disabled]) => (
                <button key={label} type="button" title={label} aria-label={label} disabled={disabled} onClick={onClick} className="rounded-lg p-2 text-muted hover:bg-slate-100 hover:text-ink disabled:opacity-40"><Icon size={17} /></button>
              ))}
              <button type="submit" className="btn-primary ml-auto" disabled={!text.trim() || pending || !online}><Send size={14} />Send</button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
