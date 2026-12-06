import type { ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../services/auth'
import { Spinner } from './ui'

export function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading, signedOut } = useAuth()
  const location = useLocation()
  if (loading) return <div role="status" className="flex min-h-screen items-center justify-center gap-2 text-sm text-slate-500"><Spinner className="h-5 w-5" />Signing you in…</div>
  if (!user) return <Navigate to="/login" state={signedOut ? undefined : { from: location.pathname + location.search }} replace />
  return <>{children}</>
}

/** UI-level guard. The API enforces the same rules on the server; this only avoids showing pages that would fail. */
export function RequireRole({ roles, children }: { roles: string[]; children: ReactNode }) {
  const { user } = useAuth()
  if (!user || !roles.includes(user.role)) return <Forbidden roles={roles} />
  return <>{children}</>
}

export function Forbidden({ roles }: { roles?: string[] }) {
  return (
    <div role="alert" className="page-enter mx-auto mt-16 max-w-md rounded-xl border border-line bg-white p-8 text-center shadow-sm">
      <p className="text-4xl font-semibold text-navy-900">403</p>
      <h1 className="mt-2 text-lg font-semibold">Access denied</h1>
      <p className="mt-1 text-sm text-slate-600">This page is for {roles ? roles.join(' or ') : 'authorised'} users. Ask an administrator if you need access.</p>
      <Link to="/" className="mt-4 inline-block text-sm text-signal hover:underline">Back to the dashboard</Link>
    </div>
  )
}

export function NotFound() {
  return (
    <div className="page-enter mx-auto mt-16 max-w-md rounded-xl border border-line bg-white p-8 text-center shadow-sm">
      <p className="text-4xl font-semibold text-navy-900">404</p>
      <h1 className="mt-2 text-lg font-semibold">Page not found</h1>
      <p className="mt-1 text-sm text-slate-600">The page you asked for does not exist.</p>
      <Link to="/" className="mt-4 inline-block text-sm text-signal hover:underline">Back to the dashboard</Link>
    </div>
  )
}
