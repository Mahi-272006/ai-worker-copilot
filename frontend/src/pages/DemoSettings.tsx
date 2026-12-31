import { useState } from 'react';
import { useStore } from '../state/store';

const read = () => { try { return JSON.parse(localStorage.getItem('prefs') ?? 'null'); } catch { return null; } };

export default function DemoSettings() {
  const { data, toast } = useStore();
  const [prefs, setPrefs] = useState<{ lang: string; reminders: boolean }>(() => read() ?? { lang: 'Hinglish', reminders: true });
  const w = data!.worker;
  const save = () => { try { localStorage.setItem('prefs', JSON.stringify(prefs)); toast('Settings saved on this device'); } catch { toast('This browser blocked saving.', 'error'); } };
  return (
    <div className="mx-auto max-w-xl space-y-3 p-3 sm:p-5">
      <section className="card p-4"><h2 className="font-semibold">Profile</h2>
        <dl className="mt-2 divide-y divide-line text-[13px]">{[['Name', w.name], ['Role', w.role], ['Employee ID', w.employeeId], ['Region', w.region]].map(([k, v]) => <div key={k} className="flex justify-between py-2"><dt className="text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>
      </section>
      <section className="card space-y-3 p-4"><h2 className="font-semibold">Preferences</h2>
        <label className="block text-[13px]" htmlFor="lang">Preferred language<select id="lang" className="field mt-1" value={prefs.lang} onChange={(e) => setPrefs({ ...prefs, lang: e.target.value })}><option>Hinglish</option><option>Hindi</option><option>English</option></select></label>
        <label className="flex items-center gap-2 text-[13px]"><input id="reminders" type="checkbox" checked={prefs.reminders} onChange={(e) => setPrefs({ ...prefs, reminders: e.target.checked })} />Remind me before deadlines</label>
        <p className="text-xs text-muted">The demo assistant replies in the language you type. These preferences take effect once a backend reads them.</p>
        <button className="btn-primary" onClick={save}>Save settings</button>
      </section>
    </div>
  );
}
