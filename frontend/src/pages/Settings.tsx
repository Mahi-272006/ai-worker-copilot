import { useState } from 'react';
import { useStore } from '../state/store';

const languages = ['Hinglish', 'Hindi', 'English'] as const;
type Language = typeof languages[number] | '';

function readLanguage(): Language {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem('prefs') ?? 'null');
    if (saved && typeof saved === 'object' && 'lang' in saved && languages.some((lang) => lang === saved.lang)) {
      return saved.lang as Language;
    }
  } catch { /* Storage may be unavailable or contain invalid data. */ }
  return '';
}

export default function SettingsPage() {
  const { toast } = useStore();
  const [lang, setLang] = useState<Language>(readLanguage);
  const save = () => {
    try {
      localStorage.setItem('prefs', JSON.stringify({ lang }));
      toast('Preference saved in this browser');
    } catch { toast('This browser blocked saving.', 'error'); }
  };
  return (
    <div className="mx-auto max-w-xl space-y-3 p-3 sm:p-5">
      <section className="card space-y-2 p-4"><h2 className="font-semibold">Profile</h2>
        <p className="text-[13px] text-muted">Profile details are unavailable in this view.</p>
      </section>
      <section className="card space-y-3 p-4"><h2 className="font-semibold">Browser preferences</h2>
        <label className="block text-[13px]" htmlFor="lang">Preferred language on this browser
          <select id="lang" className="field mt-1" value={lang} onChange={(e) => setLang(e.target.value as Language)}>
            <option value="">No preference saved</option>{languages.map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </label>
        <p className="text-xs text-muted">Saved on this browser only. This preference does not change the interface or assistant language.</p>
        <p className="text-[13px] text-muted">Deadline reminders are not currently supported.</p>
        <button type="button" className="btn-primary" onClick={save}>Save browser preference</button>
      </section>
    </div>
  );
}
