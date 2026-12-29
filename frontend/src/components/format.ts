export const date = (iso: string) => new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
export const time = (iso: string) => new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
export const stamp = (iso: string) => `${date(iso)}, ${time(iso)}`;

const dayDiff = (iso: string) => Math.round((new Date(iso).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 86400000);
export function dueLabel(iso: string) {
  const d = dayDiff(iso);
  if (d === 0) return { text: 'Due today', urgent: true };
  if (d === 1) return { text: 'Due tomorrow', urgent: false };
  if (d < 0) return { text: `Overdue since ${date(iso)}`, urgent: true };
  return { text: `Due ${date(iso)}`, urgent: false };
}
export function relative(iso: string) {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (m < 1) return 'Just now';
  if (m < 60) return `${m} min ago`;
  if (m < 1440) return `${Math.round(m / 60)} h ago`;
  return date(iso);
}
