# ADR-0155 — The website assistant: help people find, understand and apply for an organisation's services

**Status:** Proposed
**Date:** 2026-11-29 (stage 3 scope noted the same day)
**Related:** ADR-0029 (the AI proposes, a person confirms), ADR-0067 (service offerings), ADR-0079 (metering),
ADR-0111 L4 (the converse engine and the website "Ask" widget — the channel-agnostic public assistant),
ADR-0139 amendment (services belong to their organisation; applying on its own site), ADR-0151 / ADR-0152 (roles,
work allocation), Settings → AI model (each organisation's model choice).

## The problem

An organisation's website (`/t/<organisation>`) already carries an **Ask** assistant (ADR-0111): a floating widget
that sends a question to the governed **converse engine**, which answers only from the organisation's published
material and cites it. For applying to a service it falls short:

- **It knows a service only by its title and summary.** It cannot say which questions the form asks, which documents
  are needed (and when), what the fee will be, which steps follow or how long they take. Asked "what documents do I
  need for property tax registration?" it paraphrased the description ("bring your deed and the Revenue
  department's references") instead of the service's actual list.
- **It sends everyone to the wrong place.** Its apply link is always the citizen app (Jan Seva), even for a service
  the organisation offers only on its own website, where the application form actually is.
- **It forgets.** Each message is answered alone, so a follow-up ("and the fee?") loses the service it refers to.
- **The organisation cannot switch it off or limit it**, and anonymous use has no per-visitor or daily bound.
- **It cannot help fill a form, or tell a member where their application is.**

## Decision

1. **One assistant, extended.** The website assistant remains the ADR-0111 converse engine behind the Ask widget —
   one governed brain for every public channel (website, Telegram, future WhatsApp/IVR). No second assistant.

2. **It is grounded in the service as defined.** For each service the organisation lists, the engine receives,
   from the organisation's own records: the questions (in plain words, which are required, the choices, which are
   asked only after a certain answer), the documents (and the answer that makes each one needed), the steps and the
   time allowed for each, and the fee rules (what each fee is for, how it is worked out, when it applies). It
   answers only from these; a fee is stated with how it was worked out, or as "depends on …" when it needs facts the
   visitor has not given. Unknown is said plainly, with where to ask.

3. **It sends people to the right place.** A service listed on the organisation's own website links to its
   application form there; a network service links to where the network offers it.

4. **It remembers the conversation** — the last few turns — so follow-ups work.

5. **What it may and may not do, by stage.**

   | Stage | Who | It can | It cannot |
   |---|---|---|---|
   | 1 — information | anyone | explain services, questions, documents, fees, steps and time; link to the form | ask for or keep personal data; apply; see any application |
   | 2 — form help | signed-in members | explain each question in the person's language; fill a **draft** from what the person says (also spoken); check it before submitting | submit — **the person reviews and presses Submit** (ADR-0029) |
   | 3 — follow-up | signed-in members | say where the person's own applications are; open an enquiry that reaches the right role's Task Inbox (ADR-0152) | see anyone else's applications |

6. **The organisation controls it.** Settings → AI model gains *Website assistant*: on or off, and a daily limit
   on answers. It is recorded on the organisation's model-choice record (`intelligence.model_choice` 0.2.0,
   `public_assistant: {enabled, daily_limit}`). It uses the organisation's chosen chat model where that model is
   Airawat-hosted, otherwise the Airawat-hosted default — a visitor's words do not leave the platform unless the
   organisation chooses so in stage 2. Existing websites keep the assistant on (as ADR-0111 left it) until their
   administrator changes it.

7. **Bounded and honest.** Each visitor is limited per few minutes; each organisation per day. The widget always says
   it is an AI assistant that can be wrong and that answers come from the organisation's published services. It
   never asks for Aadhaar, phone numbers or other identifiers, and tells a visitor not to type them.

8. **Accounted for.** Answers are counted per organisation (ADR-0079 metering, model calls), visible in Settings →
   Usage.

## Build

| Stage | What |
|---|---|
| 1 | Converse engine 0.2.0: per-service questions, documents, steps, time and fee rules; the right apply link; conversation memory; the rules above. Host: richer material, the site link, limits, on/off. Widget: memory, English/हिन्दी, an honest note. Settings: *Website assistant*. |
| 2 | Form help for signed-in members: draft filling into the organisation's apply form, checks before submit, voice. |
| 3 | Application status for members; enquiries to a role's Task Inbox (the role holding the application's current step, else the organisation's administrators), written under the organisation's intake permission. A staff view of what the assistant answered waits for open question 2 (how long conversations are kept and who may see them): until then no conversation is stored. |

## What changes on the current build

| Today | After stage 1 |
|---|---|
| Knows a service's title and summary | Knows its questions, documents, steps, time allowed and fees |
| Apply link always to Jan Seva | To the organisation's own form for its own services |
| One message at a time | Remembers the last few turns |
| Always on, no limits | On/off and a daily limit per organisation; a per-visitor limit |

## Acceptance tests

- "What documents do I need for property tax registration?" lists the service's documents, including the ones needed
  only for a certain answer (e.g. succession certificate when inherited).
- "How much for a 150 sq m residential plot?" states the fee from the organisation's fee rules and how it was worked
  out — or says the service charges no fee.
- "How do I apply?" links to `/t/<organisation>/member/apply?service=…` for a service listed only on the website.
- "And how long does it take?" after a question about one service answers about that service.
- With the assistant switched off in Settings the website shows no Ask button and the endpoint declines.
- A visitor who exceeds the per-visitor limit is told to wait; the organisation's daily limit stops answers for the day.

## Open questions

1. Which Indian languages after English and Hindi, and the speech provider for each.
2. How long conversations are kept for staff review (stage 3), and who may see them.
3. Whether a network's members' websites share one assistant budget.
