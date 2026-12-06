import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../services/auth'
import { api } from '../services/api'
import { layoutGraph } from '../utils/graphLayout'
import type { GraphData } from '../types'

const mk = (role: string, id = 1) => ({ id, username: role === 'admin' ? 'priya' : role, role, created_at: '2026-12-01T00:00:00Z' })
const admin = mk('admin'), reviewer = mk('reviewer', 2), analyst = mk('analyst', 3)

const ev = (id: string, type: string, value: string) => ({ fact_id: id, document_id: 3, filename: 'inv.txt', fact_type: type, value, source_ref: 'line 4' })
const baseDecision = {
  id: 1, decision_id: 'DEC-0001', decision: 'REVIEW', deterministic_decision: 'REVIEW', risk_level: 'MEDIUM', risk_score: 40, confidence: 0.96, invoice_document_id: 3,
  supporting_evidence: [], conflicting_evidence: [{ conflict_detected: true, conflict_type: 'AMOUNT_MISMATCH', severity: 'HIGH', explanation: 'Invoice differs from PO', evidence_a: ev('F1', 'invoice_amount', '800000.00'), evidence_b: ev('F2', 'po_amount', '720000.00') }],
  missing_evidence: [], policy_results: [], reason_codes: ['AMOUNT_MISMATCH'], recommended_action: 'Request a corrected purchase order', human_review_required: true, risk_breakdown: [],
  confidence_breakdown: { value: 0.96, evidence_coverage: 0.9, extraction_reliability: 0.88, rule_determinacy: 1, ai_disagreement_penalty: 0, calibration_version: 'uncalibrated', weights: {} },
  evidence_coverage: { required: 10, present: 9, items: [] }, explanation: { summary: 'Decision: REVIEW', supporting_evidence: [], conflicting_evidence: [], missing_information: [], confidence_factors: [], next_steps: [], notes: [] },
  notes: [], citations: [], retrieval: { mode: 'LOCAL_FALLBACK', fallback_reason: 'x', vector_backend: 'faiss', queries: [] },
  ai: { status: 'SKIPPED', model: 'm', reason: 'off', recommended_decision: null, rationale: null, additional_concerns: [], usage: null, verification: { actions: [], invalid_citations: [], agrees_with_rules: null, passed: true } },
  metric_definitions: { risk_score: 'r', evidence_coverage: 'e', confidence: 'c' }, created_at: '2026-12-02T10:00:00Z', review: null, outcome: null, review_status: 'PENDING',
}

function routes(user: object, extra: Record<string, unknown> = {}) {
  return vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
    if (url === 'auth/me') return { data: user }
    if (url in extra) return { data: extra[url] }
    throw new Error('unmocked ' + url)
  })
}
const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
beforeEach(() => { vi.restoreAllMocks(); localStorage.setItem('trustchain_token', 't') })

describe('graph layout', () => {
  it('places node types in ordered columns, deterministically', () => {
    const nodes = [{ id: 'decision:D', type: 'decision', label: 'D', data: {} }, { id: 'doc:1', type: 'document', label: 'b.txt', data: {} }, { id: 'doc:2', type: 'document', label: 'a.txt', data: {} },
      { id: 'fact:F', type: 'fact', label: 'f', data: {} }]
    const l = layoutGraph(nodes)
    expect(l.columns).toEqual([['fact:F'], ['doc:2', 'doc:1'], ['decision:D']])
    expect(l.positions['fact:F'].x).toBeLessThan(l.positions['doc:1'].x)
    expect(l.positions['doc:2'].y).toBeLessThan(l.positions['doc:1'].y)
    expect(layoutGraph([...nodes].reverse())).toEqual(l)
  })
})

describe('Evidence graph page', () => {
  const g: GraphData = {
    nodes: [{ id: 'fact:F1', type: 'fact', label: 'invoice_amount: 800000.00', data: {} }, { id: 'fact:F2', type: 'fact', label: 'po_amount: 720000.00', data: {} },
      { id: 'decision:DEC-0001', type: 'decision', label: 'DEC-0001', data: { decision: 'REVIEW' } }, { id: 'policy:tol', type: 'policy', label: 'Tolerance policy', data: {} }],
    edges: [{ source: 'fact:F1', target: 'fact:F2', type: 'CONTRADICTS', basis: 'evidence', source_detail: 'AMOUNT_MISMATCH in DEC-0001', data: {} },
      { source: 'decision:DEC-0001', target: 'policy:tol', type: 'VIOLATES', basis: 'system_rule', source_detail: 'policy evaluation: 11% above tolerance', data: {} }],
    relations: { CONTRADICTS: 'Two facts that disagree', VIOLATES: 'Failed a policy' }, truncated: false, include_facts: true,
    stats: { nodes: 4, edges: 2, node_types: {}, edge_types: { CONTRADICTS: 1, VIOLATES: 1 }, connected_components: 2, isolated_nodes: 0 }, note: '',
  }
  it('draws nodes and relationships, filters by relation, and explains a selected node', async () => {
    routes(reviewer, { 'evidence/graph': g, decisions: { items: [], total: 0, page: 1, page_size: 100 } })
    const { container } = mount('/graph')
    expect(await screen.findByRole('img', { name: 'Evidence graph' })).toBeInTheDocument()
    expect(screen.getByLabelText('decision DEC-0001')).toBeInTheDocument()
    expect(container.querySelectorAll('path[data-relation]')).toHaveLength(2)
    await userEvent.click(screen.getByLabelText(/contradicts/))
    expect(container.querySelectorAll('path[data-relation="CONTRADICTS"]')).toHaveLength(0)
    expect(container.querySelectorAll('path[data-relation="VIOLATES"]')).toHaveLength(1)
    await userEvent.click(screen.getByLabelText('decision DEC-0001'))
    const side = within(await screen.findByRole('complementary', { name: 'Node details' }))
    expect(await side.findByText(/policy evaluation: 11% above tolerance/)).toBeInTheDocument()
    expect(side.getByText(/system_rule/)).toBeInTheDocument()
  })
  it('shows an empty state with no data', async () => {
    routes(reviewer, { 'evidence/graph': { ...g, nodes: [], edges: [], stats: { ...g.stats, nodes: 0, edges: 0 } }, decisions: { items: [], total: 0, page: 1, page_size: 100 } })
    mount('/graph')
    expect(await screen.findByText(/Nothing to show yet/)).toBeInTheDocument()
  })
})

describe('Audit page', () => {
  const event = { id: 1, seq: 1, event_id: 'EVT-000001', decision_id: 'DEC-0001', event_type: 'DECISION_CREATED', actor: 'priya', timestamp: '2026-12-02T10:00:00.000000Z', data: { decision: 'REVIEW' }, prev_hash: '0'.repeat(64), hash: 'a'.repeat(64), hash_ok: true }
  const list = { items: [event], total: 1, page: 1, page_size: 25 }
  it('lists events, expands details and reports a valid chain', async () => {
    routes(reviewer, { audit: list })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { valid: true, events_checked: 1, head_seq: 1, head_hash: 'a'.repeat(64), verified_at: 'x', issues: [], checks: ['hash recomputation'], trust_note: 'Hash chaining provides tamper evidence, not absolute immutability' } })
    mount('/audit')
    const evBtn = await screen.findByRole('button', { name: 'DECISION_CREATED' })
    await userEvent.click(evBtn)
    expect(await screen.findByText(/"decision": "REVIEW"/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Verify chain' }))
    expect(await screen.findByText(/Chain valid/)).toBeInTheDocument()
    expect(screen.getByText(/not absolute immutability/)).toBeInTheDocument()
    expect(post).toHaveBeenCalledWith('audit/verify', { expected_head_hash: undefined, expected_head_seq: undefined })
  })
  it('shows exactly what is wrong when the chain is broken, and sends the external anchor', async () => {
    routes(admin, { audit: list })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { valid: false, events_checked: 3, head_seq: 3, head_hash: 'b'.repeat(64), verified_at: 'x', checks: [], trust_note: 't',
      issues: [{ type: 'HASH_MISMATCH', seq: 2, event_id: 'EVT-000002', detail: 'Stored hash does not match the event contents (event was modified)' }, { type: 'MISSING_EVENT', seq: 4, event_id: 'EVT-000004', detail: 'Event(s) with seq 3..3 are missing from the chain' }] } })
    mount('/audit')
    await screen.findByRole('button', { name: 'DECISION_CREATED' })
    await userEvent.type(screen.getByLabelText(/Expected head sequence/), '3')
    await userEvent.click(screen.getByRole('button', { name: 'Verify chain' }))
    expect(await screen.findByText(/Chain BROKEN: 2 issue/)).toBeInTheDocument()
    expect(screen.getByText(/HASH_MISMATCH/)).toBeInTheDocument()
    expect(screen.getByText(/at event #2/)).toBeInTheDocument()
    expect(screen.getByText(/MISSING_EVENT/)).toBeInTheDocument()
    expect(post).toHaveBeenCalledWith('audit/verify', { expected_head_hash: undefined, expected_head_seq: 3 })
  })
  it('flags an event whose stored hash no longer matches', async () => {
    routes(admin, { audit: { ...list, items: [{ ...event, hash_ok: false }] } })
    mount('/audit')
    expect(await screen.findByText('MISMATCH')).toBeInTheDocument()
  })
})

describe('Navigation by role', () => {
  it('hides staff-only pages from analysts', async () => {
    routes(analyst, { 'dashboard/summary': { documents_total: 0, documents_by_status: {}, facts_total: 0, facts_by_type: {}, decisions_total: 0, decisions_by_outcome: {}, decisions_by_risk: {}, pending_reviews: 0 } })
    mount('/')
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    expect(within(nav).getByText('Decisions')).toBeInTheDocument()
    expect(within(nav).queryByText('Review queue')).not.toBeInTheDocument()
    expect(within(nav).queryByText('Audit trail')).not.toBeInTheDocument()
    expect(within(nav).queryByText('Team')).not.toBeInTheDocument()
  })
  it('shows everything to an admin and the audit integrity card on the dashboard', async () => {
    routes(admin, { 'dashboard/summary': { documents_total: 1, documents_by_status: {}, facts_total: 1, facts_by_type: {}, decisions_total: 2, decisions_by_outcome: {}, decisions_by_risk: {}, pending_reviews: 1, outcomes_total: 0,
      audit_integrity: { valid: false, events_checked: 5, head_seq: 5, head_hash: 'x', issue_count: 2 } } })
    mount('/')
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    for (const t of ['Review queue', 'Audit trail', 'Team', 'Evidence graph', 'Analytics', 'Outcomes']) expect(within(nav).getByText(t)).toBeInTheDocument()
    expect(await screen.findByText('BROKEN')).toBeInTheDocument()
    expect(screen.getByText(/2 issue/)).toBeInTheDocument()
  })
})

describe('Review queue and review panel', () => {
  const item = { id: 1, decision_id: 'DEC-0001', invoice_document_id: 3, invoice_number: 'INV-1', vendor_name: 'Acme', amount: '800000.00', decision: 'REVIEW', risk_level: 'MEDIUM', risk_score: 40, confidence: 0.9,
    human_review_required: true, ai_status: 'SKIPPED', review_status: 'PENDING', created_at: '2026-12-02T10:00:00Z', reason_codes: ['AMOUNT_MISMATCH'], recommended_action: 'Fix PO', conflict_types: [], review: null }
  it('lists pending decisions for a reviewer', async () => {
    const get = routes(reviewer, { reviews: { items: [item], total: 1, page: 1, page_size: 20 } })
    mount('/reviews')
    expect(await screen.findByRole('link', { name: 'DEC-0001' })).toBeInTheDocument()
    expect(screen.getByText(/AMOUNT_MISMATCH/)).toBeInTheDocument()
    expect(get).toHaveBeenCalledWith('reviews', { params: { status: 'pending', page: 1, page_size: 20 } })
  })
  it('lets a reviewer approve a REVIEW decision', async () => {
    const get = routes(reviewer, { 'decisions/DEC-0001': baseDecision })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: {} })
    mount('/decisions/DEC-0001')
    await userEvent.click(await screen.findByRole('button', { name: 'Approve for payment' }))
    await waitFor(() => expect(post).toHaveBeenCalledWith('reviews/DEC-0001/approve', { reason: undefined }))
    await waitFor(() => expect(get.mock.calls.filter((c) => c[0] === 'decisions/DEC-0001').length).toBeGreaterThan(1)) // reloaded after acting
  })
  it('refuses an override without a proper reason and does not call the server', async () => {
    routes(reviewer, { 'decisions/DEC-0001': baseDecision })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: {} })
    mount('/decisions/DEC-0001')
    await screen.findByRole('heading', { name: 'DEC-0001' })
    await userEvent.type(screen.getByLabelText(/Reason \(required/), 'too short')
    await userEvent.click(screen.getByRole('button', { name: 'Record override' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('at least 10 characters')
    expect(post).not.toHaveBeenCalled()
  })
  it('submits a valid override with its reason', async () => {
    routes(reviewer, { 'decisions/DEC-0001': { ...baseDecision, decision: 'REJECT' } })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: {} })
    mount('/decisions/DEC-0001')
    await screen.findByRole('heading', { name: 'DEC-0001' })
    expect(screen.getByRole('button', { name: 'Approve for payment' })).toBeDisabled()
    await userEvent.type(screen.getByLabelText(/Reason \(required/), 'Vendor onboarding completed yesterday')
    await userEvent.click(screen.getByRole('button', { name: 'Record override' }))
    await waitFor(() => expect(post).toHaveBeenCalledWith('reviews/DEC-0001/override', { final_decision: 'APPROVE', reason: 'Vendor onboarding completed yesterday' }))
  })
  it('shows server errors from a review action', async () => {
    routes(reviewer, { 'decisions/DEC-0001': baseDecision })
    vi.spyOn(api, 'post').mockRejectedValue({ isAxiosError: true, response: { status: 409, data: { detail: 'This decision has already been reviewed' } } })
    mount('/decisions/DEC-0001')
    await userEvent.click(await screen.findByRole('button', { name: 'Reject' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('already been reviewed')
  })
  it('gives analysts no action buttons', async () => {
    routes(analyst, { 'decisions/DEC-0001': baseDecision })
    mount('/decisions/DEC-0001')
    await screen.findByRole('heading', { name: 'DEC-0001' })
    expect(screen.queryByRole('button', { name: 'Approve for payment' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Record override' })).not.toBeInTheDocument()
    expect(screen.getByText(/Waiting for a reviewer/)).toBeInTheDocument()
  })
  it('shows the recorded review and keeps the original decision visible', async () => {
    routes(admin, { 'decisions/DEC-0001': { ...baseDecision, review_status: 'REVIEWED', review: { id: 1, action: 'OVERRIDE', final_decision: 'APPROVE', system_decision: 'REJECT', ai_recommendation: null, reason: 'Vendor verified by phone', reviewer: 'rev1', created_at: '2026-12-03T10:00:00Z' } } })
    mount('/decisions/DEC-0001')
    expect(await screen.findByText(/Vendor verified by phone/)).toBeInTheDocument()
    expect(screen.getByText(/original decision above is unchanged/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Record override' })).not.toBeInTheDocument()
  })
})

describe('Outcomes', () => {
  it('records an outcome from the decision page and only offers consistent options', async () => {
    routes(reviewer, { 'decisions/DEC-0001': baseDecision })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: {} })
    mount('/decisions/DEC-0001')
    const select = await screen.findByLabelText('Outcome')
    const opts = within(select).getAllByRole('option').map((o) => o.textContent)
    expect(opts).toContain('false positive')
    expect(opts).not.toContain('false negative') // the system flagged this invoice
    await userEvent.selectOptions(select, 'FRAUD_DETECTED')
    await userEvent.click(screen.getByRole('button', { name: 'Record outcome' }))
    await waitFor(() => expect(post).toHaveBeenCalledWith('outcomes', { decision_id: 'DEC-0001', outcome_type: 'FRAUD_DETECTED', notes: '' }))
  })
  it('shows prediction versus reality for a recorded outcome', async () => {
    routes(analyst, { 'decisions/DEC-0001': { ...baseDecision, outcome: { id: 1, decision_id: 'DEC-0001', outcome_type: 'PAID_SUCCESSFULLY', notes: '', predicted_decision: 'REVIEW', predicted_positive: true, actual_problem: false, correct: false, confidence_shown: 0.9, confidence_raw: 0.9, recorded_by: 'rev1', created_at: '2026-12-03T10:00:00Z', invoice_number: null, vendor_name: null } } })
    mount('/decisions/DEC-0001')
    expect(await screen.findByText(/reality was fine/)).toBeInTheDocument()
    expect(screen.getByText(/prediction wrong/)).toBeInTheDocument()
  })
  it('outcomes page: form for staff, list for everyone', async () => {
    const row = { id: 1, decision_id: 'DEC-0001', invoice_number: 'INV-1', vendor_name: 'Acme', outcome_type: 'FRAUD_DETECTED', notes: '', predicted_decision: 'REVIEW', predicted_positive: true, actual_problem: true, correct: true, confidence_shown: 0.9, confidence_raw: 0.9, recorded_by: 'rev1', created_at: '2026-12-03T10:00:00Z' }
    routes(reviewer, { outcomes: { items: [row], total: 1, page: 1, page_size: 20 }, decisions: { items: [{ id: 1, decision_id: 'DEC-0001', decision: 'REVIEW', invoice_number: 'INV-1' }], total: 1, page: 1, page_size: 100 } })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { decision_id: 'DEC-0001', comparison: { result: 'true_positive' } } })
    mount('/outcomes')
    expect(await screen.findByText('fraud detected')).toBeInTheDocument()
    const dec = screen.getByLabelText('Decision')
    await waitFor(() => expect(within(dec).getByText(/DEC-0001 · REVIEW/)).toBeInTheDocument())
    await userEvent.selectOptions(dec, 'DEC-0001')
    await userEvent.click(screen.getByRole('button', { name: 'Record outcome' }))
    expect(await screen.findByText(/true positive/)).toBeInTheDocument()
    expect(post).toHaveBeenCalledWith('outcomes', { decision_id: 'DEC-0001', outcome_type: 'PAID_SUCCESSFULLY', notes: '' })
  })
  it('outcomes page tells analysts they cannot record', async () => {
    routes(analyst, { outcomes: { items: [], total: 0, page: 1, page_size: 20 } })
    mount('/outcomes')
    expect(await screen.findByText(/Only reviewers and administrators can record outcomes/)).toBeInTheDocument()
  })
})

describe('Analytics and calibration', () => {
  const m = (b: number | null) => ({ n: 5, brier: b, ece: b, bins: [] })
  const base = { status: 'INSUFFICIENT_DATA', message: '3 labelled outcome(s) recorded; at least 20 are needed.', learning_claim: 'No calibration update has been applied. The system has not learned from feedback.',
    n_outcomes: 3, min_samples: 20, min_per_class: 3, sufficient_data: false, classification: { n: 3, tp: 1, fp: 1, fn: 0, tn: 1, accuracy: 0.6667, precision: 0.5, recall: 1, f1: 0.6667, false_positive_rate: 0.5 },
    calibration_shown: m(0.2), calibration_raw: m(0.2), active_calibration: null, history: [], human_overrides: { reviews: 2, overrides: 1, override_rate: 0.5 }, definitions: { positive_class: 'Problem invoice', brier: 'b', ece: 'e' } }
  it('is honest when there is not enough data', async () => {
    routes(admin, { 'analytics/calibration': base })
    mount('/analytics')
    expect(await screen.findByText(/has not learned from feedback/)).toBeInTheDocument()
    expect(screen.getByTestId('tp')).toHaveTextContent('1')
    expect(screen.getByTestId('fp')).toHaveTextContent('1')
    expect(screen.queryByRole('button', { name: 'Run calibration' })).not.toBeInTheDocument()
    expect(screen.getByText(/1 of 2 reviews \(50%\)/)).toBeInTheDocument()
  })
  it('lets an admin run calibration and reports the measured before/after', async () => {
    const ready = { ...base, status: 'READY_TO_CALIBRATE', sufficient_data: true, n_outcomes: 40, message: '40 labelled outcomes are available.', learning_claim: 'No calibration update has been applied yet.' }
    const done = { ...ready, status: 'CALIBRATED', learning_claim: 'A calibration update (v1) was applied and its improvement was measured out-of-sample.',
      history: [{ id: 1, version: 1, method: 'isotonic_pav', applied: true, n_samples: 40, created_at: '2026-12-03T10:00:00Z', metrics: { before: m(0.33), after_cross_validated: m(0.25), after_in_sample: m(0.24), improved: true, criterion: '' } }] }
    let calls = 0
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => (url === 'auth/me' ? { data: admin } : { data: calls++ === 0 ? ready : done }))
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: done.history[0] })
    mount('/analytics')
    await userEvent.click(await screen.findByRole('button', { name: 'Run calibration' }))
    expect(await screen.findByText(/Calibration v1 applied: cross-validated Brier 0.330 → 0.250/)).toBeInTheDocument()
    expect(post).toHaveBeenCalledWith('analytics/calibration/update')
    expect(await screen.findByText(/was applied and its improvement was measured out-of-sample/)).toBeInTheDocument()
    expect(screen.getAllByText('0.250').length).toBeGreaterThan(0)
  })
  it('reports a calibration that did not help and shows the server error for too little data', async () => {
    routes(admin, { 'analytics/calibration': { ...base, status: 'READY_TO_CALIBRATE', sufficient_data: true } })
    vi.spyOn(api, 'post').mockRejectedValue({ isAxiosError: true, response: { status: 409, data: { detail: 'Calibration needs at least 20 labelled outcomes; 3 recorded' } } })
    mount('/analytics')
    await userEvent.click(await screen.findByRole('button', { name: 'Run calibration' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('needs at least 20 labelled outcomes')
  })
})

describe('Team', () => {
  it('lets an admin change a role', async () => {
    routes(admin, { users: [admin, mk('analyst', 3)] })
    const put = vi.spyOn(api, 'put').mockResolvedValue({ data: { ...mk('analyst', 3), role: 'reviewer' } })
    mount('/team')
    await userEvent.selectOptions(await screen.findByLabelText('Role for analyst'), 'reviewer')
    await waitFor(() => expect(put).toHaveBeenCalledWith('users/3/role', { role: 'reviewer' }))
  })
})
