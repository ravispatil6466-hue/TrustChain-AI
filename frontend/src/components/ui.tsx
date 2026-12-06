import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Icon, type IconName } from './Icons'
import type { DocStatus, Outcome } from '../types'

const STATUS_STYLE: Record<DocStatus, string> = {
  PROCESSED: 'bg-emerald-50 text-emerald-800 ring-emerald-600/20',
  UNSUPPORTED: 'bg-amber-50 text-amber-800 ring-amber-600/20',
  FAILED: 'bg-red-50 text-red-800 ring-red-600/20',
}
export function StatusBadge({ status }: { status: DocStatus }) {
  return <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${STATUS_STYLE[status]}`}>{status.toLowerCase()}</span>
}
export function ErrorBanner({ message }: { message: string }) {
  return <div role="alert" className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{message}</div>
}
export function Empty({ title, hint }: { title: string; hint: string }) {
  return <div className="rounded-lg border border-dashed border-line bg-white px-6 py-12 text-center"><p className="font-medium">{title}</p><p className="mt-1 text-sm text-slate-500">{hint}</p></div>
}
export function Loading({ label = 'Loading' }: { label?: string }) {
  return <p role="status" className="flex items-center gap-2 py-8 text-sm text-slate-500"><Spinner />{label}…</p>
}
export function PageHeader({ title, sub, action }: { title: string; sub?: string; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3 page-enter">
      <div><h1 className="text-2xl font-semibold tracking-tight text-navy-900">{title}</h1>{sub && <p className="mt-1 text-sm text-slate-500">{sub}</p>}</div>
      {action}
    </div>
  )
}
export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  return (
    <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
      <span>{total} total</span>
      <div className="flex items-center gap-2">
        <button className="rounded border border-line bg-white px-3 py-1 disabled:opacity-40" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <span>Page {page} of {pages}</span>
        <button className="rounded border border-line bg-white px-3 py-1 disabled:opacity-40" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>
  )
}

const OUTCOME_STYLE: Record<Outcome, string> = {
  APPROVE: 'bg-emerald-50 text-emerald-800 ring-emerald-600/20', REVIEW: 'bg-amber-50 text-amber-900 ring-amber-600/30', REJECT: 'bg-red-50 text-red-800 ring-red-600/20',
}
export function DecisionBadge({ decision }: { decision: Outcome }) {
  return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${OUTCOME_STYLE[decision]}`}>{decision}</span>
}
const LEVEL_STYLE: Record<string, string> = {
  LOW: 'bg-emerald-50 text-emerald-800', MEDIUM: 'bg-amber-50 text-amber-900', HIGH: 'bg-red-50 text-red-800', CRITICAL: 'bg-red-100 text-red-900',
  PASS: 'bg-emerald-50 text-emerald-800', FAIL: 'bg-red-50 text-red-800', INSUFFICIENT_EVIDENCE: 'bg-amber-50 text-amber-900', NOT_APPLICABLE: 'bg-slate-100 text-slate-600',
}
export function Level({ value }: { value: string }) {
  return <span className={`inline-flex rounded px-1.5 py-0.5 text-xs font-medium ${LEVEL_STYLE[value] ?? 'bg-slate-100 text-slate-700'}`}>{value.replace(/_/g, ' ').toLowerCase()}</span>
}
export function Card({ title, children, id }: { title: string; children: ReactNode; id?: string }) {
  return <section aria-labelledby={id} className="mb-6 rounded-lg border border-line bg-white p-4"><h2 id={id} className="mb-3 font-medium text-navy-900">{title}</h2>{children}</section>
}

export const inputCls = 'mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-sm text-slate-900 shadow-sm transition-colors placeholder:text-slate-400 hover:border-slate-400 focus:border-signal disabled:bg-slate-50 disabled:text-slate-500 aria-[invalid=true]:border-red-500'

export function Spinner({ className = 'h-4 w-4' }: { className?: string }) {
  return <svg aria-hidden="true" className={`animate-spin ${className}`} viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity=".25" strokeWidth="3" /><path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" /></svg>
}

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost'
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-navy-900 text-white hover:bg-navy-700 focus-visible:outline-signal',
  secondary: 'border border-line bg-white text-slate-800 hover:bg-slate-50',
  danger: 'bg-red-700 text-white hover:bg-red-800',
  ghost: 'text-slate-700 hover:bg-slate-100',
}
export function Button({ variant = 'primary', loading, children, className = '', disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean }) {
  return (
    <button {...rest} disabled={disabled || loading} aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}>
      {loading && <Spinner />}{children}
    </button>
  )
}
export function LinkButton({ to, children, variant = 'primary' }: { to: string; children: ReactNode; variant?: Variant }) {
  return <Link to={to} className={`inline-flex items-center justify-center gap-2 rounded-md px-4 py-2 text-sm font-medium transition-colors ${VARIANTS[variant]}`}>{children}</Link>
}

/** Label + control + hint/error wired together for screen readers. */
export function Field({ id, label, error, hint, children }: { id: string; label: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="text-sm font-medium text-slate-800">{label}</label>
      {children}
      {hint && !error && <p id={`${id}-hint`} className="mt-1 text-xs text-slate-500">{hint}</p>}
      {error && <p id={`${id}-err`} role="alert" className="mt-1 text-xs font-medium text-red-700">{error}</p>}
    </div>
  )
}

export function SearchBox({ value, onChange, label, placeholder }: { value: string; onChange: (v: string) => void; label: string; placeholder?: string }) {
  return (
    <div className="min-w-56 grow">
      <label htmlFor={`sb-${label}`} className="sr-only">{label}</label>
      <div className="relative">
        <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-slate-400"><Icon name="search" className="h-4 w-4" /></span>
        <input id={`sb-${label}`} type="search" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder ?? label}
          className="w-full rounded-md border border-line bg-white py-2 pl-9 pr-3 text-sm shadow-sm placeholder:text-slate-400 hover:border-slate-400 focus:border-signal" />
      </div>
    </div>
  )
}
export function FilterSelect({ label, value, onChange, children }: { label: string } & Pick<InputHTMLAttributes<HTMLSelectElement>, 'value'> & { onChange: (v: string) => void; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={`fs-${label}`} className="sr-only">{label}</label>
      <select id={`fs-${label}`} value={value} onChange={(e) => onChange(e.target.value)} className="rounded-md border border-line bg-white px-2.5 py-2 text-sm shadow-sm hover:border-slate-400">{children}</select>
    </div>
  )
}
export function Toolbar({ children }: { children: ReactNode }) {
  return <div className="mb-4 flex flex-wrap items-center gap-3">{children}</div>
}
export function TableWrap({ children }: { children: ReactNode }) {
  return <div className="relative overflow-x-auto rounded-lg border border-line bg-white shadow-sm" tabIndex={0} role="region" aria-label="Scrollable table">{children}</div>
}

export function Skeleton({ className = 'h-4 w-full' }: { className?: string }) {
  return <div aria-hidden="true" className={`skeleton ${className}`} />
}
export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return <div role="status" aria-label="Loading" className="space-y-2 rounded-lg border border-line bg-white p-4">{Array.from({ length: rows }, (_, i) => <Skeleton key={i} className="h-8 w-full" />)}</div>
}

const TONES = { navy: 'bg-navy-900 text-white', blue: 'bg-blue-50 text-blue-700', green: 'bg-emerald-50 text-emerald-700', amber: 'bg-amber-50 text-amber-700', red: 'bg-red-50 text-red-700', slate: 'bg-slate-100 text-slate-600' }
export function StatCard({ label, value, sub, to, icon, tone = 'blue', loading }: { label: string; value: ReactNode; sub?: ReactNode; to?: string; icon: IconName; tone?: keyof typeof TONES; loading?: boolean }) {
  const body = (
    <div className="flex h-full items-start justify-between gap-3 rounded-xl border border-line bg-white p-4 shadow-sm transition-all group-hover:-translate-y-0.5 group-hover:shadow-md">
      <div className="min-w-0">
        <p className="text-sm text-slate-500">{label}</p>
        {loading ? <Skeleton className="mt-2 h-8 w-16" /> : <p className="mt-1 text-3xl font-semibold tracking-tight text-navy-900">{value}</p>}
        {sub && <p className="mt-1 truncate text-xs text-slate-500">{sub}</p>}
      </div>
      <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${TONES[tone]}`}><Icon name={icon} /></span>
    </div>
  )
  return to ? <Link to={to} aria-label={`${label}: open`} className="group block rounded-xl">{body}</Link> : <div className="group">{body}</div>
}
