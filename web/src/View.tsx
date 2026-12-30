import type { ReactNode } from 'react';
import type { Look, Region } from './api';
import { useWords } from './ui';

/** What the camera sees, in the corners of a viewfinder. Damage is ringed where it was found. */
export function View({ src, heat, regions = [], tone, alt, children }: { src?: string; heat?: string; regions?: Region[]; tone?: 'good' | 'bad' | 'unsure'; alt: string; children?: ReactNode }) {
  return <div className={`view ${tone ?? ''}`}>{src && <img src={src} alt={alt} />}{heat && <img className="heat" src={heat} alt="" />}{children}
    {regions.length > 0 && <svg viewBox="0 0 100 100" aria-hidden="true">{regions.slice(0, 4).map((r, i) => <rect key={i} x={r.x * 100 - 2} y={r.y * 100 - 2} width={r.w * 100 + 4} height={r.h * 100 + 4} rx="1.5" />)}</svg>}
    <i /><i /><i /><i /></div>;
}
export function LookView({ look, plain }: { look: Look; plain?: boolean }) {
  const w = useWords();
  return <View src={`/api/looks/${look.id}/picture`} heat={look.heat && !plain ? `/api/looks/${look.id}/heat` : undefined} regions={plain ? [] : look.regions} tone={look.truth ?? look.verdict} alt={w.t('look.alt', { product: look.product, verdict: w.t(`verdict.${look.truth ?? look.verdict}`) })} />;
}
