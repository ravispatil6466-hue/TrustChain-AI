import { Link } from 'react-router-dom'
import type { Fact } from '../types'
import { factLabel, fmtFactValue } from '../utils/format'

export function FactsTable({ facts, showDoc = false }: { facts: Fact[]; showDoc?: boolean }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-line bg-white">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-line bg-slate-50 text-slate-600">
          <tr>
            <th className="px-3 py-2 font-medium">Fact</th><th className="px-3 py-2 font-medium">Value</th>
            <th className="px-3 py-2 font-medium">Source</th><th className="px-3 py-2 font-medium">Method</th>
            <th className="px-3 py-2 font-medium">Confidence</th>
          </tr>
        </thead>
        <tbody>
          {facts.map((f) => (
            <tr key={f.id} className="border-b border-line last:border-0">
              <td className="px-3 py-2"><div className="font-medium capitalize">{factLabel(f.fact_type)}</div><div className="font-mono text-xs text-slate-500">{f.fact_id}</div></td>
              <td className="px-3 py-2 break-words">{fmtFactValue(f.fact_type, f.value, f.currency)}<div className="text-xs text-slate-400">as written: {f.raw_text}</div></td>
              <td className="px-3 py-2">{showDoc ? <Link className="text-signal hover:underline" to={`/documents/${f.document_id}`}>Doc #{f.document_id}</Link> : null} <span className="text-slate-600">{f.source_ref}</span></td>
              <td className="px-3 py-2 font-mono text-xs">{f.method}</td>
              <td className="px-3 py-2">{(f.confidence * 100).toFixed(0)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
