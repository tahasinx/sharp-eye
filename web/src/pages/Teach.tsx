import { ArrowLeft, Camera, GraduationCap, ImagePlus, Pencil, Play, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { ApiError, asBase64, call, useApi, type Product, type Status } from '../api';
import { useCamera } from '../camera';
import { Field, Head, Loaded, useAction, useInspector, useWords } from '../ui';
import { View } from '../View';
import { ProductForm } from './Lines';

/** Each dot is a good one, judged by an eye that had not seen it. The gap to the limit is the room for error. */
function Room({ own, strict }: { own: number[]; strict: number }) {
  const w = useWords();
  const at = (v: number) => Math.min(v * strict, 1.35) / 1.35 * 100;
  const over = own.filter((v) => v * strict > 1).length;
  return <figure className="room"><div className="scale" role="img" aria-label={w.t('teach.room', { n: own.length, max: w.percent(Math.max(...own) * strict) })}><i className="ok" style={{ width: `${100 / 1.35}%` }} />{own.map((v, i) => <b key={i} className={v * strict > 1 ? 'out' : ''} style={{ left: `${at(v)}%`, top: `${20 + (i * 37) % 60}%` }} />)}<span style={{ left: `${100 / 1.35}%` }}>{w.t('teach.limit')}</span></div><figcaption className={over ? 'bad' : ''}>{over ? w.t('teach.over', { n: over }) : w.t('teach.roomText')}</figcaption></figure>;
}

function Lesson({ p, status }: { p: Product; status: Status }) {
  const w = useWords();
  const inspector = useInspector();
  const [camera, setCamera] = useState(false);
  const [editing, setEditing] = useState(false);
  const [strict, setStrict] = useState(p.strict);
  const [after, setAfter] = useState(p.reportAfter);
  const cam = useCamera(camera);
  const { busy, run, note } = useAction();
  const n = p.photos.length;
  const add = (files: File[]) => { if (files.length) void run(async () => { for (const f of files) await call('POST', `/products/${p.id}/photos`, { data: await asBase64(f) }); }); };
  const save = (part: Partial<Product>) => run(async () => { await call('PUT', `/products/${p.id}`, { code: p.code, name: p.name, surface: p.surface, strict, reportAfter: after, active: p.active, ...part }); return w.t('common.saved'); });
  return <><Head title={p.name} lead={<>{p.code}. {w.t(p.surface ? 'line.surface' : 'line.shape')}. {p.taughtAt ? w.t('teach.done', { n: p.taughtWith, time: w.moment(p.taughtAt) }) : w.t('teach.notYet')}</>}>{inspector && <>{p.taughtAt && p.active && <Link className="btn main" to={`/lines/${p.id}/live`}><Play />{w.t('line.start')}</Link>}<button className="btn" onClick={() => setEditing(true)}><Pencil />{w.t('common.edit')}</button></>}</Head>
    <div className="lesson"><section className="card"><h2>{w.t('teach.title')}</h2><p className="soft">{w.t('teach.text', { few: status.few })}</p>
      {inspector && <><div className="actions"><label className="btn"><ImagePlus />{w.t('teach.add')}<input type="file" multiple accept="image/jpeg,image/png,image/webp" disabled={busy} onChange={(e) => { add([...(e.target.files ?? [])]); e.target.value = ''; }} /></label><button className="btn" onClick={() => setCamera(!camera)}><Camera />{w.t(camera ? 'teach.cameraOff' : 'teach.camera')}</button><span className="soft">{w.t('teach.count', { n, many: status.many })}</span></div>
        {camera && <div className="snap"><View alt=""><video ref={cam.video} playsInline muted aria-label={w.t('live.camera')} />{cam.state !== 'on' && <p className="over">{w.t(cam.state === 'refused' ? 'live.refused' : 'live.asking')}</p>}</View><button className="btn main big" disabled={busy || cam.state !== 'on'} onClick={() => run(async () => { const data = cam.photo(); if (!data) throw new ApiError('unknown'); await call('POST', `/products/${p.id}/photos`, { data }); })}><Camera />{w.t('teach.snap')}</button></div>}</>}
      {n > 0 && <ul className="photos">{p.photos.map((id, i) => <li key={id}><img src={`/api/photos/${id}`} alt={w.t('teach.photo', { n: i + 1 })} loading="lazy" />{inspector && <button className="btn quiet square" aria-label={w.t('teach.remove', { n: i + 1 })} disabled={busy} onClick={() => run(async () => { await call('DELETE', `/photos/${id}`); })}><Trash2 /></button>}</li>)}</ul>}
      {inspector && <button className="btn main big" disabled={busy || n < status.few} onClick={() => run(async () => { await call('POST', `/products/${p.id}/teach`); return w.t('teach.ready'); })}><GraduationCap />{w.t(busy ? 'teach.busy' : p.taughtAt ? 'teach.again' : 'teach.go')}</button>}{n < status.few && <p className="soft">{w.t('teach.missing', { n: status.few - n })}</p>}{note}</section>
      {p.taughtAt && <aside className="card"><h2>{w.t('teach.how')}</h2><Room own={p.own} strict={strict} />
        <Field label={w.t('teach.strict')} hint={w.t('teach.strictHint')}><input type="range" min={0.5} max={2} step={0.05} disabled={!inspector} value={strict} onChange={(e) => setStrict(e.target.valueAsNumber)} /></Field>
        <Field label={w.t('teach.report')} hint={w.t(status.connected ? 'teach.reportOn' : 'teach.reportOff')}><select disabled={!inspector} value={after} onChange={(e) => setAfter(Number(e.target.value))}>{[0, 1, 2, 3, 5, 8].map((k) => <option key={k} value={k}>{k ? w.t('teach.after', { n: k }) : w.t('teach.never')}</option>)}</select></Field>
        {inspector && <button className="btn main" disabled={busy || (strict === p.strict && after === p.reportAfter)} onClick={() => save({})}>{w.t('common.save')}</button>}</aside>}</div>
    {editing && <ProductForm p={p} onClose={() => setEditing(false)} />}</>;
}
export function Teach({ status }: { status: Status }) {
  const w = useWords();
  const { id } = useParams();
  const page = useApi<Product>(`/products/${id}`, 3_600_000);
  return <><Link className="back" to="/lines"><ArrowLeft />{w.t('nav.lines')}</Link><Loaded from={page}>{(p) => <Lesson key={p.id} p={p} status={status} />}</Loaded></>;
}
