import type { Evidence, Notice, Priority, Requirement, Sample, Step, Submission, Task, TaskStatus, Worker, Message } from '../types';

export const worker: Worker = { name: 'Ramesh Kumar', role: 'Field Technician', employeeId: 'FT-3187', region: 'North Zone' };

const HOUR = 3600_000;
export const ago = (hours: number) => new Date(Date.now() - hours * HOUR).toISOString();
const due = (days: number, hour = 18) => { const d = new Date(); d.setDate(d.getDate() + days); d.setHours(hour, 0, 0, 0); return d.toISOString(); };

const f = (pairs: [string, string][]) => pairs.map(([label, value]) => ({ label, value }));
const good = (file: string, fields: [string, string][], confidence = 0.95): Sample => ({ id: 'good', label: 'Clear sample', fileName: file, status: 'verified', confidence, fields: f(fields) });
const blurry = (file: string): Sample => ({ id: 'blurry', label: 'Blurry sample', fileName: file, status: 'unclear', confidence: 0.38, fields: [], note: 'Image is blurred, so the text cannot be read. Hold the phone steady and retake it in good light.' });

/** [requirement label, kind, step title, instructions, samples] */
type Spec = [string, Requirement['kind'], string, string[], Sample[]];

function build(id: string, title: string, description: string, location: string, priority: Priority, status: TaskStatus, assigned: number, dueIn: number, specs: Spec[]): Task {
  const requirements: Requirement[] = specs.map(([label, kind, , , samples], i) => ({ id: `${id}-r${i}`, label, kind, samples }));
  const steps: Step[] = specs.map(([, , t, instructions], i) => ({ id: `${id}-s${i}`, title: t, instructions, requirementId: `${id}-r${i}` }));
  return { id, title, description, location, priority, status, assignedAt: ago(assigned), dueAt: due(dueIn), requirements, steps, evidence: [], messages: [],
    evaluation: { steps: {}, requirements: {}, issues: [], progress: 0, canSubmit: false, blockers: [] } };
}

/** Evidence already on file, taken from the requirement's clear sample. */
function seed(task: Task, index: number, hours: number, sample = task.requirements[index].samples[0]): Evidence {
  const r = task.requirements[index];
  return { id: `${r.id}-e`, requirementId: r.id, fileName: sample.fileName, kind: r.kind, status: sample.status, confidence: sample.confidence, fields: sample.fields, note: sample.note, conflict: sample.conflict, uploadedAt: ago(hours), isSample: true };
}

const msg = (id: string, from: Message['from'], text: string, hours: number, extra: Partial<Message> = {}): Message => ({ id, from, text, at: ago(hours), ...extra });

export function seedTasks(): Task[] {
  const transformer = build('TSK-2041', 'Distribution transformer inspection', 'Quarterly safety and load inspection of pole-mounted transformer DT-114.', 'Sector 12 feeder, Pole 47', 'High', 'in_progress', 30, 0, [
    ['Site photo with PPE and safety barrier', 'photo', 'Secure the work area', ['Wear helmet, insulated gloves and safety shoes.', 'Place the barrier and warning sign before going near the pole.', 'Take one wide photo showing the barrier and the pole.'], [good('site_barrier.jpg', [['Barrier', 'Present'], ['Helmet', 'Visible']])]],
    ['Transformer nameplate photo', 'photo', 'Record the nameplate', ['Stand at a safe distance and zoom in. Do not climb.', 'Serial number and kVA rating must be readable.'], [
      { id: 'mismatch', label: 'Serial differs from work order', fileName: 'nameplate_A.jpg', status: 'needs_review', confidence: 0.91, fields: f([['Serial no.', 'TR-88214'], ['Rating', '100 kVA']]), conflict: 'Nameplate shows serial TR-88214, but the work order lists TR-88241.' },
      good('nameplate_B.jpg', [['Serial no.', 'TR-88241'], ['Rating', '100 kVA']], 0.96), blurry('nameplate_blur.jpg')]],
    ['Oil level gauge photo', 'photo', 'Check the oil level', ['Photograph the gauge straight on.', 'The MIN and MAX marks must be in frame.'], [good('oil_gauge.jpg', [['Oil level', 'Between MIN and MAX'], ['Visible leak', 'None detected']], 0.89), blurry('oil_gauge_blur.jpg')]],
    ['Signed load reading sheet (PDF)', 'document', 'Upload load readings', ['Measure R, Y and B phase current with a clamp meter.', 'Fill the load sheet, sign it and upload it as PDF or photo.'], [good('load_sheet.pdf', [['R phase', '92 A'], ['Y phase', '88 A'], ['B phase', '95 A'], ['Signature', 'Present']], 0.93)]],
  ]);
  transformer.evidence = [seed(transformer, 0, 2)];
  transformer.messages = [
    msg('m1', 'assistant', 'Namaste Ramesh ji. Aaj ka task hai DT-114 transformer inspection, Pole 47. Total 4 steps hain. Safety pehle: helmet, gloves aur barrier.', 2.4),
    msg('m2', 'worker', 'Barrier laga diya hai, photo bhej raha hoon.', 2.1, { via: 'voice' }),
    msg('m3', 'assistant', 'Site photo verify ho gayi. Ab next step: nameplate ki clear photo chahiye, jisme serial number aur kVA rating padh sakein. Climb mat kijiye, zoom use kijiye.', 2, { suggestions: ['Nameplate kahan hota hai?', 'What is left?'] }),
  ];

  const water = build('TSK-2042', 'Water quality sampling', 'Collect and record a drinking water sample from the overhead tank.', 'Ward 8 overhead tank', 'Medium', 'pending', 20, 1, [
    ['Sampling point photo', 'photo', 'Identify the sampling point', ['Photograph the tap or outlet used for sampling.'], [good('tap_point.jpg', [['Sampling point', 'Outlet tap']])]],
    ['Test strip result photo', 'photo', 'Test residual chlorine', ['Flush the tap for 2 minutes.', 'Photograph the strip next to the colour chart.'], [good('strip.jpg', [['Residual chlorine', '0.5 mg/L']], 0.88), blurry('strip_blur.jpg')]],
    ['Labelled sample bottle photo', 'photo', 'Label and seal the bottle', ['Write date, time and ward on the label.'], [good('bottle.jpg', [['Label', 'Ward 8'], ['Seal', 'Intact']])]],
  ]);

  const pump = build('TSK-2030', 'Hand pump repair report', 'Reviewer asked for a clearer photo of the replaced part.', 'Rampur primary school', 'High', 'in_progress', 96, -1, [
    ['Before-repair photo', 'photo', 'Record the fault', ['Photograph the pump before opening it.'], [good('before.jpg', [['Condition', 'Handle chain broken']])]],
    ['Replaced part photo', 'photo', 'Show the replaced part', ['Place the old and new chain side by side.', 'Keep both fully in frame.'], [good('chain_new.jpg', [['Part', 'Chain assembly'], ['Old part', 'Visible']]), blurry('chain_blur.jpg')]],
    ['Water flow photo', 'photo', 'Confirm water flow', ['Photograph water coming out after 10 strokes.'], [good('flow.jpg', [['Water flow', 'Visible']], 0.9)]],
  ]);
  pump.evidence = [seed(pump, 0, 50), seed(pump, 2, 49)];

  const stock = build('TSK-2044', 'Anganwadi nutrition stock check', 'Verify take-home ration stock against the register.', 'Anganwadi Centre 23', 'Low', 'pending', 5, 3, [
    ['Stock shelf photo', 'photo', 'Photograph the stock', ['All ration packets should be visible.'], [good('shelf.jpg', [['Packets counted', '142']], 0.86)]],
    ['Stock register page', 'document', 'Upload the register page', ['Upload this month’s page with the closing balance.'], [good('register.pdf', [['Closing balance', '142'], ['Signed by', 'Centre worker']]), { id: 'mismatch', label: 'Balance differs from shelf count', fileName: 'register_B.pdf', status: 'needs_review', confidence: 0.9, fields: f([['Closing balance', '160']]), conflict: 'Register balance is 160, but the shelf photo shows 142 packets.' }]],
  ]);

  const fire = build('TSK-2038', 'Fire extinguisher check', 'Monthly check of extinguishers in the substation control room.', '33 kV substation', 'Medium', 'submitted', 72, 0, [
    ['Pressure gauge photo', 'photo', 'Check pressure gauge', ['Needle must be visible.'], [good('gauge.jpg', [['Gauge', 'Green zone']])]],
    ['Inspection tag photo', 'photo', 'Check inspection tag', ['Expiry date must be readable.'], [good('tag.jpg', [['Refill due', 'Aug 2027']])]],
  ]);
  fire.evidence = [seed(fire, 0, 26), seed(fire, 1, 26)];

  const meter = build('TSK-2035', 'Smart meter installation', 'Replace a faulty meter and record opening reading.', 'House 214, Block C', 'Medium', 'completed', 140, -3, [
    ['Installed meter photo', 'photo', 'Install the meter', ['Meter number must be readable.'], [good('meter.jpg', [['Meter no.', 'SM-55102'], ['Reading', '0000.4 kWh']])]],
    ['Consumer signature sheet', 'document', 'Take consumer sign-off', ['Upload the signed sheet.'], [good('signoff.pdf', [['Signature', 'Present']])]],
  ]);
  meter.evidence = [seed(meter, 0, 100), seed(meter, 1, 100)];

  return [transformer, pump, water, stock, fire, meter];
}

export function seedSubmissions(tasks: Task[]): Submission[] {
  const by = (id: string) => tasks.find((t) => t.id === id)!;
  const passed = (t: Task) => t.requirements.map((r) => ({ label: r.label, result: 'Passed' as const, detail: 'Evidence verified at submission.' }));
  return [
    { id: 'SUB-901', taskId: 'TSK-2038', taskTitle: by('TSK-2038').title, submittedAt: ago(26), review: 'Under review', report: 'ready', corrections: [], evidence: by('TSK-2038').evidence, checks: passed(by('TSK-2038')) },
    { id: 'SUB-884', taskId: 'TSK-2035', taskTitle: by('TSK-2035').title, submittedAt: ago(96), review: 'Approved', report: 'ready', feedback: 'Clean installation and readable photos. Good work.', corrections: [], evidence: by('TSK-2035').evidence, checks: passed(by('TSK-2035')) },
    { id: 'SUB-872', taskId: 'TSK-2030', taskTitle: by('TSK-2030').title, submittedAt: ago(48), review: 'Correction requested', report: 'ready', feedback: 'The replaced chain is not clearly visible.', corrections: ['Retake the replaced part photo with old and new chain side by side.'], evidence: by('TSK-2030').evidence, checks: [{ label: 'Replaced part photo', result: 'Failed', detail: 'Reviewer could not identify the part.' }] },
  ];
}

export const seedNotices = (): Notice[] => [
  { id: 'n1', type: 'evidence', title: 'Additional evidence needed', body: 'Hand pump repair: retake the replaced part photo.', at: ago(3), read: false, taskId: 'TSK-2030', submissionId: 'SUB-872' },
  { id: 'n2', type: 'deadline', title: 'Due today', body: 'Transformer inspection (TSK-2041) is due by 6:00 PM.', at: ago(4), read: false, taskId: 'TSK-2041' },
  { id: 'n3', type: 'assignment', title: 'New task assigned', body: 'Anganwadi nutrition stock check has been assigned to you.', at: ago(5), read: false, taskId: 'TSK-2044' },
  { id: 'n4', type: 'feedback', title: 'Admin feedback', body: 'Priya (supervisor): “Clean installation and readable photos.”', at: ago(70), read: true, submissionId: 'SUB-884' },
  { id: 'n5', type: 'approval', title: 'Submission approved', body: 'Smart meter installation was approved.', at: ago(70), read: true, submissionId: 'SUB-884' },
  { id: 'n6', type: 'completion', title: 'Task completed', body: 'TSK-2035 is closed.', at: ago(70), read: true, taskId: 'TSK-2035' },
];
