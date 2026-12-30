import { CircleCheck, CircleX, GraduationCap } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import { call, useApi, type Look, type Product } from '../api';
import { Dialog, Field, Head, Loaded, useAction, useInspector, useWords } from '../ui';
import { LookView } from '../View';

function Judge({ look, onClose }: { look: Look; onClose: () => void }) {
  const w = useWords();
  const inspector = useInspector();
  const names = useApi<string[]>(`/names?product=${look.productId}`);
  const [name, setName] = useState(look.name ?? look.guess ?? '');
  const [plain, setPlain] = useState(false);
  const { busy, run, note } = useAction();
  const say = (body: object) => run(async () => { await call('POST', `/looks/${look.id}/truth`, body); onClose(); });
  return <Dialog title={look.product} onClose={onClose} wide><div className="judge"><div><LookView look={look} plain={plain} />{look.heat && <label className="tick"><input type="checkbox" checked={plain} onChange={(e) => setPlain(e.target.checked)} />{w.t('find.plain')}</label>}</div>
    <div className="column"><p className={`verdict ${look.verdict}`}>{w.t(`verdict.${look.verdict}`)}</p><p className="soft">{look.verdict === 'unsure' ? w.t(`reason.${look.reason!}`) : w.t('find.score', { n: Math.round(look.score * 10) / 10 })} {w.moment(look.at)}, {look.by}{look.batch && `, ${look.batch}`}</p>
      {look.truth && <p>{w.t(look.truth === 'bad' ? 'find.saidBad' : 'find.saidGood', { name: look.judgedBy ?? '' })}{look.name && ` ${look.name}`}</p>}
      {inspector && <><Field label={w.t('find.name')} hint={w.t('find.nameHint')}><input list="names" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} /></Field><datalist id="names">{names.data?.map((n) => <option key={n} value={n} />)}</datalist>
        <button className="btn main" disabled={busy} onClick={() => say({ truth: 'bad', name })}><CircleX />{w.t('find.isBad')}</button><button className="btn" disabled={busy} onClick={() => say({ truth: 'good' })}><CircleCheck />{w.t('find.isGood')}</button>{look.verdict === 'bad' && <button className="btn" disabled={busy} onClick={() => say({ truth: 'good', learn: true })}><GraduationCap />{w.t(busy ? 'teach.busy' : 'find.learn')}</button>}</>}{note}<button className="link" onClick={onClose}>{w.t('common.close')}</button></div></div></Dialog>;
}

function Wall({ query, wanted, onOpen }: { query: string; wanted: number | null; onOpen: (l: Look) => void }) {
  const w = useWords();
  const page = useApi<Look[]>(`/looks?${query}`);
  const [more, setMore] = useState<Look[]>([]);
  const [end, setEnd] = useState(false);
  const { busy, run, note } = useAction();
  useEffect(() => { const hit = wanted && page.data?.find((l) => l.id === wanted); if (hit) onOpen(hit); }, [wanted, page.data, onOpen]);
  return <Loaded from={page}>{(first) => {
    const rows = [...first, ...more.filter((m) => first.every((f) => f.id !== m.id))];
    return rows.length === 0 ? <p className="empty"><CircleCheck />{w.t('find.none')}</p> : <><ul className="wall">{rows.map((l) => <li key={l.id}><button onClick={() => onOpen(l)}><LookView look={l} /><b className={l.truth ?? l.verdict}>{l.name ?? (l.truth ? w.t(`verdict.${l.truth}`) : l.verdict === 'unsure' ? w.t(`reason.${l.reason!}`) : l.guess ? `${l.guess}?` : w.t(`verdict.${l.verdict}`))}</b><small>{l.product}<br />{w.moment(l.at)}{l.batch && `, ${l.batch}`}</small></button></li>)}</ul>
      {!end && rows.length >= 60 && <button className="btn" disabled={busy} onClick={() => run(async () => { const next = await call<Look[]>('GET', `/looks?${query}&before=${rows[rows.length - 1]!.id}`); setMore([...more, ...next]); setEnd(next.length < 60); })}>{w.t('find.older')}</button>}{note}</>;
  }}</Loaded>;
}

export function Findings() {
  const w = useWords();
  const [params, setParams] = useSearchParams();
  const products = useApi<Product[]>('/products');
  const [show, setShow] = useState<'open' | 'bad' | 'unsure' | 'all'>(params.get('look') ? 'all' : 'open');
  const [product, setProduct] = useState('');
  const [open, setOpen] = useState<Look | null>(null);
  const query = new URLSearchParams([...(show === 'all' ? [] : show === 'open' ? [['verdict', 'bad'], ['open', 'true']] : [['verdict', show]]), ...(product ? [['product', product]] : [])] as [string, string][]).toString();
  const close = () => { setOpen(null); if (params.get('look')) setParams({}, { replace: true }); };
  return <><Head title={w.t('nav.findings')} lead={w.t('find.lead')} /><div className="filters"><div className="tabs">{(['open', 'bad', 'unsure', 'all'] as const).map((s) => <button key={s} aria-pressed={show === s} onClick={() => setShow(s)}>{w.t(`find.${s}`)}</button>)}</div><select aria-label={w.t('find.product')} value={product} onChange={(e) => setProduct(e.target.value)}><option value="">{w.t('find.every')}</option>{products.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></div>
    <Wall key={query} query={query} wanted={params.get('look') ? Number(params.get('look')) : null} onOpen={setOpen} />{open && <Judge key={open.id} look={open} onClose={close} />}</>;
}
