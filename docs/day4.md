# Day 4: product interface

## Pages (all connected to real FastAPI endpoints)
| # | Page | Route | Notes |
|---|---|---|---|
| 1 | Sign in / Register | `/login` | inline validation, show-password, confirm password, session-expired notice, returns to the requested page |
| 2 | Dashboard | `/` | 8 KPI cards + 6 charts from `/api/dashboard/summary` and `/api/dashboard/analytics`; range 7/30/90 days |
| 3 | Documents | `/documents`, `/documents/:id` | search by file name, filter by type/status, confirm-before-delete dialog |
| 4 | Upload | `/documents/upload` | drag and drop, client-side type/size/empty checks, ordered upload queue, per-file results, "analyse" deep link |
| 5 | Evidence explorer | `/evidence` | fact search + filters; cited passage search (RAG) |
| 6 | Decisions | `/decisions`, `/decisions/:ref` | search, decision/risk/review filters (deep-linkable from the dashboard), full explanation, review and outcome panels |
| 7 | Contradiction viewer | `/contradictions` | |
| 8 | Evidence graph | `/graph` | relation filters, node details; facts off by default in the all-decisions view |
| 9 | Audit trail | `/audit` (admin, reviewer) | event list, expandable data, integrity verification with optional external anchor |
| 10 | Review queue | `/reviews` (admin, reviewer) | |
| 11 | Outcomes | `/outcomes` | |
| 12 | Analytics | `/analytics` | metrics, confusion matrix, reliability chart, calibration history |
| 13 | Policies | `/policies` | search/filter, admin editing |
| 14 | Settings | `/settings` | profile, change password, system configuration, admin-only Gemini connection test |
| - | Team | `/team` (admin) | roles |

## Design system (`components/`)
`ui.tsx` (Button, LinkButton, Field, SearchBox, FilterSelect, Toolbar, TableWrap, Skeleton/TableSkeleton, StatCard, Card, Pager, badges, empty/error/loading states),
`Icons.tsx`, `Toast.tsx` (live-region notifications), `ConfirmDialog.tsx` (focus, Escape, alert dialog role), `ErrorBoundary.tsx`,
`RouteGuards.tsx` (RequireAuth, RequireRole, 403, 404), `DashboardCharts.tsx`, `ReviewPanel.tsx`, `OutcomePanel.tsx`, `FactsTable.tsx`.
Hooks: `useDebounced`, `useMediaQuery`. Accessibility: labelled controls, `aria-invalid`/`aria-describedby` on errors, skip link, keyboard-operable graph nodes and dialogs, reduced-motion respected, charts have text summaries for screen readers.

## API client (`services/api.ts`)
One Axios instance; JWT added by a request interceptor; a 401 (except on the sign-in/registration forms) clears the token and signs the user out through React state, so the user lands on sign-in with an explanation and returns to the page afterwards.
`errorDetails`/`errorMessage` turn every failure (network down, 403, 404, 5xx, FastAPI validation arrays, domain errors) into one readable message; server messages always win. All responses are typed (`types/index.ts`).
The client also signs out when the token's own expiry time passes.

## New backend endpoints
`GET /api/dashboard/analytics`, `POST /api/auth/change-password` (400 on wrong current password so it is not mistaken for an expired session; audited as `USER_PASSWORD_CHANGED`),
`GET /api/settings/system` (never returns secrets), `POST /api/settings/gemini-test` (admin; two tiny real calls). Added `q`, `review_status`, `text` search parameters to documents, decisions and evidence lists (wildcards are escaped).

## Bugs found by running the real UI, and fixed
1. A sign-in after an explicit sign-out sent the next person to the previous user's last page.
2. A chart given incomplete data crashed the whole dashboard (now tolerant; test added).
3. The Gemini connection test returned a 500 because an embedding result was merged as if it were a dict (found by its own test).
4. On phones the Documents page scrolled sideways: a visually hidden table header escaped the scroll container (fixed in the shared table wrapper).

## Verification performed
Vitest (87 tests), pytest (143 tests), `scripts/e2e_browser.py` (41 checks in headless Chromium at 1440 px and 390 px: sign-in/registration, every page loads without console errors, dashboard numbers equal the API's, role restrictions in UI and API, upload flow, password change, mobile navigation, no horizontal overflow, no 5xx responses).

## Known limitations
Google Fonts load from the internet (system fonts are used if offline). The JWT lives in localStorage and an existing token stays valid after a password change (no revocation list). Graph layout is a deterministic layered layout, not a physics layout, so the all-decisions graph is dense. Gemini behaviour was verified against a stub and, by you, on a real key for the 503 retry case; the connection test button is the quickest live check.
