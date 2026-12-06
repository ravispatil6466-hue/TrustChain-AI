import type { ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { DashboardAnalytics, NameCount } from '../types'
import { Skeleton } from './ui'

export const OUTCOME_COLORS: Record<string, string> = { APPROVE: '#059669', REVIEW: '#d97706', REJECT: '#dc2626' }
const RISK_COLORS: Record<string, string> = { LOW: '#059669', MEDIUM: '#d97706', HIGH: '#dc2626' }
const GRID = '#e5eaf1'
const tick = { fontSize: 11, fill: '#64748b' }

export function ChartCard({ title, summary, empty, loading, children, hint }: { title: string; summary: string; empty: boolean; loading?: boolean; children: ReactNode; hint?: string }) {
  return (
    <figure aria-label={title} className="flex flex-col rounded-xl border border-line bg-white p-4 shadow-sm">
      <figcaption className="mb-3"><span className="font-medium text-navy-900">{title}</span>{hint && <span className="block text-xs text-slate-500">{hint}</span>}<span className="sr-only">{summary}</span></figcaption>
      {loading ? <Skeleton className="h-56 w-full" /> : empty ? (
        <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-line text-sm text-slate-500">No data yet</div>
      ) : <div className="h-56 min-w-0">{children}</div>}
    </figure>
  )
}
const sum = (l: NameCount[]) => l.reduce((a, b) => a + b.count, 0)
const text = (l: NameCount[]) => l.map((x) => `${x.count} ${x.name.toLowerCase().replace(/_/g, ' ')}`).join(', ')

export function Charts({ a, loading }: { a: DashboardAnalytics | null; loading: boolean }) {
  const time = a?.decisions_over_time ?? []
  const pva = a?.predicted_vs_actual
  const cal = a?.confidence_calibration
  const conflicts = (a?.conflict_categories ?? []).slice(0, 8).map((c) => ({ ...c, name: c.name.replace(/_/g, ' ').toLowerCase() }))
  const bins = (cal?.bins ?? []).map((b) => ({ name: `${b.bin_low.toFixed(1)}–${b.bin_high.toFixed(1)}`, 'Stated confidence': b.avg_confidence, 'Actual accuracy': b.accuracy }))
  const breakdown = (a?.decision_breakdown ?? []).filter((d) => d.count > 0)
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div className="lg:col-span-2">
        <ChartCard title="Decisions over time" loading={loading} empty={!time.some((d) => d.total > 0)} hint={`Last ${a?.days ?? 30} days, by system decision`}
          summary={`${time.reduce((s, d) => s + d.total, 0)} decisions in the last ${a?.days ?? 30} days.`}>
          <ResponsiveContainer width="100%" height="100%"><BarChart data={time} margin={{ left: -20, right: 8 }}>
            <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="date" tick={tick} tickFormatter={(d: string) => d.slice(5)} interval="preserveStartEnd" /><YAxis allowDecimals={false} tick={tick} />
            <Tooltip /><Legend />
            {['APPROVE', 'REVIEW', 'REJECT'].map((k) => <Bar key={k} dataKey={k} stackId="d" fill={OUTCOME_COLORS[k]} />)}
          </BarChart></ResponsiveContainer>
        </ChartCard>
      </div>
      <ChartCard title="Decision breakdown" loading={loading} empty={sum(breakdown) === 0} summary={text(breakdown)}>
        <ResponsiveContainer width="100%" height="100%"><PieChart>
          <Pie data={breakdown} dataKey="count" nameKey="name" innerRadius={50} outerRadius={80} paddingAngle={2}>{breakdown.map((d) => <Cell key={d.name} fill={OUTCOME_COLORS[d.name]} />)}</Pie>
          <Tooltip /><Legend />
        </PieChart></ResponsiveContainer>
      </ChartCard>
      <ChartCard title="Risk distribution" loading={loading} empty={sum(a?.risk_distribution ?? []) === 0} summary={text(a?.risk_distribution ?? [])}>
        <ResponsiveContainer width="100%" height="100%"><BarChart data={a?.risk_distribution ?? []} margin={{ left: -20 }}>
          <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="name" tick={tick} /><YAxis allowDecimals={false} tick={tick} /><Tooltip />
          <Bar dataKey="count" name="Decisions" radius={[4, 4, 0, 0]}>{(a?.risk_distribution ?? []).map((d) => <Cell key={d.name} fill={RISK_COLORS[d.name]} />)}</Bar>
        </BarChart></ResponsiveContainer>
      </ChartCard>
      <ChartCard title="Conflict categories" loading={loading} empty={conflicts.length === 0} hint="Most frequent contradictions found between documents" summary={conflicts.map((c) => `${c.count} ${c.name}`).join(', ')}>
        <ResponsiveContainer width="100%" height="100%"><BarChart data={conflicts} layout="vertical" margin={{ left: 40, right: 12 }}>
          <CartesianGrid stroke={GRID} horizontal={false} /><XAxis type="number" allowDecimals={false} tick={tick} /><YAxis type="category" dataKey="name" tick={tick} width={120} /><Tooltip />
          <Bar dataKey="count" name="Conflicts" fill="#1b3a6b" radius={[0, 4, 4, 0]} />
        </BarChart></ResponsiveContainer>
      </ChartCard>
      <ChartCard title="Predicted versus actual outcomes" loading={loading} empty={!pva || pva.n === 0} hint="Needs recorded outcomes"
        summary={pva ? `${pva.n} outcomes. Flagged: ${pva.matrix.tp} real problems, ${pva.matrix.fp} fine. Approved: ${pva.matrix.fn} problems, ${pva.matrix.tn} fine.` : ''}>
        <ResponsiveContainer width="100%" height="100%"><BarChart data={pva?.by_prediction ?? []} margin={{ left: -20 }}>
          <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="predicted" tick={tick} /><YAxis allowDecimals={false} tick={tick} /><Tooltip /><Legend />
          <Bar dataKey="actual_problem" name="Actually a problem" fill="#dc2626" radius={[4, 4, 0, 0]} /><Bar dataKey="actual_fine" name="Actually fine" fill="#059669" radius={[4, 4, 0, 0]} />
        </BarChart></ResponsiveContainer>
      </ChartCard>
      <div className="lg:col-span-2">
        <ChartCard title="Confidence calibration" loading={loading} empty={bins.length === 0} hint={cal ? `${cal.n_outcomes} outcome(s); calibration status: ${cal.status.replace(/_/g, ' ').toLowerCase()}${typeof cal.brier === 'number' ? ` · Brier ${cal.brier.toFixed(3)}` : ''}${typeof cal.ece === 'number' ? ` · ECE ${cal.ece.toFixed(3)}` : ''}` : ''}
          summary={bins.map((b) => `${b.name}: stated ${b['Stated confidence']}, actual ${b['Actual accuracy']}`).join('; ')}>
          <ResponsiveContainer width="100%" height="100%"><BarChart data={bins} margin={{ left: -20 }}>
            <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="name" tick={tick} /><YAxis domain={[0, 1]} tick={tick} /><Tooltip /><Legend />
            <Bar dataKey="Stated confidence" fill="#94a3b8" radius={[4, 4, 0, 0]} /><Bar dataKey="Actual accuracy" fill="#0b1f3f" radius={[4, 4, 0, 0]} />
          </BarChart></ResponsiveContainer>
        </ChartCard>
      </div>
    </div>
  )
}
