# ADR-0183 — Several accounts in one browser, and sessions that survive restarts

**Status:** Accepted (owner, 2026-12-16: "accept ADR-0183, merge #69 and start M1"). Asked for 2026-12-16: "can we build support for multiple users to be signed into different realms as different users at the same time".
**Date:** 2026-12-16
**Related:**
- ADR-0139: services belong to their organisation.
- ADR-0151: organisation roles and *acts as*.
- ADR-0163: each organisation keeps its own copies.
- ADR-0179: mobile-ready apps.
- ADR-0182: the Agent Runtime, whose runs pause until the person's sign-in is back.
- Staging patch 89: session renewal.
- Staging patch 75: the app-host adds the staging banner to pages.

## The problem

A browser can be signed in to AirawatOS as **one person, in one organisation, at a time**. As of 2026-12-16 (live app-host):
- **One cookie for the whole site.** The app-host keeps one cookie, `airawat_sid` (Path=/, HttpOnly, SameSite=Lax, 12 h). It points at one session.
- **Signing in replaces it.** Signing in as someone else replaces the session in every tab.
- **Sessions live only in memory.** They're held in the app-host process (`_SESSIONS = {}`), so every app-host restart signs everyone out. That happened at each deploy on 15–16 December (PQ-481, PQ-487, PQ-489, PQ-493).

This gets in the way of real work:
- **Testing and running solutions means switching between people.** One property-tax loop needs devrick (developer), `airawatstandards-admin` (domain owner, approves record types), the `airawat` steward (approves listings), a city administrator, a superintendent and an inspector. Today that means separate browser profiles, private windows, or signing in and out repeatedly.
- **Some people belong to more than one organisation.** A state official also works in a city. A consultant serves two universities. A developer also administers a city.
- **Restarts interrupt people.** Everyone signed in is signed out, open forms lose their state, and agent runs pause until the person signs in again.

## Decision

A browser can hold **several signed-in accounts at once**, and each tab works as one chosen account, the way Gmail does. Sessions are **kept across app-host restarts**.

### 1. Sessions that survive restarts

- Sessions are kept in a small store on a volume (SQLite), not only in memory. The memory copy stays as a cache.
- The tokens in a session are **encrypted at rest** with a key file that only the app-host can read (like the agent-runtime key). Nothing about a session goes into the registry or any record.
- After a restart, a session whose token is still valid continues, and patch 89's renewal keeps it fresh. A session whose token expired while the app-host was down asks the person to sign in again, as today.
- Signing out deletes the stored session. Sessions expire after 12 hours, as today.

### 2. Several accounts per browser

- **The cookie** holds a short list of session ids, at most **5 accounts**. Each account has a position: 0, 1, 2…
- **"Add another account"** on the sign-in page signs in to any organisation without signing out of the others.
- **Sign-out:** each account signs out on its own, and "Sign out of all accounts" is also there.
- **Every request still runs as exactly one account,** with that person's rights. Nothing is ever combined across accounts.

### 3. Each tab chooses its account

- **Pages** carry the account in their address: `/u/1/` in front of the usual path (`/u/1/apps/studio/`, `/u/1/desktop`). The app-host removes the prefix and uses account 1 for that request. Without a prefix, account 0 is used, so existing links and bookmarks keep working.
- **App requests** (`/bridge/…`, `/session`, and so on) carry the tab's account in a header, `X-Airawat-Account: 1`.
- **A small shared script** (`/shared/account.js`) adds that header and keeps the prefix on links. The app-host adds it to every HTML page it serves, at the same point where it already adds the staging banner (patch 75), so **no app changes are needed**. The script:
  - adds the header to `fetch`, `XMLHttpRequest` and `EventSource`;
  - keeps `/u/<n>/` on same-site links, frames, `window.open` and form actions;
  - offers `AOS.account` to apps that need it (which account this tab is, and a key prefix for browser storage).
- **The account a request may use is only ever one this browser already holds.** An unknown or signed-out number is refused, with a sign-in prompt, and never falls back silently to another account.

### 4. Knowing who you are in each tab

- **The desktop's top bar** shows the tab's account: the person's name, the organisation, and a colour per organisation.
- **The switcher** lists the other signed-in accounts. Choosing one opens it in a new tab, and from there you can add an account or sign out.
- **App windows** show the same colour stripe, so a tab working as the steward can't be mistaken for one working as a city officer.
- **Phones** get the same switcher (ADR-0179).

### 5. What follows the account

- **The assistant:** conversations, tasks, notifications and Task Inbox counts are per account. Two tabs as two people never see each other's.
- **Agent runs** (ADR-0182) belong to the account that started them. A paused run resumes when that account's tab checks on it.
- **Browser storage** (`localStorage`) is shared by all tabs, so the script gives apps a per-account key prefix (`AOS.account.key("…")`). Apps that keep per-person state in the browser are checked and moved to it (§ Risks).

## What does not change

- **Authority:** each request acts as one person, in one organisation, with that person's rights (ADR-0151 *acts as* included). Holding two accounts gives neither account anything of the other's.
- **Identity:** sign-in still goes to the organisation's own realm. Passwords and tokens are handled exactly as today.
- **Organisations:** an organisation sees only its own data. Having two organisations' accounts in one browser shares nothing between them.
- **Public pages:** a citizen on an organisation's public site (`/t/<tenant>`) is unaffected.

## Risks

1. **Apps that build their own links or open windows** in ways the script misses would fall back to account 0. *Mitigation:* every installed app is checked in slice M3, with a test that walks each app as account 1 and fails on any request without the header.
2. **Apps that keep per-person state in browser storage** could show one account's saved state in another account's tab, for example Studio's "resume this run" key. *Mitigation:* the M3 check finds them, and they move to `AOS.account.key()`.
3. **Stored sessions are a new thing to protect.** *Mitigation:* tokens are encrypted at rest, the key file is root-owned, the store is on a volume only the app-host mounts, and nothing is logged.
4. **Five accounts in one browser on a shared computer.** *Mitigation:* the switcher makes it obvious who is signed in, "sign out of all" is one click, and the 12-hour expiry still applies.

## Build

| Slice | Work | Est. (days) |
|---|---|---|
| M1 | Sessions that survive restarts: the store, encryption, load at start, delete on sign-out, expiry. **Test:** restart the app-host and stay signed in. | 1 |
| M2 | Several accounts: the cookie's account list, "Add another account", per-account and sign-out-all; `/u/<n>/` and `X-Airawat-Account` binding; `/shared/account.js`, added to every page; unknown accounts refused. | 1½ |
| M3 | The desktop switcher, the identity chip and colour, the app-window stripe, the phone layout; **every installed app checked** as account 1 (links, frames, windows, browser storage), with fixes in the script or the app. | 1–1½ |

## Acceptance tests

1. **Two organisations, two tabs.** devrick (airawatdeveloper) and `airawatstandards-admin` (airawatstandards) are signed in to the same browser. In one tab devrick publishes a component; in the other the domain owner approves a record type. Each tab's Task Inbox shows only its own person's tasks.
2. **No mixing.** A request from account 1's tab never runs as account 0. An address with an account this browser doesn't hold asks to sign in and shows no other account's data.
3. **Restarts keep you signed in.** Restarting the app-host leaves every account signed in. An agent run keeps going, or resumes without asking to sign in.
4. **Signing out is clear.** Signing out one account leaves the others signed in, and "Sign out of all" signs out all of them.
5. **Every app works as account 1.** The M3 walk-through passes for every installed app, on desktop and phone.

## Owner decisions (2026-12-16)

Accepted as written, and the build starts with M1. Open questions with a proposed answer take it:
1. **At most 5 accounts per browser.**
2. **The development vs live warning stays open** (no proposed answer). It will be decided in M3.
3. **A bookmark without `/u/<n>/` always opens as account 0.**

## Open questions (as proposed)

1. **Maximum accounts:** 5 (proposed), or more for testers?
2. **Development organisations:** should a tab show a stronger warning when one account is in a development organisation and another in a live one?
3. **Remember the last account per app:** should opening an app from a bookmark without `/u/<n>/` open it as the account last used for that app (proposed: no; it always opens as account 0)?

## Alternatives considered

- **Separate browser profiles or private windows.** These work today and need no build, but are clumsy, and they don't solve sign-outs on restart. Kept as the recommendation until M2 ships.
- **One subdomain per organisation** (`jalandhar.airawat.…`). The browser then keeps each organisation's cookies and storage fully separate. But it needs wildcard DNS and certificates on every deployment, changes every link and embedded app address, and still allows only one person per organisation per browser. Rejected for now; it could be added later for organisations with their own domains.
- **Switching the one session to another account.** It's simple, but every tab switches together, which is the confusion this ADR removes. Rejected.
