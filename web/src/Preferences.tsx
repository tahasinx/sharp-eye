import { Languages, SunMoon } from 'lucide-react';
import { useContext } from 'react';
import { AppContext } from './ui';

export const remember = (key: string, value: string) => { try { localStorage.setItem(key, value); } catch { /* private window */ } };
export const recall = (key: string) => { try { return localStorage.getItem(key); } catch { return null; } };

export function Preferences() {
  const { w, setLang } = useContext(AppContext);
  const other = w.lang === 'en' ? 'bn' : 'en';
  const flip = () => {
    const root = document.documentElement;
    const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    remember('theme', root.dataset.theme = dark ? 'light' : 'dark');
  };
  return <>
    <button className="btn quiet" onClick={() => setLang(other)} lang={other}><Languages />{w.t('common.language')}</button>
    <button className="btn quiet square" onClick={flip} aria-label={w.t('nav.theme')} title={w.t('nav.theme')}><SunMoon /></button>
  </>;
}
