// Scripted stand-in for the LangGraph assistant. It can explain and ask, but it cannot change task state.
import type { Message, Task } from '../types';

type Reply = Pick<Message, 'text' | 'suggestions'>;

export function reply(task: Task, input: string): Reply {
  const q = input.toLowerCase();
  const next = task.steps.find((s) => task.evaluation.steps[s.id] !== 'complete');
  const need = next && task.requirements.find((r) => r.id === next.requirementId);
  const hindi = /\b(hai|kya|kaise|kar|ho|gaya|nahi|kahan|diya|karu|bata|mera|baaki|hoon)\b|[\u0900-\u097F]/.test(q);
  const say = (hi: string, en: string, suggestions?: string[]): Reply => ({ text: hindi ? hi : en, suggestions });

  if (/(shock|current lag|sparking|aag lag|on fire|injur|chot|emergency)/.test(q))
    return say('Kaam turant rokiye, safe distance par jaiye aur supervisor ya emergency helpline 112 ko call kijiye.', 'Stop work now, move to a safe distance, and call your supervisor or emergency number 112.');
  if (task.status === 'submitted' || task.status === 'completed')
    return say('Yeh task submit ho chuka hai. Status My Submissions mein dekh sakte hain.', 'This task is already submitted. You can follow its status in My Submissions.');
  if (!next || !need)
    return say('Saare evidence verify ho gaye hain. Details check karke Submit Task dabaiye.', 'All required evidence is verified. Check the details, then press Submit Task.');
  if (/\b(done|complete[d]?|finished|ho gaya|kar diya|hogaya|mark)\b|हो गया/.test(q))
    return say(`Samajh gaya. Lekin main sirf bolne par step complete mark nahi kar sakta. “${need.label}” upload kijiye; verification pass hone par hi tick lagega.`,
      `Understood, but I can’t mark a step complete on your word. Please upload “${need.label}”. It is ticked only after verification passes.`);
  if (/(left|baaki|remaining|status|pending|bacha)/.test(q))
    return say(`Abhi ${task.evaluation.blockers.length} cheezein baaki hain: ${task.evaluation.blockers.join('; ')}.`, `${task.evaluation.blockers.length} items are still open: ${task.evaluation.blockers.join('; ')}.`);
  if (/(serial|mismatch|galat|wrong|contradiction)/.test(q) && task.evaluation.issues.length)
    return say(`${task.evaluation.issues[0].detail} Kya aap sahi equipment par hain? Pole number check karke dobara photo lijiye. Agar phir bhi alag hai to supervisor ko bataiye.`,
      `${task.evaluation.issues[0].detail} Are you at the right equipment? Check the pole number and retake the photo. If it still differs, tell your supervisor.`);
  if (/(how|kaise|kahan|where|help|step|next|aage|kya karu|instruction)/.test(q))
    return say(`Step: ${next.title}\n${next.instructions.map((s, i) => `${i + 1}. ${s}`).join('\n')}\n(Yeh approved instructions hain.)`,
      `Step: ${next.title}\n${next.instructions.map((s, i) => `${i + 1}. ${s}`).join('\n')}\n(From the approved instructions.)`, ['What is left?']);
  return say(`Mujhe thoda clear bataiye: kya aap “${next.title}” ke baare mein pooch rahe hain, ya kisi aur problem ke baare mein?`,
    `Can you tell me a bit more? Are you asking about “${next.title}”, or is there a different problem?`, ['How do I do this step?', 'What is left?']);
}
