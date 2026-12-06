import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage, reviewsApi } from '../services/api'
import type { ReviewItem } from '../types'
import { DecisionBadge, Empty, ErrorBanner, Level, Loading, PageHeader, Pager } from '../components/ui'
import { fmtDate, fmtMoney, pct } from '../utils/format'

export default function Reviews() {
  const [status, setStatus] = useState<'pending' | 'reviewed'>('pending')
  const [page, setPage] = useState(1)
  const [rows, setRows] = useState<ReviewItem[] | null>(null)
  const [total, setTotal] = useState(0)
  const [err, setErr] = useState('')
  const load = useCallback(() => { setRows(null); reviewsApi.list(status, page).then((r) => { setRows(r.items); setTotal(r.total) }).catch((e) => setErr(errorMessage(e))) }, [status, page])
  useEffect(load, [load])
  const tab = (t: string) => `rounded-md px-3 py-1.5 text-sm ${status === t ? 'bg-navy-900 text-white' : 'bg-white text-slate-700 border border-line'}`
  return (
    <>
      <PageHeader title="Review queue" sub="Decisions that need a human. Open one to inspect the evidence, then approve, reject or override with a reason." />
      <div className="mb-4 flex gap-2" role="tablist">
        <button role="tab" aria-selected={status === 'pending'} className={tab('pending')} onClick={() => { setStatus('pending'); setPage(1) }}>Pending</button>
        <button role="tab" aria-selected={status === 'reviewed'} className={tab('reviewed')} onClick={() => { setStatus('reviewed'); setPage(1) }}>Reviewed</button>
      </div>
      {err ? <ErrorBanner message={err} /> : !rows ? <Loading /> : rows.length === 0 ? <Empty title={status === 'pending' ? 'Nothing waiting for review' : 'No reviewed decisions yet'} hint="Decisions marked REVIEW or high-risk appear here." /> : (
        <>
          <div className="overflow-x-auto rounded-lg border border-line bg-white"><table className="w-full text-left text-sm">
            <thead className="border-b border-line bg-slate-50 text-slate-600"><tr>{['Decision', 'Invoice', 'Amount', 'Risk', 'Confidence', 'Why', status === 'reviewed' ? 'Final' : 'Created'].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id} className="border-b border-line align-top last:border-0">
                <td className="px-3 py-2"><Link to={`/decisions/${r.decision_id}`} className="font-mono text-xs text-signal hover:underline">{r.decision_id}</Link><div><DecisionBadge decision={r.decision} /></div></td>
                <td className="px-3 py-2">{r.invoice_number ?? '—'}<div className="text-xs text-slate-500">{r.vendor_name}</div></td><td className="px-3 py-2">{fmtMoney(r.amount)}</td>
                <td className="px-3 py-2"><Level value={r.risk_level} /></td><td className="px-3 py-2">{pct(r.confidence)}</td>
                <td className="px-3 py-2 text-xs">{r.reason_codes.slice(0, 3).join(', ') || '—'}<div className="text-slate-500">{r.recommended_action}</div></td>
                <td className="px-3 py-2 text-xs">{status === 'reviewed' && r.review ? <><DecisionBadge decision={r.review.final_decision} /><div>{r.review.reviewer} · {r.review.action.toLowerCase()}</div></> : fmtDate(r.created_at)}</td>
              </tr>))}</tbody></table></div>
          <Pager page={page} pageSize={20} total={total} onPage={setPage} />
        </>)}
    </>
  )
}
