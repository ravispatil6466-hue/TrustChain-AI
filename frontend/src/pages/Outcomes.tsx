import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { decisionsApi, errorMessage, outcomesApi } from '../services/api'
import { useAuth } from '../services/auth'
import type { DecisionSummary, OutcomeRow, OutcomeType } from '../types'
import { Empty, ErrorBanner, Level, Loading, PageHeader, Pager } from '../components/ui'
import { outcomeLabel } from '../components/OutcomePanel'
import { fmtDate, pct } from '../utils/format'

const TYPES: OutcomeType[] = ['PAID_SUCCESSFULLY', 'FRAUD_DETECTED', 'PAYMENT_REJECTED', 'VENDOR_VERIFICATION_FAILED', 'FALSE_POSITIVE', 'FALSE_NEGATIVE']

export default function Outcomes() {
  const { user } = useAuth()
  const can = user?.role === 'reviewer' || user?.role === 'admin'
  const [rows, setRows] = useState<OutcomeRow[] | null>(null)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [decisions, setDecisions] = useState<DecisionSummary[]>([])
  const [sel, setSel] = useState('')
  const [type, setType] = useState<OutcomeType>('PAID_SUCCESSFULLY')
  const [notes, setNotes] = useState('')
  const [err, setErr] = useState('')
  const [ok, setOk] = useState('')
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => { outcomesApi.list(page).then((r) => { setRows(r.items); setTotal(r.total) }).catch((e) => setErr(errorMessage(e))) }, [page])
  useEffect(load, [load])
  useEffect(() => { if (can) decisionsApi.list(1, 100).then((r) => setDecisions(r.items)).catch(() => undefined) }, [can])
  const chosen = decisions.find((d) => d.decision_id === sel)
  const flagged = chosen ? chosen.decision !== 'APPROVE' : undefined
  const valid = TYPES.filter((t) => !(t === 'FALSE_POSITIVE' && flagged === false) && !(t === 'FALSE_NEGATIVE' && flagged === true))

  async function submit() {
    if (!sel) return
    setErr(''); setOk(''); setBusy(true)
    try {
      const r = await outcomesApi.create(sel, valid.includes(type) ? type : valid[0], notes)
      setOk(`Recorded for ${r.decision_id}: ${r.comparison.result.replace(/_/g, ' ')}`); setNotes(''); setSel(''); setPage(1); load()
    } catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  const field = 'mt-1 w-full rounded-md border border-line bg-white px-2 py-2 text-sm'
  return (
    <>
      <PageHeader title="Outcomes" sub="What actually happened after each decision. Each outcome is compared with the prediction and feeds the calibration analytics." />
      {can ? (
        <div className="mb-6 rounded-lg border border-line bg-white p-5">
          <div className="grid gap-3 md:grid-cols-4">
            <div><label htmlFor="o-dec" className="text-sm font-medium">Decision</label>
              <select id="o-dec" className={field} value={sel} onChange={(e) => setSel(e.target.value)}><option value="">Select a decision</option>
                {decisions.map((d) => <option key={d.id} value={d.decision_id}>{d.decision_id} · {d.decision} · {d.invoice_number ?? 'n/a'}</option>)}</select></div>
            <div><label htmlFor="o-type" className="text-sm font-medium">Actual outcome</label>
              <select id="o-type" className={field} value={valid.includes(type) ? type : valid[0]} onChange={(e) => setType(e.target.value as OutcomeType)}>{valid.map((t) => <option key={t} value={t}>{outcomeLabel(t)}</option>)}</select></div>
            <div className="md:col-span-2"><label htmlFor="o-notes" className="text-sm font-medium">Notes (optional)</label>
              <input id="o-notes" className={field} value={notes} maxLength={500} onChange={(e) => setNotes(e.target.value)} /></div>
          </div>
          <button onClick={submit} disabled={!sel || busy} className="mt-3 rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{busy ? 'Saving…' : 'Record outcome'}</button>
        </div>) : <p className="mb-4 rounded-md border border-line bg-white px-4 py-3 text-sm text-slate-600">Only reviewers and administrators can record outcomes.</p>}
      <div className="mb-4 space-y-2">{err && <ErrorBanner message={err} />}{ok && <p role="status" className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">{ok}</p>}</div>
      {!rows ? <Loading /> : rows.length === 0 ? <Empty title="No outcomes recorded" hint="Record what happened to a decision to start measuring accuracy." /> : (
        <><div className="overflow-x-auto rounded-lg border border-line bg-white"><table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-slate-50 text-slate-600"><tr>{['Decision', 'Predicted', 'Actual outcome', 'Result', 'Confidence', 'By', 'When'].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
          <tbody>{rows.map((o) => (
            <tr key={o.id} className="border-b border-line last:border-0">
              <td className="px-3 py-2"><Link to={`/decisions/${o.decision_id}`} className="font-mono text-xs text-signal hover:underline">{o.decision_id}</Link></td>
              <td className="px-3 py-2">{o.predicted_decision}</td><td className="px-3 py-2">{outcomeLabel(o.outcome_type)}</td>
              <td className="px-3 py-2"><Level value={o.correct ? 'PASS' : 'FAIL'} /> <span className="text-xs">{o.correct ? 'correct' : 'wrong'}</span></td>
              <td className="px-3 py-2">{pct(o.confidence_shown)}</td><td className="px-3 py-2">{o.recorded_by}</td><td className="px-3 py-2">{fmtDate(o.created_at)}</td></tr>))}</tbody></table></div>
          <Pager page={page} pageSize={20} total={total} onPage={setPage} /></>)}
    </>
  )
}
