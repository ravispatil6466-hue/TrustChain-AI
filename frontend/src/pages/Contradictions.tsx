import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { decisionsApi, errorMessage } from '../services/api'
import type { ConflictRow } from '../types'
import { Empty, ErrorBanner, Loading, PageHeader } from '../components/ui'
import { ConflictCard } from './DecisionDetail'

export default function Contradictions() {
  const [rows, setRows] = useState<ConflictRow[] | null>(null)
  const [sev, setSev] = useState('')
  const [err, setErr] = useState('')
  useEffect(() => { decisionsApi.conflicts().then((r) => setRows(r.items)).catch((e) => setErr(errorMessage(e))) }, [])
  if (err) return <ErrorBanner message={err} />
  if (!rows) return <Loading />
  const shown = rows.filter((r) => !sev || r.severity === sev)
  return (
    <>
      <PageHeader title="Contradiction viewer" sub="Every disagreement found between documents, with both pieces of evidence side by side."
        action={<div><label htmlFor="sev" className="mr-2 text-sm">Severity</label><select id="sev" value={sev} onChange={(e) => setSev(e.target.value)} className="rounded-md border border-line bg-white px-2 py-1 text-sm">
          <option value="">All</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select></div>} />
      {shown.length === 0 ? <Empty title="No contradictions" hint="Contradictions appear here after you analyse invoices whose documents disagree." /> : shown.map((r, i) => (
        <div key={i} className="mb-5"><p className="mb-1 text-sm text-slate-600"><Link to={`/decisions/${r.decision_id}`} className="font-mono text-signal hover:underline">{r.decision_id}</Link> · {r.invoice_number ?? 'unknown invoice'} · {r.vendor_name ?? 'unknown vendor'}</p><ConflictCard c={r} /></div>))}
    </>
  )
}
