import { useApi, type Report, type Score } from '../api';
import { Head, Loaded, useWords } from '../ui';

export function ScorePage() {
  const w = useWords();
  const page = useApi<Score>('/model');
  const here = useApi<Report>('/report?days=92');
  return <><Head title={w.t('score.title')} lead={w.t('score.lead')} />
    <Loaded from={here}>{({ judged: j }) => <section className="card"><h2>{w.t('score.here')}</h2>{j.all === 0 ? <p className="soft">{w.t('score.hereNone')}</p> : <dl className="figures plain"><div><dt>{w.t('score.right')}</dt><dd>{w.t('rep.of', { n: j.right, all: j.all })}</dd></div><div><dt>{w.t('rep.falseAlarms')}</dt><dd>{w.n(j.falseAlarms)}</dd></div><div><dt>{w.t('score.missed')}</dt><dd>{w.n(j.missed)}</dd><small>{w.t('score.missedText')}</small></div></dl>}</section>}</Loaded>
    <Loaded from={page}>{(r) => <><section className="card"><h2>{w.t('score.test')}</h2><p className="soft">{w.t('score.testText', { good: r.good, damaged: r.damaged, faint: r.faint_ones, taught: r.taught })}</p>
      <dl className="figures plain"><div><dt>{w.t('score.found')}</dt><dd>{w.percent(r.found)}</dd><small>{w.t('score.simple', { n: w.percent(r.plain_found) })}</small></div><div><dt>{w.t('score.faint')}</dt><dd>{w.percent(r.faint)}</dd><small>{w.t('score.simple', { n: w.percent(r.plain_faint) })}</small></div><div><dt>{w.t('score.false')}</dt><dd>{w.percent(r.false)}</dd><small>{w.t('score.simple', { n: w.percent(r.plain_false) })}</small></div><div><dt>{w.t('score.named')}</dt><dd>{w.percent(r.named)}</dd><small>{w.t('score.namedText')}</small></div></dl></section>
      <section className="card"><h2>{w.t('score.faintBy')}</h2><p className="soft">{w.t('score.faintText')}</p><ul className="pairs">{(['cap', 'label', 'plate', 'cloth'] as const).map((k) => <li key={k}><span>{w.t(`goods.${k}`)}</span><div><i style={{ width: `${r.products[k].faint * 100}%` }} /><b>{w.percent(r.products[k].faint)}</b></div><div><i className="rule" style={{ width: `${r.products[k].plain_faint * 100}%` }} /><b>{w.percent(r.products[k].plain_faint)}</b></div></li>)}</ul><p className="legend"><i className="key" />{w.t('score.this')}<i className="key rule" />{w.t('score.plain')}</p></section>
      <section className="card"><h2>{w.t('score.careful')}</h2><ul className="plain-list">{(['score.c1', 'score.c2', 'score.c3', 'score.c4'] as const).map((k) => <li key={k}>{w.t(k)}</li>)}</ul></section></>}</Loaded></>;
}
