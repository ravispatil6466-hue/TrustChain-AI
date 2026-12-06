# TrustChain AI (Day 4 build)

Self-auditing enterprise decision intelligence for procurement.
**Done:** Day 1 (auth, ingestion, evidence extraction) and Day 2 (RAG, contradictions, missing evidence, policy engine, risk/confidence,
APPROVE/REVIEW/REJECT decisions with explanations, Gemini verification layer). Day 3 (evidence graph, SHA-256 audit chain with tamper detection, human review and overrides, outcome feedback, measured confidence calibration). Day 4 (professional interface: dashboard with real metrics and six charts, upload page, settings, search and filters, role-guarded routes, responsive layout). **Day 5 additions:** Docker Compose deployment, idempotent API-based demo loader, and evaluation/security protocol in `docs/day5-evaluation.md`. See `docs/day2.md`, `docs/day3.md`, `docs/day4.md` and `docs/day5-evaluation.md`.

## Windows setup (PowerShell, repo root)
    python --version ; node --version ; npm --version     # need Python 3.11+ and Node 20+
    .\scripts\setup_windows.ps1                           # creates .env, venv, installs everything
    # terminal 1
    cd backend ; .\.venv\Scripts\Activate.ps1 ; uvicorn app.main:app --reload
    # terminal 2
    cd frontend ; npm run dev                             # http://localhost:5173

First account you register becomes the admin. Edit `SECRET_KEY` in `.env`.

## Gemini (optional)
Put `GEMINI_API_KEY=...` in `.env` (model `gemini-4-hydrogen`). Without a key everything still works in deterministic mode and every response says so.

## One-command synthetic demo load (backend running)
    python scripts/load_demo.py
This reuses existing demo documents/decisions, processes the five labelled invoice scenarios, and verifies the audit chain. It uses deterministic rules (Gemini disabled).

## Docker deployment (repo root)
    Copy-Item .env.example .env
    # Edit .env: set a unique SECRET_KEY before sharing/deployment
    docker compose up --build -d
Open http://localhost:8080; stop with `docker compose down`. See `docs/day5-evaluation.md`.

## Verify Day 2 end to end (backend running)
    .\backend\.venv\Scripts\python.exe scripts\verify_day2.py

## Verify Day 3 end to end (backend running; run verify_day2.py first or let it upload)
    .\backend\.venv\Scripts\python.exe scripts\verify_day3.py
The script ends with a tamper demonstration: it edits one audit event in the SQLite file, shows the verifier catching it, then restores it.

## Verify Day 4 (optional browser check)
    .\backend\.venv\Scripts\python.exe -m pip install playwright
    .\backend\.venv\Scripts\python.exe -m playwright install chromium
    .\backend\.venv\Scripts\python.exe scripts\e2e_browser.py     # needs a fresh database; writes docs\screenshots
Screenshots from a real run are in `docs/screenshots`.

## Roles
The first account is `admin`. Admins promote users to `reviewer` on the Team page. Reviewers review decisions, record outcomes and read the audit trail. Analysts upload and analyse.

## Tests
    cd backend ; .\.venv\Scripts\Activate.ps1 ; python -m pytest -q
    cd frontend ; npm test ; npm run build               # build also type-checks

## What Day 1 does
- JWT auth (bcrypt hashes, roles admin/reviewer/analyst, backend `require_roles` dependency).
- Upload PDF/DOCX/CSV/JSON/TXT: extension allow-list, magic-byte check, size limit, SHA-256 duplicate detection,
  server-generated storage names (path-traversal safe), status PROCESSED / UNSUPPORTED (scanned PDF, no OCR) / FAILED.
- Evidence facts: id, value, raw text, source document, page/line/record/JSON-path reference, method, confidence, timestamp.
- Extraction is rule-based (no LLM yet). Confidence: 0.95 structured field, 0.85 text label match, 0.60 unparseable value.
- Dashboard numbers come from `GET /api/dashboard/summary` (live DB queries).

## Known limits
Free-text extraction needs `Label: value` lines. SQLite `create_all`, no migrations.
Token stored in localStorage (XSS trade-off). Demo files in `data/demo` are synthetic.

## Day 2 limits
Gemini calls were tested against a stub at the network boundary, not a live key. Multi-invoice CSV/JSON files analyse only the first record.
Extraction needs labelled lines. Policy changes are not yet written to the audit chain. Demo files in `data/demo` are synthetic.

## Day 3 limits
Hash chaining is tamper evidence, not immutability (see `docs/day3.md`). Calibration needs 20+ labelled outcomes and is applied only if it measurably improves out-of-sample Brier score. No four-eyes rule yet.

## Day 4 limits
Fonts come from Google Fonts when online. Tokens are kept in localStorage and are not revoked on password change. See `docs/day4.md`.
