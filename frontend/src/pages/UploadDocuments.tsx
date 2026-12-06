import { useRef, useState, type DragEvent } from 'react'
import { Link } from 'react-router-dom'
import { docsApi, errorMessage } from '../services/api'
import type { DocDetail } from '../types'
import { Button, FilterSelect, LinkButton, PageHeader } from '../components/ui'
import { Icon } from '../components/Icons'
import { useToast } from '../components/Toast'
import { DOC_TYPES } from './Documents'
import { fmtBytes } from '../utils/format'

export const ALLOWED = ['.pdf', '.docx', '.csv', '.json', '.txt']
export const MAX_MB = 10 // mirrors the server default; the server enforces the real limit

type State = 'queued' | 'uploading' | 'done' | 'error'
interface Item { id: number; file: File; state: State; message?: string; doc?: DocDetail }

export function checkFile(f: File): string | null {
  const ext = f.name.includes('.') ? `.${f.name.split('.').pop()!.toLowerCase()}` : ''
  if (!ALLOWED.includes(ext)) return `Unsupported file type${ext ? ` "${ext}"` : ''}. Allowed: ${ALLOWED.join(', ')}`
  if (f.size === 0) return 'The file is empty'
  if (f.size > MAX_MB * 1024 * 1024) return `Larger than ${MAX_MB} MB`
  return null
}
let counter = 0

export default function UploadDocuments() {
  const notify = useToast()
  const input = useRef<HTMLInputElement>(null)
  const [items, setItems] = useState<Item[]>([])
  const [docType, setDocType] = useState('')
  const [busy, setBusy] = useState(false)
  const [over, setOver] = useState(false)

  function add(files: FileList | File[]) {
    const next: Item[] = Array.from(files).map((file) => {
      const bad = checkFile(file)
      return { id: ++counter, file, state: bad ? 'error' : 'queued', message: bad ?? undefined }
    })
    setItems((l) => [...l, ...next])
    if (input.current) input.current.value = ''
  }
  const patch = (id: number, p: Partial<Item>) => setItems((l) => l.map((i) => (i.id === id ? { ...i, ...p } : i)))
  const queued = items.filter((i) => i.state === 'queued')

  async function run() {
    setBusy(true)
    let ok = 0, failed = 0
    for (const it of items.filter((i) => i.state === 'queued')) { // sequential, in the order chosen
      patch(it.id, { state: 'uploading' })
      try { const doc = await docsApi.upload(it.file, docType); patch(it.id, { state: 'done', doc }); ok++ }
      catch (e) { patch(it.id, { state: 'error', message: errorMessage(e) }); failed++ }
    }
    setBusy(false)
    notify(failed ? 'error' : 'success', `${ok} uploaded${failed ? `, ${failed} failed` : ''}`)
  }
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); if (e.dataTransfer.files.length) add(e.dataTransfer.files) }

  return (
    <>
      <PageHeader title="Upload documents" sub={`PDF, DOCX, CSV, JSON or TXT, up to ${MAX_MB} MB each. Scanned PDFs are not supported (no OCR).`} action={<LinkButton to="/documents" variant="secondary">View all documents</LinkButton>} />
      <div onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={onDrop}
        className={`rounded-xl border-2 border-dashed p-8 text-center transition-colors ${over ? 'border-signal bg-blue-50' : 'border-line bg-white'}`}>
        <Icon name="upload" className="mx-auto h-8 w-8 text-slate-400" />
        <label htmlFor="files" className="mt-2 block cursor-pointer text-sm font-medium text-navy-900">Upload invoices, purchase orders, receipts or vendor records</label>
        <p className="mt-1 text-xs text-slate-500">Drag files here or choose them. Upload the invoice together with its purchase order and the vendor master so they can be cross-checked.</p>
        <input id="files" ref={input} type="file" multiple accept={ALLOWED.join(',')} onChange={(e) => e.target.files && add(e.target.files)} className="mx-auto mt-3 block text-sm file:mr-3 file:cursor-pointer file:rounded-md file:border-0 file:bg-navy-900 file:px-3 file:py-2 file:text-sm file:text-white" />
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <FilterSelect label="Document type" value={docType} onChange={setDocType}><option value="">Detect type automatically</option>{DOC_TYPES.map((t) => <option key={t} value={t}>{t.replace('_', ' ').toLowerCase()}</option>)}</FilterSelect>
        <Button onClick={run} loading={busy} disabled={queued.length === 0}>{`Upload ${queued.length} file${queued.length === 1 ? '' : 's'}`}</Button>
        {items.length > 0 && !busy && <Button variant="ghost" onClick={() => setItems([])}>Clear list</Button>}
      </div>
      {items.length > 0 && (
        <ul aria-label="Upload queue" className="mt-5 divide-y divide-line overflow-hidden rounded-lg border border-line bg-white shadow-sm">
          {items.map((i) => (
            <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
              <div className="min-w-0"><p className="truncate font-medium">{i.file.name}</p><p className="text-xs text-slate-500">{fmtBytes(i.file.size)}</p></div>
              <div className="text-right text-xs">
                {i.state === 'queued' && <span className="text-slate-500">Ready</span>}
                {i.state === 'uploading' && <span role="status" className="text-signal">Uploading and extracting…</span>}
                {i.state === 'error' && <span role="alert" className="font-medium text-red-700">{i.message}</span>}
                {i.state === 'done' && i.doc && (
                  <span className="text-emerald-800">{i.doc.status.toLowerCase()} as {i.doc.doc_type.replace('_', ' ').toLowerCase()} · {i.doc.fact_count} facts
                    {i.doc.status_message ? ` (${i.doc.status_message})` : ''} · <Link to={`/documents/${i.doc.id}`} className="text-signal hover:underline">view</Link>
                    {i.doc.doc_type === 'INVOICE' && i.doc.status === 'PROCESSED' && <> · <Link to={`/decisions?invoice=${i.doc.id}`} className="text-signal hover:underline">analyse</Link></>}</span>)}
              </div>
            </li>))}
        </ul>)}
    </>
  )
}
