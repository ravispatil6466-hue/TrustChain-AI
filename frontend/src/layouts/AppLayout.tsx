import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../services/auth'
import { Icon, type IconName } from '../components/Icons'
import { ToastProvider } from '../components/Toast'
import { ErrorBoundary } from '../components/ErrorBoundary'
import { useMediaQuery } from '../hooks/useMediaQuery'

const STAFF = ['admin', 'reviewer']
interface Item { to: string; label: string; icon: IconName; end?: boolean; roles?: string[] }
const GROUPS: { title: string; items: Item[] }[] = [
  { title: 'Overview', items: [{ to: '/', label: 'Dashboard', icon: 'dashboard', end: true }] },
  { title: 'Evidence', items: [
    { to: '/documents', label: 'Documents', icon: 'document', end: true }, { to: '/documents/upload', label: 'Upload', icon: 'upload' },
    { to: '/evidence', label: 'Evidence explorer', icon: 'search' }, { to: '/graph', label: 'Evidence graph', icon: 'graph' }] },
  { title: 'Workflow', items: [
    { to: '/decisions', label: 'Decisions', icon: 'scale' }, { to: '/contradictions', label: 'Contradictions', icon: 'alert' },
    { to: '/reviews', label: 'Review queue', icon: 'inbox', roles: STAFF }, { to: '/outcomes', label: 'Outcomes', icon: 'flag' }] },
  { title: 'Governance', items: [
    { to: '/audit', label: 'Audit trail', icon: 'shield', roles: STAFF }, { to: '/analytics', label: 'Analytics', icon: 'chart' },
    { to: '/policies', label: 'Policies', icon: 'book' }] },
  { title: 'Administration', items: [{ to: '/team', label: 'Team', icon: 'users', roles: ['admin'] }, { to: '/settings', label: 'Settings', icon: 'settings' }] },
]

export default function AppLayout() {
  const { user, logout } = useAuth()
  const location = useLocation()
  const desktop = useMediaQuery('(min-width: 768px)')
  const [open, setOpen] = useState(false)
  useEffect(() => setOpen(false), [location.pathname])
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open])
  if (!user) return null
  const hidden = !desktop && !open

  return (
    <ToastProvider>
      <a href="#main" className="sr-only z-50 rounded bg-white px-3 py-2 text-sm focus:not-sr-only focus:fixed focus:left-3 focus:top-3">Skip to content</a>
      <div className="min-h-screen md:flex">
        <header className="sticky top-0 z-30 flex items-center justify-between bg-navy-900 px-4 py-3 text-white md:hidden">
          <button onClick={() => setOpen(true)} aria-label="Open navigation menu" aria-expanded={open} className="rounded p-1 hover:bg-navy-700"><Icon name="menu" /></button>
          <span className="font-semibold">TrustChain AI</span>
          <span className="w-7" />
        </header>
        {open && <div className="fixed inset-0 z-30 bg-navy-950/50 md:hidden" onClick={() => setOpen(false)} aria-hidden="true" />}
        <aside inert={hidden || undefined} aria-hidden={hidden || undefined}
          className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-navy-900 text-slate-200 md:sticky md:top-0 md:h-screen md:shrink-0 ${open ? 'drawer-enter' : 'max-md:-translate-x-full'}`}>
          <div className="flex items-center justify-between px-5 py-5">
            <div><p className="text-lg font-semibold tracking-tight text-white">TrustChain AI</p><p className="text-xs text-slate-400">Self-auditing decisions</p></div>
            <button onClick={() => setOpen(false)} aria-label="Close navigation menu" className="rounded p-1 hover:bg-navy-700 md:hidden"><Icon name="close" /></button>
          </div>
          <nav aria-label="Main" className="grow overflow-y-auto px-3 pb-4">
            {GROUPS.map((g) => {
              const items = g.items.filter((i) => !i.roles || i.roles.includes(user.role))
              if (!items.length) return null
              return (
                <div key={g.title} className="mb-4">
                  <p className="px-3 pb-1 text-[11px] font-medium uppercase tracking-wider text-slate-500">{g.title}</p>
                  {items.map((n) => (
                    <NavLink key={n.to} to={n.to} end={n.end}
                      className={({ isActive }) => `flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${isActive ? 'bg-navy-700 text-white' : 'text-slate-300 hover:bg-navy-700/60 hover:text-white'}`}>
                      <Icon name={n.icon} className="h-4 w-4 shrink-0" /><span>{n.label}</span>
                    </NavLink>))}
                </div>)
            })}
          </nav>
          <div className="border-t border-navy-700 p-4">
            <div className="flex items-center gap-3">
              <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-full bg-navy-700 text-sm font-semibold uppercase text-white">{user.username.slice(0, 2)}</span>
              <div className="min-w-0"><p className="truncate text-sm font-medium text-white">{user.username}</p><p className="text-xs capitalize text-slate-400">{user.role}</p></div>
            </div>
            <button onClick={logout} className="mt-3 flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm text-slate-300 hover:bg-navy-700 hover:text-white"><Icon name="logout" className="h-4 w-4" />Sign out</button>
          </div>
        </aside>
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 py-6 md:px-8 md:py-8">
          <div className="mx-auto max-w-7xl page-enter" key={location.pathname}><ErrorBoundary><Outlet /></ErrorBoundary></div>
        </main>
      </div>
    </ToastProvider>
  )
}
