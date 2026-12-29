// Server-side validation rules (stands in for the FastAPI rules engine). UI code must not import this.
import type { Evaluation, Task } from '../types';

export function evaluate(task: Task): Evaluation {
  const requirements: Evaluation['requirements'] = {};
  const steps: Evaluation['steps'] = {};
  const issues: Evaluation['issues'] = [];
  const blockers: string[] = [];

  for (const r of task.requirements) {
    // The newest upload for a requirement supersedes older ones.
    const e = [...task.evidence].reverse().find((x) => x.requirementId === r.id);
    requirements[r.id] = e ? e.status : 'missing';
    if (e?.conflict) issues.push({ id: e.id, severity: 'error', title: 'Contradiction found', detail: e.conflict });
    else if (e?.status === 'unclear') issues.push({ id: e.id, severity: 'warning', title: `Unclear: ${r.label}`, detail: e.note ?? 'Please upload again.' });
    else if (e?.status === 'needs_review') issues.push({ id: e.id, severity: 'warning', title: `Needs review: ${r.label}`, detail: e.note ?? 'Awaiting verification.' });
    if (requirements[r.id] !== 'verified') blockers.push(r.label);
  }
  for (const s of task.steps) {
    const state = requirements[s.requirementId];
    steps[s.id] = state === 'verified' ? 'complete' : state === 'unclear' || state === 'needs_review' ? 'attention' : 'pending';
  }
  const done = Object.values(steps).filter((s) => s === 'complete').length;
  const open = task.status === 'pending' || task.status === 'in_progress';
  return { steps, requirements, issues, blockers, progress: Math.round((done / task.steps.length) * 100), canSubmit: open && blockers.length === 0 };
}
