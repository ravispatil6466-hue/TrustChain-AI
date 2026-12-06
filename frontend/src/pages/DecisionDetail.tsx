import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { decisionsApi, errorMessage } from '../services/api'
import { useAuth } from '../services/auth'
import { ReviewPanel } from '../components/ReviewPanel'
import { OutcomePanel } from '../components/OutcomePanel'
import type { Conflict, Decision, EvRef } from '../types'
import { Card, DecisionBadge, ErrorBanner, Level, Loading, PageHeader } from '../components/ui'
import { factLabel, fmtDate, pct } from '../utils/format'

function Ev({ e }: { e: EvRef }) {
  return (
    <div className="rounded border border-line bg-slate-50 p-2 text-sm">
      <div className="text-xs uppercase tracking-wide text-slate-500">{factLabel(e.fact_type)}</div>
      <div className="font-medium break-words">{e.value}</div>
      <div className="text-xs text-slate-500">{e.document_id ? <Link className="text-signal hover:underline" to={`/documents/${e.document_id}`}>{e.filename}</Link> : e.filename} · {e.source_ref}</div>
      <div className="font-mono text-xs text-slate-400">{e.fact_id}</div>
    </div>
  )
}
export function ConflictCard({ c }: { c: Conflict }) {
  return (
    <div className="mb-3 rounded-lg border border-line p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2"><span className="font-medium">{c.conflict_type.replace(/_/g, ' ')}</span><Level value={c.severity} /></div>
      <p className="mb-2 text-sm">{c.explanation}</p>
      <div className="grid gap-2 md:grid-cols-2"><Ev e={c.evidence_a} /><Ev e={c.evidence_b} /></div>
    </div>
  )
}

export default function DecisionDetail() {
  const { ref } = useParams()
  const [d, setD] = useState<Decision | null>(null)
  const [err, setErr] = useState('')
  const { user } = useAuth()
  const load = () => decisionsApi.get(ref!).then(setD).catch((e) => setErr(errorMessage(e)))
  useEffect(() => { load() }, [ref]) // eslint-disable-line react-hooks/exhaustive-deps
  if (err) return <><ErrorBanner message={err} /><Link to="/decisions" className="mt-4 inline-block text-sm text-signal hover:underline">Back to decisions</Link></>
  if (!d) return <Loading />
  const cb = d.confidence_breakdown
  return (
    <>
      <PageHeader title={d.decision_id} sub={`Invoice document #${d.invoice_document_id} · ${fmtDate(d.created_at)}`} action={<DecisionBadge decision={d.decision} />} />
      {d.human_review_required && !d.review && <div className="mb-4 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">Human review required before any payment action.</div>}
      <ReviewPanel d={d} role={user?.role ?? ''} onDone={load} />
      <OutcomePanel d={d} role={user?.role ?? ''} onDone={load} />
      <Card title="Decision explanation" id="expl">
        <p className="text-sm">{d.explanation.summary}</p>
        <p className="mt-3 text-sm"><span className="font-medium">Recommended action:</span> {d.recommended_action}</p>
        {d.reason_codes.length > 0 && <div className="mt-3 flex flex-wrap gap-1.5">{d.reason_codes.map((c) => <span key={c} className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs">{c}</span>)}</div>}
        {d.notes.length > 0 && <ul className="mt-3 list-disc pl-5 text-xs text-slate-600">{d.notes.map((n, i) => <li key={i}>{n.message}</li>)}</ul>}
      </Card>

      <div className="mb-6 grid gap-4 md:grid-cols-3">
        {[['Risk score', `${d.risk_score}/100`, d.metric_definitions.risk_score, d.risk_level], ['Evidence coverage', pct(cb.evidence_coverage), d.metric_definitions.evidence_coverage, `${d.evidence_coverage.present} of ${d.evidence_coverage.required} items`],
          ['Confidence', pct(cb.value), d.metric_definitions.confidence, cb.calibration_version === 'uncalibrated' ? 'uncalibrated' : `calibrated ${cb.calibration_version} (raw ${pct(d.confidence_raw ?? cb.value)})`]].map(([t, v, def, extra]) => (
          <div key={t} className="rounded-lg border border-line bg-white p-4"><p className="text-sm text-slate-500">{t}</p><p className="text-3xl font-semibold text-navy-900">{v}</p>
            <p className="text-xs text-slate-500">{extra}</p><p className="mt-2 text-xs text-slate-500">{def}</p></div>))}
      </div>

      <Card title={`Contradictions (${d.conflicting_evidence.length})`} id="conf">
        {d.conflicting_evidence.length === 0 ? <p className="text-sm text-slate-500">No contradictions between the documents.</p> : d.conflicting_evidence.map((c, i) => <ConflictCard key={i} c={c} />)}
      </Card>

      <Card title="Policy evaluation" id="pol">
        <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-slate-500"><tr><th className="py-1 pr-3 font-medium">Policy</th><th className="pr-3 font-medium">Result</th><th className="font-medium">Why</th></tr></thead>
          <tbody>{d.policy_results.map((p) => (
            <tr key={p.key} className="border-t border-line align-top"><td className="py-2 pr-3">{p.name}<div className="text-xs text-slate-500">{p.mandatory ? 'mandatory' : 'advisory'} · on fail: {p.on_fail}</div></td>
              <td className="pr-3"><Level value={p.status} /></td><td className="py-2">{p.message}</td></tr>))}</tbody></table></div>
      </Card>

      <Card title={`Missing evidence (${d.missing_evidence.length})`} id="miss">
        {d.missing_evidence.length === 0 ? <p className="text-sm text-slate-500">All required evidence is present.</p> : (
          <ul className="space-y-2 text-sm">{d.missing_evidence.map((m) => <li key={m.item}><span className="font-medium">{factLabel(m.item.toLowerCase())}</span> <span className="text-xs text-slate-500">needs a {m.document_type.toLowerCase().replace('_', ' ')} document{m.blocking ? ' · blocks approval' : ''}</span><br />{m.reason}</li>)}</ul>)}
      </Card>

      <Card title={`Supporting evidence (${d.supporting_evidence.length})`} id="sup">
        <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-slate-500"><tr><th className="py-1 pr-3 font-medium">Fact</th><th className="pr-3 font-medium">Value</th><th className="pr-3 font-medium">Citation</th><th className="font-medium">Confidence</th></tr></thead>
          <tbody>{d.supporting_evidence.map((e) => (
            <tr key={e.fact_id} className="border-t border-line"><td className="py-1.5 pr-3 capitalize">{factLabel(e.fact_type)}<div className="font-mono text-xs text-slate-400">{e.fact_id}</div></td>
              <td className="pr-3 break-words">{e.value}</td><td className="pr-3 text-xs text-slate-600">{e.citation}</td><td>{pct(e.confidence)}</td></tr>))}</tbody></table></div>
      </Card>

      <Card title="How the numbers were calculated" id="calc">
        <p className="mb-2 text-sm font-medium">Risk breakdown</p>
        {d.risk_breakdown.length === 0 ? <p className="text-sm text-slate-500">No risk contributions.</p> : <ul className="mb-4 text-sm">{d.risk_breakdown.map((r, i) => <li key={i} className="flex justify-between border-t border-line py-1"><span>{r.detail}</span><span className="font-mono">+{r.points}</span></li>)}</ul>}
        <p className="mb-1 text-sm font-medium">Confidence factors</p>
        <ul className="list-disc pl-5 text-sm">{d.explanation.confidence_factors.map((f, i) => <li key={i}>{f}</li>)}</ul>
      </Card>

      <Card title="AI assessment (Gemini)" id="ai">
        <p className="text-sm">Status: <span className="font-medium">{d.ai.status}</span> · model {d.ai.model}</p>
        {d.ai.reason && <p className="mt-1 text-sm text-slate-600">{d.ai.reason}</p>}
        {d.ai.status === 'USED' && <>
          <p className="mt-2 text-sm">Recommended: <span className="font-medium">{d.ai.recommended_decision}</span> {d.ai.verification.agrees_with_rules ? '(agrees with the rules)' : '(differs from the rules)'}</p>
          <p className="mt-1 text-sm">{d.ai.rationale}</p>
          {d.ai.additional_concerns.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm">{d.ai.additional_concerns.map((c, i) => <li key={i}>{c}</li>)}</ul>}
          {d.ai.usage && <p className="mt-2 text-xs text-slate-500">{d.ai.usage.prompt_tokens} input / {d.ai.usage.output_tokens} output tokens · est. ${d.ai.usage.cost_usd.toFixed(4)}</p>}</>}
        {d.ai.verification.actions.length > 0 && <div className="mt-3 rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900"><p className="font-medium">Verification layer</p><ul className="list-disc pl-4">{d.ai.verification.actions.map((a, i) => <li key={i}>{a}</li>)}</ul></div>}
      </Card>

      <Card title="Retrieved context and citations" id="cit">
        <p className="mb-2 text-sm">Retrieval mode: <span className="font-medium">{d.retrieval.mode}</span> · index: {d.retrieval.vector_backend}</p>
        {d.retrieval.fallback_reason && <p className="mb-3 rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">Fallback in use: {d.retrieval.fallback_reason}. Results are lexical (keyword) matches, not Gemini semantic search.</p>}
        {d.citations.length === 0 ? <p className="text-sm text-slate-500">No supporting passages were retrieved.</p> : d.citations.map((c) => (
          <div key={c.citation_id} className="mb-2 rounded border border-line p-2 text-sm"><div className="text-xs text-slate-500"><span className="font-mono">[{c.citation_id}]</span> {c.filename}, {c.source_ref} · {c.purpose?.replace('_', ' ')} · score {c.scores.hybrid.toFixed(2)}</div><pre className="mt-1 whitespace-pre-wrap font-mono text-xs">{c.text}</pre></div>))}
      </Card>
    </>
  )
}
