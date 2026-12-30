import { ArrowLeft, Camera, CircleCheck, CirclePause, CircleX, Eye, Play, ScanEye } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, Navigate, useParams } from 'react-router';
import { ApiError, asBase64, call, useApi, type Look, type Product } from '../api';
import { stillness, useCamera } from '../camera';
import { Field, Loaded, useInspector, useWords } from '../ui';
import { LookView, View } from '../View';

type Source = 'belt' | 'camera';
function Station({ p, demo }: { p: Product; demo: boolean }) {
  const w = useWords();
  const samples = useApi<string[]>(demo ? `/samples/${p.code}` : null, 3_600_000);
  const names = samples.data?.join(' ') ?? ''; // one string, so that asking again does not start the belt anew
  const hasBelt = names !== '';
  const [wanted, setSource] = useState<Source>(demo ? 'belt' : 'camera');
  const source: Source = hasBelt || (demo && !samples.data && !samples.error) ? wanted : 'camera'; // only the products of the demo have a belt
  const [auto, setAuto] = useState(true);
  const [running, setRunning] = useState(true);
  const [batch, setBatch] = useState('');
  const [looks, setLooks] = useState<Look[]>([]);
  const [busy, setBusy] = useState(false);
  const [fault, setFault] = useState('');
  const [passing, setPassing] = useState<string | null>(null);
  const working = useRef(false);
  const label = useRef(batch);
  label.current = batch;
  const camera = useCamera(source === 'camera');
  const { state, snap, photo } = camera;

  const judge = useCallback(async (data: string | null) => {
    if (!data || working.current) return;
    working.current = true; setBusy(true); setFault('');
    try { const look = await call<Look>('POST', `/products/${p.id}/looks`, { data, batch: label.current }); setLooks((old) => [look, ...old].slice(0, 200)); }
    catch (e) { setFault(w.error(e instanceof ApiError ? e : new ApiError('unknown'))); }
    finally { working.current = false; setBusy(false); }
  }, [p.id, w]);

  // The demo has a belt of its own: every few seconds the next product comes by.
  useEffect(() => {
    if (source !== 'belt' || !running || !names) return;
    const belt = names.split(' ');
    let at = 0, over = false, timer = 0;
    const step = async () => {
      const url = `/api/samples/${p.code}/${belt[at++ % belt.length]}`;
      const blob = await (await fetch(url)).blob().catch(() => null);
      if (over) return;
      setPassing(url);
      timer = window.setTimeout(async () => { if (blob) await judge(await asBase64(blob)); if (!over) timer = window.setTimeout(step, 1500); }, 700);
    };
    void step();
    return () => { over = true; clearTimeout(timer); };
  }, [source, running, names, p.code, judge]);

  useEffect(() => {
    if (source !== 'camera' || state !== 'on' || !auto || !running) return;
    const now = stillness();
    const timer = setInterval(() => { const small = snap(48); if (small && now(small.getContext('2d')!.getImageData(0, 0, 48, 48).data)) void judge(photo()); }, 180);
    return () => clearInterval(timer);
  }, [source, state, snap, photo, auto, running, judge]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.code === 'Space' && source === 'camera' && !(e.target as HTMLElement).closest('input, button, a, select')) { e.preventDefault(); void judge(photo()); } };
    window.addEventListener('keydown', key);
    return () => window.removeEventListener('keydown', key);
  }, [source, photo, judge]);

  const last = looks[0];
  const count = (v: Look['verdict']) => looks.filter((l) => l.verdict === v).length;
  const all = count('good') + count('bad');
  const Icon = last?.verdict === 'good' ? CircleCheck : last?.verdict === 'bad' ? CircleX : Eye;
  return <div className="station"><section className="scene">
    {source === 'belt' ? <div className="belt" key={passing ?? ''}><View src={passing ?? undefined} alt={w.t('live.passing')} tone={undefined} /></div> : <View alt=""><video ref={camera.video} playsInline muted aria-label={w.t('live.camera')} />{camera.state !== 'on' && <p className="over">{w.t(camera.state === 'refused' ? 'live.refused' : 'live.asking')}</p>}</View>}
    <div className="controls"><div className="actions">{hasBelt && <div className="tabs"><button aria-pressed={source === 'belt'} onClick={() => setSource('belt')}>{w.t('live.belt')}</button><button aria-pressed={source === 'camera'} onClick={() => setSource('camera')}>{w.t('live.camera')}</button></div>}
      <button className="btn" onClick={() => setRunning(!running)}>{running ? <CirclePause /> : <Play />}{w.t(running ? 'live.pause' : 'live.go')}</button>
      {source === 'camera' && <button className="btn main" disabled={busy || camera.state !== 'on'} onClick={() => judge(camera.photo())}><Camera />{w.t('live.now')}</button>}</div>
      {source === 'camera' && <label className="tick"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />{w.t('live.auto')}</label>}
      <Field label={w.t('live.batch')} hint={w.t('live.batchHint')}><input maxLength={60} value={batch} onChange={(e) => setBatch(e.target.value)} /></Field>{fault && <p className="note bad" role="alert">{fault}</p>}</div></section>
    <section className={`result ${last?.verdict ?? 'none'}`} aria-live="assertive">{last ? <><div className="say"><Icon /><div><strong>{w.t(`verdict.${last.verdict}`)}</strong><span>{last.verdict === 'unsure' ? w.t(`reason.${last.reason!}`) : last.verdict === 'bad' ? last.guess ? w.t('live.probably', { name: last.guess }) : w.t('live.places', { n: last.regions.length }) : w.t('live.level', { n: w.percent(Math.min(last.score, 1)) })}</span></div></div><LookView look={last} /></> : <div className="say"><ScanEye /><div><strong>{w.t('live.wait')}</strong><span>{w.t(source === 'belt' ? 'live.waitBelt' : 'live.waitCamera')}</span></div></div>}</section>
    <aside className="shift"><dl><div><dt>{w.t('live.seen')}</dt><dd>{w.n(looks.length)}</dd></div><div><dt>{w.t('rep.good')}</dt><dd>{all ? w.percent(count('good') / all) : '–'}</dd></div></dl><h2>{w.t('live.stopped')}</h2>{count('bad') + count('unsure') === 0 ? <p className="soft">{w.t('live.none')}</p> : <ul className="strip-list">{looks.filter((l) => l.verdict !== 'good').slice(0, 12).map((l) => <li key={l.id}><Link to={`/findings?look=${l.id}`}><LookView look={l} /><small>{l.verdict === 'unsure' ? w.t('verdict.unsure') : l.guess ?? w.t('verdict.bad')}</small></Link></li>)}</ul>}</aside></div>;
}

export function Live({ demo }: { demo: boolean }) {
  const w = useWords();
  const { id } = useParams();
  const inspector = useInspector();
  const page = useApi<Product>(`/products/${id}`, 3_600_000);
  if (!inspector) return <Navigate to={`/lines/${id}`} replace />;
  return <><Link className="back" to="/lines"><ArrowLeft />{w.t('nav.lines')}</Link><Loaded from={page}>{(p) => p.taughtAt ? <><h1>{p.name}</h1><Station key={p.id} p={p} demo={demo} /></> : <Navigate to={`/lines/${p.id}`} replace />}</Loaded></>;
}
