# TrustChain AI — 3-minute hackathon pitch

## Problem
Enterprise procurement teams make payment decisions using fragmented invoices, purchase orders, vendor records, receipts and approval evidence. A conventional chatbot can summarise documents, but it may miss contradictions, invent unsupported facts or provide an answer that cannot be audited.

## Solution
TrustChain AI is a self-auditing procurement decision intelligence platform. It ingests source documents, extracts traceable facts, retrieves supporting passages, checks contradictions and missing evidence, applies deterministic policies, and produces an explainable APPROVE / REVIEW / REJECT recommendation. Optional Gemini analysis is a second opinion only: it cannot override mandatory policy rules.

## What makes it different
- **Evidence-first:** every extracted fact is linked to its source document and page/line reference.
- **Policy-bounded AI:** mandatory controls are evaluated deterministically; AI can escalate but cannot relax them.
- **Conflict-aware:** contradictory values and missing records are reported separately.
- **Auditable:** business actions are linked in a SHA-256 hash chain, with a verification endpoint and external-head anchoring support.
- **Human accountable:** authorised reviewers approve, reject or override with a reason; decisions are not silently rewritten.
- **Feedback-aware:** recorded outcomes feed evaluation metrics and a guarded calibration workflow.

## Live demo flow
1. Sign in as the first registered admin user.
2. Load the labelled synthetic demo data using `python scripts/load_demo.py`.
3. Open the Decisions page and compare the clean invoice with the amount mismatch, unknown vendor, duplicate and missing-evidence cases.
4. Open one decision and show its cited evidence, conflicts, missing items, policy results, risk and confidence breakdown.
5. Open the Evidence Graph to show document/fact/policy/decision relationships.
6. Open Audit and run chain verification.
7. Use a reviewer account to process a pending decision with a reason, then record a synthetic outcome and show Analytics.

## Honest limitations
The included cases are synthetic and are a workflow/regression demo, not proof of production fraud-detection accuracy. Gemini is optional and external model availability can vary; local fallback is labelled. Scanned-PDF OCR, external immutable audit anchoring, production database scaling and a four-eyes review rule are not implemented. Hash chaining is tamper-evident, not absolutely immutable.

## Closing
TrustChain AI does not ask enterprises to trust a black-box answer. It makes each recommendation traceable to evidence, constrained by policy, reviewable by a human and verifiable after the fact.
