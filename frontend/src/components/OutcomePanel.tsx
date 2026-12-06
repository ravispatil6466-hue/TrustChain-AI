import { useState } from 'react'
import { errorMessage, outcomesApi } from '../services/api'
import type { Decision, OutcomeType } from '../types'
import { Card, ErrorBanner, Level } from './ui'

const ALL: OutcomeType[] = ['PAID_SUCCESSFULLY', 'FRAUD_DETECTED', 'PAYMENT_REJECTED', 'VENDOR_VERIFICATION_FAILED', 'FALSE_POSITIVE', 'FALSE_NEGATIVE']
export const outcomeLabel = (t: string) => t.replace(/_/g, ' ').toLowerCase()

export function OutcomePanel({ d, role, onDone }: { d: Decision; role: string; onDone: () => void }) {
  const flagged = d.decision !== 'APPROVE'
  const options = ALL.filter((t) => !(t === 'FALSE_POSITIVE' && !flagged) && !(t === 'FALSE_NEGATIVE' && flagged))
  const [type, setType] = useState<OutcomeType>(options[0])
  const [notes, setNotes] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  if (d.outcome) {
    const o = d.outcome
    return (
      <Card title="Actual outcome" id="outcome">
        <p className="text-sm">Recorded: <span className="font-medium">{outcomeLabel(o.outcome_type)}</span> by {o.recorded_by}</p>
        <p className="mt-1 text-sm">System predicted {o.predicted_positive ? 'a problem (flagged)' : 'no problem (approved)'}; reality was {o.actual_problem ? 'a problem' : 'fine'}. <Level value={o.correct ? 'PASS' : 'FAIL'} /> <span className="text-xs text-slate-500">{o.correct ? 'prediction correct' : 'prediction wrong'}</span></p>
        {o.notes && <p className="mt-1 text-sm text-slate-600">{o.notes}</p>}
      </Card>)
  }
  if (role !== 'reviewer' && role !== 'admin') return null
  async function save() {
    setErr(''); setBusy(true)
    try { await outcomesApi.create(d.decision_id, type, notes); onDone() } catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  return (
    <Card title="Record the actual outcome" id="outcome">
      {err && <div className="mb-3"><ErrorBanner message={err} /></div>}
      <p className="mb-2 text-xs text-slate-500">What really happened after this decision? It is compared with the prediction and feeds calibration. The decision itself is never changed.</p>
      <div className="grid gap-3 md:grid-cols-3">
        <div><label htmlFor="oc-type" className="text-sm">Outcome</label>
          <select id="oc-type" value={type} onChange={(e) => setType(e.target.value as OutcomeType)} className="mt-1 w-full rounded-md border border-line px-2 py-2 text-sm">{options.map((t) => <option key={t} value={t}>{outcomeLabel(t)}</option>)}</select></div>
        <div className="md:col-span-2"><label htmlFor="oc-notes" className="text-sm">Notes (optional)</label>
          <input id="oc-notes" value={notes} maxLength={500} onChange={(e) => setNotes(e.target.value)} className="mt-1 w-full rounded-md border border-line px-3 py-2 text-sm" /></div>
      </div>
      <button disabled={busy} onClick={save} className="mt-3 rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{busy ? 'Saving…' : 'Record outcome'}</button>
    </Card>
  )
}
