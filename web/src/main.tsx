import '@fontsource-variable/saira';
import '@fontsource-variable/anek-bangla';
import './app.css';
import { ChartNoAxesColumn, Images, LogOut, ScanEye, Settings2, Target } from 'lucide-react';
import { StrictMode, useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Navigate, NavLink, Outlet, Route, Routes, useLocation } from 'react-router';
import { call, useApi, type Look, type Me, type Status } from './api';
import type { Lang } from './messages';
import { Brand, Landing, Login } from './pages/Doors';
import { Findings } from './pages/Findings';
import { Lines } from './pages/Lines';
import { Live } from './pages/Live';
import { ReportPage } from './pages/Report';
import { ScorePage } from './pages/Score';
import { Settings } from './pages/Settings';
import { Teach } from './pages/Teach';
import { Preferences, recall, remember } from './Preferences';
import { AppContext, useMe, useWords, words } from './ui';

function Shell({ signOut }: { signOut: () => void }) {
  const w = useWords();
  const me = useMe();
  const { pathname } = useLocation();
  const list = useApi<Look[]>('/looks?verdict=bad&open=true');
  const open = list.data?.length ?? 0;
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return <><a className="skip" href="#main">{w.t('nav.skip')}</a>
    <header className="bar"><div className="wrap top"><Brand to="/lines" /><nav aria-label={w.t('nav.menu')}><NavLink to="/lines"><ScanEye /><span>{w.t('nav.lines')}</span></NavLink><NavLink to="/findings"><Images /><span>{w.t('nav.findings')}</span>{open > 0 && <b className="n">{open < 60 ? w.n(open) : `${w.n(59)}+`}</b>}</NavLink><NavLink to="/report"><ChartNoAxesColumn /><span>{w.t('nav.report')}</span></NavLink><NavLink to="/score"><Target /><span>{w.t('nav.score')}</span></NavLink><NavLink to="/settings"><Settings2 /><span>{w.t('nav.settings')}</span></NavLink></nav><span className="gap" /><Preferences /><button className="btn quiet" onClick={signOut} title={me.name} aria-label={w.t('nav.signOut')}><LogOut /><span className="wide-only">{w.t('nav.signOut')}</span></button></div></header>
    <main id="main" className="wrap page"><Outlet /></main></>;
}

function App() {
  const [lang, change] = useState<Lang>(() => (recall('lang') ?? (navigator.language.startsWith('bn') ? 'bn' : 'en')) === 'bn' ? 'bn' : 'en');
  const [me, setMe] = useState<Me | null>();
  const [status, setStatus] = useState<Status>({ demo: false, connected: false, few: 10, many: 60 });
  const w = useMemo(() => words(lang), [lang]);
  const setLang = (l: Lang) => { remember('lang', l); change(l); };
  useEffect(() => { document.documentElement.lang = lang; document.title = w.t('app.name'); }, [lang, w]);
  useEffect(() => {
    call<Me | null>('GET', '/auth/me').then(setMe, () => setMe(null));
    call<Status>('GET', '/status').then(setStatus, () => undefined);
    const out = () => setMe(null);
    window.addEventListener('signed-out', out);
    return () => window.removeEventListener('signed-out', out);
  }, []);
  if (me === undefined) return null;
  const signOut = () => { void call('POST', '/auth/logout').catch(() => undefined).finally(() => setMe(null)); };
  return <AppContext value={{ w, me, setLang }}><Routes>
    <Route index element={<Landing />} />
    <Route path="login" element={me ? <Navigate to="/lines" replace /> : <Login onDone={setMe} demo={status.demo} />} />
    <Route element={me ? <Shell signOut={signOut} /> : <Navigate to="/login" replace />}>
      <Route path="lines" element={<Lines />} /><Route path="lines/:id" element={<Teach status={status} />} /><Route path="lines/:id/live" element={<Live demo={status.demo} />} /><Route path="findings" element={<Findings />} /><Route path="report" element={<ReportPage status={status} />} /><Route path="score" element={<ScorePage />} /><Route path="settings" element={<Settings />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes></AppContext>;
}

const theme = recall('theme');
if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme;
createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>);
