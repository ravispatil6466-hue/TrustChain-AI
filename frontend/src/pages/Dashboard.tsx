import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { dashboardApi, errorMessage } from '../services/api'
import { useAuth } from '../services/auth'
import type { DashboardAnalytics, Summary } from '../types'
import { Button, ErrorBanner, PageHeader, StatCard } from '../components/ui'
import { Charts } from '../components/DashboardCharts'

export default function Dashboard() {
  const { user } = useAuth()
  const staff = user?.role === 'admin' || user?.role === 'reviewer'
  const [days, setDays] = useState(30)
  const [s, setS] = useState<Summary | null>(null)
  const [a, setA] = useState<DashboardAnalytics | null>(null)
  const [sErr, setSErr] = useState('')
  const [aErr, setAErr] = useState('')

  const loadSummary = useCallback(() => { setSErr(''); dashboardApi.summary().then(setS).catch((e) => setSErr(errorMessage(e))) }, [])
  const loadAnalytics = useCallback(() => { setAErr(''); dashboardApi.analytics(days).then(setA).catch((e) => setAErr(errorMessage(e))) }, [days])
  useEffect(loadSummary, [loadSummary])
  useEffect(loadAnalytics, [loadAnalytics])

  const out = s?.decisions_by_outcome ?? {}
  const integrity = s?.audit_integrity
  const loading = !s && !sErr
  return (
    <>
      <PageHeader title="Dashboard" sub="Live figures from the database. Nothing on this page is sample data."
        action={<div className="flex items-center gap-2"><label htmlFor="range" className="text-sm text-slate-600">Chart range</label>
          <select id="range" value={days} onChange={(e) => setDays(Number(e.target.value))} className="rounded-md border border-line bg-white px-2.5 py-1.5 text-sm shadow-sm">
            <option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option></select>
          <Button variant="secondary" onClick={() => { loadSummary(); loadAnalytics() }}>Refresh</Button></div>} />
      {sErr && <div className="mb-4"><ErrorBanner message={sErr} /></div>}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total decisions" value={s?.decisions_total} loading={loading} icon="scale" to="/decisions" sub={`Across ${s?.documents_total ?? 0} uploaded documents`} />
        <StatCard label="Approved decisions" value={out.APPROVE ?? 0} loading={loading} icon="check" tone="green" to="/decisions?decision=APPROVE" sub="System recommended approval" />
        <StatCard label="Rejected decisions" value={out.REJECT ?? 0} loading={loading} icon="close" tone="red" to="/decisions?decision=REJECT" sub="Mandatory policy failed" />
        <StatCard label="Pending reviews" value={s?.pending_reviews} loading={loading} icon="inbox" tone="amber" to={staff ? '/reviews' : '/decisions?review=PENDING'} sub="Waiting for a human" />
        <StatCard label="High-risk decisions" value={s?.decisions_by_risk?.HIGH ?? 0} loading={loading} icon="alert" tone="red" to="/decisions?risk=HIGH" sub="Risk score 55 or more" />
        <StatCard label="Detected conflicts" value={s?.conflicts_total ?? 0} loading={loading} icon="graph" tone="amber" to="/contradictions" sub={`${s?.decisions_with_conflicts ?? 0} decision(s) affected`} />
        <StatCard label="Missing evidence" value={s?.missing_evidence_total ?? 0} loading={loading} icon="document" tone="amber" to="/decisions" sub="Required items not found" />
        <StatCard label="Audit integrity" loading={loading} icon="shield" tone={integrity ? (integrity.valid ? 'green' : 'red') : 'slate'} to={staff ? '/audit' : undefined}
          value={integrity ? (integrity.valid ? 'Valid' : 'BROKEN') : '—'} sub={integrity ? `${integrity.events_checked} events${integrity.valid ? '' : ` · ${integrity.issue_count} issue(s)`}` : undefined} />
      </div>
      {s && <p className="mt-3 text-xs text-slate-500">{s.documents_total} documents · {s.facts_total} extracted facts · {s.outcomes_total ?? 0} recorded outcomes · {(s.documents_by_status.FAILED ?? 0) + (s.documents_by_status.UNSUPPORTED ?? 0)} unreadable.{' '}
        <Link to="/analytics" className="text-signal hover:underline">Open analytics</Link></p>}
      <h2 className="mb-3 mt-8 text-lg font-semibold text-navy-900">Trends and quality</h2>
      {aErr ? <div className="space-y-2"><ErrorBanner message={aErr} /><Button variant="secondary" onClick={loadAnalytics}>Retry</Button></div> : <Charts a={a} loading={!a} />}
    </>
  )
}
