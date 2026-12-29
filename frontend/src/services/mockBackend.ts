import { seedNotices, seedSubmissions, seedTasks, worker } from '../data/mock';
import type { Evidence, Snapshot, Task } from '../types';
import type { WorkerApi } from './api';
import { reply } from './assistant';
import { evaluate } from './rules';

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const now = () => new Date().toISOString();
let n = 0;
const uid = (p: string) => `${p}-${Date.now().toString(36)}-${n++}`;

const tasks = seedTasks();
const db: Snapshot = { worker, tasks, submissions: [], notices: seedNotices() };
db.submissions = seedSubmissions(tasks);
tasks.forEach((t) => (t.evaluation = evaluate(t)));

const snapshot = (): Snapshot => structuredClone(db);
const find = (id: string): Task => {
  const t = db.tasks.find((x) => x.id === id);
  if (!t) throw new Error('Task not found');
  return t;
};
const editable = (t: Task) => { if (t.status === 'submitted' || t.status === 'completed') throw new Error('This task is locked after submission.'); };
const refresh = (t: Task) => (t.evaluation = evaluate(t));
const say = (t: Task, text: string, suggestions?: string[]) => t.messages.push({ id: uid('m'), from: 'assistant', text, at: now(), suggestions });

export const mockApi: WorkerApi = {
  async getSnapshot() { await wait(600); return snapshot(); },

  async startTask(id) {
    const t = find(id);
    if (t.status === 'pending') t.status = 'in_progress';
    refresh(t);
    return snapshot();
  },

  async sendMessage(id, text, via) {
    const t = find(id);
    t.messages.push({ id: uid('m'), from: 'worker', text, via, at: now() });
    await wait(800);
    const r = reply(t, text);
    say(t, r.text, r.suggestions);
    return snapshot();
  },

  async uploadEvidence(id, requirementId, source) {
    const t = find(id);
    editable(t);
    const req = t.requirements.find((r) => r.id === requirementId);
    if (!req) throw new Error('Unknown evidence type');
    let ev: Evidence;
    const base = { id: uid('e'), requirementId, kind: req.kind, uploadedAt: now() };
    if ('file' in source) {
      const { file } = source;
      const image = file.type.startsWith('image/');
      if (file.size > 10 * 1024 * 1024) throw new Error('File is larger than 10 MB. Upload a smaller one.');
      if (!image && file.type !== 'application/pdf') throw new Error('Only photos and PDF files are accepted.');
      if (req.kind === 'photo' && !image) throw new Error('This step needs a photo, not a document.');
      // The prototype cannot read real files, so it never invents values or marks them verified.
      ev = { ...base, fileName: file.name, previewUrl: image ? URL.createObjectURL(file) : undefined, status: 'needs_review', confidence: null, fields: [], isSample: false,
        note: 'Received. This prototype cannot read real files, so it stays unverified until a backend checks it.' };
    } else {
      const s = req.samples.find((x) => x.id === source.sampleId);
      if (!s) throw new Error('Sample not found');
      ev = { ...base, fileName: s.fileName, status: s.status, confidence: s.confidence, fields: s.fields, note: s.note, conflict: s.conflict, isSample: true };
    }
    if (t.status === 'pending') t.status = 'in_progress';
    t.messages.push({ id: uid('m'), from: 'worker', via: 'file', text: `Uploaded ${ev.fileName} for “${req.label}”`, at: now() });
    await wait(1100);
    t.evidence.push(ev);
    refresh(t);
    if (ev.status === 'verified') say(t, `${req.label}: verified. ${t.evaluation.canSubmit ? 'Saari requirements poori hain. Aap task submit kar sakte hain.' : `Next: ${t.evaluation.blockers[0]}.`}`);
    else if (ev.conflict) say(t, `Ek dikkat hai: ${ev.conflict} Kya aap sahi jagah par hain? Check karke dobara photo bhejiye.`, ['Serial mismatch, ab kya karu?']);
    else say(t, ev.note ?? 'This needs review.');
    return snapshot();
  },

  async removeEvidence(id, evidenceId) {
    const t = find(id);
    editable(t);
    t.evidence = t.evidence.filter((e) => e.id !== evidenceId);
    refresh(t);
    return snapshot();
  },

  async submitTask(id) {
    const t = find(id);
    await wait(900);
    if (!refresh(t).canSubmit) throw new Error('Submission blocked: some evidence is missing or unverified.');
    t.status = 'submitted';
    refresh(t);
    const sid = `SUB-${902 + db.submissions.length}`;
    const latest = t.requirements.map((r) => [...t.evidence].reverse().find((e) => e.requirementId === r.id)!);
    db.submissions.unshift({ id: sid, taskId: id, taskTitle: t.title, submittedAt: now(), review: 'Under review', report: 'generating', corrections: [], evidence: latest,
      checks: t.requirements.map((r) => ({ label: r.label, result: 'Passed', detail: 'Evidence verified at submission.' })) });
    db.notices.unshift({ id: uid('n'), type: 'completion', title: 'Submitted for review', body: `${t.title} was sent to your supervisor.`, at: now(), read: false, submissionId: sid });
    say(t, 'Task submit ho gaya. Ab supervisor review karenge. Approval automatic nahi hota.');
    return snapshot();
  },

  async markRead(ids) {
    db.notices.forEach((x) => { if (ids.includes(x.id)) x.read = true; });
    return snapshot();
  },
};

/** Demo only: finishes report generation a few seconds after submission. */
export function finishReports() {
  db.submissions.forEach((s) => (s.report = 'ready'));
  return snapshot();
}
