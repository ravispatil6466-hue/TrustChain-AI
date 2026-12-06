import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { analyticsApi, errorMessage } from '../services/api'
import { useAuth } from '../services/auth'
import type { Calibration } from '../types'
import { Card, ErrorBanner, Loading, PageHeader } from '../components/ui'
import { fmtDate, pct } from '../utils/format'

const num = (v: number | null | undefined, d = 3) => (v === null || v === undefined ? '—' : v.toFixed(d))
const STATUS_STYLE: Record<string, string> = { INSUFFICIENT_DATA: 'border-amber-300 bg-amber-50 text-amber-900', READY_TO_CALIBRATE: 'border-blue-300 bg-blue-50 text-blue-900',
  CALIBRATED: 'border-emerald-300 bg-emerald-50 text-emerald-900', CALIBRATION_NOT_BENEFICIAL: 'border-slate-300 bg-slate-50 text-slate-800' }

export default function Analytics() {
  const { user } = useAuth()
  const [c, setC] = useState<Calibration | null>(null)
  const [err, setErr] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => analyticsApi.calibration().then(setC).catch((e) => setErr(errorMessage(e)))
  useEffect(() => { load() }, [])
  async function run() {
    setErr(''); setNote(''); setBusy(true)
    try {
      const m = await analyticsApi.update()
      setNote(m.applied ? `Calibration v${m.version} applied: cross-validated Brier ${num(m.metrics.before.brier)} → ${num(m.metrics.after_cross_validated.brier)}.`
        : `Not applied: cross-validated Brier ${num(m.metrics.after_cross_validated.brier)} did not beat the raw ${num(m.metrics.before.brier)}.`)
      await load()
    } catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  if (!c) return err ? <ErrorBanner message={err} /> : <Loading />
  const k = c.classification
  const bins = c.calibration_raw.bins.map((b) => ({ name: `${b.bin_low.toFixed(1)}–${b.bin_high.toFixed(1)}`, 'Stated confidence': b.avg_confidence, 'Actual accuracy': b.accuracy, n: b.n }))
  const metric = (label: string, value: string, hint: string) => <div key={label} className="rounded-lg border border-line bg-white p-3" title={hint}><p className="text-xs text-slate-500">{label}</p><p className="text-2xl font-semibold text-navy-900">{value}</p></div>
  return (
    <>
      <PageHeader title="Analytics and calibration" sub="How often the system was right against real outcomes, and whether its confidence can be trusted." />
      {err && <div className="mb-4"><ErrorBanner message={err} /></div>}
      <div className={`mb-4 rounded-lg border p-4 text-sm ${STATUS_STYLE[c.status]}`} role="status">
        <p className="font-semibold">{c.status.replace(/_/g, ' ').toLowerCase()}</p><p className="mt-1">{c.message}</p><p className="mt-2 font-medium">{c.learning_claim}</p>
        {user?.role === 'admin' && c.sufficient_data && <button onClick={run} disabled={busy} className="mt-3 rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60">{busy ? 'Calibrating…' : 'Run calibration'}</button>}
        {note && <p className="mt-2">{note}</p>}
      </div>
      <p className="mb-2 text-sm text-slate-600">Based on {c.n_outcomes} recorded outcome(s). Positive class: {c.definitions.positive_class}</p>
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7">
        {metric('Accuracy', num(k.accuracy), 'Share of predictions that matched reality')}{metric('Precision', num(k.precision), 'Of flagged invoices, share that were truly problems')}
        {metric('Recall', num(k.recall), 'Of truly problematic invoices, share that were flagged')}{metric('F1 score', num(k.f1), 'Harmonic mean of precision and recall')}
        {metric('False positive rate', num(k.false_positive_rate), 'Good invoices that were wrongly flagged')}{metric('Brier score', num(c.calibration_shown.brier), c.definitions.brier)}{metric('Expected calibration error', num(c.calibration_shown.ece), c.definitions.ece)}
      </div>
      <div className="mb-6 grid gap-4 lg:grid-cols-2">
        <Card title="Confusion matrix" id="cm">
          <table className="w-full text-center text-sm"><thead><tr><th /><th className="font-medium">Actually a problem</th><th className="font-medium">Actually fine</th></tr></thead>
            <tbody><tr><th className="py-2 text-left font-medium">Flagged (REVIEW/REJECT)</th><td className="bg-emerald-50 py-2" data-testid="tp">{k.tp}</td><td className="bg-red-50 py-2" data-testid="fp">{k.fp}</td></tr>
              <tr><th className="py-2 text-left font-medium">Approved</th><td className="bg-red-50 py-2" data-testid="fn">{k.fn}</td><td className="bg-emerald-50 py-2" data-testid="tn">{k.tn}</td></tr></tbody></table>
          <p className="mt-3 text-xs text-slate-500">Human overrides: {c.human_overrides.overrides} of {c.human_overrides.reviews} reviews{c.human_overrides.override_rate !== null ? ` (${pct(c.human_overrides.override_rate)})` : ''}.</p>
        </Card>
        <Card title="Confidence reliability" id="rel">
          {bins.length === 0 ? <p className="text-sm text-slate-500">No outcomes yet.</p> : (
            <div className="h-56"><ResponsiveContainer width="100%" height="100%"><BarChart data={bins}><CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e5eaf1" /><XAxis dataKey="name" tick={{ fontSize: 11 }} /><YAxis domain={[0, 1]} tick={{ fontSize: 11 }} /><Tooltip /><Legend />
              <Bar dataKey="Stated confidence" fill="#94a3b8" /><Bar dataKey="Actual accuracy" fill="#0b1f3f" /></BarChart></ResponsiveContainer></div>)}
          <p className="mt-2 text-xs text-slate-500">If the bars match, the stated confidence is trustworthy. Before calibration the stated value is the raw confidence.</p>
        </Card>
      </div>
      <Card title="Calibration history (before versus after)" id="hist">
        {c.history.length === 0 ? <p className="text-sm text-slate-500">No calibration has been attempted.</p> : (
          <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-slate-500"><tr>{['Version', 'Applied', 'Samples', 'Brier before', 'Brier after (cross-validated)', 'ECE before', 'ECE after (cross-validated)', 'When'].map((h) => <th key={h} className="py-1 pr-3 font-medium">{h}</th>)}</tr></thead>
            <tbody>{c.history.map((m) => (
              <tr key={m.id} className="border-t border-line"><td className="py-1.5 pr-3">{m.version ? `v${m.version}` : '—'}</td><td className="pr-3">{m.applied ? 'yes' : 'no (no improvement)'}</td><td className="pr-3">{m.n_samples}</td>
                <td className="pr-3">{num(m.metrics.before.brier)}</td><td className="pr-3">{num(m.metrics.after_cross_validated.brier)}</td><td className="pr-3">{num(m.metrics.before.ece)}</td><td className="pr-3">{num(m.metrics.after_cross_validated.ece)}</td><td>{fmtDate(m.created_at)}</td></tr>))}</tbody></table>
            <p className="mt-2 text-xs text-slate-500">Cross-validated means each result was predicted by a model that never saw it, so the improvement is not flattered by training data. A calibration is applied only if that score improves. It changes new decisions only.</p></div>)}
      </Card>
    </>
  )
}
