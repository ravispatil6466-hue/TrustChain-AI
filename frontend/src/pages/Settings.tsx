import { useEffect, useState, type FormEvent } from 'react'
import { authApi, errorMessage, settingsApi } from '../services/api'
import { useAuth } from '../services/auth'
import type { GeminiTest, SystemInfo } from '../types'
import { Button, Card, ErrorBanner, Field, LinkButton, PageHeader, Skeleton, inputCls } from '../components/ui'
import { useToast } from '../components/Toast'
import { fmtDate } from '../utils/format'

export function validatePassword(current: string, next: string, confirm: string) {
  const e: { current?: string; next?: string; confirm?: string } = {}
  if (!current) e.current = 'Enter your current password.'
  if (next.length < 8) e.next = 'Use at least 8 characters.'
  else if (new TextEncoder().encode(next).length > 72) e.next = 'Use at most 72 bytes.'
  else if (next === current) e.next = 'The new password must differ from the current one.'
  if (confirm !== next) e.confirm = 'The passwords do not match.'
  return e
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <div className="flex justify-between gap-4 border-t border-line py-2 text-sm first:border-0"><dt className="text-slate-500">{k}</dt><dd className="text-right font-medium text-slate-900">{v}</dd></div>
}

export default function Settings() {
  const { user, expiresAt } = useAuth()
  const notify = useToast()
  const [sys, setSys] = useState<SystemInfo | null>(null)
  const [sysErr, setSysErr] = useState('')
  const [cur, setCur] = useState('')
  const [next, setNext] = useState('')
  const [conf, setConf] = useState('')
  const [errs, setErrs] = useState<ReturnType<typeof validatePassword>>({})
  const [pwErr, setPwErr] = useState('')
  const [pwBusy, setPwBusy] = useState(false)
  const [test, setTest] = useState<GeminiTest | null>(null)
  const [testBusy, setTestBusy] = useState(false)
  const [testErr, setTestErr] = useState('')
  useEffect(() => { settingsApi.system().then(setSys).catch((e) => setSysErr(errorMessage(e))) }, [])

  async function changePassword(e: FormEvent) {
    e.preventDefault()
    const v = validatePassword(cur, next, conf)
    setErrs(v); setPwErr('')
    if (Object.keys(v).length) return
    setPwBusy(true)
    try { await authApi.changePassword(cur, next); notify('success', 'Password changed'); setCur(''); setNext(''); setConf('') }
    catch (x) { setPwErr(errorMessage(x)) } finally { setPwBusy(false) }
  }
  async function runTest() {
    setTestErr(''); setTestBusy(true)
    try { setTest(await settingsApi.geminiTest()) } catch (x) { setTestErr(errorMessage(x)) } finally { setTestBusy(false) }
  }
  if (!user) return null
  const aria = (id: string, bad?: string) => ({ 'aria-invalid': bad ? true : undefined, 'aria-describedby': bad ? `${id}-err` : undefined })
  return (
    <>
      <PageHeader title="Settings" sub="Your account, security and the system configuration this installation is running with." />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Profile" id="profile">
          <dl><Row k="Username" v={user.username} /><Row k="Role" v={<span className="capitalize">{user.role}</span>} /><Row k="Member since" v={fmtDate(user.created_at)} />
            <Row k="Session ends" v={expiresAt ? fmtDate(new Date(expiresAt * 1000).toISOString()) : 'when you sign out'} /></dl>
          {user.role === 'admin' && <div className="mt-3 flex gap-2"><LinkButton to="/team" variant="secondary">Manage team</LinkButton><LinkButton to="/policies" variant="secondary">Manage policies</LinkButton></div>}
        </Card>
        <Card title="Change password" id="password">
          <form onSubmit={changePassword} noValidate aria-label="Change password" className="space-y-3">
            {pwErr && <ErrorBanner message={pwErr} />}
            <Field id="cur" label="Current password" error={errs.current}><input id="cur" type="password" autoComplete="current-password" className={inputCls} value={cur} onChange={(e) => setCur(e.target.value)} {...aria('cur', errs.current)} /></Field>
            <Field id="new" label="New password" error={errs.next} hint="At least 8 characters."><input id="new" type="password" autoComplete="new-password" className={inputCls} value={next} onChange={(e) => setNext(e.target.value)} {...aria('new', errs.next)} /></Field>
            <Field id="conf" label="Confirm new password" error={errs.confirm}><input id="conf" type="password" autoComplete="new-password" className={inputCls} value={conf} onChange={(e) => setConf(e.target.value)} {...aria('conf', errs.confirm)} /></Field>
            <Button type="submit" loading={pwBusy}>Change password</Button>
          </form>
        </Card>
        <Card title="System" id="system">
          {sysErr ? <ErrorBanner message={sysErr} /> : !sys ? <div className="space-y-2"><Skeleton className="h-5" /><Skeleton className="h-5" /><Skeleton className="h-5" /></div> : (
            <dl>
              <Row k="Version" v={sys.app_version} /><Row k="Database" v={sys.database} />
              <Row k="Vector search" v={sys.retrieval.vector_backend} />
              <Row k="Upload limit" v={`${sys.limits.max_upload_mb} MB (${sys.limits.allowed_extensions.join(' ')})`} />
              <Row k="Session length" v={`${sys.limits.token_minutes} minutes`} />
              <Row k="Policies enabled" v={`${sys.policies.enabled} of ${sys.policies.total}`} />
              <Row k="Calibration needs" v={`${sys.calibration.min_samples} outcomes`} />
            </dl>)}
        </Card>
        <Card title="Gemini AI" id="gemini">
          {!sys ? <Skeleton className="h-16" /> : (
            <>
              <dl><Row k="API key" v={sys.gemini.configured ? <span className="text-emerald-700">configured</span> : <span className="text-amber-700">not set (deterministic mode)</span>} />
                <Row k="Model" v={sys.gemini.model} /><Row k="Embedding model" v={sys.gemini.embedding_model} /><Row k="Thinking level" v={sys.gemini.thinking_level} /></dl>
              <p className="mt-2 text-xs text-slate-500">The key is stored only on the server. It is never sent to this page.</p>
              {user.role === 'admin' ? <Button className="mt-3" variant="secondary" loading={testBusy} onClick={runTest}>Test Gemini connection</Button> : <p className="mt-3 text-xs text-slate-500">Only administrators can run the connection test.</p>}
              {testErr && <div className="mt-3"><ErrorBanner message={testErr} /></div>}
              {test && (
                <div role="status" className={`mt-3 rounded-md border p-3 text-sm ${test.ok ? 'border-emerald-300 bg-emerald-50 text-emerald-900' : 'border-amber-300 bg-amber-50 text-amber-900'}`}>
                  <p className="font-medium">{test.message}</p>
                  <ul className="mt-1 space-y-1 text-xs">{test.checks.map((c) => <li key={c.name}>{c.ok ? 'OK' : 'FAILED'} · {c.name} ({c.model}) · {c.latency_ms} ms{c.error ? ` · ${c.error}` : ''}{c.cost_usd !== undefined ? ` · est. $${c.cost_usd.toFixed(5)}` : ''}</li>)}</ul>
                </div>)}
            </>)}
        </Card>
      </div>
    </>
  )
}
