# Day 2: decision intelligence engine

## Pipeline (POST /api/decisions/analyze)
1. **Case assembly** (`engines/case_builder.py`): finds the PO, receipts, approvals, vendor-master record and earlier duplicate invoices that
   belong to the invoice, from real extracted facts (matching on PO number / invoice number / vendor ID, then fuzzy vendor name).
2. **Contradictions** (`engines/contradiction.py`): needs two present, disagreeing values. Missing values are *not* conflicts (they become
   missing evidence); older superseded PO uploads become notes. Types: AMOUNT_MISMATCH, VENDOR_MISMATCH, VENDOR_ID_MISMATCH, PO_MISMATCH,
   DATE_CONFLICT, APPROVAL_CONFLICT, PAYMENT_MISMATCH, INTERNAL_INCONSISTENCY, POLICY_CONFLICT.
3. **Missing evidence** (`engines/missing_evidence.py`): PO, PO amount, vendor verification, approval, receipt, policy records, invoice fields.
4. **Policies** (`engines/policy_engine.py`): seven rule types, stored in the `policies` table (seeded from `data/policies/default_policies.json`),
   editable by admins. Results: PASS / FAIL / INSUFFICIENT_EVIDENCE / NOT_APPLICABLE.
5. **Risk** and **confidence** (`engines/risk_confidence.py`), then the **deterministic decision** (`engines/decision_engine.py`).
6. **Hybrid RAG** (`services/rag.py`) retrieves cited passages for context. Rules use extracted facts; RAG supplies citations and AI context.
7. **Gemini second opinion** (optional) and **verification**: the AI may only escalate APPROVE to REVIEW. It cannot relax or override a
   mandatory policy; hallucinated fact citations are stripped and reported.

## Metrics (three different things)
| Metric | Meaning | Formula |
|---|---|---|
| risk_score (0-100) | Danger of paying this invoice | policy failures (CRITICAL 55, HIGH 30, MEDIUM 15, LOW 5) + conflicts (HIGH 20, MEDIUM 10, LOW 4) + missing evidence (blocking 10, other 4) + amount (>=5L: 5, >=10L: 10); LOW < 25, MEDIUM < 55, HIGH |
| evidence_coverage (0-1) | Share of required evidence items present | present / required |
| confidence (0-1) | How well supported the decision is. **Not** an LLM-reported percentage | 0.45 x coverage + 0.30 x extraction reliability + 0.25 x rule determinacy, minus 0.10 if the AI disagrees, x calibration factor (1.0 until Day 3 calibrates it) |

## Retrieval modes (always reported, never silent)
- `HYBRID_GEMINI`: BM25 + Gemini embeddings (`gemini-embedding-2`) through FAISS.
- `LOCAL_FALLBACK`: BM25 + deterministic hashed-vector embeddings through FAISS. Lexical, not semantic. Used when the key is missing or the
  embedding call fails; the reason is returned in `fallback_reason` and shown in the UI.

## Security notes
- Gemini key is read only by the backend; errors are scrubbed of the key before being stored or returned.
- Retrieved document text is wrapped as untrusted data in the prompt, and the verification layer enforces the policy boundary in code,
  so prompt injection inside a document cannot change a mandatory-policy outcome.
- Policy create/update require the `admin` role (enforced server-side).

## Not done yet (Day 3+)
Audit hash chain (decisions are not yet hash-linked), human review actions, outcomes, calibration, evidence graph, Docker.
