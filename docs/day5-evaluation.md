# Day 5: reproducibility, deployment and evaluation

## Reproducible demo

`python scripts/load_demo.py` loads the ten labelled synthetic source files in `data/demo`, reuses documents already present, analyses the five invoice scenarios that do not already have a decision, and verifies the audit chain. It calls the real upload, analysis and audit APIs; it does not insert database rows directly. Gemini is disabled for this fixture run so policy outcomes are deterministic. Default local demo credentials are `demo_admin` / `DemoPass123`; change them for any shared deployment.

Expected scenario labels are documented in `scripts/load_demo.py`: one APPROVE, two REVIEW and two REJECT. The script prints actual decisions and the scenario agreement rate. Existing decisions are reused, so rerunning the loader does not create another decision for each invoice document. If a previous run produced a different decision, the script reports the mismatch rather than overwriting it.

## What the demo evaluation means

The scenario agreement rate is a fixture-regression check against five hand-authored synthetic expected labels. It is **not** a production accuracy estimate, statistical validation, or proof of fraud detection. The five examples are small, selected and not an independent test set. Do not present this percentage as model accuracy.

The application separately exposes outcome-based metrics (accuracy, precision, recall, F1, false-positive rate, Brier score and expected calibration error) from recorded outcomes. These metrics are meaningful only when actual outcomes are labelled and sufficiently numerous. Confidence calibration is not fitted until the configured minimum of 20 outcomes and class-count conditions are met; do not claim calibrated learning before the API reports it.

## Evaluation protocol for a judge/demo

1. Start with an empty demo database or clearly state if prior decisions are present.
2. Run `python scripts/load_demo.py` and retain the terminal output as the run record.
3. Confirm the expected decision and reason codes for each synthetic invoice in the Decisions page.
4. Open a decision and inspect source citations, missing evidence, conflicts and policy results.
5. Verify the audit chain in the Audit page and capture its event count/head hash.
6. Record reviewer action with a reason; then record the known synthetic outcome only as a demonstration of the feedback workflow.
7. Open Analytics and report sample count alongside every metric. If sample count is too small, explicitly say calibration is unavailable.
8. Repeat after code changes and compare scenario agreement; investigate any regression.

## Security and operational checks

- `.env` is excluded by `.gitignore`; never commit API keys or production secrets.
- Replace the default `SECRET_KEY` before exposing the service. Use HTTPS and a managed secret store for production.
- Upload validation, role checks and audit logic are enforced server-side; frontend route guards are not a security boundary.
- SHA-256 hash chaining is tamper evidence, not absolute immutability. Store an external audit-head anchor for stronger truncation detection.
- SQLite and a single-host Docker volume are suitable for this demo, not a high-concurrency production deployment. Use managed PostgreSQL, backups, migrations, external audit anchoring and monitoring before production use.
- Scanned PDF OCR is not implemented; the app marks unsupported scanned documents rather than claiming extraction.
- Gemini is optional. When unavailable, the product must visibly identify deterministic/local fallback mode.

## Docker

From the repository root, copy `.env.example` to `.env`, set a unique random `SECRET_KEY`, then run:

```powershell
Copy-Item .env.example .env
# Edit .env and replace SECRET_KEY before starting
$env:SECRET_KEY = "replace-with-a-long-random-secret-before-sharing"
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:8080/api/health
```

Open `http://localhost:8080`. Stop with `docker compose down`; persistent database/uploads remain in the `trustchain_data` volume. To delete demo data as well, use `docker compose down -v` (destructive).
