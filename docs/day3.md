# Day 3: self-auditing and feedback

## Audit trail (`services/audit_service.py`)
One global SHA-256 hash chain. `hash = SHA-256(canonical_json({seq, event_id, decision_id, event_type, actor, actor_id, timestamp, data, prev_hash}))`.
Canonical JSON = sorted keys, no whitespace, UTF-8, NaN rejected. The first event links to `0000…0`. Timestamps are stored as text so the hashed bytes never change.
Each business change and its audit event commit in **one transaction** (`audit.transaction`); if the event cannot be written, the change is rolled back.

Events: `DECISION_CREATED`, `REVIEW_APPROVED/REJECTED/OVERRIDDEN`, `OUTCOME_RECORDED`, `POLICY_CREATED/UPDATED`, `USER_ROLE_CHANGED`, `CALIBRATION_UPDATED`
(non-decision events use `decision_id = "SYSTEM"`).

`POST /api/audit/verify` checks: hash recomputation (`HASH_MISMATCH`), prev-hash links (`BROKEN_LINK`), contiguous sequence (`MISSING_EVENT`),
sequence/timestamp ordering (`ORDER_VIOLATION`), decision payload binding (`DECISION_PAYLOAD_MISMATCH`, `DECISION_MISSING`) and, if you supply them,
an external anchor (`HEAD_MISMATCH`, `TRUNCATION_OR_EXTENSION`).

### Trust assumptions (say this to judges)
Hash chaining gives **tamper evidence, not absolute immutability**.
- Editing, deleting, reordering or inserting past events is detected by anyone who re-verifies.
- Someone with write access to the database could rewrite the *entire* chain consistently, or delete the newest events, and the chain alone would still look valid.
  Defence: record `head_hash`/`head_seq` somewhere you trust (email, ticket, paper) and pass them as `expected_head_hash`/`expected_head_seq` when verifying.
- Single-process appends are serialised by a lock; `UNIQUE(seq)` stops duplicate numbers across processes. SQLite is assumed (single writer).

## Human review (`services/review_service.py`)
Roles: `admin`, `reviewer`, `analyst` (admins change roles in Team, audited; the last admin cannot be demoted). Review, outcome-recording, audit and calibration-update permissions are enforced by backend dependencies.
| System decision | approve | reject | override |
|---|---|---|---|
| REVIEW | allowed (final APPROVE) | allowed (final REJECT) | allowed (reason required) |
| REJECT | refused (use override) | allowed (confirms) | to APPROVE, reason required, recorded as overriding mandatory-policy failures |
| APPROVE | no review needed | refused (use override) | to REJECT, reason required |
Override needs a reason of at least 10 characters and a final decision different from the system's. One human action per decision (a second one is 409). The decision row is never edited.

## Outcomes (`services/outcome_service.py`)
Positive class = the invoice turned out to be problematic. The system predicts positive when its decision is REVIEW or REJECT.
`PAID_SUCCESSFULLY`/`FALSE_POSITIVE` = fine, `FRAUD_DETECTED`/`PAYMENT_REJECTED`/`VENDOR_VERIFICATION_FAILED`/`FALSE_NEGATIVE` = problem.
`FALSE_POSITIVE` is only accepted for a flagged decision and `FALSE_NEGATIVE` only for an approved one. A comparison snapshot is stored with the outcome; the decision is untouched.

## Calibration (`engines/calibration.py`, `services/calibration_service.py`)
Metrics: accuracy, precision, recall, F1, false-positive rate, Brier score, expected calibration error (10 bins, reliability table).
Method: isotonic regression (pool-adjacent-violators, ties pooled) mapping raw confidence to the measured probability that the decision was correct.
Rules that keep claims honest:
1. Nothing is fitted below `CALIBRATION_MIN_SAMPLES` (20) outcomes, or with fewer than 3 correct or 3 incorrect predictions.
2. Improvement is judged **out-of-sample** (5-fold cross-validation, seeded shuffle). A calibration is applied only if cross-validated Brier is strictly lower than the raw confidence's.
3. Applied models get a version (v1, v2…). Unhelpful attempts are stored (applied = no) and change nothing.
4. Calibration affects **new** decisions only; stored decisions keep their confidence. Raw confidence is saved as `confidence_raw`, and refits always use the raw value.
5. `learning_claim` in `GET /api/analytics/calibration` states exactly what happened. Admins run `POST /api/analytics/calibration/update`.

## Evidence graph (`services/graph_service.py`, NetworkX `MultiDiGraph`)
Nodes: document, invoice, purchase_order, vendor, fact, policy, decision, reviewer, outcome.
Every edge has `basis` (`evidence` or `system_rule`) and `source_detail`. Nothing is inferred.
| Edge | Built from |
|---|---|
| DERIVED_FROM | fact → document (extraction record); decision → documents it used |
| BELONGS_TO | document → invoice/PO; invoice → PO and vendor; PO → vendor; vendor-master document → vendor (from extracted facts) |
| SUPPORTS | fact → decision, for facts in the decision's supporting evidence |
| CONTRADICTS | fact ↔ fact (or policy ↔ policy) from the decision's recorded conflicts |
| VIOLATES | decision → policy, for policies that FAILED (basis `system_rule`) |
| APPROVES | reviewer → decision, review action with final APPROVE |
| REJECTS | reviewer → decision, review action with final REJECT (added next to the seven required relations; omitting it would misrepresent rejections) |
| RESULTS_IN | decision → recorded outcome |

## Database changes (new tables; existing tables untouched)
`audit_events`, `review_actions`, `outcomes`, `calibration_models`. Created automatically on start-up.

## API changes
New: `GET /api/evidence/graph`, `GET /api/audit`, `GET /api/audit/{decision_id}`, `POST /api/audit/verify`, `GET /api/reviews`, `POST /api/reviews/{id}/approve|reject|override`,
`POST /api/outcomes`, `GET /api/outcomes`, `GET /api/analytics/calibration`, `POST /api/analytics/calibration/update`, `GET /api/users`, `PUT /api/users/{id}/role`.
Changed: decisions carry `confidence_raw`; `GET /api/decisions/{id}` adds `review`, `review_status`, `outcome`; dashboard summary adds `audit_integrity`, `outcomes_total` and counts only *unreviewed* decisions as pending.

## Not done
Four-eyes rule (a reviewer may review a decision they analysed), outcome edits (one outcome per decision), automatic scheduled re-verification, external anchoring service, graph physics layout (a deterministic layered layout is used).
