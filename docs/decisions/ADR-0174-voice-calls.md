# ADR-0174 — Voice calls in Chat: browser-to-browser audio, a relay for blocked networks, no recording

**Status:** Proposed (2026-12-11).
**Date:** 2026-12-11
**Related:** ADR-0173 (notifications — missed calls, the desktop bell), ADR-0171 (mobile clients — push for ringing
when the app is closed, its stage M5), the Chat work of 2026-12-11 (PQ-340…PQ-347: people, unread, pictures, message
times; "typing…" presence planned), the staging firewall note (starting `iptables.service` by hand wipes Docker's
chains on the staging host — any port change goes through the AWS security group and Docker, never a hand-started
firewall).

## The problem

People in an organisation can now message each other in Chat, but they cannot talk. A call today means leaving the
platform for a phone or another app — losing the context of the conversation, and with no record that a call
happened. Owner request (2026-12-11): voice calls from Chat.

## Decision

### 1. One-to-one calls first, browser to browser (WebRTC)

- A 📞 button in a one-to-one conversation calls the other person. Audio goes **directly between the two browsers**
  where the networks allow it, encrypted end to end by the browsers (DTLS-SRTP — always on; the platform never sees
  or hears the audio).
- Works in desktop and mobile browsers; the browser asks for the microphone the first time.
- **Group calls (three or more) are a later stage** (§6) — they need a media server.

### 2. Ringing and call set-up through a short-lived signal

- Setting up a call (offer, answer, network candidates, ring / accept / decline / hang up) goes through a small
  **in-memory signal** on the app-host — the same mechanism planned for "typing…" in Chat:
  `POST /bridge/signal {topic: <conversation id>, kind, data}` and a stream the desktop listens on.
- **Only the conversation's members** can send or receive signals on it (checked against the conversation's members
  on every signal). Signals are **never stored**; they expire after a minute.
- **Incoming call:** wherever the person is on the desktop, a pop-up "📞 Yash is calling — Accept / Decline" with a
  ring; the call opens in a small call bar that stays while they use other apps. On a phone with the app closed, the
  ring arrives as a push notification once ADR-0171 M5 is live (until then: a missed call).
- Delivery uses a server-sent event stream from the desktop (one connection per signed-in desktop), falling back to a
  2-second check if the stream is blocked.

### 3. A relay for networks that block direct connections (STUN + TURN)

- Most calls connect directly. Behind some office networks and mobile carriers (roughly 10–20% of calls) they cannot,
  and need a **relay (TURN)** that passes the still-encrypted audio through.
- **coturn**, open source, as one more container on the staging host, with:
  - **short-lived credentials** issued per call by the app-host (valid 10 minutes, derived from a shared secret kept
    in Vault) — the relay cannot be used without a signed-in member placing a call;
  - **ports opened:** UDP and TCP **3478** (also STUN), and a relay range **UDP 49160–49200** — in the **AWS security
    group** and Docker's port mapping, never by hand-starting the host firewall (see Related);
  - the relay sees only encrypted packets; it is limited in bandwidth per call and logs no content.
- STUN (finding one's public address) is served by the same coturn — no third-party STUN servers.

### 4. A call log, no recording

- **No recording**, by anyone, by default. (Recording would need consent from everyone on the call and a separate
  decision.)
- Each call leaves one **`chat.call`** record in the conversation — `{channel_ref, caller, callee, started_at,
  answered_at?, ended_at?, outcome: answered | missed | declined | failed, duration_s?}` — shown in the conversation
  ("📞 Call · 4 min" / "Missed call") and visible only to its members, like the messages.
- A **missed call** raises an information notification for the person called (ADR-0173 — grouped per conversation).

### 5. Who can call whom

- People **in the same organisation**, from a conversation they are both members of.
- Across organisations: only between organisations that share a network, once cross-organisation chat is decided
  (separate ADR) — not in this stage.

### 6. Later stages

- **Group calls** through a media server (SFU) — LiveKit or Jitsi, self-hosted — a separate decision on hosting and
  capacity.
- Video (the same WebRTC path with a camera track), screen sharing.
- Ringing on closed phones via push (ADR-0171 M5).

## What does not change

- Chat stays the place conversations live; a call belongs to a conversation.
- No audio passes through or is stored by the platform; only the call log record is kept.

## Build

| Stage | What | Where | Days |
|---|---|---|---|
| V1 | `/bridge/signal` (members-only, in memory, expiring) + desktop signal stream with polling fallback; Chat "typing…" on it | staging | 1–2 |
| V2 | coturn container; per-call credentials from the app-host (secret in Vault); ports in the AWS security group + Docker | staging | 1 |
| V3 | Calls in Chat: 📞 button, incoming-call pop-up on the desktop, call bar, mute / hang up; `chat.call` 0.1.0 log + missed-call notification | staging | 2–3 |
| V4 | Group calls (SFU) — separate decision | later | — |

## Acceptance tests (each must fail safely)

- A person who is not a member of a conversation cannot send or receive its signals, nor get relay credentials for it.
- Relay credentials expire after 10 minutes and work only for the relay; the relay refuses unauthenticated use.
- A call connects directly where possible and through the relay when direct connection is blocked (tested with
  direct connection disabled).
- No audio is stored anywhere; the call log has no content; a missed call reaches the person's bell.
- Closing the tab or losing the network ends the call cleanly on both sides and logs it.

## Open questions for the owner

1. **Open the ports on staging** (UDP+TCP 3478, UDP 49160–49200) for the relay? (Without them, calls work only where
   both people's networks allow a direct connection.)
2. **Call log retention:** keep `chat.call` records as long as the conversation (proposed), or expire them?
3. **Group calls:** later stage with a self-hosted SFU — agree to defer?

## Alternatives considered

- **Embed a third-party calling service** (e.g. a hosted Jitsi or a commercial API). Rejected for now: audio and call
  metadata would leave the platform, and sign-in/membership would be duplicated.
- **Route all audio through a media server from the start.** Deferred: more infrastructure for one-to-one calls,
  which direct connection plus a relay handle well.
- **Use the 15–20 s notification check for ringing.** Rejected: a call must ring within a second or two — hence the
  signal stream.
