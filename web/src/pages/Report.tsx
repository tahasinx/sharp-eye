import { CircleCheck, Send } from 'lucide-react';
import { useState } from 'react';
import { useApi, type Product, type Report, type Status } from '../api';
import { Head, Loaded, Tag, useWords } from '../ui';

export const ticks = (max: number) => { const step = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find((s) => max / s <= 4) ?? 10_000; return Array.from({ length: Math.ceil(Math.max(max, 1) / step) + 1 }, (_, i) => i * step); };

export function ReportPage({ status }: { status: Status }) {
  const w = useWords();
  const products = useApi<Product[]>('/products');
  const [product, setProduct] = useState('');
  const [days, setDays] = useState(14);
  const page = useApi<Report>(`/report?days=${days}${product ? `&product=${product}` : ''}`);
  return <><Head title={w.t('nav.report')} lead={w.t('rep.lead')} /><div className="filters"><select aria-label={w.t('find.product')} value={product} onChange={(e) => setProduct(e.target.value)}><option value="">{w.t('find.every')}</option>{products.data?.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select><div className="tabs">{[7, 14, 30].map((d) => <button key={d} aria-pressed={days === d} onClick={() => setDays(d)}>{w.t('rep.days', { n: d })}</button>)}</div></div>
    <Loaded from={page}>{(r) => {
      const sum = (k: 'good' | 'bad' | 'unsure') => r.days.reduce((s, d) => s + d[k], 0);
      const all = sum('good') + sum('bad'), axis = ticks(Math.max(...r.days.map((d) => d.bad))), top = axis[axis.length - 1]!;
      return <><dl className="figures"><div><dt>{w.t('rep.seen')}</dt><dd>{w.n(all + sum('unsure'))}</dd></div><div><dt>{w.t('rep.good')}</dt><dd>{all ? w.percent(sum('good') / all) : '–'}</dd></div><div><dt>{w.t('rep.bad')}</dt><dd>{w.n(sum('bad'))}</dd></div><div><dt>{w.t('rep.falseAlarms')}</dt><dd>{w.t('rep.of', { n: r.judged.falseAlarms, all: r.judged.all })}</dd><small>{w.t('rep.judged')}</small></div></dl>
        <div className="halves"><section className="card"><h2>{w.t('rep.chart')}</h2><div className="chart"><div className="axis" aria-hidden="true">{axis.map((a) => <span key={a}>{w.n(a)}</span>)}</div><div className="cols" style={{ '--ticks': axis.length - 1 } as React.CSSProperties}>{r.days.map((d) => <button key={d.day} aria-label={w.t('rep.day', { day: w.fullDay(d.day), bad: d.bad, all: d.good + d.bad })}><i style={{ height: `${(d.bad / top) * 100}%` }} /><span className="tip" aria-hidden="true"><b>{w.day(d.day)}</b><span>{w.t('rep.bad')} <b>{w.n(d.bad)}</b></span><span>{w.t('rep.seen')} <b>{w.n(d.good + d.bad)}</b></span></span></button>)}</div><div className="ends" aria-hidden="true">{r.days.map((d, i) => <span key={d.day}>{i % Math.ceil(r.days.length / 7) === 0 && w.day(d.day)}</span>)}</div></div></section>
          <section className="card"><h2>{w.t('rep.names')}</h2>{r.names.length === 0 ? <p className="soft">{w.t('rep.noNames')}</p> : <ul className="bars">{r.names.map((n) => <li key={n.name}><span>{n.name || w.t('rep.nameless')}</span><span className="track"><i style={{ width: `${(n.count / r.names[0]!.count) * 100}%` }} /></span><b>{w.n(n.count)}</b></li>)}</ul>}</section>
          <section className="card"><h2>{w.t('rep.batches')}</h2>{r.batches.length === 0 ? <p className="soft">{w.t('rep.noBatches')}</p> : <div className="scroll"><table><thead><tr><th>{w.t('live.batch')}</th><th>{w.t('find.product')}</th><th className="num">{w.t('rep.bad')}</th><th className="num">{w.t('rep.good')}</th></tr></thead><tbody>{r.batches.map((b) => <tr key={`${b.productId}${b.batch}`}><td><b>{b.batch}</b></td><td>{products.data?.find((p) => p.id === b.productId)?.name}</td><td className={`num ${b.bad ? 'bad' : ''}`}>{w.n(b.bad)}</td><td className="num">{b.good + b.bad ? w.percent(b.good / (b.good + b.bad)) : '–'}</td></tr>)}</tbody></table></div>}</section>
          <section className="card"><h2>{w.t('rep.notices')}</h2><p className="soft">{w.t(status.connected ? 'teach.reportOn' : 'teach.reportOff')}</p>{r.notices.length > 0 && <ul className="rows">{r.notices.map((n) => <li key={n.id}><div><b>{w.t('rep.notice', { bad: n.bad, seen: n.seen, batch: n.batch || '–' })}</b><small>{n.product}, {w.moment(n.at)}</small></div>{n.sent && n.number ? <Tag tone="good" icon={CircleCheck}>{w.t('rep.issue', { n: n.number })}</Tag> : n.sent === false && <Tag tone="warn" icon={Send}>{w.t('rep.sending')}</Tag>}</li>)}</ul>}</section></div></>;
    }}</Loaded></>;
}
