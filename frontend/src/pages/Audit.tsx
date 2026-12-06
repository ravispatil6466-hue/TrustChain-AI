import { Fragment, useCallback, useEffect, useState } from 'react'
import { auditApi, errorMessage } from '../services/api'
import type { AuditEvent, VerifyResult } from '../types'
import { Empty, ErrorBanner, Loading, PageHeader, Pager } from '../components/ui'

const short = (h: string) => `${h.slice(0, 10)}…${h.slice(-6)}`

export default function Audit() {
  const [rows, setRows] = useState<AuditEvent[] | null>(null)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [dec, setDec] = useState('')
  const [etype, setEtype] = useState('')
  const [open, setOpen] = useState<number | null>(null)
  const [res, setRes] = useState<VerifyResult | null>(null)
  const [anchorHash, setAnchorHash] = useState('')
  const [anchorSeq, setAnchorSeq] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const load = useCallback(() => { auditApi.list(page, dec.trim(), etype).then((r) => { setRows(r.items); setTotal(r.total) }).catch((e) => setErr(errorMessage(e))) }, [page, dec, etype])
  useEffect(load, [load])

  async function verify() {
    setErr(''); setBusy(true)
    try { setRes(await auditApi.verify(anchorHash.trim() || undefined, anchorSeq.trim() === '' ? undefined : Number(anchorSeq))) }
    catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  const field = 'mt-1 rounded-md border border-line bg-white px-2 py-1.5 text-sm'
  return (
    <>
      <PageHeader title="Audit trail" sub="Every decision, review, outcome, policy and role change, linked by SHA-256 hashes. Tamper-evident, not tamper-proof." />
      <section aria-labelledby="ver-h" className="mb-6 rounded-lg border border-line bg-white p-4">
        <h2 id="ver-h" className="mb-2 font-medium">Integrity verification</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <div className="md:col-span-2"><label htmlFor="a-hash" className="text-sm">Expected head hash (optional, from your external record)</label><input id="a-hash" className={`${field} w-full font-mono`} value={anchorHash} onChange={(e) => setAnchorHash(e.target.value)} maxLength={64} /></div>
          <div><label htmlFor="a-seq" className="text-sm">Expected head sequence (optional)</label><input id="a-seq" type="number" min={0} className={`${field} w-full`} value={anchorSeq} onChange={(e) => setAnchorSeq(e.target.value)} /></div>
        </div>
        <button onClick={verify} disabled={busy} className="mt-3 rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60">{busy ? 'Verifying…' : 'Verify chain'}</button>
        {res && (
          <div role="status" className={`mt-4 rounded-md border p-3 text-sm ${res.valid ? 'border-emerald-300 bg-emerald-50 text-emerald-900' : 'border-red-300 bg-red-50 text-red-900'}`}>
            <p className="font-semibold">{res.valid ? 'Chain valid' : `Chain BROKEN: ${res.issues.length} issue(s)`} · {res.events_checked} events checked</p>
            <p className="mt-1 font-mono text-xs break-all">head #{res.head_seq} {res.head_hash}</p>
            {res.issues.length > 0 && <ul className="mt-2 list-disc pl-5">{res.issues.map((i, k) => <li key={k}><span className="font-mono text-xs">{i.type}</span>{i.seq !== null ? ` at event #${i.seq}` : ''}: {i.detail}</li>)}</ul>}
            <p className="mt-2 text-xs">Checks run: {res.checks.join('; ')}.</p>
            <p className="mt-1 text-xs">{res.trust_note}</p>
          </div>)}
      </section>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <div><label htmlFor="f-dec" className="text-sm">Decision ID</label><br /><input id="f-dec" placeholder="DEC-0001 or SYSTEM" className={field} value={dec} onChange={(e) => { setDec(e.target.value); setPage(1) }} /></div>
        <div><label htmlFor="f-type" className="text-sm">Event type</label><br />
          <select id="f-type" className={field} value={etype} onChange={(e) => { setEtype(e.target.value); setPage(1) }}><option value="">All</option>
            {['DECISION_CREATED', 'REVIEW_APPROVED', 'REVIEW_REJECTED', 'REVIEW_OVERRIDDEN', 'OUTCOME_RECORDED', 'POLICY_CREATED', 'POLICY_UPDATED', 'USER_ROLE_CHANGED', 'CALIBRATION_UPDATED'].map((t) => <option key={t}>{t}</option>)}</select></div>
      </div>
      {err && <ErrorBanner message={err} />}
      {!rows ? <Loading /> : rows.length === 0 ? <Empty title="No audit events" hint="Events appear when decisions are created or reviewed." /> : (
        <><div className="overflow-x-auto rounded-lg border border-line bg-white"><table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-slate-50 text-slate-600"><tr>{['#', 'Event', 'Decision', 'Actor', 'Time (UTC)', 'Previous hash', 'Hash'].map((h) => <th key={h} className="px-3 py-2 font-medium">{h}</th>)}</tr></thead>
          <tbody>{rows.map((e) => (
            <Fragment key={e.id}>
              <tr className="cursor-pointer border-b border-line hover:bg-slate-50" onClick={() => setOpen(open === e.id ? null : e.id)}>
                <td className="px-3 py-2 font-mono text-xs">{e.seq}</td><td className="px-3 py-2"><button className="text-left text-signal hover:underline" aria-expanded={open === e.id}>{e.event_type}</button></td>
                <td className="px-3 py-2 font-mono text-xs">{e.decision_id}</td><td className="px-3 py-2">{e.actor}</td><td className="px-3 py-2 text-xs">{e.timestamp.replace('T', ' ').slice(0, 19)}</td>
                <td className="px-3 py-2 font-mono text-xs">{short(e.prev_hash)}</td><td className="px-3 py-2 font-mono text-xs">{short(e.hash)} {!e.hash_ok && <span className="text-red-700">MISMATCH</span>}</td></tr>
              {open === e.id && <tr className="border-b border-line bg-slate-50"><td colSpan={7} className="px-3 py-2"><pre className="max-h-64 overflow-auto whitespace-pre-wrap font-mono text-xs">{JSON.stringify(e.data, null, 2)}</pre><p className="mt-1 break-all font-mono text-xs text-slate-500">hash {e.hash}<br />prev {e.prev_hash}</p></td></tr>}
            </Fragment>))}</tbody></table></div>
          <Pager page={page} pageSize={25} total={total} onPage={setPage} /></>)}
    </>
  )
}
