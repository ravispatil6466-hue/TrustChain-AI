export const fmtBytes = (n: number) => (n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`)
export const fmtDate = (s: string) => new Date(s).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
export const factLabel = (t: string) => t.replace(/_/g, ' ')
export const pct = (n: number) => `${Math.round(n * 100)}%`
export const fmtMoney = (v: string | null) => {
  const n = Number(v)
  return v !== null && Number.isFinite(n) ? `₹${n.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'
}
export const fmtFactValue = (type: string, value: string, currency: string | null) => {
  if (!type.endsWith('_amount')) return value
  const n = Number(value)
  return Number.isFinite(n) ? `${currency === 'USD' ? '$' : '₹'}${n.toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : value
}
