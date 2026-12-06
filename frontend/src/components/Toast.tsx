import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { Icon } from './Icons'

type ToastType = 'success' | 'error' | 'info'
interface Toast { id: number; type: ToastType; message: string }
const Ctx = createContext<{ notify: (type: ToastType, message: string) => void }>({ notify: () => undefined })
const STYLE: Record<ToastType, string> = { success: 'border-emerald-300 bg-emerald-50 text-emerald-900', error: 'border-red-300 bg-red-50 text-red-900', info: 'border-slate-300 bg-white text-slate-900' }

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const dismiss = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), [])
  const notify = useCallback((type: ToastType, message: string) => {
    const id = Date.now() + Math.random()
    setItems((l) => [...l.slice(-3), { id, type, message }])
    setTimeout(() => dismiss(id), type === 'error' ? 8000 : 4500)
  }, [dismiss])
  const value = useMemo(() => ({ notify }), [notify])
  return (
    <Ctx.Provider value={value}>
      {children}
      <div aria-live="polite" role="status" className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} className={`toast-enter pointer-events-auto flex items-start gap-2 rounded-lg border p-3 text-sm shadow-lg ${STYLE[t.type]}`}>
            <span className="grow">{t.message}</span>
            <button onClick={() => dismiss(t.id)} aria-label="Dismiss notification" className="rounded p-0.5 hover:bg-black/5"><Icon name="close" className="h-4 w-4" /></button>
          </div>))}
      </div>
    </Ctx.Provider>
  )
}
/** No-op outside a provider so isolated component tests keep working. */
export const useToast = () => useContext(Ctx).notify
