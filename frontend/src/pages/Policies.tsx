import { useEffect, useState } from 'react'
import { errorMessage, policiesApi } from '../services/api'
import { useAuth } from '../services/auth'
import type { Policy } from '../types'
import { Empty, ErrorBanner, FilterSelect, Level, PageHeader, SearchBox, TableSkeleton, Toolbar } from '../components/ui'

function Row({ p, canEdit, onSaved }: { p: Policy; canEdit: boolean; onSaved: (p: Policy) => void }) {
  const [open, setOpen] = useState(false)
  const [params, setParams] = useState(JSON.stringify(p.params))
  const [sev, setSev] = useState(p.severity)
  const [onFail, setOnFail] = useState(p.on_fail)
  const [mand, setMand] = useState(p.mandatory)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  async function save(patch?: Partial<Policy>) {
    setErr('')
    let parsed: Record<string, unknown>
    try { parsed = JSON.parse(params) } catch { setErr('Parameters must be valid JSON'); return }
    setBusy(true)
    try { onSaved(await policiesApi.update(p.id, { params: parsed, severity: sev, on_fail: onFail, mandatory: mand, ...patch })); setOpen(false) }
    catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  return (
    <div className="mb-3 rounded-lg border border-line bg-white p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><p className="font-medium">{p.name}</p><p className="text-sm text-slate-500">{p.description}</p>
          <p className="mt-1 text-xs text-slate-500"><span className="font-mono">{p.rule_type}</span> · <Level value={p.severity} /> · {p.mandatory ? 'mandatory' : 'advisory'} · on fail: {p.on_fail} · <span className="font-mono">{JSON.stringify(p.params)}</span></p></div>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={p.enabled} disabled={!canEdit || busy} onChange={(e) => save({ enabled: e.target.checked })} aria-label={`Enable ${p.name}`} /> Enabled</label>
          {canEdit && <button onClick={() => setOpen(!open)} className="text-sm text-signal hover:underline">{open ? 'Cancel' : 'Edit'}</button>}
        </div>
      </div>
      {open && canEdit && (
        <div className="mt-3 grid gap-3 border-t border-line pt-3 md:grid-cols-4">
          <div className="md:col-span-4"><label htmlFor={`params-${p.id}`} className="text-sm font-medium">Parameters (JSON)</label>
            <input id={`params-${p.id}`} value={params} onChange={(e) => setParams(e.target.value)} className="mt-1 w-full rounded-md border border-line px-3 py-2 font-mono text-sm" /></div>
          <div><label htmlFor={`sev-${p.id}`} className="text-sm font-medium">Severity</label>
            <select id={`sev-${p.id}`} value={sev} onChange={(e) => setSev(e.target.value as Policy['severity'])} className="mt-1 w-full rounded-md border border-line px-2 py-2 text-sm">{['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((s) => <option key={s}>{s}</option>)}</select></div>
          <div><label htmlFor={`of-${p.id}`} className="text-sm font-medium">On failure</label>
            <select id={`of-${p.id}`} value={onFail} onChange={(e) => setOnFail(e.target.value as Policy['on_fail'])} className="mt-1 w-full rounded-md border border-line px-2 py-2 text-sm"><option>REVIEW</option><option>REJECT</option></select></div>
          <label className="flex items-center gap-2 pt-6 text-sm"><input type="checkbox" checked={mand} onChange={(e) => setMand(e.target.checked)} /> Mandatory</label>
          <div className="pt-5"><button onClick={() => save()} disabled={busy} className="rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60">{busy ? 'Saving…' : 'Save'}</button></div>
          {err && <div className="md:col-span-4"><ErrorBanner message={err} /></div>}
        </div>)}
      {!open && err && <div className="mt-2"><ErrorBanner message={err} /></div>}
    </div>
  )
}

export default function Policies() {
  const { user } = useAuth()
  const [list, setList] = useState<Policy[] | null>(null)
  const [err, setErr] = useState('')
  const [q, setQ] = useState('')
  const [state, setState] = useState('')
  useEffect(() => { policiesApi.list().then(setList).catch((e) => setErr(errorMessage(e))) }, [])
  if (err) return <ErrorBanner message={err} />
  if (!list) return <TableSkeleton rows={4} />
  const canEdit = user?.role === 'admin'
  return (
    <>
      <PageHeader title="Policies" sub="Deterministic procurement rules. They are stored in the database, not in AI prompts, and Gemini cannot override a mandatory policy." />
      {!canEdit && <p className="mb-4 rounded-md border border-line bg-white px-4 py-3 text-sm text-slate-600">You can view policies. Only administrators can change them.</p>}
      <Toolbar>
        <SearchBox label="Search policies" placeholder="Search by name or rule type" value={q} onChange={setQ} />
        <FilterSelect label="Filter by state" value={state} onChange={setState}><option value="">All policies</option><option value="on">enabled</option><option value="off">disabled</option></FilterSelect>
      </Toolbar>
      {(() => {
        const shown = list.filter((p) => (!q || `${p.name} ${p.rule_type} ${p.key}`.toLowerCase().includes(q.toLowerCase())) && (!state || (state === 'on') === p.enabled))
        return shown.length === 0 ? <Empty title="No policies match" hint="Clear the search or filter." /> : shown.map((p) => <Row key={p.id} p={p} canEdit={canEdit} onSaved={(n) => setList((l) => l!.map((x) => (x.id === n.id ? n : x)))} />)
      })()}
    </>
  )
}
