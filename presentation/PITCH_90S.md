# ClauseAudit v2.1 — 90-Second Hackathon Pitch Script

> Delivery cadence: ~140 words/minute (~210 words total, calm institutional tone, zero hype or unverified market claims).

---

### [0:00 – 0:10] Hook (Problem Contrast)
When a D2C brand or manufacturer ships 1,000+ consignments a month, finance teams rarely audit every AWB against a multi-page 3PL rate card. Volumetric divisors, capped fuel surcharges, exempt metro ODA fees, and GST rates quietly drift by 2 to 3 percent — every single billing cycle.

### [0:10 – 0:20] Core Product Thesis
We built **ClauseAudit**: instead of asking an LLM to summarize PDFs or audit rows on every invoice, ClauseAudit compiles signed contracts once into a **schema-validated Rule Intermediate Representation**, then executes **deterministic decimal math** at scale.

### [0:20 – 0:35] Safety & Verification Architecture
Here is why deterministic execution alone isn't enough: if extraction misreads an ambiguous clause, buggy rules execute fast. So ClauseAudit separates extraction from approval:
- Missing annexures, OCR corruption, conflicting clauses, and unapproved conditions pause cleanly in **`PENDING_APPROVAL`** and produce **`UNABLE_TO_ESTABLISH`** abstentions rather than silent assumptions.
- Zero `eval()` or `exec()`: only a restricted declarative Rule IR executes.
- And statutory tax is decoupled from commercial pricing via our **CBIC GST & CGST Section 14 Time-of-Supply engine**, keeping courier services (SAC 996812) distinct from GTA transport (SAC 996511).

### [0:35 – 0:60] Product Walkthrough (Live / Demo)
In the **Overview** and **Contracts & Rulebook** views, our synthetic GTA freight baseline (`1,206` consignments) compiles into 6 Rule IR nodes, passes `10/10` pre-audit verification invariants, and flags `114` discrepant lines (`₹7,697.66`) in ~80 milliseconds.
Opening **Findings & Evidence** reveals line-level calculation traces pinned to exact clause and page quotes, separating commercial rate drift from statutory GST mismatches.
And in **Disputes & Recovery**, a **12-stage append-only recovery ledger** tracks Claimed vs Credit Note Issued vs Credit Note Utilized or Cash Refunded — so contingency fees only count once economic benefit is actually realized.

### [0:60 – 0:75] Security, Isolation & Benchmark Honesty
Every mutation sits behind strict client-tenant isolation, SSRF-guarded webhooks, upload limits, prompt-injection containment, and Excel formula neutralization.
And we stay blunt about evaluation: across five synthetic, held-out-seed, paraphrase, and adversarial benchmarks we reach `100%` detection precision with zero false alarms — while disclosing clearly that **zero real enterprise invoices** have been audited yet.

### [0:75 – 0:90] Closing
ClauseAudit turns commercial contracts from static PDFs into auditable, conservative financial controls ready for a 3-month design-partner pilot with CA sign-off. Thank you.
