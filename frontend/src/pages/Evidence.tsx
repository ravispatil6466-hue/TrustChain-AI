import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage, evidenceApi } from '../services/api'
import type { Fact, Paged, SearchResult } from '../types'
import { Empty, ErrorBanner, FilterSelect, PageHeader, Pager, SearchBox, TableSkeleton, Toolbar } from '../components/ui'
import { useDebounced } from '../hooks/useDebounced'
import { FactsTable } from '../components/FactsTable'
import { factLabel } from '../utils/format'

const TYPES = ['invoice_id', 'vendor_name', 'vendor_id', 'vendor_status', 'invoice_amount', 'po_number', 'po_amount', 'invoice_date', 'due_date', 'tax_amount', 'payment_details', 'approval_status', 'approved_by']
const DOC_TYPES = ['INVOICE', 'PURCHASE_ORDER', 'VENDOR_MASTER', 'APPROVAL', 'RECEIPT', 'POLICY', 'OTHER']

function Facts() {
  const [data, setData] = useState<Paged<Fact> | null>(null)
  const [page, setPage] = useState(1)
  const [type, setType] = useState('')
  const [text, setText] = useState('')
  const [dt, setDt] = useState('')
  const dtext = useDebounced(text)
  const [err, setErr] = useState('')
  useEffect(() => { setData(null); setErr(''); evidenceApi.list(page, type, { text: dtext, doc_type: dt }).then(setData).catch((e) => setErr(errorMessage(e))) }, [page, type, dtext, dt])
  useEffect(() => setPage(1), [dtext, dt])
  return (
    <>
      <Toolbar>
        <SearchBox label="Search facts" placeholder="Search values, e.g. INV-2026 or Acme" value={text} onChange={setText} />
        <div className="flex items-center gap-2"><label htmlFor="ftype" className="text-sm text-slate-600">Fact type</label>
          <select id="ftype" value={type} onChange={(e) => { setType(e.target.value); setPage(1) }} className="rounded-md border border-line bg-white px-2.5 py-2 text-sm shadow-sm"><option value="">All</option>{TYPES.map((t) => <option key={t} value={t}>{factLabel(t)}</option>)}</select></div>
        <FilterSelect label="Filter by document type" value={dt} onChange={setDt}><option value="">All document types</option>{DOC_TYPES.map((t) => <option key={t} value={t}>{t.replace('_', ' ').toLowerCase()}</option>)}</FilterSelect>
      </Toolbar>
      {err ? <ErrorBanner message={err} /> : !data ? <TableSkeleton /> : data.items.length === 0 ? <Empty title="No evidence found" hint="Upload documents, or change the search and filters." /> : (
        <><FactsTable facts={data.items} showDoc /><Pager page={page} pageSize={data.page_size} total={data.total} onPage={setPage} /></>)}
    </>
  )
}

function Search() {
  const [q, setQ] = useState('')
  const [dt, setDt] = useState('')
  const [res, setRes] = useState<SearchResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  async function run(e: FormEvent) {
    e.preventDefault(); setErr(''); setBusy(true)
    try { setRes(await evidenceApi.search(q, dt)) } catch (x) { setErr(errorMessage(x)) } finally { setBusy(false) }
  }
  return (
    <>
      <form onSubmit={run} className="mb-4 flex flex-wrap items-end gap-3" aria-label="Search documents">
        <div className="grow"><label htmlFor="q" className="text-sm font-medium">Search all documents</label>
          <input id="q" value={q} onChange={(e) => setQ(e.target.value)} minLength={2} required placeholder="e.g. Bright Tools bank account" className="mt-1 w-full rounded-md border border-line bg-white px-3 py-2 text-sm" /></div>
        <div><label htmlFor="dt" className="text-sm font-medium">Document type</label>
          <select id="dt" value={dt} onChange={(e) => setDt(e.target.value)} className="mt-1 rounded-md border border-line bg-white px-2 py-2 text-sm"><option value="">All</option>{DOC_TYPES.map((t) => <option key={t} value={t}>{t.replace('_', ' ').toLowerCase()}</option>)}</select></div>
        <button disabled={busy} className="rounded-md bg-navy-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60">{busy ? 'Searching…' : 'Search'}</button>
      </form>
      {err && <ErrorBanner message={err} />}
      {res && <>
        <p className="mb-2 text-sm">Retrieval mode: <span className="font-medium">{res.mode}</span> · index: {res.vector_backend}</p>
        {res.fallback_reason && <p className="mb-3 rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">Fallback in use: {res.fallback_reason}. These are keyword matches, not Gemini semantic search.</p>}
        {res.hits.length === 0 ? <Empty title="No matching passages" hint="Try different words or clear the document type filter." /> : res.hits.map((h) => (
          <div key={h.chunk_id} className="mb-2 rounded-lg border border-line bg-white p-3 text-sm">
            <div className="text-xs text-slate-500"><span className="font-mono">[{h.citation_id}]</span> <Link className="text-signal hover:underline" to={`/documents/${h.document_id}`}>{h.filename}</Link>, {h.source_ref} · {h.doc_type.replace('_', ' ').toLowerCase()} · score {h.scores.hybrid.toFixed(2)} (keyword {h.scores.bm25.toFixed(2)}, vector {h.scores.dense.toFixed(2)})</div>
            <pre className="mt-1 whitespace-pre-wrap font-mono text-xs">{h.text}</pre></div>))}</>}
    </>
  )
}

export default function Evidence() {
  const [tab, setTab] = useState<'facts' | 'search'>('facts')
  const tabCls = (t: string) => `rounded-md px-3 py-1.5 text-sm ${tab === t ? 'bg-navy-900 text-white' : 'bg-white text-slate-700 border border-line'}`
  return (
    <>
      <PageHeader title="Evidence explorer" sub="Extracted facts with provenance, and cited passage search across every uploaded document." />
      <div className="mb-4 flex gap-2" role="tablist">
        <button role="tab" aria-selected={tab === 'facts'} className={tabCls('facts')} onClick={() => setTab('facts')}>Extracted facts</button>
        <button role="tab" aria-selected={tab === 'search'} className={tabCls('search')} onClick={() => setTab('search')}>Search passages</button>
      </div>
      {tab === 'facts' ? <Facts /> : <Search />}
    </>
  )
}
