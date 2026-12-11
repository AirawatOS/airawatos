# ADR-0175 — Sign-in without passwords: one-time codes for everyone, passkeys for administrators

**Status:** Proposed (2026-12-11).
**Date:** 2026-12-11
**Related:** PQ-171 (2026-12-03: no passwordless sign-in for privileged accounts; first sign-in sets the password —
identity patch I4), identity patch I5 (2026-12-11: nobody sets their own first password), network patch N36,
ADR-0171 (mobile clients — app sign-in, push), ADR-0173 (notifications — email delivery), the registration form
(`/network/join`: verified contact email), mobile-number sign-in with a one-time code for residents and members.

## The problem

Employees and administrators sign in with passwords. On 2026-12-11 a new organisation (`airawat-research-foundation`)
was approved and its administrator account was created **without a password**; the registration form promised a
temporary one that was never set, and under patch I4 whoever tried first could have chosen the password and taken the
organisation. Patch I5 closed that gap (only the operator gives a first password), but the root cause remains:
passwords have to be created, delivered, remembered, reset — and every hand-off is a place to get it wrong.

Owner request (2026-12-11): register with the administrator's sign-in already set, and move employees to one-time
code sign-in instead of passwords.

## Decision

### 1. Three tiers

| Who | Signs in with | Fallback |
|---|---|---|
| Residents, network members (as today) | Mobile or email one-time code | — |
| Employees of an organisation | **Email one-time code** (mobile where the organisation enables SMS); a **passkey** optional on their own devices | Their organisation's administrator re-issues access |
| Administrators (organisation administrators, network administrators, the steward) | **Passkey** (Face ID / fingerprint / device PIN — WebAuthn) | Email one-time code **plus** a second check for sensitive actions (§4) |

Passwords stop being the normal way in. They remain only as the operator's **break-glass** (a temporary password, set
by the operator, changed at first sign-in — as today) until the organisation is switched over (§6).

### 2. One-time codes

- 6 digits, valid **10 minutes**, **single use**, sent to the person's verified email (or mobile).
- **Bound to the browser that asked**: the code works only in the sign-in page session that requested it.
- **Limits:** 5 wrong tries then the code is void; at most 5 codes an hour per account and 20 an hour per network
  address; a refusal never says whether an account exists.
- The email says plainly where to enter it ("only on airos.airawat.org — we never ask for it by phone or chat").
- **Delivery is critical:** sign-in codes go through a **platform sender** (not each organisation's own email sender,
  which may be unconfigured). Staging needs one before codes can replace passwords there.

### 3. Passkeys

- Registered from My Account → *Sign-in and security* after signing in (a code first, or the break-glass password).
- Phishing-resistant: the browser only offers the passkey on the real site.
- **Administrators must register one** within 14 days of their first sign-in under this ADR; until then each sign-in
  also needs an email code.
- Several passkeys per person (laptop, phone); each can be named and removed.

### 4. A second check for sensitive actions

Approving an organisation, granting or removing administrator roles, deciding record types or domains, changing an
organisation's sign-in settings: **re-confirm with the passkey** (or a fresh email code) if the last check is older
than 15 minutes. Recorded with the action.

### 5. Registration

- The registration form already verifies the **contact email** with a code. That email **becomes the administrator's
  sign-in**; no password is asked for.
- On submit, the administrator account is created **switched off**, reserved under the chosen username (a taken name
  is refused). Signing in before approval: "your organisation's application is waiting for approval".
- On approval the account is switched on and the administrator signs in with a code to that email, then registers a
  passkey. On rejection the account is removed.

### 6. Switching over (owner 2026-12-11: one date for everyone)

- One platform-wide switch date, announced in advance: from then on everyone signs in with codes and passkeys;
  passwords become the operator's break-glass only. New organisations start on codes and passkeys at once.
- Before the date, each administrator sees who in their organisation has no verified email or mobile.
- A person with no verified email (or mobile) cannot be switched; the administrator sees who and adds one.

### 7. Recovery

- An employee who lost access: their organisation's administrator re-issues it (a fresh code to the verified address,
  or removes a lost passkey) — recorded.
- An administrator who lost all passkeys and their email: the steward, after checking with another administrator of
  the organisation where there is one — recorded; the operator's break-glass otherwise.

## What changes from PQ-171

PQ-171 said privileged accounts must not sign in without a password, and that the first sign-in sets it. This ADR
replaces the password with something stronger for administrators (a passkey, with a code as the fallback and a second
check for sensitive actions), and patch I5 has already removed self-set first passwords. Until §6 switches an
organisation over, PQ-171 + I5 stand for it.

## Build

| Stage | What | Where | Days |
|---|---|---|---|
| S1 | Email one-time codes in identity (issue, bind, limit, verify) + the sign-in page; platform sender for codes | staging (platform organisations) | 3 |
| S2 | Registration: verified email becomes the administrator's sign-in; account switched off until approval | staging | 2 |
| S3 | Passkeys (WebAuthn register / sign-in) in identity + My Account → *Sign-in and security* | staging | 3–4 |
| S4 | Second check for sensitive actions; per-organisation sign-in setting + switch-over screen | staging | 2–3 |
| S5 | Switch the platform's own organisations; then others, each by its administrator | staging | — |

## Acceptance tests (each must fail safely)

- A code works once, only within 10 minutes, only in the session that asked; the 6th wrong try voids it.
- Asking for codes cannot tell whether an account exists, and is limited per account and per address.
- An administrator with a passkey cannot be signed in by a code alone after the 14 days; a sensitive action older
  than 15 minutes asks again.
- A registration's administrator cannot sign in before approval; a rejected registration leaves no account.
- No password, code or passkey secret appears in any log or record; every sign-in, recovery and switch is recorded.

## Owner decisions (2026-12-11)

1. **Codes by email and mobile** — both from the start (mobile where a number is verified).
2. **Passkeys required for administrators** within 14 days of their first sign-in under this ADR (as proposed).
3. **Switch-over on one date for everyone** (not organisation by organisation) — §6 changes accordingly: a platform-wide
   date announced in advance; people without a verified email or mobile are listed to their administrators before it.
4. **Staging delivery:** open — the owner asked whether staging could show the code on screen; not adopted as asked
   (anyone who knows a username could then sign in as that person on an internet-facing system with administrator
   accounts). Proposed instead: an operator-only staging outbox (codes in a file on the host) now, Amazon SES (sandbox:
   verified addresses only) next; on-screen codes only for accounts of a marked test organisation with no administrator
   roles, if wanted for demos.

## Questions as asked

1. **Codes by email only first, or mobile too?** (Proposed: email first; SMS where an organisation enables it.)
2. **Passkeys:** required for administrators within 14 days (proposed) — and optional for everyone else?
3. **Switch-over:** organisation by organisation, decided by its administrator (proposed) — or a platform-wide date?
4. **Platform sender for sign-in codes:** which email service to use for staging?

## Alternatives considered

- **Keep passwords, add a code as a second factor.** Rejected as the end state: people still create, forget and reuse
  passwords; it keeps the delivery problem that caused this ADR.
- **Codes only, for everyone including administrators.** Rejected: codes can be phished by a fake sign-in page;
  administrators need the phishing-resistant passkey.
- **SMS first.** Deferred: cost per message, SIM-swap risk; email is already verified at registration.
