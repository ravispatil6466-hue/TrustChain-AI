import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { docsApi, errorMessage } from '../services/api'
import type { DocDetail } from '../types'
import { Empty, ErrorBanner, Loading, PageHeader, StatusBadge } from '../components/ui'
import { FactsTable } from '../components/FactsTable'
import { fmtBytes, fmtDate } from '../utils/format'

export default function DocumentDetail() {
  const { id } = useParams()
  const [doc, setDoc] = useState<DocDetail | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { docsApi.get(Number(id)).then(setDoc).catch((e) => setErr(errorMessage(e))) }, [id])
  if (err) return <><ErrorBanner message={err} /><Link to="/documents" className="mt-4 inline-block text-sm text-signal hover:underline">Back to documents</Link></>
  if (!doc) return <Loading />
  return (
    <>
      <PageHeader title={doc.filename} sub={`${doc.doc_type.replace('_', ' ').toLowerCase()} · ${fmtBytes(doc.size_bytes)} · ${doc.page_count} page(s) · uploaded ${fmtDate(doc.created_at)}`} action={<StatusBadge status={doc.status} />} />
      {doc.status_message && <div className="mb-4"><ErrorBanner message={doc.status_message} /></div>}
      <p className="mb-6 break-all font-mono text-xs text-slate-500">SHA-256 {doc.sha256}</p>
      <h2 className="mb-2 font-medium">Extracted evidence ({doc.facts.length})</h2>
      {doc.facts.length === 0 ? <Empty title="No evidence extracted" hint="No recognised invoice fields were found in this document." /> : <FactsTable facts={doc.facts} />}
      {doc.text_preview && <><h2 className="mb-2 mt-8 font-medium">Text preview</h2>
        <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-white p-4 font-mono text-xs">{doc.text_preview}</pre></>}
    </>
  )
}
