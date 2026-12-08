# L4 — Invoice verification and reconciliation (UNI-036): design

**Status:** Approved by the owner 2026-12-08 (decisions below). Build started.
**Brief:** §13 Lighthouse 4 — multiple enterprise operations; retrieve invoices, purchase orders and goods receipts;
deterministic matching and financial validation; AI-assisted discrepancy analysis; exception and human review;
evidence and provenance.
**Gap closed:** G-16 match/reconcile (generic: also UNI-030 and UNI-039).
**Builds on:** ADR-0161 (operation catalogue, bindings, Operation Runner 0.3.1, `ctx.operation`), ADR-0029 (the AI
recommends, a person decides), the Task Inbox (ADR-0151/0152).

## What it does, in one line

Every invoice waiting for verification in Finance is checked line by line against its purchase order and goods
receipts; invoices that agree are marked matched, and every disagreement becomes a Task Inbox case for Accounts
Payable with the numbers, a short AI-written explanation, and three choices.

## The flow

1. **Find the work.** On a schedule (every 15 minutes in development), list Finance invoices with status *received*
   (awaiting verification) — `finance.list_invoices {status: received}`.
2. **Gather the three documents** for each invoice through catalogue operations, each with a stable key so a repeat
   run never asks twice:
   `finance.get_invoice`, `finance.get_invoice_lines`, `procurement.get_purchase_order`,
   `procurement.get_purchase_order_lines`, `procurement.get_goods_receipt`, `procurement.get_supplier`.
   Answers arrive through the Operation Runner; an invoice waits (state *gathering*) until all six are back. Nothing
   reads a vendor format: every field is a catalogue field.
3. **Match — deterministic, no AI.** The match-reconcile engine compares each invoice line with its purchase-order line
   and the quantity received, using the organisation's tolerances (below). Result per line: *ok*, *note* or
   *exception*, each with the rule that decided it and the numbers.
4. **Explain — AI, advisory only.** For an invoice with any exception, the model writes two or three sentences: what
   differs, the likely cause, what to check. It sees only the matched numbers, never anything else, and it cannot
   change the result. It is stored as a recommendation citing the match as evidence (ADR-0029).
5. **Decide — a person.** One Task Inbox task per exception invoice to the role `finance.finance-officer`, showing the
   lines side by side, the rules that fired, and the AI note. Choices: **Approve with variance** (reason required),
   **Hold and query supplier**, **Reject**. The decision is recorded with who, when and why.
6. **Close the loop.** Matched invoices and decided exceptions are written back to Finance (*approved* / *on hold* /
   *rejected*) — see decision 3 — and the match record is closed.

## Matching rules (the organisation's tolerances — configuration, not code)

| Check | Rule (proposed defaults) | Result |
|---|---|---|
| Purchase order exists and is not cancelled | must hold | exception |
| Supplier is active | blocked supplier | exception |
| Each invoice line has its purchase-order line | unknown line | exception |
| Goods received for the line | no goods receipt | exception |
| Quantity invoiced ≤ quantity received | over-billed quantity | exception |
| Quantity invoiced < quantity received | under-billed quantity | note |
| Unit price vs order | above by more than 1% (or AED 5 a unit, whichever is larger) | exception |
| Unit price vs order | below the order price | note |
| Line amount = quantity × unit price | differs by more than AED 0.01 | exception |
| Invoice total = sum of lines | differs by more than AED 0.01 | exception |
| Duplicate | same supplier and supplier invoice reference already matched | exception |

The simulated systems create exactly these cases on purpose: invoiced quantity ±20% (7% of lines each way), unit
price +5% (6%) or −5% (4%), no goods receipt (8% of lines), only 80% received (12% of lines). The exact count in each
environment is measured when it runs, and the test expects every seeded case to be caught.

## What is generic, and what is the university's

| Generic (reusable, platform) | The university's (configuration) |
|---|---|
| **`engine/match-reconcile`**: compares a header and lines from 2 or 3 sources on configured keys; checks presence, quantities, amounts, totals, duplicates with tolerances; returns per-line results with the rule and numbers | **`reconcile.ruleset` "invoice-3-way"**: the keys (purchase-order line id), the checks and tolerances above |
| **`driver/reconcile-runner`**: lists the work, gathers each source with `ctx.operation` (keyed, resumable), calls the engine, writes results, asks for the AI note, routes exceptions | **`reconcile.job` "supplier-invoices"**: which operation lists the work, which operations fetch each source, which fields join them, which role reviews |
| Record types **`reconcile.ruleset`**, **`reconcile.job`**, **`reconcile.match`** (one per item: sources used, line results, status) | The reviewer role and the decision choices |

A bank or payroll reconciliation later is a new ruleset and job — no new code.

## Evidence and provenance

Each `reconcile.match` records: the operation requests it used (each holds what the system answered, translated),
the ruleset version, the engine version, every rule that fired with its numbers, the AI note (as a separate
recommendation, marked as AI), and the decision (who, when, reason). Every save is a new version, so the history shows
*gathering → exception → held → approved*.

## Build

| Step | Work | Days |
|---|---|---|
| 1 | Record types `reconcile.ruleset`, `reconcile.job`, `reconcile.match` (filed by airawatplatform, approved by airawatstandards) | 0.5 |
| 2 | `engine/match-reconcile` + tests (every rule, tolerances, 2- and 3-way, duplicates) | 2 |
| 3 | `driver/reconcile-runner`: gather with `ctx.operation`, resume, engine, AI note, Task Inbox case, write-back | 2.5 |
| 4 | Write-back operation (decision 3): catalogue + binding + simulator — configuration | 0.5 |
| 5 | Runtime image with SDK 0.1.0a5 (`ctx.operation`), Studio publish, install; university package 0.13.0 | 1 |
| 6 | university-dev: run end to end, every seeded mismatch caught, decisions in the Task Inbox; then staging | 1 |
| | **Total** | **≈ 7.5** |

## Acceptance

- Every seeded mismatch in the environment is caught, with the right rule; no clean line is flagged.
- A repeat run asks no system twice and creates no second match or task.
- A system that is slow or refuses (a waiting or failed operation) leaves the invoice *gathering* or *blocked* with the
  reason — never matched on partial data.
- The AI note never changes a result; with the model switched off, matching and cases still work (the note says it is
  unavailable).
- Approving with variance requires a reason; the decision and its reason are on the match record.
- The same ruleset run against staging's simulator gives the same kind of results.

## Owner decisions (2026-12-08)

1. **Tolerances** as proposed: unit price more than 1% (or AED 5 a unit, whichever is larger) above the order is an
   exception; quantities exact against what was received; under-billing is a note, not an exception.
2. **Reviewer:** `finance.finance-officer`, one task per invoice.
3. **Write-back:** add the catalogue write `finance.set_invoice_status` (approve / hold / reject, keyed) with its
   binding and simulator support — configuration only — so the outcome reaches Finance.
4. **Approval authority:** anyone with the reviewer role may approve a variance for L4; an amount limit with a second
   approver comes with L5 (G-20).

## Build notes

- **2026-12-08 — the matcher ships inside the runner.** A component run through the broker cannot call another engine
  (`ctx.call` exists only in the platform's in-process runtime), so the generic matcher is a pure module
  (`drivers/reconcile-runner/match.py`) inside the one generic component, not a separate engine. It stays generic and
  ruleset-driven; another reconciliation reuses the component with its own `reconcile.ruleset` and `reconcile.job`.
- **2026-12-08 — measured on the simulators' seeded data** (the same deterministic seed every environment starts
  from): 80 supplier invoices, 35 awaiting verification. With the approved ruleset: 18 exceptions, 2 matched with
  notes, 15 matched. Every deviation present was flagged — goods not received 3/3, price above the order 6/6, price
  below 4/4, quantity above what was received 14/14, below 4/4 — and nothing else (no line-amount, total or
  unknown-line findings). The AED 5 per-unit floor did not hide any seeded overcharge.
