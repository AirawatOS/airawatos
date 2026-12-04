# UNI-009 — Replying to an unanswered question (design, for owner approval)

**Status:** proposed 2026-12-04. **Context:** UNI-009 (student policy and services assistant), app-host patches 125–126,
the *Unanswered question* service (university-staging). **Related gaps:** G-05 (notifications are in-app only), G-08
(knowledge-gap signal), G-21 (decisions carry no signed evidence), G-38/G-39 (services).

## What we found

- An unanswered website question now becomes a case and a Student Services task (patch 125). The officer can only
  **Approve**, **Send back** or **Reject**. Approving closes the case; **nothing else is recorded**.
- The Task Inbox has **no note box**, and `/bridge/decide` stores only the outcome (`decision`), who and when — for
  **every** service, not only this one. An officer cannot give a reason for a rejection, and cannot answer the person.
- A **signed-in member** sees the case and its status in *My account*, but no words. A **visitor** asked anonymously
  and cannot be reached at all.
- The only useful action today is indirect: fix or add the document in Knowledge, so the *next* person gets an answer.

## Design

```
 Task: "Is there a university shuttle bus from the airport at weekends?"   (asked by: visitor | member)
   ├─ Reply ─────────► officer writes the answer (optionally from an AI draft they edit)
   │                    → member: shown in My account + an Inbox notice
   │                    → visitor: emailed, only if they left an address when asking (R4)
   ├─ Reply + add to FAQ ► as Reply, and the edited Q&A becomes an FAQ entry in a collection the officer may
   │                    write to → the Ask answers it from then on, with a citation
   └─ Not for us ────► closed with a reason (Reject), shown to a member like a reply
```

### R1 — Decision notes and replies (generic, every service)

1. **A note on every decision.** `/bridge/decide` accepts `note` (≤ 2,000 characters), stored on the task
   (`decision_note`) and appended to the case history. The Task Inbox shows a note box under the buttons.
2. **Required where it matters.** A note is required on *Reject* and *Send back* for every service (an applicant is
   always told why). Per step, Service Studio can also require it on *Approve* and mark it **"a reply to the
   applicant"** (G-39 adds per-step outcome settings) — for *Unanswered question*, both are on.
3. **The applicant sees it.** A note marked as a reply (and every reject/send-back reason) is shown to a signed-in
   member in *My account* under that application, in their language as written, with the decision and date, and an
   in-app notice. Visitors: R4.
4. **Audit.** The decision record keeps outcome, note, who, when; G-21 later signs it with an evidence manifest.

### R2 — An AI draft the officer edits

- A **Draft a reply** button on the task: the knowledge engine retrieves from the collections the *officer* may read
  (staff audiences included — the visitor's limits do not bind staff), and the organisation's own model (Settings →
  AI, G-19) writes a short draft **with citations**, in the asker's language.
- The draft fills the note box; the officer edits it; the decision records `drafted_by_ai: true, edited: true|false`.
  **Nothing is sent without the officer's decision** (autonomy: AI proposes, a person decides).
- If retrieval finds nothing good enough, the button says so instead of inventing an answer.

### R3 — Add to FAQ

- Outcome **Reply + add to FAQ**: the officer picks a collection they may write to (ADR-0159 `steward_role`; default:
  the organisation's public FAQ collection) and confirms "this contains no personal details".
- The edited question and answer become a `knowledge.ingest_request` (a short FAQ document, in its language), through
  the normal pipeline (ingest → sections → embeddings) — no shortcut into the index.
- The FAQ entry cites the case it came from; retiring it is the normal document retirement.

### R4 — Visitors (after G-05)

- When the Ask files a visitor's question it may offer **"leave an email to get the reply"** (optional, with a privacy
  note; kept only until the case closes + 30 days). The reply is emailed when G-05 (email channel) exists; until then
  visitors are told the answer will appear on the website once the documents are updated.

## Slices

| Slice | What | Where | Est. |
|---|---|---|---|
| R1 | Decision note + required reasons + reply shown to members | `/bridge/decide`, Task Inbox app, My account page, Service Studio step settings (G-39) | 1–1.5 days |
| R2 | AI draft with citations | Task Inbox button + a host route using knowledge-engine + the organisation's model | 1 day |
| R3 | Add to FAQ | decision outcome → `knowledge.ingest_request`; collection permission check | 0.5–1 day |
| R4 | Visitor contact + email reply | Ask + G-05 email channel | after G-05 |

R1 is a platform fix every service needs (rejections without reasons); R2–R3 complete UNI-009's "insufficient
information" loop. Each slice is tested with positive / negative / exception scenarios and joins the UNI-009
evaluation set.

## Decisions needed

1. Build R1 → R3 in that order (R4 after G-05)?
2. Notes required on Reject and Send back for **all** services (recommended), or opt-in per service?
3. The default FAQ collection: a new public "Frequently asked questions" collection in the university's package?
