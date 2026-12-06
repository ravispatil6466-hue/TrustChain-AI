import { useEffect, useMemo, useState } from 'react'
import { decisionsApi, errorMessage, graphApi } from '../services/api'
import type { DecisionSummary, GraphData, GraphEdge, GraphNode } from '../types'
import { ErrorBanner, Loading, PageHeader } from '../components/ui'
import { NODE_COLORS, NODE_H, NODE_W, RELATION_COLORS, layoutGraph } from '../utils/graphLayout'

const trunc = (s: string, n = 24) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

export default function Graph() {
  const [decisions, setDecisions] = useState<DecisionSummary[]>([])
  const [sel, setSel] = useState('')
  const [facts, setFacts] = useState(false) // facts make the all-decisions view very dense; they switch on when one decision is chosen
  const [g, setG] = useState<GraphData | null>(null)
  const [hidden, setHidden] = useState<string[]>([])
  const [pick, setPick] = useState<GraphNode | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { decisionsApi.list(1, 100).then((r) => setDecisions(r.items)).catch(() => undefined) }, [])
  useEffect(() => { setFacts(!!sel) }, [sel])
  useEffect(() => { setG(null); setPick(null); graphApi.get(sel, facts).then(setG).catch((e) => setErr(errorMessage(e))) }, [sel, facts])

  const layout = useMemo(() => (g ? layoutGraph(g.nodes) : null), [g])
  const edges = useMemo(() => (g ? g.edges.filter((e) => !hidden.includes(e.type)) : []), [g, hidden])
  const incident = useMemo(() => (pick ? (g?.edges ?? []).filter((e) => e.source === pick.id || e.target === pick.id) : []), [g, pick])
  if (err) return <ErrorBanner message={err} />

  const path = (e: GraphEdge) => {
    const a = layout!.positions[e.source], b = layout!.positions[e.target]
    if (!a || !b) return ''
    const sameCol = a.x === b.x
    const x1 = sameCol ? a.x + NODE_W : b.x > a.x ? a.x + NODE_W : a.x
    const x2 = sameCol ? b.x + NODE_W : b.x > a.x ? b.x : b.x + NODE_W
    const y1 = a.y + NODE_H / 2, y2 = b.y + NODE_H / 2
    const dx = sameCol ? 70 : (x2 - x1) / 2
    return `M${x1},${y1} C${x1 + dx},${y1} ${x2 - (sameCol ? -70 : dx)},${y2} ${x2},${y2}`
  }
  const label = (id: string) => g?.nodes.find((n) => n.id === id)?.label ?? id
  return (
    <>
      <PageHeader title="Evidence graph" sub="How documents, facts, policies, decisions, reviewers and outcomes connect. Every line comes from recorded evidence or an explicit policy evaluation." />
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <div><label htmlFor="g-dec" className="text-sm">Scope</label><br />
          <select id="g-dec" value={sel} onChange={(e) => setSel(e.target.value)} className="mt-1 rounded-md border border-line bg-white px-2 py-1.5 text-sm"><option value="">All decisions and documents</option>
            {decisions.map((d) => <option key={d.id} value={d.decision_id}>{d.decision_id} · {d.decision} · {d.invoice_number ?? 'n/a'}</option>)}</select></div>
        <label className="flex items-center gap-2 pb-1.5 text-sm"><input type="checkbox" checked={facts} onChange={(e) => setFacts(e.target.checked)} /> Show extracted facts</label>
      </div>
      {!g || !layout ? <Loading label="Building graph" /> : g.nodes.length === 0 ? <p className="rounded-lg border border-dashed border-line bg-white p-8 text-center text-sm text-slate-500">Nothing to show yet. Upload documents and analyse an invoice.</p> : (
        <>
          <fieldset className="mb-3"><legend className="sr-only">Relationship filters</legend>
            <div className="flex flex-wrap gap-3 text-sm">{Object.keys(RELATION_COLORS).filter((r) => g.stats.edge_types[r]).map((r) => (
              <label key={r} className="flex items-center gap-1.5" title={g.relations[r]}><input type="checkbox" checked={!hidden.includes(r)} onChange={() => setHidden((h) => (h.includes(r) ? h.filter((x) => x !== r) : [...h, r]))} />
                <span className="inline-block h-0.5 w-5" style={{ background: RELATION_COLORS[r] }} />{r.replace('_', ' ').toLowerCase()} <span className="text-slate-400">({g.stats.edge_types[r]})</span></label>))}</div></fieldset>
          <p className="mb-2 text-xs text-slate-500">{g.stats.nodes} nodes · {g.stats.edges} relationships · {g.stats.connected_components} connected group(s){g.truncated ? ' · facts hidden because the graph is large' : ''}. Select a node for details.</p>
          <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
            <div className="overflow-auto rounded-lg border border-line bg-white">
              <svg role="img" aria-label="Evidence graph" width={layout.width} height={layout.height} viewBox={`0 0 ${layout.width} ${layout.height}`} className="min-w-full">
                {edges.map((e, i) => <path key={i} d={path(e)} fill="none" stroke={RELATION_COLORS[e.type] ?? '#64748b'} strokeWidth={e.type === 'CONTRADICTS' || e.type === 'VIOLATES' ? 2.4 : 1.2} opacity={e.type === 'SUPPORTS' || e.type === 'DERIVED_FROM' ? 0.28 : 0.85} data-relation={e.type}><title>{`${e.type}: ${label(e.source)} → ${label(e.target)} (${e.basis}) ${e.source_detail}`}</title></path>)}
                {g.nodes.map((n) => { const p = layout.positions[n.id]; const dark = n.type === 'decision'
                  return (
                    <g key={n.id} transform={`translate(${p.x},${p.y})`} tabIndex={0} role="button" aria-label={`${n.type} ${n.label}`} data-node-type={n.type} className="cursor-pointer outline-none"
                       onClick={() => setPick(n)} onKeyDown={(ev) => { if (ev.key === 'Enter' || ev.key === ' ') setPick(n) }}>
                      <rect width={NODE_W} height={NODE_H} rx={6} fill={NODE_COLORS[n.type] ?? '#fff'} stroke={pick?.id === n.id ? '#2f6fed' : '#94a3b8'} strokeWidth={pick?.id === n.id ? 2.5 : 1} />
                      <text x={8} y={19} fontSize={11} fill={dark ? '#fff' : '#0f172a'}>{trunc(n.label)}</text><title>{`${n.type}: ${n.label}`}</title>
                    </g>) })}
              </svg>
            </div>
            <aside aria-label="Node details" aria-live="polite" className="rounded-lg border border-line bg-white p-3 text-sm">
              {!pick ? <p className="text-slate-500">Select a node to see what it is and why it is connected.</p> : (
                <><p className="text-xs uppercase tracking-wide text-slate-500">{pick.type.replace('_', ' ')}</p><p className="font-medium break-words">{pick.label}</p>
                  <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap font-mono text-xs">{JSON.stringify(pick.data, null, 1)}</pre>
                  <p className="mt-3 font-medium">Relationships ({incident.length})</p>
                  <ul className="mt-1 space-y-1.5">{incident.map((e, i) => <li key={i} className="text-xs"><span className="font-mono font-semibold" style={{ color: RELATION_COLORS[e.type] }}>{e.type}</span> {e.source === pick.id ? '→' : '←'} {label(e.source === pick.id ? e.target : e.source)}<br /><span className="text-slate-500">{e.basis}: {e.source_detail}</span></li>)}</ul></>)}
            </aside>
          </div>
        </>)}
    </>
  )
}
