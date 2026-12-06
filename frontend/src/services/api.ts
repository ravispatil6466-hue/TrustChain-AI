import axios, { AxiosError } from 'axios'
import type { DashboardAnalytics, GeminiTest, SystemInfo, AuditEvent, Calibration, CalModel, Conflict, ConflictRow, GraphData, OutcomeRow, OutcomeType, Review, ReviewItem, VerifyResult, Decision, DecisionSummary, DocDetail, Doc, Fact, Paged, Policy, SearchResult, Summary, User } from '../types'

export const TOKEN_KEY = 'trustchain_token'
export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL ?? '/api' })

api.interceptors.request.use((cfg) => {
  const t = localStorage.getItem(TOKEN_KEY)
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})
let onUnauthorized: (() => void) | null = null
/** AuthProvider registers this so an expired/invalid token signs the user out through React state (no hard reload). */
export const setUnauthorizedHandler = (fn: (() => void) | null) => { onUnauthorized = fn }

api.interceptors.response.use((r) => r, (err: AxiosError) => {
  const url = err.config?.url ?? ''
  const isAuthForm = url.includes('auth/login') || url.includes('auth/register')
  if (err.response?.status === 401 && !isAuthForm) {
    localStorage.removeItem(TOKEN_KEY)
    if (onUnauthorized) onUnauthorized()
    else if (location.pathname !== '/login') location.assign('/login')
  }
  return Promise.reject(err)
})

export interface ErrorDetails { status: number | null; code: string | null; message: string }
/** Normalises any thrown value into something the UI can show. Server-provided messages always win. */
export function errorDetails(e: unknown): ErrorDetails {
  if (axios.isAxiosError(e)) {
    const status = e.response?.status ?? null
    const data = e.response?.data as { detail?: unknown; code?: string } | undefined
    const d = data?.detail
    let message: string | null = null
    if (typeof d === 'string') message = d
    else if (Array.isArray(d) && d[0]?.msg) message = String(d[0].msg).replace(/^Value error, /, '')
    if (!e.response) message = 'Cannot reach the server. Check that the backend is running.'
    else if (!message && status === 403) message = 'You do not have permission to do that.'
    else if (!message && status === 404) message = 'That item was not found.'
    else if (!message && status !== null && status >= 500) message = 'The server had a problem. Try again in a moment.'
    return { status, code: data?.code ?? null, message: message ?? 'Something went wrong. Try again.' }
  }
  return { status: null, code: null, message: 'Something went wrong. Try again.' }
}
export const errorMessage = (e: unknown): string => errorDetails(e).message

export const authApi = {
  login: (username: string, password: string) =>
    api.post<{ access_token: string; user: User }>('auth/login', { username, password }).then((r) => r.data),
  register: (username: string, password: string) => api.post<User>('auth/register', { username, password }).then((r) => r.data),
  changePassword: (current_password: string, new_password: string) => api.post('auth/change-password', { current_password, new_password }).then(() => undefined),
  me: () => api.get<User>('auth/me').then((r) => r.data),
}
export const docsApi = {
  list: (page = 1, page_size = 10, doc_type?: string, f: { q?: string; status?: string } = {}) =>
    api.get<Paged<Doc>>('documents', { params: { page, page_size, doc_type: doc_type || undefined, q: f.q || undefined, status: f.status || undefined } }).then((r) => r.data),
  get: (id: number) => api.get<DocDetail>(`documents/${id}`).then((r) => r.data),
  upload: (file: File, doc_type?: string) => {
    const fd = new FormData()
    fd.append('file', file)
    if (doc_type) fd.append('doc_type', doc_type)
    return api.post<DocDetail>('documents/upload', fd).then((r) => r.data)
  },
  remove: (id: number) => api.delete(`documents/${id}`),
  setType: (id: number, doc_type: string) => api.put<Doc>(`documents/${id}/type`, { doc_type }).then((r) => r.data),
}
export const evidenceApi = {
  list: (page = 1, fact_type?: string, f: { text?: string; doc_type?: string } = {}) =>
    api.get<Paged<Fact>>('evidence', { params: { page, page_size: 25, fact_type: fact_type || undefined, text: f.text || undefined, doc_type: f.doc_type || undefined } }).then((r) => r.data),
  search: (q: string, doc_type?: string) => api.get<SearchResult>('evidence/search', { params: { q, doc_type: doc_type || undefined, k: 8 } }).then((r) => r.data),
}
export const decisionsApi = {
  analyze: (invoice_document_id: number, use_ai: boolean) => api.post<Decision>('decisions/analyze', { invoice_document_id, use_ai }).then((r) => r.data),
  list: (page = 1, page_size = 10, f: { q?: string; decision?: string; risk_level?: string; review_status?: string } = {}) =>
    api.get<Paged<DecisionSummary>>('decisions', { params: { page, page_size, q: f.q || undefined, decision: f.decision || undefined, risk_level: f.risk_level || undefined, review_status: f.review_status || undefined } }).then((r) => r.data),
  get: (ref: string) => api.get<Decision>(`decisions/${ref}`).then((r) => r.data),
  conflicts: () => api.get<{ items: ConflictRow[]; total: number }>('decisions/conflicts').then((r) => r.data),
}
export type { Conflict }
export const policiesApi = {
  list: () => api.get<Policy[]>('policies').then((r) => r.data),
  update: (id: number, body: Partial<Policy>) => api.put<Policy>(`policies/${id}`, body).then((r) => r.data),
  create: (body: Omit<Policy, 'id'>) => api.post<Policy>('policies', body).then((r) => r.data),
}
export const dashboardApi = {
  summary: () => api.get<Summary>('dashboard/summary').then((r) => r.data),
  analytics: (days = 30) => api.get<DashboardAnalytics>('dashboard/analytics', { params: { days } }).then((r) => r.data),
}
export const settingsApi = {
  system: () => api.get<SystemInfo>('settings/system').then((r) => r.data),
  geminiTest: () => api.post<GeminiTest>('settings/gemini-test').then((r) => r.data),
}

export const reviewsApi = {
  list: (status: 'pending' | 'reviewed' | 'all', page = 1) => api.get<Paged<ReviewItem>>('reviews', { params: { status, page, page_size: 20 } }).then((r) => r.data),
  approve: (ref: string, reason?: string) => api.post<Review>(`reviews/${ref}/approve`, { reason }).then((r) => r.data),
  reject: (ref: string, reason?: string) => api.post<Review>(`reviews/${ref}/reject`, { reason }).then((r) => r.data),
  override: (ref: string, final_decision: 'APPROVE' | 'REJECT', reason: string) => api.post<Review>(`reviews/${ref}/override`, { final_decision, reason }).then((r) => r.data),
}
export const outcomesApi = {
  list: (page = 1) => api.get<Paged<OutcomeRow>>('outcomes', { params: { page, page_size: 20 } }).then((r) => r.data),
  create: (decision_id: string, outcome_type: OutcomeType, notes: string) => api.post<OutcomeRow & { comparison: { result: string } }>('outcomes', { decision_id, outcome_type, notes }).then((r) => r.data),
}
export const auditApi = {
  list: (page = 1, decision_id?: string, event_type?: string) => api.get<Paged<AuditEvent>>('audit', { params: { page, page_size: 25, decision_id: decision_id || undefined, event_type: event_type || undefined } }).then((r) => r.data),
  verify: (expected_head_hash?: string, expected_head_seq?: number) => api.post<VerifyResult>('audit/verify', { expected_head_hash: expected_head_hash || undefined, expected_head_seq }).then((r) => r.data),
}
export const analyticsApi = {
  calibration: () => api.get<Calibration>('analytics/calibration').then((r) => r.data),
  update: () => api.post<CalModel>('analytics/calibration/update').then((r) => r.data),
}
export const graphApi = { get: (decision_id?: string, include_facts = true) => api.get<GraphData>('evidence/graph', { params: { decision_id: decision_id || undefined, include_facts } }).then((r) => r.data) }
export const usersApi = {
  list: () => api.get<User[]>('users').then((r) => r.data),
  setRole: (id: number, role: string) => api.put<User>(`users/${id}/role`, { role }).then((r) => r.data),
}
