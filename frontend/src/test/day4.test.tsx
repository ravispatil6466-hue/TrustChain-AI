import { AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig } from 'axios'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../services/auth'
import { TOKEN_KEY, api, errorDetails, errorMessage, setUnauthorizedHandler } from '../services/api'
import { decodeJwtExp } from '../utils/jwt'
import { validate } from '../pages/Login'
import { validatePassword } from '../pages/Settings'
import { checkFile } from '../pages/UploadDocuments'

const mk = (role: string, id = 1) => ({ id, username: role === 'admin' ? 'priya' : role, role, created_at: '2026-12-01T00:00:00Z' })
const admin = mk('admin'), reviewer = mk('reviewer', 2), analyst = mk('analyst', 3)
const err = (status: number, data: unknown) => ({ isAxiosError: true, response: { status, data } })

const summary = { documents_total: 12, documents_by_status: { PROCESSED: 10, FAILED: 1, UNSUPPORTED: 1 }, facts_total: 80, facts_by_type: {}, decisions_total: 9,
  decisions_by_outcome: { APPROVE: 4, REVIEW: 3, REJECT: 2 }, decisions_by_risk: { LOW: 4, MEDIUM: 2, HIGH: 3 }, pending_reviews: 3, outcomes_total: 5,
  conflicts_total: 6, missing_evidence_total: 4, decisions_with_conflicts: 3, audit_integrity: { valid: true, events_checked: 21, head_seq: 21, head_hash: 'h', issue_count: 0 } }
const analytics = { days: 30, generated_at: 'x', decisions_considered: 9,
  decisions_over_time: [{ date: '2026-12-01', APPROVE: 2, REVIEW: 1, REJECT: 0, total: 3 }], decision_breakdown: [{ name: 'APPROVE', count: 4 }, { name: 'REVIEW', count: 3 }, { name: 'REJECT', count: 2 }],
  final_breakdown: [], risk_distribution: [{ name: 'LOW', count: 4 }, { name: 'MEDIUM', count: 2 }, { name: 'HIGH', count: 3 }], conflict_categories: [{ name: 'AMOUNT_MISMATCH', count: 4 }, { name: 'VENDOR_MISMATCH', count: 2 }],
  conflict_severities: [], missing_evidence_categories: [], predicted_vs_actual: { n: 5, matrix: { tp: 2, fp: 1, fn: 1, tn: 1 }, by_prediction: [{ predicted: 'Flagged (REVIEW/REJECT)', actual_problem: 2, actual_fine: 1 }, { predicted: 'Approved', actual_problem: 1, actual_fine: 1 }] },
  confidence_calibration: { status: 'INSUFFICIENT_DATA', n_outcomes: 5, min_samples: 20, brier: 0.21, ece: 0.12, bins: [{ bin_low: 0.8, bin_high: 0.9, n: 5, avg_confidence: 0.85, accuracy: 0.6 }] } }

function routes(user: object, extra: Record<string, unknown> = {}) {
  return vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
    if (url === 'auth/me') return { data: user }
    if (url in extra) return { data: extra[url] }
    throw new Error('unmocked ' + url)
  })
}
const mount = (path: string) => render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
beforeEach(() => { vi.restoreAllMocks(); localStorage.clear(); localStorage.setItem(TOKEN_KEY, 't') })

describe('form validation helpers', () => {
  it('login and registration rules', () => {
    expect(validate('login', '', '', '')).toEqual({ username: 'Enter your username.', password: 'Enter your password.' })
    expect(validate('login', 'a', 'x', '')).toEqual({}) // login does not enforce registration rules
    expect(validate('register', 'ab', 'Passw0rd!x', 'Passw0rd!x').username).toMatch(/3 to 50/)
    expect(validate('register', 'bad name!', 'Passw0rd!x', 'Passw0rd!x').username).toMatch(/letters, digits/)
    expect(validate('register', 'good_name', 'short', 'short').password).toMatch(/at least 8/)
    expect(validate('register', 'good_name', 'Passw0rd!x', 'different').confirm).toMatch(/do not match/)
    expect(validate('register', 'good_name', 'Passw0rd!x', 'Passw0rd!x')).toEqual({})
  })
  it('password change rules', () => {
    expect(validatePassword('', 'short', 'x')).toEqual({ current: 'Enter your current password.', next: 'Use at least 8 characters.', confirm: 'The passwords do not match.' })
    expect(validatePassword('samePassw0rd', 'samePassw0rd', 'samePassw0rd').next).toMatch(/must differ/)
    expect(validatePassword('oldPassw0rd', 'newPassw0rd!', 'newPassw0rd!')).toEqual({})
  })
  it('upload file checks', () => {
    expect(checkFile(new File(['x'], 'a.txt'))).toBeNull()
    expect(checkFile(new File(['x'], 'virus.exe'))).toMatch(/Unsupported file type ".exe"/)
    expect(checkFile(new File(['x'], 'noextension'))).toMatch(/Unsupported/)
    expect(checkFile(new File([], 'empty.txt'))).toMatch(/empty/)
    expect(checkFile(new File([new Uint8Array(11 * 1024 * 1024)], 'big.pdf'))).toMatch(/Larger than 10 MB/)
  })
  it('reads the token expiry', () => {
    const tok = `x.${btoa(JSON.stringify({ exp: 1900000000 }))}.y`
    expect(decodeJwtExp(tok)).toBe(1900000000)
    expect(decodeJwtExp('t')).toBeNull()
    expect(decodeJwtExp(null)).toBeNull()
    expect(decodeJwtExp('a.b!!.c')).toBeNull()
  })
})

describe('API error handling', () => {
  it('turns every failure shape into a clear message', () => {
    expect(errorMessage(err(409, { detail: 'Duplicate of document #1' }))).toBe('Duplicate of document #1')
    expect(errorMessage(err(422, { detail: [{ msg: 'Value error, password too short' }] }))).toBe('password too short')
    expect(errorMessage({ isAxiosError: true })).toMatch(/Cannot reach the server/)
    expect(errorMessage(err(403, {}))).toMatch(/do not have permission/)
    expect(errorMessage(err(404, {}))).toMatch(/not found/)
    expect(errorMessage(err(500, {}))).toMatch(/server had a problem/)
    expect(errorMessage(new Error('boom'))).toBe('Something went wrong. Try again.')
    expect(errorDetails(err(409, { detail: 'x', code: 'duplicate_document' }))).toEqual({ status: 409, code: 'duplicate_document', message: 'x' })
  })

  const orig = api.defaults.adapter
  afterEach(() => { api.defaults.adapter = orig; setUnauthorizedHandler(null) })
  const fail = (status: number): AxiosAdapter => async (config: InternalAxiosRequestConfig) => {
    throw new AxiosError('failed', 'ERR_BAD_REQUEST', config, null, { status, data: { detail: 'nope' }, statusText: '', headers: {}, config })
  }

  it('a 401 clears the token and signs the user out through the registered handler', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    api.defaults.adapter = fail(401)
    await expect(api.get('documents')).rejects.toBeTruthy()
    expect(handler).toHaveBeenCalledTimes(1)
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull()
  })
  it('a wrong password at the login form is not treated as an expired session', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    api.defaults.adapter = fail(401)
    await expect(api.post('auth/login', {})).rejects.toBeTruthy()
    expect(handler).not.toHaveBeenCalled()
  })
  it('other errors do not sign the user out', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    for (const s of [400, 403, 404, 409, 500]) { api.defaults.adapter = fail(s); await expect(api.get('x')).rejects.toBeTruthy() }
    expect(handler).not.toHaveBeenCalled()
    expect(localStorage.getItem(TOKEN_KEY)).toBe('t')
  })
  it('end to end: an expired token returns the user to sign-in with an explanation', async () => {
    api.defaults.adapter = (async (config: InternalAxiosRequestConfig) => {
      if (config.url === 'auth/me') return { data: admin, status: 200, statusText: 'OK', headers: {}, config }
      throw new AxiosError('expired', 'ERR_BAD_REQUEST', config, null, { status: 401, data: { detail: 'Invalid or expired token' }, statusText: '', headers: {}, config })
    }) as AxiosAdapter
    mount('/')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    expect(screen.getByText(/Your session expired/)).toBeInTheDocument()
  })
})

describe('Login and registration screens', () => {
  beforeEach(() => localStorage.clear())
  it('shows inline errors and does not call the server for an empty form', async () => {
    const post = vi.spyOn(api, 'post')
    mount('/login')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter your username.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(screen.getByLabelText('Username')).toHaveAttribute('aria-invalid', 'true')
    expect(post).not.toHaveBeenCalled()
  })
  it('validates registration (mismatch, length, characters) before sending anything', async () => {
    const post = vi.spyOn(api, 'post')
    mount('/login')
    await userEvent.click(screen.getByRole('button', { name: 'Need an account? Register' }))
    expect(screen.getByRole('heading', { name: 'Create account' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Username'), 'bad name')
    await userEvent.type(screen.getByLabelText('Password'), 'short')
    await userEvent.type(screen.getByLabelText('Confirm password'), 'other')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText(/letters, digits/)).toBeInTheDocument()
    expect(screen.getByText(/at least 8/, { selector: '[role="alert"]' })).toBeInTheDocument()
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()
    expect(post).not.toHaveBeenCalled()
  })
  it('registers, signs in and lands on the dashboard', async () => {
    const post = vi.spyOn(api, 'post').mockImplementation(async (url: string) => ({ data: url === 'auth/login' ? { access_token: 't', user: admin } : admin }))
    routes(admin, { 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    mount('/login')
    await userEvent.click(screen.getByRole('button', { name: 'Need an account? Register' }))
    await userEvent.type(screen.getByLabelText('Username'), 'priya')
    await userEvent.type(screen.getByLabelText('Password'), 'Passw0rd!x')
    await userEvent.type(screen.getByLabelText('Confirm password'), 'Passw0rd!x')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(post.mock.calls.map((c) => c[0])).toEqual(['auth/register', 'auth/login'])
  })
  it('shows the server message when registration fails', async () => {
    vi.spyOn(api, 'post').mockRejectedValue(err(409, { detail: 'Username already exists' }))
    mount('/login')
    await userEvent.click(screen.getByRole('button', { name: 'Need an account? Register' }))
    await userEvent.type(screen.getByLabelText('Username'), 'priya')
    await userEvent.type(screen.getByLabelText('Password'), 'Passw0rd!x')
    await userEvent.type(screen.getByLabelText('Confirm password'), 'Passw0rd!x')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Username already exists')
  })
  it('sends the user back to the page they asked for after signing in', async () => {
    vi.spyOn(api, 'post').mockResolvedValue({ data: { access_token: 't', user: admin } })
    routes(admin, { 'settings/system': { app_version: '0.4.0', database: 'sqlite', gemini: { configured: false, model: 'm', embedding_model: 'e', thinking_level: 'LOW', max_retries: 2 }, retrieval: { vector_backend: 'faiss', mode_when_gemini_unavailable: 'x' }, limits: { max_upload_mb: 10, allowed_extensions: ['.pdf'], token_minutes: 60 }, calibration: { min_samples: 20, min_per_class: 3, cv_folds: 5 }, policies: { total: 7, enabled: 7 } } })
    localStorage.clear()
    mount('/settings')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Username'), 'priya')
    await userEvent.type(screen.getByLabelText('Password'), 'Passw0rd!x')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Settings' })).toBeInTheDocument()
  })
  it('after an explicit sign-out the next sign-in starts at the dashboard, not at the previous page', async () => {
    localStorage.setItem(TOKEN_KEY, 't') // start signed in (this describe block clears it in beforeEach)
    vi.spyOn(api, 'post').mockResolvedValue({ data: { access_token: 't', user: analyst } })
    routes(admin, { 'settings/system': { app_version: '0.4.0', database: 'sqlite', gemini: { configured: false, model: 'm', embedding_model: 'e', thinking_level: 'LOW', max_retries: 2 }, retrieval: { vector_backend: 'faiss', mode_when_gemini_unavailable: 'x' }, limits: { max_upload_mb: 10, allowed_extensions: ['.pdf'], token_minutes: 60 }, calibration: { min_samples: 20, min_per_class: 3, cv_folds: 5 }, policies: { total: 7, enabled: 7 } }, 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    mount('/settings')
    await screen.findByRole('heading', { name: 'Settings' })
    await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Username'), 'someone')
    await userEvent.type(screen.getByLabelText('Password'), 'Passw0rd!x')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
  })
  it('the show-password button toggles visibility', async () => {
    mount('/login')
    const pw = screen.getByLabelText('Password')
    expect(pw).toHaveAttribute('type', 'password')
    await userEvent.click(screen.getByRole('button', { name: 'Show password' }))
    expect(pw).toHaveAttribute('type', 'text')
  })
})

describe('Protected routes', () => {
  it('sends signed-out visitors to sign-in', async () => {
    localStorage.clear()
    mount('/decisions')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
  it.each([['/audit', analyst], ['/reviews', analyst], ['/team', reviewer], ['/team', analyst]])('%s is denied to %s', async (path, who) => {
    routes(who)
    mount(path)
    expect(await screen.findByText('Access denied')).toBeInTheDocument()
  })
  it('lets staff open staff pages and shows 404 for unknown pages', async () => {
    routes(reviewer, { reviews: { items: [], total: 0, page: 1, page_size: 20 } })
    mount('/reviews')
    expect(await screen.findByRole('heading', { name: 'Review queue' })).toBeInTheDocument()
  })
  it('unknown routes show a 404', async () => {
    routes(admin)
    mount('/does-not-exist')
    expect(await screen.findByText('Page not found')).toBeInTheDocument()
  })
})

describe('Dashboard', () => {
  it('a chart with incomplete data cannot take the whole page down', async () => {
    routes(admin, { 'dashboard/summary': summary, 'dashboard/analytics': { days: 30, confidence_calibration: { status: 'X', n_outcomes: 1, bins: [{ bin_low: 0.1, bin_high: 0.2, avg_confidence: 0.15, accuracy: 0.5, n: 1 }] } } })
    mount('/')
    expect(await within(await screen.findByRole('link', { name: 'Total decisions: open' })).findByText('9')).toBeInTheDocument()
    expect(screen.getByRole('figure', { name: 'Confidence calibration' })).toBeInTheDocument()
  })
  it('renders all eight required metrics from the API and all six charts', async () => {
    const get = routes(admin, { 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    mount('/')
    const card = async (name: string) => within(await screen.findByRole('link', { name: `${name}: open` }))
    expect(await (await card('Total decisions')).findByText('9')).toBeInTheDocument()
    expect((await card('Approved decisions')).getByText('4')).toBeInTheDocument()
    expect((await card('Rejected decisions')).getByText('2')).toBeInTheDocument()
    expect((await card('Pending reviews')).getByText('3')).toBeInTheDocument()
    expect((await card('High-risk decisions')).getByText('3')).toBeInTheDocument()
    expect((await card('Detected conflicts')).getByText('6')).toBeInTheDocument()
    expect((await card('Missing evidence')).getByText('4')).toBeInTheDocument()
    expect((await card('Audit integrity')).getByText('Valid')).toBeInTheDocument()
    for (const t of ['Decisions over time', 'Decision breakdown', 'Risk distribution', 'Conflict categories', 'Predicted versus actual outcomes', 'Confidence calibration'])
      expect(await screen.findByRole('figure', { name: t })).toBeInTheDocument()
    expect(screen.getByText(/80 extracted facts|12 documents · 80 extracted facts/)).toBeInTheDocument()
    expect(get).toHaveBeenCalledWith('dashboard/analytics', { params: { days: 30 } })
  })
  it('re-queries the charts when the range changes', async () => {
    const get = routes(admin, { 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    mount('/')
    await userEvent.selectOptions(await screen.findByLabelText('Chart range'), '7')
    await waitFor(() => expect(get).toHaveBeenCalledWith('dashboard/analytics', { params: { days: 7 } }))
  })
  it('shows honest empty states when there is no data', async () => {
    routes(admin, { 'dashboard/summary': { ...summary, decisions_total: 0, decisions_by_outcome: {}, decisions_by_risk: {}, pending_reviews: 0, conflicts_total: 0, missing_evidence_total: 0, audit_integrity: { ...summary.audit_integrity, events_checked: 0 } },
      'dashboard/analytics': { ...analytics, decisions_over_time: [{ date: '2026-12-01', APPROVE: 0, REVIEW: 0, REJECT: 0, total: 0 }], decision_breakdown: [], risk_distribution: [{ name: 'LOW', count: 0 }], conflict_categories: [], predicted_vs_actual: { n: 0, matrix: {}, by_prediction: [] }, confidence_calibration: { ...analytics.confidence_calibration, bins: [] } } })
    mount('/')
    await waitFor(() => expect(screen.getAllByText('No data yet')).toHaveLength(6))
  })
  it('flags a broken audit chain prominently', async () => {
    routes(admin, { 'dashboard/summary': { ...summary, audit_integrity: { valid: false, events_checked: 5, head_seq: 5, head_hash: 'h', issue_count: 2 } }, 'dashboard/analytics': analytics })
    mount('/')
    const card = within(await screen.findByRole('link', { name: 'Audit integrity: open' }))
    expect(await card.findByText('BROKEN')).toBeInTheDocument()
    expect(card.getByText(/2 issue/)).toBeInTheDocument()
  })
  it('pending reviews link goes to the queue for staff and to a filtered list for analysts', async () => {
    routes(reviewer, { 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    const { unmount } = mount('/')
    expect(await screen.findByRole('link', { name: 'Pending reviews: open' })).toHaveAttribute('href', '/reviews')
    unmount()
    routes(analyst, { 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    mount('/')
    expect(await screen.findByRole('link', { name: 'Pending reviews: open' })).toHaveAttribute('href', '/decisions?review=PENDING')
  })
  it('shows an error with retry when the charts fail but still shows the metrics', async () => {
    let fail = true
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
      if (url === 'auth/me') return { data: admin }
      if (url === 'dashboard/summary') return { data: summary }
      if (fail) throw err(500, { detail: 'Internal server error' })
      return { data: analytics }
    })
    mount('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('Internal server error')
    expect(screen.getByRole('link', { name: 'Total decisions: open' })).toBeInTheDocument()
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('figure', { name: 'Risk distribution' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
  it('shows the failure when the summary cannot be loaded', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
      if (url === 'auth/me') return { data: admin }
      if (url === 'dashboard/summary') throw { isAxiosError: true }
      return { data: analytics }
    })
    mount('/')
    expect(await screen.findByText(/Cannot reach the server/)).toBeInTheDocument()
  })
})

describe('Upload page', () => {
  it('rejects unsupported files immediately and keeps the upload button disabled', async () => {
    routes(analyst)
    const post = vi.spyOn(api, 'post')
    mount('/documents/upload')
    const input = await screen.findByLabelText(/Upload invoices/)
    await userEvent.upload(input, new File(['MZ'], 'malware.exe'), { applyAccept: false })
    expect(await screen.findByRole('alert')).toHaveTextContent('Unsupported file type ".exe"')
    expect(screen.getByRole('button', { name: 'Upload 0 files' })).toBeDisabled()
    expect(post).not.toHaveBeenCalled()
  })
  it('uploads in order, sends the chosen type, and reports successes and failures separately', async () => {
    routes(analyst)
    const calls: [string, string | null][] = []
    vi.spyOn(api, 'post').mockImplementation(async (_u: string, body: unknown) => {
      const fd = body as FormData
      const f = fd.get('file') as File
      calls.push([f.name, fd.get('doc_type') as string | null])
      if (f.name === 'dup.txt') throw err(409, { detail: 'Duplicate of document #1 (a.txt)' })
      return { data: { id: 5, filename: f.name, status: 'PROCESSED', doc_type: 'INVOICE', fact_count: 7, status_message: null } }
    })
    mount('/documents/upload')
    await userEvent.selectOptions(await screen.findByLabelText('Document type'), 'INVOICE')
    await userEvent.upload(screen.getByLabelText(/Upload invoices/), [new File(['a: b'], 'one.txt'), new File(['a: c'], 'dup.txt'), new File(['a: d'], 'two.txt')])
    await userEvent.click(screen.getByRole('button', { name: 'Upload 3 files' }))
    expect(await screen.findByText(/Duplicate of document #1/)).toBeInTheDocument()
    expect(calls).toEqual([['one.txt', 'INVOICE'], ['dup.txt', 'INVOICE'], ['two.txt', 'INVOICE']])
    const queue = within(screen.getByRole('list', { name: 'Upload queue' }))
    await waitFor(() => expect(queue.getAllByRole('link', { name: 'analyse' })).toHaveLength(2))
    expect(queue.getAllByRole('link', { name: 'analyse' })[0]).toHaveAttribute('href', '/decisions?invoice=5')
    expect(await screen.findByText('2 uploaded, 1 failed')).toBeInTheDocument()
  })
})

describe('Documents list: search, filters and delete', () => {
  const doc = { id: 7, filename: 'inv.txt', extension: '.txt', size_bytes: 120, sha256: 'a'.repeat(64), status: 'PROCESSED', status_message: null, page_count: 1, doc_type: 'INVOICE', doc_metadata: {}, uploaded_by: 1, created_at: '2026-12-01T00:00:00Z', fact_count: 3 }
  it('sends search and filter values to the server and explains an empty result', async () => {
    const get = vi.spyOn(api, 'get').mockImplementation(async (url: string, cfg?: unknown) => {
      if (url === 'auth/me') return { data: admin }
      const p = (cfg as { params: Record<string, unknown> }).params
      return { data: p.q === 'zzz' ? { items: [], total: 0, page: 1, page_size: 10 } : { items: [doc], total: 1, page: 1, page_size: 10 } }
    })
    mount('/documents')
    expect(await screen.findByRole('link', { name: 'inv.txt' })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Search documents'), 'zzz')
    expect(await screen.findByText('No documents match')).toBeInTheDocument()
    expect(get).toHaveBeenCalledWith('documents', { params: expect.objectContaining({ q: 'zzz', page: 1 }) })
    await userEvent.clear(screen.getByLabelText('Search documents'))
    await userEvent.selectOptions(screen.getByLabelText('Filter by type'), 'RECEIPT')
    await waitFor(() => expect(get).toHaveBeenCalledWith('documents', { params: expect.objectContaining({ doc_type: 'RECEIPT' }) }))
  })
  it('asks for confirmation before deleting, and cancelling does nothing', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => (url === 'auth/me' ? { data: admin } : { data: { items: [doc], total: 1, page: 1, page_size: 10 } }))
    const del = vi.spyOn(api, 'delete').mockResolvedValue({ data: null })
    mount('/documents')
    await userEvent.click(await screen.findByRole('button', { name: 'Delete inv.txt' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(within(dialog).getByText(/extracted evidence will be removed/)).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(del).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Delete inv.txt' }))
    await userEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(del).toHaveBeenCalledWith('documents/7'))
    expect(await screen.findByText('Deleted inv.txt')).toBeInTheDocument()
  })
  it('Escape closes the confirmation dialog', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => (url === 'auth/me' ? { data: admin } : { data: { items: [doc], total: 1, page: 1, page_size: 10 } }))
    mount('/documents')
    await userEvent.click(await screen.findByRole('button', { name: 'Delete inv.txt' }))
    await screen.findByRole('alertdialog')
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })
})

describe('Decisions and evidence filters', () => {
  const page = { items: [], total: 0, page: 1, page_size: 10 }
  it('applies filters from a dashboard link and sends them to the API', async () => {
    const get = routes(admin, { decisions: page, documents: page })
    mount('/decisions?decision=REJECT&risk=HIGH')
    await waitFor(() => expect(get).toHaveBeenCalledWith('decisions', { params: expect.objectContaining({ decision: 'REJECT', risk_level: 'HIGH' }) }))
    expect(screen.getByLabelText('Filter by decision')).toHaveValue('REJECT')
    expect(await screen.findByText('No decisions match')).toBeInTheDocument()
  })
  it('searches decisions', async () => {
    const get = routes(admin, { decisions: page, documents: page })
    mount('/decisions')
    await userEvent.type(await screen.findByLabelText('Search decisions'), 'Acme')
    await waitFor(() => expect(get).toHaveBeenCalledWith('decisions', { params: expect.objectContaining({ q: 'Acme' }) }))
  })
  it('preselects the invoice when arriving from the upload page', async () => {
    routes(admin, { decisions: page, documents: { items: [{ id: 5, filename: 'inv.txt', status: 'PROCESSED', doc_type: 'INVOICE' }], total: 1, page: 1, page_size: 100 } })
    mount('/decisions?invoice=5')
    await waitFor(() => expect(screen.getByLabelText('Invoice to analyse')).toHaveValue('5'))
  })
  it('searches extracted facts', async () => {
    const get = routes(admin, { evidence: page })
    mount('/evidence')
    await userEvent.type(await screen.findByLabelText('Search facts'), 'INV-2026')
    await waitFor(() => expect(get).toHaveBeenCalledWith('evidence', { params: expect.objectContaining({ text: 'INV-2026' }) }))
  })
})

describe('Settings', () => {
  const sys = { app_version: '0.4.0', database: 'sqlite', gemini: { configured: true, model: 'gemini-4-hydrogen', embedding_model: 'gemini-embedding-2', thinking_level: 'LOW', max_retries: 2 },
    retrieval: { vector_backend: 'faiss', mode_when_gemini_unavailable: 'LOCAL_FALLBACK' }, limits: { max_upload_mb: 10, allowed_extensions: ['.pdf', '.txt'], token_minutes: 60 },
    calibration: { min_samples: 20, min_per_class: 3, cv_folds: 5 }, policies: { total: 7, enabled: 6 } }
  const fill = async (cur: string, next: string, conf: string) => {
    const typeInto = async (label: string, text: string) => { if (text) await userEvent.type(await screen.findByLabelText(label), text) }
    await typeInto('Current password', cur)
    await typeInto('New password', next)
    await typeInto('Confirm new password', conf)
    await userEvent.click(screen.getByRole('button', { name: 'Change password' }))
  }
  it('shows profile and real system configuration without exposing secrets', async () => {
    routes(admin, { 'settings/system': sys })
    mount('/settings')
    expect(await screen.findByText('gemini-4-hydrogen')).toBeInTheDocument()
    expect(screen.getByText('configured')).toBeInTheDocument()
    expect(screen.getByText('6 of 7')).toBeInTheDocument()
    expect(screen.getByText('priya', { selector: 'dd' })).toBeInTheDocument()
    expect(screen.getByText(/never sent to this page/)).toBeInTheDocument()
  })
  it('validates the password form locally', async () => {
    routes(admin, { 'settings/system': sys })
    const post = vi.spyOn(api, 'post')
    mount('/settings')
    await fill('', 'short', 'nope')
    expect(await screen.findByText('Enter your current password.')).toBeInTheDocument()
    expect(screen.getByText('Use at least 8 characters.', { selector: '[role="alert"]' })).toBeInTheDocument()
    expect(screen.getByText('The passwords do not match.')).toBeInTheDocument()
    expect(post).not.toHaveBeenCalled()
  })
  it('changes the password, clears the form and confirms with a notification', async () => {
    routes(admin, { 'settings/system': sys })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: null })
    mount('/settings')
    await fill('OldPassw0rd!', 'NewPassw0rd!', 'NewPassw0rd!')
    await waitFor(() => expect(post).toHaveBeenCalledWith('auth/change-password', { current_password: 'OldPassw0rd!', new_password: 'NewPassw0rd!' }))
    expect(await screen.findByText('Password changed')).toBeInTheDocument()
    expect(screen.getByLabelText('Current password')).toHaveValue('')
  })
  it('shows the server message for a wrong current password', async () => {
    routes(admin, { 'settings/system': sys })
    vi.spyOn(api, 'post').mockRejectedValue(err(400, { detail: 'Current password is incorrect' }))
    mount('/settings')
    await fill('WrongPassw0rd', 'NewPassw0rd!', 'NewPassw0rd!')
    expect(await screen.findByRole('alert')).toHaveTextContent('Current password is incorrect')
  })
  it('lets an admin test the Gemini connection and shows each check', async () => {
    routes(admin, { 'settings/system': sys })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { configured: true, ok: false, message: 'At least one Gemini call failed; the app falls back to deterministic mode for that feature.',
      checks: [{ name: 'embedding', model: 'gemini-embedding-2', ok: true, latency_ms: 210, error: null }, { name: 'structured generation', model: 'gemini-4-hydrogen', ok: false, latency_ms: 800, error: 'ServerError: 503 UNAVAILABLE' }] } })
    mount('/settings')
    await userEvent.click(await screen.findByRole('button', { name: 'Test Gemini connection' }))
    expect(await screen.findByText(/OK · embedding \(gemini-embedding-2\) · 210 ms/)).toBeInTheDocument()
    expect(screen.getByText(/FAILED · structured generation .* 503 UNAVAILABLE/)).toBeInTheDocument()
    expect(post).toHaveBeenCalledWith('settings/gemini-test')
  })
  it('does not offer the connection test to non-admins', async () => {
    routes(analyst, { 'settings/system': sys })
    mount('/settings')
    expect(await screen.findByText(/Only administrators can run the connection test/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Test Gemini connection' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Manage team' })).not.toBeInTheDocument()
  })
  it('shows an error if system information cannot be loaded', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => { if (url === 'auth/me') return { data: admin }; throw err(500, { detail: 'Internal server error' }) })
    mount('/settings')
    expect(await screen.findByText('Internal server error')).toBeInTheDocument()
  })
})

describe('Responsive navigation', () => {
  afterEach(() => { delete (window as unknown as { matchMedia?: unknown }).matchMedia })
  it('on a phone the menu is hidden until opened, and Escape closes it', async () => {
    window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener: () => undefined, removeEventListener: () => undefined })) as unknown as typeof window.matchMedia
    routes(admin, { 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    mount('/')
    await screen.findByRole('heading', { name: 'Dashboard' })
    expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Open navigation menu' }))
    expect(await screen.findByRole('navigation', { name: 'Main' })).toBeInTheDocument()
    await userEvent.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('navigation', { name: 'Main' })).not.toBeInTheDocument())
  })
  it('groups links by task and exposes a skip link', async () => {
    routes(admin, { 'dashboard/summary': summary, 'dashboard/analytics': analytics })
    mount('/')
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    for (const t of ['Overview', 'Evidence', 'Workflow', 'Governance', 'Administration']) expect(within(nav).getByText(t)).toBeInTheDocument()
    for (const t of ['Dashboard', 'Documents', 'Upload', 'Evidence explorer', 'Evidence graph', 'Decisions', 'Contradictions', 'Review queue', 'Outcomes', 'Audit trail', 'Analytics', 'Policies', 'Team', 'Settings']) expect(within(nav).getByText(t)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Skip to content' })).toHaveAttribute('href', '#main')
  })
})
