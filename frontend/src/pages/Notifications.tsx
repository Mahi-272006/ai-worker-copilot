import { Bell } from 'lucide-react';

export default function Notifications() {
  return (
    <div className="mx-auto max-w-3xl space-y-3 p-3 sm:p-5">
      <h2 className="text-xl font-semibold tracking-tight">Notifications</h2>
      <section className="card space-y-2 p-4">
        <h3 className="flex items-center gap-2 font-semibold"><Bell size={17} aria-hidden="true" /> Live notifications unavailable</h3>
        <p className="text-[13px] text-muted">Notifications and read tracking are not currently available here.</p>
      </section>
    </div>
  );
}
