import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { TOKEN_KEY, authApi, setUnauthorizedHandler } from './api'
import { decodeJwtExp } from '../utils/jwt'
import type { User } from '../types'

interface AuthCtx {
  user: User | null; loading: boolean; sessionExpired: boolean; signedOut: boolean; expiresAt: number | null
  login: (u: string, p: string) => Promise<void>
  register: (u: string, p: string) => Promise<void>
  logout: () => void
}
const Ctx = createContext<AuthCtx | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(!!localStorage.getItem(TOKEN_KEY))
  const [sessionExpired, setSessionExpired] = useState(false)
  const [signedOut, setSignedOut] = useState(false) // explicit sign-out: do not send the next person back to this user's last page
  const [expiresAt, setExpiresAt] = useState<number | null>(decodeJwtExp(localStorage.getItem(TOKEN_KEY)))
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)

  const expire = useCallback(() => { localStorage.removeItem(TOKEN_KEY); setUser(null); setExpiresAt(null); setSessionExpired(true) }, [])

  useEffect(() => { setUnauthorizedHandler(expire); return () => setUnauthorizedHandler(null) }, [expire])
  useEffect(() => {
    if (!localStorage.getItem(TOKEN_KEY)) return
    authApi.me().then(setUser).catch(() => localStorage.removeItem(TOKEN_KEY)).finally(() => setLoading(false))
  }, [])
  useEffect(() => { // sign out when the token's own expiry passes, instead of waiting for a surprise 401
    clearTimeout(timer.current)
    if (!user || !expiresAt) return
    const ms = expiresAt * 1000 - Date.now()
    if (ms <= 0) { expire(); return }
    timer.current = setTimeout(expire, Math.min(ms, 2_000_000_000))
    return () => clearTimeout(timer.current)
  }, [user, expiresAt, expire])

  const login = useCallback(async (u: string, p: string) => {
    const r = await authApi.login(u, p)
    localStorage.setItem(TOKEN_KEY, r.access_token)
    setExpiresAt(decodeJwtExp(r.access_token)); setSessionExpired(false); setSignedOut(false); setUser(r.user)
  }, [])
  const register = useCallback(async (u: string, p: string) => { await authApi.register(u, p); await login(u, p) }, [login])
  const logout = useCallback(() => { localStorage.removeItem(TOKEN_KEY); setUser(null); setExpiresAt(null); setSessionExpired(false); setSignedOut(true) }, [])

  return <Ctx.Provider value={{ user, loading, sessionExpired, signedOut, expiresAt, login, register, logout }}>{children}</Ctx.Provider>
}

export function useAuth() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useAuth must be used inside AuthProvider')
  return c
}
