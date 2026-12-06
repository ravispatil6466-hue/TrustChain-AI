import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { decisionsApi, docsApi, errorMessage } from '../services/api'
import type { Doc, DecisionSummary } from '../types'
import { DecisionBadge, Empty, ErrorBanner, FilterSelect, Level, PageHeader, Pager, SearchBox, TableSkeleton, TableWrap, Toolbar } from '../components/ui'
import { useDebounced } from '../hooks/useDebounced'
import { fmtDate, fmtMoney, pct } from '../utils/format'

export default function Decisions() {
  const nav = useNavigate()
  const [params] = useSearchParams()
  const [invoices, setInvoices] = useState<Doc[] | null>(null)
  const [rows, setRows] = useState<DecisionSummary[] | null>(null)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [sel, setSel] = useState(params.get('invoice') ?? '')
  const [q, setQ] = useState('')
  const [fDecision, setFDecision] = useState(params.get('decision') ?? '')
  const [fRisk, setFRisk] = useState(params.get('risk') ?? '')
  const [fReview, setFReview] = useState(params.get('review') ?? '')
  const dq = useDebounced(q)
  const [useAi, setUseAi] = useState(true)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const load = useCallback(() => { decisionsApi.list(page, 10, { q: dq, decision: fDecision, risk_level: fRisk, review_status: fReview }).then((r) => { setRows(r.items); setTotal(r.total) }).catch((e) => setErr(errorMessage(e))) }, [page, dq, fDecision, fRisk, fReview])
  useEffect(load, [load])
  useEffect(() => setPage(1), [dq, fDecision, fRisk, fReview])
  useEffect(() => { docsApi.list(1, 100, 'INVOICE').then((r) => setInvoices(r.items.filter((d) => d.status === 'PROCESSED'))).catch((e) => setErr(errorMessage(e))) }, [])

  async function analyze() {
    if (!sel) return
    setErr(''); setBusy(true)
    try { const d = await decisionsApi.analyze(Number(sel), useAi); nav(`/decisions/${d.decision_id}`) }
    catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  return (
    <>
      <PageHeader title="Decisions" sub="Analyse an uploaded invoice against its purchase order, vendor record, approvals and company policies." />
      <div className="mb-6 rounded-lg border border-line bg-white p-5">
        <label htmlFor="inv" className="text-sm font-medium">Invoice to analyse</label>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <select id="inv" value={sel} onChange={(e) => setSel(e.target.value)} className="min-w-64 rounded-md border border-line bg-white px-3 py-2 text-sm">
            <option value="">{invoices === null ? 'Loading invoices…' : invoices.length ? 'Select an invoice' : 'No invoices uploaded'}</option>
            {invoices?.map((d) => <option key={d.id} value={d.id}>#{d.id} · {d.filename}</option>)}
          </select>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} /> Ask Gemini for a second opinion</label>
          <button onClick={analyze} disabled={!sel || busy} className="rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white hover:bg-navy-700 disabled:opacity-50">{busy ? 'Analysing…' : 'Analyse invoice'}</button>
        </div>
        <p className="mt-2 text-xs text-slate-500">Rules decide. Gemini can only make a decision stricter and can never override a mandatory policy.</p>
      </div>
      {err && <div className="mb-4"><ErrorBanner message={err} /></div>}
      <Toolbar>
        <SearchBox label="Search decisions" placeholder="Search invoice, vendor or decision ID" value={q} onChange={setQ} />
        <FilterSelect label="Filter by decision" value={fDecision} onChange={setFDecision}><option value="">All decisions</option><option>APPROVE</option><option>REVIEW</option><option>REJECT</option></FilterSelect>
        <FilterSelect label="Filter by risk" value={fRisk} onChange={setFRisk}><option value="">All risk levels</option><option>LOW</option><option>MEDIUM</option><option>HIGH</option></FilterSelect>
        <FilterSelect label="Filter by review status" value={fReview} onChange={setFReview}><option value="">Any review status</option><option value="PENDING">pending review</option><option value="REVIEWED">reviewed</option><option value="NOT_REQUIRED">no review needed</option></FilterSelect>
      </Toolbar>
      {!rows ? <TableSkeleton /> : rows.length === 0 ? (dq || fDecision || fRisk || fReview ? <Empty title="No decisions match" hint="Try a different search or clear the filters." /> : <Empty title="No decisions yet" hint="Upload an invoice with its purchase order and vendor master, then analyse it." />) : (
        <>
          <TableWrap>
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line bg-slate-50 text-slate-600"><tr>
                {['Decision', 'Invoice', 'Vendor', 'Amount', 'Risk', 'Confidence', 'Review', 'When'].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
              <tbody>{rows.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-0">
                  <td className="px-3 py-2"><Link to={`/decisions/${r.decision_id}`} className="font-mono text-xs text-signal hover:underline">{r.decision_id}</Link> <DecisionBadge decision={r.decision} /></td>
                  <td className="px-3 py-2">{r.invoice_number ?? '—'}</td><td className="px-3 py-2">{r.vendor_name ?? '—'}</td><td className="px-3 py-2">{fmtMoney(r.amount)}</td>
                  <td className="px-3 py-2"><Level value={r.risk_level} /> <span className="text-xs text-slate-500">{r.risk_score}</span></td>
                  <td className="px-3 py-2">{pct(r.confidence)}</td><td className="px-3 py-2 text-xs">{(r.review_status ?? '').replace('_', ' ').toLowerCase()}</td><td className="px-3 py-2">{fmtDate(r.created_at)}</td>
                </tr>))}</tbody>
            </table>
          </TableWrap>
          <Pager page={page} pageSize={10} total={total} onPage={setPage} />
        </>)}
    </>
  )
}
