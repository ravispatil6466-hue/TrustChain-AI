import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../services/auth'
import { StatusBadge } from '../components/ui'
import { api } from '../services/api'

const user = { id: 1, username: 'priya', role: 'admin', created_at: '2026-12-01T00:00:00Z' }
const docRow = { id: 7, filename: 'inv.txt', extension: '.txt', size_bytes: 120, sha256: 'a'.repeat(64), status: 'PROCESSED', status_message: null, page_count: 1, doc_type: 'INVOICE', doc_metadata: {}, uploaded_by: 1, created_at: '2026-12-01T00:00:00Z', fact_count: 3 }

function mount(path = '/') {
  return render(<MemoryRouter initialEntries={[path]}><AuthProvider><App /></AuthProvider></MemoryRouter>)
}

beforeEach(() => { vi.restoreAllMocks() })

describe('StatusBadge', () => {
  it('renders the status text', () => {
    render(<StatusBadge status="UNSUPPORTED" />)
    expect(screen.getByText('unsupported')).toBeInTheDocument()
  })
})

describe('Login', () => {
  it('signs in and shows the dashboard with live numbers', async () => {
    vi.spyOn(api, 'post').mockResolvedValue({ data: { access_token: 't', user } })
    const summary = { documents_total: 4, documents_by_status: { PROCESSED: 3, FAILED: 1 }, facts_total: 21, facts_by_type: { invoice_id: 3 }, decisions_total: 7, decisions_by_outcome: { APPROVE: 3, REJECT: 1 }, decisions_by_risk: { HIGH: 2 }, pending_reviews: 2, conflicts_total: 5, missing_evidence_total: 4 }
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => ({ data: url === 'dashboard/analytics' ? { days: 30, decisions_over_time: [], decision_breakdown: [], risk_distribution: [], conflict_categories: [], predicted_vs_actual: { n: 0, matrix: {}, by_prediction: [] }, confidence_calibration: { status: 'INSUFFICIENT_DATA', n_outcomes: 0, bins: [] } } : summary }))
    mount('/login')
    await userEvent.type(screen.getByLabelText('Username'), 'priya')
    await userEvent.type(screen.getByLabelText('Password'), 'Passw0rd!x')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument()
    expect(await within(await screen.findByRole('link', { name: 'Total decisions: open' })).findByText('7')).toBeInTheDocument()
    expect(screen.getByText(/21 extracted facts/)).toBeInTheDocument()
    expect(localStorage.getItem('trustchain_token')).toBe('t')
  })

  it('shows the server error message on bad credentials', async () => {
    vi.spyOn(api, 'post').mockRejectedValue({ isAxiosError: true, response: { status: 401, data: { detail: 'Invalid username or password' } } })
    mount('/login')
    await userEvent.type(screen.getByLabelText('Username'), 'priya')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username or password')
  })

  it('redirects unauthenticated visitors to login', async () => {
    mount('/documents')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
})

describe('Documents and upload', () => {
  beforeEach(() => { localStorage.setItem('trustchain_token', 't') })

  it('lists documents with their type and status', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => (url === 'auth/me' ? { data: user } : { data: { items: [docRow], total: 1, page: 1, page_size: 10 } }))
    mount('/documents')
    expect(await screen.findByRole('link', { name: 'inv.txt' })).toBeInTheDocument()
    expect(within(screen.getByRole('table')).getByText('processed')).toBeInTheDocument()
  })

  it('uploads a file from the upload page and shows the extraction result', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: user })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { ...docRow, filename: 'new.txt', fact_count: 9, facts: [], text_preview: '' } })
    mount('/documents/upload')
    await userEvent.upload(await screen.findByLabelText(/Upload invoices/), new File(['Invoice Number: INV-1'], 'new.txt', { type: 'text/plain' }))
    await userEvent.click(screen.getByRole('button', { name: 'Upload 1 file' }))
    await waitFor(() => expect(post).toHaveBeenCalledWith('documents/upload', expect.any(FormData)))
    expect(await screen.findByText(/processed as invoice · 9 facts/)).toBeInTheDocument()
  })

  it('shows an upload error from the server (e.g. duplicate)', async () => {
    vi.spyOn(api, 'get').mockResolvedValue({ data: user })
    vi.spyOn(api, 'post').mockRejectedValue({ isAxiosError: true, response: { status: 409, data: { detail: 'Duplicate of document #1 (a.txt)' } } })
    mount('/documents/upload')
    await userEvent.upload(await screen.findByLabelText(/Upload invoices/), new File(['x: y'], 'a.txt', { type: 'text/plain' }))
    await userEvent.click(screen.getByRole('button', { name: 'Upload 1 file' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Duplicate of document #1')
  })
})
