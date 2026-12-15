# ADR-0180 — Voice and a proactive personal assistant

**Status:** Accepted (owner, 2026-12-15: "accept"; decisions below). Build: V1 first.
**Date:** 2026-12-15
**Related:**
- ADR-0179: mobile-ready apps (the assistant must work on a phone).
- ADR-0151: organisation roles and *acts as* (what the assistant may know and do).
- ADR-0172: data exchange (what crosses organisations).
- p154: the assistant panel on the desktop.
- p159 / N1: notifications, the bell and the attention feed.
- p145 / p161: assistant tools declared by apps (`agent_tools`).
- The Bodhan AI provider (`ds:airawatdeveloper:provider/bodhan`), `/bridge/transcribe` and the shared `voice.js`.

## The problem

The personal assistant only answers when typed to, and knows nothing about what the person is doing.

The people the platform is for are often on the move or on a phone: inspectors, superintendents, commissioners. Many of them think and work in Hindi or Punjabi. They should be able to **talk** to the assistant, and the assistant should **notice** when something needs them. Examples:
- a notice waiting to be issued;
- a ward falling behind target;
- a task due today;
- a report another agent has finished.

It should do this the way a good personal assistant does: it knows the person's role and goals, asks how they want to be helped, and stays quiet when not wanted.

## What already exists (2026-12-15)

- **Dictation:** `/shared/voice.js` adds a 🎤 to any marked field. It records in the frame as 16 kHz mono WAV, uploads, and sends it to `/bridge/transcribe`. The model gateway sends it to **Bodhan AI** `indic-transcribe` (OpenAI-compatible `/audio/transcriptions`), using the organisation's own key from the secret store.
  - There is a language picker: Auto, English, हिन्दी, ਪੰਜਾਬੀ and 10 more.
  - The mic appears only where `/bridge/voice-status` says the organisation has a key.
  - It is used today in Chat, Docs, Mail, Sheets, Slides and City Scan.
- **The assistant:** an installed app (`personal-assistant`) embedded as a panel in the desktop (p154).
  - It calls `/bridge/agent` with the person's own session, so it reads and acts **as the person**, with their roles and grants and nothing more.
  - Its tools are the `agent_tools` that installed apps declare (p161), plus built-ins such as Org Setup's (p145, administrators only).
- **Attention:** `/bridge/attention` and the bell (p159) already gather what needs the person: Task Inbox tasks, network decisions, notifications.
- **Who the person is:** effective roles (grants plus *acts as*), units and postings, and installed apps are all known to the host.

So voice is not new, and neither is acting as the person. What's new is:
- voice **to the assistant** (not just into a field);
- the assistant knowing **what's on screen**;
- the assistant knowing **the person's goals**;
- the assistant **speaking up** within limits the person sets.

## Decision

### 1. Push to talk, in English, Hindi and Punjabi (owner: Bodhan AI; en / hi / pa; push to talk)

- **One microphone button,** in the desktop's top bar and in the assistant panel, plus a keyboard shortcut.
  - **Press and hold** to talk; release to send. On a phone, tap to start and tap again to stop.
  - **No wake word.** The browser never listens in the background.
- **The desktop holds the microphone, not the apps.** Speech goes through the existing `voice.js` → `/bridge/transcribe` → model gateway → Bodhan path. The transcript goes to the assistant as the person's message, and the person sees it before it's sent.
- **Language:**
  - English, हिन्दी and ਪੰਜਾਬੀ first: the person picks once, and it's remembered.
  - Auto-detect stays available, but isn't the default, because Bodhan's own guidance is to name the language.
  - The assistant answers in the language it was spoken to.
- **Reading answers aloud** is optional, and off by default:
  - **First version:** the browser's own speech (`speechSynthesis`). It runs on the device and sends nothing anywhere.
  - **Later:** an Indian-language voice through the model gateway, chosen like any other provider (open question 1).
- **The 30-second limit:** Bodhan takes at most 30 seconds of audio per request. Longer speech is split on pauses, and the parts are joined in order.
- **Availability:** each organisation sets its own Bodhan key (Settings → Components → Bodhan AI), as today. With no key, there's no mic and the assistant still works by typing.
- **The voice model is switchable in Settings → AI Models,** like the assistant's model (owner, 2026-12-15).
  - **Today:** the model gateway already routes speech by task (`transcribe`) to whichever provider record offers it, so a swap needs no code. But Settings → AI Models lists only *Assistant and writing help* (`chat`) and *Code and schema authoring* (`code`).
  - **V1 adds rows:** *Voice (speech to text)* (`transcribe`), and later *Read aloud* (`speak`). An administrator picks the provider and model per organisation, from the providers installed and keyed there (Bodhan by default).

### 2. The assistant knows what's on screen — and nothing it shouldn't

Each app tells the desktop what the person is looking at, through one message:

```
parent.postMessage({type: "aos:context", app, screen, records: [ids], selection: "…short text…"}, origin)
```

- **Mostly automatic:** a helper in the shared `aos-app.js` (ADR-0179 R1) sends it on navigation.
- **Apps opt in** to anything richer, such as the selected record.
- **The desktop keeps only the latest context for the current session.** It is not logged or stored.
- **The assistant reads records only through the person's own access.** Being "on screen" gives it no extra rights.
- **Explicitly not done:**
  - recording keystrokes;
  - taking screenshots;
  - reading other apps' frames;
  - keeping an activity history;
  - reporting anything about the person to anyone else (their manager, the organisation).
- **The assistant works for the person.** Their manager can't see what it noticed, suggested or was told.

### 3. Activity levels 0–5 (owner: default 2)

| Level | The assistant… |
|---|---|
| 0 | Off. Answers only when spoken or typed to. No context. |
| 1 | Answers when asked, and knows the current screen. |
| **2 (default)** | Plus one short daily summary when the person signs in (due and overdue tasks, things waiting on them). |
| 3 | Plus suggestions about the screen they're on ("this notice is ready to issue: open it?"), shown in the panel, never as pop-ups. |
| 4 | Plus timely nudges through the bell: deadlines, things blocked on them, an unusual change in a record they're responsible for. |
| 5 | Plus **offering** to do routine steps ("shall I assign these 5 to Gurpreet?"). Every action waits for an explicit **yes**, then runs as the person, through the app's declared tools. |

- **Level 5 is still the person acting.** The assistant never acts without an explicit yes at any level.
- **The person changes the level any time:** from the assistant panel, or by saying it ("be quieter" or "level 1").
- **Organisation defaults:** an organisation may set a default level per role (e.g. 3 for Superintendents), but never above 4. The person may always lower their own level.
- **Per-session pause:** a **Quiet now** switch stops suggestions until the next sign-in.

### 4. Goals, and "how can I help?"

- **First use asks a few questions:**
  - what the person is responsible for;
  - what they'd like help with;
  - which language they prefer;
  - what level they want, explaining 0–5.
- **Suggested goals from the role:** e.g. for a Superintendent, "keep my wards above the coverage target" and "clear verifications within 3 days". The person accepts, edits or removes them.
- **Goals rank suggestions.** Each suggestion shows **Useful** and **Not now**, plus **Less like this**. Repeated "less like this" mutes that kind of suggestion for the person.
- **All of this lives in one record per person, `assistant.profile`** (a new record type, platform domain, owned by the person):
  - level, language and read-aloud;
  - goals;
  - muted suggestion kinds;
  - the first-use answers.
- **The person can see, change and delete everything in it,** from **My account → Assistant**. Deleting it starts afresh.

### 5. When it speaks up — events, not watching

Suggestions come from events the platform already has, checked against the person's level, goals and mutes:
- **Attention:** new and overdue Task Inbox tasks, network requests, notifications.
- **Records the person is responsible for** (by role, unit or assignment): changes, such as coverage falling below target or an mSeva demand turning overdue.
- **Other agents' outputs:** a report or recommendation addressed to the person or their role.
- **Screen context** (level ≥ 3): what's actionable on the open record. "Actionable" means an app tool the person may call, or a workflow step they may take.

How the suggestions are made and limited:
- **Two stages.** First, rules pick the few events that matter, with no model call. Then one model call phrases them, or decides the matter is too minor.
- **Never on a timer:** the assistant isn't run on a schedule to look around.
- **Limits per person:**
  - a daily budget of model calls (organisation-set, default 30);
  - at most one bell nudge per hour;
  - nothing between 20:00 and 08:00 local time.
- **Every suggestion carries "why am I seeing this?"**: the event and the goal behind it.

### 6. Other agents

- **The assistant can see agents its person may use:** agents installed in the organisation that declare their audience roles.
- **It can hand work to an agent** ("ask the coverage agent for a ward report"), through that agent's declared interface, as the person.
- **It never talks to another person's assistant.** Anything crossing people goes through the normal channels: a task, a message, a request.

## What does not change

- **Access is the person's own:** the assistant never gains rights beyond the signed-in person.
- **App isolation:** apps keep their content policies, and never get the microphone or each other's context.
- **Speech-to-text keys and limits** stay with each organisation's Bodhan provider and the gateway's metering.
- **The person can type everything they can say.**

## Build

| Slice | Work | Est. (days) |
|---|---|---|
| V1 | Push to talk in the desktop and assistant panel (reuse `voice.js` → Bodhan); en/hi/pa picker; answer in the spoken language; 30-second splitting; read-aloud with browser speech (off by default); phone layout; Settings → AI Models gains *Voice (speech to text)* (task `transcribe`) | 3.5 |
| V2 | `assistant.profile` record type (domain owner: platform); My account → Assistant (level, language, read-aloud, goals, delete); levels 0–2 incl. the daily summary | 3 |
| V3 | `aos:context` from apps via `aos-app.js` (after ADR-0179 R1) + desktop context; the assistant uses it at level ≥ 1 | 2 |
| V4 | Suggestion engine: event rules → one model call → panel suggestions (level 3) and bell nudges (level 4); budgets, quiet hours, "why", Useful / Not now / Less like this | 4–5 |
| V5 | First-use conversation and role-based goal suggestions; organisation default level per role (≤ 4) | 2 |
| V6 | Level 5: offered actions through app tools and workflow steps, each with an explicit yes; hand-off to other agents | 3–4 |

**First pilot:** the Punjab property-tax roles (Inspector, Superintendent, Commissioner), with Bodhan keys set for Jalandhar, Amritsar, Ludhiana and Punjab UD.

## Acceptance tests

1. **Voice:** a Superintendent presses the mic, asks in Punjabi "ਅੱਜ ਮੇਰੇ ਕੰਮ ਕਿਹੜੇ ਹਨ?" ("what are my tasks today?"), and gets the answer in Punjabi, listing their real tasks.
2. **No voice without a key:** with no Bodhan key, no mic appears anywhere, and typing still works.
3. **Level 2:** shows the daily summary once per sign-in, and nothing else unprompted.
4. **Level 3:** on an issuable notice, the panel suggests issuing it. At level 2 it doesn't.
5. **Never acts without a yes:** at level 5, "assign these to Gurpreet" assigns only after the person says yes, and the assignment is recorded as made by the person.
6. **No surveillance:** a manager has no way to see another person's suggestions, context or profile. No activity history exists.
7. **Limits hold:** the budget and quiet hours stop suggestions. "Why am I seeing this?" names the event and goal.
8. **Deletion:** deleting the profile resets level, goals and mutes.

## Owner decisions (2026-12-15)

1. **Speech-to-text:** Bodhan AI (the existing provider component).
2. **Languages first:** English, Hindi, Punjabi.
3. **Default level:** 2.
4. **Push to talk only;** no wake word.
5. **The voice model is chosen in Settings → AI Models,** per organisation, like the assistant's model (§1; built in V1).

## Open questions

1. **A spoken voice for Hindi and Punjabi:** after the browser's own voices, Bodhan (if it offers text-to-speech), or another Indian provider through the gateway?
2. **Audio retention:** the uploaded clip is deleted right after transcription. Confirm nothing is kept for model improvement, and that Bodhan's terms allow this.
3. **Running Bodhan's open models ourselves,** for organisations that can't send audio out.
4. **Organisation default levels per role:** who sets them (organisation admin, in Org Setup), and the ceiling (4 proposed).

## Alternatives considered

- **Browser speech recognition** (Chrome's Web Speech API): free, but audio goes to Google, and Punjabi quality is uneven. Rejected for official work.
- **Always listening, with a wake word:** not possible in the background on phones, drains battery, and makes a microphone that is always on in government offices. Rejected (owner).
- **Watching the screen** (screenshots or keystrokes) to infer intent: far more than needed, and surveillance in effect. Rejected: apps report context instead.
- **A separate voice app:** duplicates the assistant. Voice is a way into the one assistant.
