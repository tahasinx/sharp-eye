import { GraduationCap, Play, Plus } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { call, useApi, type Product } from '../api';
import { Dialog, Field, Head, Loaded, submit, useAction, useInspector, useWords } from '../ui';
import { View } from '../View';

export function ProductForm({ p, onClose }: { p?: Product; onClose: () => void }) {
  const w = useWords();
  const go = useNavigate();
  const [form, setForm] = useState({ code: p?.code ?? '', name: p?.name ?? '', surface: p?.surface ?? false, strict: p?.strict ?? 1, reportAfter: p?.reportAfter ?? 3, active: p?.active ?? true });
  const { busy, run, note } = useAction();
  return <Dialog title={w.t(p ? 'line.edit' : 'line.new')} onClose={onClose}><form onSubmit={submit(() => run(async () => { const id = await call<number>(p ? 'PUT' : 'POST', p ? `/products/${p.id}` : '/products', form); onClose(); if (!p) void go(`/lines/${id}`); }))}>
    <div className="pair"><Field label={w.t('line.code')} hint={w.t('line.codeHint')}><input required autoFocus={!p} disabled={!!p} maxLength={40} className="upper" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} /></Field><Field label={w.t('user.name')}><input required maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field></div>
    <fieldset><legend>{w.t('line.what')}</legend>{([false, true] as const).map((surface) => <label key={String(surface)} className="option"><input type="radio" name="surface" checked={form.surface === surface} onChange={() => setForm({ ...form, surface })} /><span><b>{w.t(surface ? 'line.surface' : 'line.shape')}</b><small>{w.t(surface ? 'line.surfaceText' : 'line.shapeText')}</small></span></label>)}</fieldset>
    {p && <label className="tick"><input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} />{w.t('line.active')}</label>}
    <div className="actions"><button className="btn main" disabled={busy}>{w.t('common.save')}</button><button type="button" className="btn" onClick={onClose}>{w.t('common.cancel')}</button></div>{note}</form></Dialog>;
}

export function Lines() {
  const w = useWords();
  const inspector = useInspector();
  const list = useApi<Product[]>('/products');
  const [adding, setAdding] = useState(false);
  return <><Head title={w.t('nav.lines')} lead={w.t('line.lead')}>{inspector && <button className="btn main" onClick={() => setAdding(true)}><Plus />{w.t('line.new')}</button>}</Head>
    <Loaded from={list}>{(rows) => rows.length === 0 ? <p className="empty">{w.t('line.none')}</p> : <ul className="lines">{rows.map((p) => {
      const all = p.good + p.bad;
      return <li key={p.id} className={p.active ? '' : 'faded'}><View src={p.last ? `/api/looks/${p.last}/picture` : p.photos[0] ? `/api/photos/${p.photos[0]}` : undefined} alt="" /><div><small>{p.code}</small><h2><Link to={`/lines/${p.id}`}>{p.name}</Link></h2>
        {p.taughtAt ? <><p className="rate">{all ? w.percent(p.good / all) : '–'}<small>{w.t('line.good')}</small></p><div className="strip" aria-hidden="true"><i className="good" style={{ flex: p.good }} /><i className="bad" style={{ flex: p.bad }} /><i className="unsure" style={{ flex: p.unsure }} /></div><small>{w.t('line.counts', { good: p.good, bad: p.bad, unsure: p.unsure })}</small></> : <p className="soft">{w.t('line.untaught', { n: p.photos.length })}</p>}
        <div className="actions">{inspector && p.taughtAt && p.active && <Link className="btn main" to={`/lines/${p.id}/live`}><Play />{w.t('line.start')}</Link>}<Link className="btn" to={`/lines/${p.id}`}><GraduationCap />{w.t(p.taughtAt ? 'line.open' : 'line.teach')}</Link></div></div></li>;
    })}</ul>}</Loaded>{adding && <ProductForm onClose={() => setAdding(false)} />}</>;
}
