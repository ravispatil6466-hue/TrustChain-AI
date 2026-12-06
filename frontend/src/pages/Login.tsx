import { useState, type FormEvent } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../services/auth'
import { errorMessage } from '../services/api'
import { Button, ErrorBanner, Field, inputCls } from '../components/ui'
import { Icon } from '../components/Icons'

type Mode = 'login' | 'register'
interface Errors { username?: string; password?: string; confirm?: string }

export function validate(mode: Mode, username: string, password: string, confirm: string): Errors {
  const e: Errors = {}
  if (!username.trim()) e.username = 'Enter your username.'
  else if (mode === 'register' && (username.length < 3 || username.length > 50)) e.username = 'Use 3 to 50 characters.'
  else if (mode === 'register' && !/^[A-Za-z0-9_.-]+$/.test(username)) e.username = 'Use letters, digits, dot, dash or underscore only.'
  if (!password) e.password = 'Enter your password.'
  else if (mode === 'register' && password.length < 8) e.password = 'Use at least 8 characters.'
  else if (mode === 'register' && new TextEncoder().encode(password).length > 72) e.password = 'Use at most 72 bytes.'
  if (mode === 'register' && confirm !== password) e.confirm = 'The passwords do not match.'
  return e
}

export default function Login() {
  const { user, login, register, sessionExpired } = useAuth()
  const nav = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/'
  const [mode, setMode] = useState<Mode>('login')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [show, setShow] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  if (user) return <Navigate to={from} replace />

  async function submit(e: FormEvent) {
    e.preventDefault()
    const v = validate(mode, username, password, confirm)
    setErrors(v); setError('')
    if (Object.keys(v).length) return
    setBusy(true)
    try { await (mode === 'login' ? login : register)(username.trim(), password); nav(from, { replace: true }) }
    catch (err) { setError(errorMessage(err)) } finally { setBusy(false) }
  }
  const swap = () => { setMode(mode === 'login' ? 'register' : 'login'); setErrors({}); setError(''); setConfirm('') }
  const aria = (id: string, bad?: string) => ({ 'aria-invalid': bad ? true : undefined, 'aria-describedby': bad ? `${id}-err` : undefined })
  return (
    <div className="grid min-h-screen md:grid-cols-2">
      <div className="hidden flex-col justify-between bg-navy-950 p-12 text-slate-200 md:flex">
        <p className="flex items-center gap-2 text-lg font-semibold text-white"><Icon name="shield" className="h-6 w-6" />TrustChain AI</p>
        <div>
          <p className="max-w-md text-3xl font-semibold leading-tight text-white">Every decision, traced back to the document line that justified it.</p>
          <ul className="mt-6 max-w-md space-y-2 text-sm text-slate-400">
            <li>Evidence extracted with provenance and confidence</li><li>Contradictions and missing documents found before payment</li><li>A tamper-evident audit trail for every action</li>
          </ul>
        </div>
        <p className="text-xs text-slate-500">Demonstration build. All sample data is synthetic.</p>
      </div>
      <div className="flex items-center justify-center bg-mist p-6">
        <form onSubmit={submit} noValidate aria-label={mode === 'login' ? 'Sign in' : 'Create account'} className="page-enter w-full max-w-sm space-y-4 rounded-xl border border-line bg-white p-6 shadow-sm">
          <h1 className="text-2xl font-semibold text-navy-900">{mode === 'login' ? 'Sign in' : 'Create account'}</h1>
          {sessionExpired && mode === 'login' && <p role="status" className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">Your session expired. Please sign in again.</p>}
          {mode === 'register' && <p className="text-sm text-slate-500">The first account created becomes the administrator.</p>}
          {error && <ErrorBanner message={error} />}
          <Field id="username" label="Username" error={errors.username}>
            <input id="username" className={inputCls} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoFocus {...aria('username', errors.username)} />
          </Field>
          <Field id="password" label="Password" error={errors.password} hint={mode === 'register' ? 'At least 8 characters.' : undefined}>
            <div className="relative">
              <input id="password" type={show ? 'text' : 'password'} className={`${inputCls} pr-10`} value={password} onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'} {...aria('password', errors.password)} />
              <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'} className="absolute inset-y-0 right-0 mt-1 px-3 text-slate-500 hover:text-slate-800"><Icon name={show ? 'eyeoff' : 'eye'} className="h-4 w-4" /></button>
            </div>
          </Field>
          {mode === 'register' && (
            <Field id="confirm" label="Confirm password" error={errors.confirm}>
              <input id="confirm" type={show ? 'text' : 'password'} className={inputCls} value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" {...aria('confirm', errors.confirm)} />
            </Field>)}
          <Button type="submit" loading={busy} className="w-full">{mode === 'login' ? 'Sign in' : 'Create account'}</Button>
          <button type="button" className="text-sm text-signal hover:underline" onClick={swap}>{mode === 'login' ? 'Need an account? Register' : 'Have an account? Sign in'}</button>
        </form>
      </div>
    </div>
  )
}
