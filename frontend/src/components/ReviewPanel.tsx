import { useState } from 'react'
import { errorMessage, reviewsApi } from '../services/api'
import type { Decision, Outcome } from '../types'
import { Card, DecisionBadge, ErrorBanner } from './ui'
import { fmtDate } from '../utils/format'

export function ReviewPanel({ d, role, onDone }: { d: Decision; role: string; onDone: () => void }) {
  const [reason, setReason] = useState('')
  const [final, setFinal] = useState<'APPROVE' | 'REJECT'>('APPROVE')
  const [ovReason, setOvReason] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const can = role === 'reviewer' || role === 'admin'
  const sys: Outcome = d.decision

  if (d.review) {
    const r = d.review
    return (
      <Card title="Human review" id="review">
        <p className="text-sm">Final decision: <DecisionBadge decision={r.final_decision} /> by <span className="font-medium">{r.reviewer}</span> on {fmtDate(r.created_at)}</p>
        <p className="mt-1 text-sm">Action: {r.action.toLowerCase()} · system said {r.system_decision}{r.ai_recommendation ? ` · AI said ${r.ai_recommendation}` : ''}</p>
        {r.reason && <p className="mt-1 text-sm text-slate-600">Reason: {r.reason}</p>}
        <p className="mt-2 text-xs text-slate-500">Recorded in the audit trail. The original decision above is unchanged.</p>
      </Card>
    )
  }
  if (!can) return d.human_review_required ? <p className="mb-6 rounded-md border border-line bg-white px-4 py-3 text-sm text-slate-600">Waiting for a reviewer. Only reviewers and administrators can act on this decision.</p> : null

  async function run(fn: () => Promise<unknown>) {
    setErr(''); setBusy(true)
    try { await fn(); onDone() } catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  function override() {
    if (ovReason.trim().length < 10) { setErr('An override needs a reason of at least 10 characters.'); return }
    if (final === sys) { setErr(`The system decision is already ${sys}. Use Approve or Reject instead.`); return }
    run(() => reviewsApi.override(d.decision_id, final, ovReason.trim()))
  }
  const canApprove = sys === 'REVIEW' && d.human_review_required
  const canReject = sys !== 'APPROVE' && d.human_review_required
  const field = 'mt-1 w-full rounded-md border border-line px-3 py-2 text-sm'
  return (
    <Card title="Human review" id="review">
      {err && <div className="mb-3"><ErrorBanner message={err} /></div>}
      <p className="mb-3 text-sm text-slate-600">System decision: <span className="font-medium">{sys}</span>{d.ai.recommended_decision ? ` · AI recommendation: ${d.ai.recommended_decision}` : ''}. Every action is written to the audit trail.</p>
      {(canApprove || canReject) && (
        <div className="mb-4">
          <label htmlFor="rv-reason" className="text-sm font-medium">Comment (optional)</label>
          <input id="rv-reason" className={field} value={reason} onChange={(e) => setReason(e.target.value)} />
          <div className="mt-3 flex gap-2">
            <button disabled={busy || !canApprove} onClick={() => run(() => reviewsApi.approve(d.decision_id, reason || undefined))} className="rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-40">Approve for payment</button>
            <button disabled={busy || !canReject} onClick={() => run(() => reviewsApi.reject(d.decision_id, reason || undefined))} className="rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-40">Reject</button>
          </div>
          {!canApprove && <p className="mt-1 text-xs text-slate-500">Approve is only available when the system asked for a review. To contradict the system, use override.</p>}
        </div>)}
      <div className="rounded-lg border border-amber-200 bg-amber-50/50 p-3">
        <p className="mb-2 text-sm font-medium">Override the system{sys === 'REJECT' ? ' (required to approve a rejection)' : ''}</p>
        <div className="grid gap-3 md:grid-cols-4">
          <div><label htmlFor="ov-final" className="text-sm">Final decision</label>
            <select id="ov-final" className={field} value={final} onChange={(e) => setFinal(e.target.value as 'APPROVE' | 'REJECT')}><option>APPROVE</option><option>REJECT</option></select></div>
          <div className="md:col-span-3"><label htmlFor="ov-reason" className="text-sm">Reason (required, at least 10 characters)</label>
            <textarea id="ov-reason" rows={2} className={field} value={ovReason} onChange={(e) => setOvReason(e.target.value)} /></div>
        </div>
        <button disabled={busy} onClick={override} className="mt-3 rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">Record override</button>
      </div>
    </Card>
  )
}
