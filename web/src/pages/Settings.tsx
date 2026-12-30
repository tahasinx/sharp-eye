import { Check, Copy, KeyRound, UserPlus } from 'lucide-react';
import { useState } from 'react';
import { call, useApi, type Key, type Role, type User } from '../api';
import { Dialog, Field, Head, Loaded, submit, useAction, useInspector, useWords } from '../ui';

function UserForm({ user, onClose }: { user?: User; onClose: () => void }) {
  const w = useWords();
  const [form, setForm] = useState({ email: user?.email ?? '', name: user?.name ?? '', role: user?.role ?? ('viewer' as Role), active: user?.active ?? true, password: '' });
  const { busy, run, note } = useAction();
  return <Dialog title={user?.email ?? w.t('user.new')} onClose={onClose}><form onSubmit={submit(() => run(async () => { await call(user ? 'PUT' : 'POST', user ? `/users/${user.id}` : '/users', form); onClose(); }))}>
    {!user && <Field label={w.t('user.email')}><input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>}
    <div className="pair"><Field label={w.t('user.name')}><input required maxLength={100} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field><Field label={w.t('user.role')}><select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}><option value="inspector">{w.t('role.inspector')}</option><option value="viewer">{w.t('role.viewer')}</option></select></Field></div>
    <Field label={w.t('user.password')} hint={w.t(user ? 'user.passwordKeep' : 'user.passwordHint')}><input type="password" autoComplete="new-password" required={!user} minLength={10} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
    {user && <label className="tick"><input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} />{w.t('user.active')}</label>}
    <div className="actions"><button className="btn main" disabled={busy}>{w.t('common.save')}</button><button type="button" className="btn" onClick={onClose}>{w.t('common.cancel')}</button></div>{note}</form></Dialog>;
}

function PasswordCard() {
  const w = useWords();
  const [form, setForm] = useState({ current: '', next: '' });
  const { busy, run, note } = useAction();
  return <section className="card"><h2>{w.t('password.title')}</h2><form className="narrow" onSubmit={submit(() => run(async () => { await call('POST', '/auth/password', form); setForm({ current: '', next: '' }); return w.t('common.saved'); }))}><Field label={w.t('password.current')}><input type="password" autoComplete="current-password" required value={form.current} onChange={(e) => setForm({ ...form, current: e.target.value })} /></Field><Field label={w.t('password.next')} hint={w.t('user.passwordHint')}><input type="password" autoComplete="new-password" minLength={10} required value={form.next} onChange={(e) => setForm({ ...form, next: e.target.value })} /></Field><button className="btn main" disabled={busy}>{w.t('common.save')}</button>{note}</form></section>;
}

function Admin() {
  const w = useWords();
  const users = useApi<User[]>('/users');
  const keys = useApi<Key[]>('/keys');
  const [editing, setEditing] = useState<User | 'new' | null>(null);
  const [name, setName] = useState('');
  const [secret, setSecret] = useState('');
  const [copied, setCopied] = useState(false);
  const { busy, run, note } = useAction();
  return <><section className="card"><div className="card-top"><h2>{w.t('user.many')}</h2><button className="btn" onClick={() => setEditing('new')}><UserPlus />{w.t('user.new')}</button></div><Loaded from={users}>{(rows) => <ul className="rows">{rows.map((u) => <li key={u.id}><div><b>{u.name}</b><small>{u.email}</small></div><span className="soft">{u.active ? w.t(`role.${u.role}`) : w.t('user.blocked')}</span><button className="btn" onClick={() => setEditing(u)}>{w.t('common.edit')}</button></li>)}</ul>}</Loaded></section>
    <section className="card"><h2>{w.t('key.many')}</h2><p className="soft">{w.t('key.text')}</p><pre className="code">{`curl ${location.origin}/api/v1/products/CAP-28/looks \\\n  -H "Authorization: Bearer se_…" -H "Content-Type: application/json" \\\n  -d "{\\"batch\\": \\"A7\\", \\"data\\": \\"$(base64 -w0 photo.jpg)\\"}"`}</pre>
      <form className="inline" onSubmit={submit(() => run(async () => { setSecret((await call<{ secret: string }>('POST', '/keys', { name })).secret); setName(''); setCopied(false); }))}><Field label={w.t('key.name')}><input required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} /></Field><button className="btn main" disabled={busy}><KeyRound />{w.t('key.make')}</button></form>{note}
      <Loaded from={keys}>{(rows) => <ul className="rows">{rows.map((k) => <li key={k.id} className={k.revoked ? 'faded' : ''}><div><b>{k.name}</b><small>{k.start}… {k.revoked ? w.t('key.revoked') : k.usedAt ? w.t('key.used', { time: w.moment(k.usedAt) }) : w.t('key.unused')}</small></div>{!k.revoked && <button className="btn" disabled={busy} onClick={() => run(async () => { await call('POST', `/keys/${k.id}/revoke`); })}>{w.t('key.revoke')}</button>}</li>)}</ul>}</Loaded></section>
    {editing && <UserForm user={editing === 'new' ? undefined : editing} onClose={() => setEditing(null)} />}
    {secret && <Dialog title={w.t('key.ready')} onClose={() => setSecret('')}><p className="soft">{w.t('key.readyText')}</p><div className="secret"><input readOnly aria-label={w.t('key.ready')} value={secret} onFocus={(e) => e.target.select()} /><button className="btn main" onClick={() => void navigator.clipboard.writeText(secret).then(() => setCopied(true))}>{copied ? <Check /> : <Copy />}{w.t(copied ? 'common.copied' : 'common.copy')}</button></div><button className="btn" onClick={() => setSecret('')}>{w.t('common.close')}</button></Dialog>}</>;
}

export function Settings() {
  const w = useWords();
  return <><Head title={w.t('nav.settings')} />{useInspector() && <Admin />}<PasswordCard /></>;
}
