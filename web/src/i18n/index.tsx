import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { translate, type Locale, type Translator } from './translate';
export { translate, type Locale, type Translator } from './translate';

const storageKey = 'missing-orders-lab:language:v1';
interface LanguageContext { locale: Locale; setLocale: (locale: Locale) => void; t: Translator }
const Context = createContext<LanguageContext>({ locale: 'en', setLocale: () => undefined, t: (message, values) => translate(message, 'en', values) });

function readLocale(): Locale {
  try { return window.localStorage.getItem(storageKey) === 'fr' ? 'fr' : 'en'; }
  catch { return 'en'; }
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>(readLocale);
  useEffect(() => {
    document.documentElement.lang = locale;
    try { window.localStorage.setItem(storageKey, locale); } catch { /* Selection still works when storage is blocked. */ }
  }, [locale]);
  const t = useCallback<Translator>((message, values) => translate(message, locale, values), [locale]);
  return <Context.Provider value={{ locale, setLocale, t }}>{children}</Context.Provider>;
}

export function useI18n(): LanguageContext { return useContext(Context); }

export function LanguageSelect() {
  const { locale, setLocale } = useI18n();
  return <label className="language-select">
    <span>Language / Langue</span>
    <select aria-label="Language / Langue" value={locale} onChange={(event) => setLocale(event.target.value === 'fr' ? 'fr' : 'en')}>
      <option value="en" lang="en">English</option>
      <option value="fr" lang="fr">Français</option>
    </select>
  </label>;
}
