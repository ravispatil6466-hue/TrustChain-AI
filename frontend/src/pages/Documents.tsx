import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { docsApi, errorMessage } from '../services/api'
import type { Doc } from '../types'
import { Empty, ErrorBanner, FilterSelect, LinkButton, PageHeader, Pager, SearchBox, StatusBadge, TableSkeleton, TableWrap, Toolbar } from '../components/ui'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { useToast } from '../components/Toast'
import { useDebounced } from '../hooks/useDebounced'
import { fmtBytes, fmtDate } from '../utils/format'

const PAGE_SIZE = 10
export const DOC_TYPES = ['INVOICE', 'PURCHASE_ORDER', 'VENDOR_MASTER', 'APPROVAL', 'RECEIPT', 'POLICY', 'OTHER']

export default function Documents() {
  const notify = useToast()
  const [docs, setDocs] = useState<Doc[] | null>(null)
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [status, setStatus] = useState('')
  const [type, setType] = useState('')
  const [err, setErr] = useState('')
  const [target, setTarget] = useState<Doc | null>(null)
  const [deleting, setDeleting] = useState(false)
  const dq = useDebounced(q)
  const filtered = !!(dq || status || type)

  const load = useCallback(() => {
    setErr('')
    docsApi.list(page, PAGE_SIZE, type, { q: dq, status }).then((r) => { setDocs(r.items); setTotal(r.total) }).catch((e) => setErr(errorMessage(e)))
  }, [page, dq, status, type])
  useEffect(load, [load])
  useEffect(() => setPage(1), [dq, status, type])

  async function remove() {
    if (!target) return
    setDeleting(true)
    try { await docsApi.remove(target.id); notify('success', `Deleted ${target.filename}`); setTarget(null); load() }
    catch (e) { setErr(errorMessage(e)); setTarget(null) } finally { setDeleting(false) }
  }
  return (
    <>
      <PageHeader title="Documents" sub="Everything uploaded for analysis. Open a document to see the evidence extracted from it."
        action={<LinkButton to="/documents/upload">Upload documents</LinkButton>} />
      <Toolbar>
        <SearchBox label="Search documents" placeholder="Search by file name" value={q} onChange={setQ} />
        <FilterSelect label="Filter by type" value={type} onChange={setType}><option value="">All types</option>{DOC_TYPES.map((t) => <option key={t} value={t}>{t.replace('_', ' ').toLowerCase()}</option>)}</FilterSelect>
        <FilterSelect label="Filter by status" value={status} onChange={setStatus}><option value="">All statuses</option><option value="PROCESSED">processed</option><option value="UNSUPPORTED">unsupported</option><option value="FAILED">failed</option></FilterSelect>
      </Toolbar>
      {err && <div className="mb-4"><ErrorBanner message={err} /></div>}
      {!docs ? <TableSkeleton /> : docs.length === 0 ? (
        filtered ? <Empty title="No documents match" hint="Try a different search or clear the filters." /> : <Empty title="No documents yet" hint="Upload your first invoice to start extracting evidence." />
      ) : (
        <>
          <TableWrap>
            <table className="w-full text-left text-sm">
              <thead className="border-b border-line bg-slate-50 text-slate-600"><tr>
                <th className="px-3 py-2 font-medium">File</th><th className="px-3 py-2 font-medium">Type</th><th className="px-3 py-2 font-medium">Status</th><th className="px-3 py-2 font-medium">Facts</th>
                <th className="px-3 py-2 font-medium">Size</th><th className="px-3 py-2 font-medium">Uploaded</th><th className="px-3 py-2"><span className="sr-only">Actions</span></th></tr></thead>
              <tbody>{docs.map((d) => (
                <tr key={d.id} className="border-b border-line transition-colors last:border-0 hover:bg-slate-50/70">
                  <td className="px-3 py-2"><Link to={`/documents/${d.id}`} className="font-medium text-signal hover:underline">{d.filename}</Link><div className="font-mono text-xs text-slate-400">sha256 {d.sha256.slice(0, 12)}…</div></td>
                  <td className="px-3 py-2 text-xs capitalize">{d.doc_type.replace('_', ' ').toLowerCase()}</td>
                  <td className="px-3 py-2"><StatusBadge status={d.status} /></td>
                  <td className="px-3 py-2">{d.fact_count}</td><td className="px-3 py-2">{fmtBytes(d.size_bytes)}</td><td className="px-3 py-2">{fmtDate(d.created_at)}</td>
                  <td className="px-3 py-2 text-right"><button onClick={() => setTarget(d)} className="text-xs text-red-700 hover:underline" aria-label={`Delete ${d.filename}`}>Delete</button></td>
                </tr>))}</tbody>
            </table>
          </TableWrap>
          <Pager page={page} pageSize={PAGE_SIZE} total={total} onPage={setPage} />
        </>)}
      <ConfirmDialog open={!!target} title="Delete this document?" confirmLabel="Delete" danger busy={deleting} onConfirm={remove} onCancel={() => setTarget(null)}>
        <p><span className="font-medium">{target?.filename}</span> and its extracted evidence will be removed. Existing decisions keep their recorded evidence.</p>
      </ConfirmDialog>
    </>
  )
}
