import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../services/auth'
import { api } from '../services/api'

const admin = { id: 1, username: 'priya', role: 'admin', created_at: '2026-12-01T00:00:00Z' }
const analyst = { ...admin, id: 2, username: 'ravi', role: 'analyst' }
const ev = (id: string, type: string, value: string) => ({ fact_id: id, document_id: 3, filename: 'inv.txt', fact_type: type, value, source_ref: 'line 4' })
const conflict = { conflict_detected: true, conflict_type: 'AMOUNT_MISMATCH', severity: 'HIGH', explanation: 'Invoice amount 800,000.00 differs from purchase order amount 720,000.00 (11.1%)',
  evidence_a: ev('FACT-0003-006', 'invoice_amount', '800000.00'), evidence_b: ev('FACT-0002-004', 'po_amount', '720000.00') }
const decision = {
  id: 1, decision_id: 'DEC-0001', decision: 'REVIEW', deterministic_decision: 'REVIEW', risk_level: 'MEDIUM', risk_score: 40, confidence: 0.96, invoice_document_id: 3,
  supporting_evidence: [{ ...ev('FACT-0003-001', 'vendor_name', 'Acme'), role: 'INVOICE', confidence: 0.85, citation: 'inv.txt, page 1, lines 1-9', chunk_id: 1 }],
  conflicting_evidence: [conflict], missing_evidence: [{ item: 'RECEIPT', document_type: 'RECEIPT', reason: 'No goods receipt found', blocking: true, severity: 'HIGH' }],
  policy_results: [{ policy_id: 1, key: 'amount_tolerance', name: 'Invoice must match PO', rule_type: 'AMOUNT_TOLERANCE', status: 'FAIL', mandatory: true, severity: 'MEDIUM', on_fail: 'REVIEW', message: 'Differs by 11.11%', evidence: [] }],
  reason_codes: ['AMOUNT_MISMATCH'], recommended_action: 'Request a corrected purchase order or a corrected invoice', human_review_required: true,
  risk_breakdown: [{ source: 'conflict', detail: 'AMOUNT_MISMATCH (HIGH)', points: 20 }],
  confidence_breakdown: { value: 0.96, evidence_coverage: 0.9, extraction_reliability: 0.88, rule_determinacy: 1, ai_disagreement_penalty: 0, calibration_version: 'uncalibrated', weights: {} },
  evidence_coverage: { required: 10, present: 9, items: [] },
  explanation: { summary: 'Decision: REVIEW (risk MEDIUM, score 40/100).', supporting_evidence: [], conflicting_evidence: [], missing_information: [], confidence_factors: ['Evidence coverage 90%'], next_steps: [], notes: [] },
  notes: [], citations: [], retrieval: { mode: 'LOCAL_FALLBACK', fallback_reason: 'Gemini not configured (GEMINI_API_KEY is empty)', vector_backend: 'faiss', queries: [] },
  ai: { status: 'UNAVAILABLE', model: 'gemini-4-hydrogen', reason: 'Gemini not configured; deterministic decision only', recommended_decision: null, rationale: null, additional_concerns: [], usage: null, verification: { actions: [], invalid_citations: [], agrees_with_rules: null, passed: true } },
  metric_definitions: { risk_score: 'Hazard of paying', evidence_coverage: 'Share of required evidence', confidence: 'Not an LLM percentage' }, created_at: '2026-12-02T10:00:00Z',
}
const policy = { id: 1, key: 'amount_tolerance', name: 'Invoice must match PO', description: 'Tolerance rule', rule_type: 'AMOUNT_TOLERANCE', params: { tolerance_pct: 2 }, severity: 'MEDIUM', mandatory: true, on_fail: 'REVIEW', enabled: true }

function routes(user: object, extra: Record<string, unknown> = {}) {
  return vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
    if (url === 'auth/me') return { data: user }
    if (url in extra) return { data: extra[url] }
    throw new Error('unmocked ' + url)
  })
}
function mount(path: string) {
  return render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
}
beforeEach(() => { vi.restoreAllMocks(); localStorage.setItem('trustchain_token', 't') })

describe('Decision detail', () => {
  it('shows decision, contradiction evidence, policy result, missing evidence and honest fallback/AI status', async () => {
    routes(admin, { 'decisions/DEC-0001': decision })
    mount('/decisions/DEC-0001')
    expect(await screen.findByRole('heading', { name: 'DEC-0001' })).toBeInTheDocument()
    expect(screen.getAllByText('REVIEW').length).toBeGreaterThan(0) // badge (and the review panel's system-decision line)
    expect(screen.getByText(/Human review required/)).toBeInTheDocument()
    expect(screen.getByText(/differs from purchase order amount 720,000.00/)).toBeInTheDocument()
    expect(screen.getByText('800000.00')).toBeInTheDocument()
    expect(screen.getByText('Differs by 11.11%')).toBeInTheDocument()
    expect(screen.getByText(/No goods receipt found/)).toBeInTheDocument()
    expect(screen.getByText(/Fallback in use: Gemini not configured/)).toBeInTheDocument()
    expect(screen.getByText(/deterministic decision only/)).toBeInTheDocument()
    expect(screen.getByText('UNAVAILABLE')).toBeInTheDocument()
    expect(screen.getByText('inv.txt, page 1, lines 1-9')).toBeInTheDocument()
  })
  it('shows an error for an unknown decision', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
      if (url === 'auth/me') return { data: admin }
      throw { isAxiosError: true, response: { status: 404, data: { detail: 'Decision not found' } } }
    })
    mount('/decisions/DEC-9999')
    expect(await screen.findByRole('alert')).toHaveTextContent('Decision not found')
  })
})

describe('Decisions page', () => {
  it('analyses the chosen invoice and opens the decision', async () => {
    const doc = { id: 3, filename: 'inv.txt', status: 'PROCESSED', doc_type: 'INVOICE' }
    routes(admin, { documents: { items: [doc], total: 1, page: 1, page_size: 100 }, decisions: { items: [], total: 0, page: 1, page_size: 10 }, 'decisions/DEC-0001': decision })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: decision })
    mount('/decisions')
    expect(await screen.findByText('No decisions yet')).toBeInTheDocument()
    const select = await screen.findByLabelText('Invoice to analyse')
    await waitFor(() => expect(within(select).getByText(/#3 · inv.txt/)).toBeInTheDocument())
    await userEvent.selectOptions(select, '3')
    await userEvent.click(screen.getByRole('button', { name: 'Analyse invoice' }))
    await waitFor(() => expect(post).toHaveBeenCalledWith('decisions/analyze', { invoice_document_id: 3, use_ai: true }))
    expect(await screen.findByRole('heading', { name: 'DEC-0001' })).toBeInTheDocument()
  })
})

describe('Contradiction viewer', () => {
  it('lists conflicts across decisions and filters by severity', async () => {
    routes(admin, { 'decisions/conflicts': { total: 1, items: [{ ...conflict, decision_id: 'DEC-0001', decision_row_id: 1, invoice_number: 'INV-1', vendor_name: 'Acme' }] } })
    mount('/contradictions')
    expect(await screen.findByText(/differs from purchase order amount/)).toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText('Severity'), 'LOW')
    expect(await screen.findByText('No contradictions')).toBeInTheDocument()
  })
})

describe('Policies', () => {
  it('lets an admin edit parameters and saves them through the API', async () => {
    routes(admin, { policies: [policy] })
    const put = vi.spyOn(api, 'put').mockResolvedValue({ data: { ...policy, params: { tolerance_pct: 5 } } })
    mount('/policies')
    await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
    const box = screen.getByLabelText('Parameters (JSON)')
    await userEvent.clear(box)
    await userEvent.click(box)
    await userEvent.paste('{"tolerance_pct": 5}')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(put).toHaveBeenCalledWith('policies/1', expect.objectContaining({ params: { tolerance_pct: 5 } })))
    expect(await screen.findByText(/"tolerance_pct":5/)).toBeInTheDocument()
  })
  it('is read-only for non-admins', async () => {
    routes(analyst, { policies: [policy] })
    mount('/policies')
    expect(await screen.findByText('Invoice must match PO')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
    expect(screen.getByLabelText('Enable Invoice must match PO')).toBeDisabled()
    expect(screen.getByText(/Only administrators can change them/)).toBeInTheDocument()
  })
  it('shows the server validation error', async () => {
    routes(admin, { policies: [policy] })
    vi.spyOn(api, 'put').mockRejectedValue({ isAxiosError: true, response: { status: 422, data: { detail: 'Invalid params for AMOUNT_TOLERANCE: tolerance_pct must be at most 100' } } })
    mount('/policies')
    await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('tolerance_pct must be at most 100')
  })
})

describe('Evidence search', () => {
  it('shows cited passages and the retrieval mode', async () => {
    const hit = { citation_id: 'C1', chunk_id: 9, document_id: 4, filename: 'vendor_master.csv', doc_type: 'VENDOR_MASTER', source_ref: 'page 1, lines 1-4', text: 'VND-2002,Bright Tools LLP', scores: { bm25: 1, dense: 0.5, hybrid: 0.8 } }
    routes(admin, { 'evidence/search': { query: 'Bright', mode: 'LOCAL_FALLBACK', fallback_reason: 'Gemini not configured', vector_backend: 'faiss', hits: [hit] } })
    mount('/evidence')
    await userEvent.click(await screen.findByRole('tab', { name: 'Search passages' }))
    await userEvent.type(screen.getByLabelText('Search all documents'), 'Bright Tools')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByText('VND-2002,Bright Tools LLP')).toBeInTheDocument()
    expect(screen.getByText(/page 1, lines 1-4/)).toBeInTheDocument()
    expect(screen.getByText(/Fallback in use: Gemini not configured/)).toBeInTheDocument()
  })
})
