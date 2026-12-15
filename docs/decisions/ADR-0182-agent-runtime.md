# ADR-0182 — The Agent Runtime: one governed harness for every AI agent on AirawatOS

**Status:** Accepted (owner, 2026-12-15: "accept ADR-0182, merge #68 and start R1"). Asked for 2026-12-15: "suggest an AI agent harness that we should incorporate into AirawatOS, that can be used by all components".
**Date:** 2026-12-15
**Related:**
- ADR-0081: agent session receipts (`platform.agent_session`).
- ADR-0109: service specifications.
- ADR-0151: organisation roles and *acts as*.
- ADR-0155: the website assistant.
- ADR-0163: each organisation keeps its own copies.
- ADR-0164: specifications and pipelines.
- ADR-0180: the voice and proactive assistant, and the model chosen per task in Settings → AI Models.
- ADR-0181: the solution development chain. Its specs, build and test agents are the first users.

## The problem

AirawatOS has no shared way to run an AI agent. Each component calls the model gateway's `/complete` itself:
- **The assistant's agent loop** is inside the app-host (`_agent_loop`):
  - it runs up to 10 steps;
  - tools are named in a `<<TOOL>>` line in the model's text;
  - read tools run, write tools come back as proposals;
  - each turn writes a `platform.agent_session` receipt.
- **Nine components call the model directly** (counted in the monorepo on 2026-12-15), each with its own prompt, JSON repair, token budget and timeout:
  - engines: authoring-engine (the Solution Expert, Service Expert and the ADR-0181 requirements and specs agents), knowledge-engine, rule-extract, doc-chunk-version, news-classify and news-geocode;
  - skills: flood-advisory, proposal-advisory and welfare-recommendation-advisory.

Each component meets the same problems separately. Measured on staging on 15 December 2026, after airawatdeveloper switched its chat model to kimi-k3, a reasoning model that writes about 75 tokens a second (PQ-485…487):

| What happened | Why |
|---|---|
| The requirements agent's answer came back **empty** | Its 1,800-token budget was spent on reasoning (finish = length, 3,000 reasoning tokens) |
| A specification section failed with **HTTP 502 after 60 s** | The gateway's timeout for OpenAI-compatible providers was 60 s. p195 raised it to 170 s |
| After that, the same call ran **145 s, used 13,200 tokens reasoning, and answered nothing** | The step was too big ("design all the workflows"). Nothing broke it into smaller steps |
| The assistant returned **HTTP 504** (earlier the same day) | Its loop waits for each model call while the request stays open |
| Background runs (`platform.background_run`) **stop on an app-host restart** | They run in an app-host thread; a restart also signs everyone out |
| Many copies of "find the JSON in the answer" | Each component repairs model output in its own way |

Within ADR-0181, the specs, build and test agents each need 10–30 model calls per run, with checks between them. They can't be written as one blocking call. Building that separately in each component would repeat every problem in this table.

## Decision

AirawatOS gets **one Agent Runtime**: a platform service, plus a small client in the SDK, that runs every AI agent. A component **declares** its agents. The runtime runs them:
- with the signed-in person's rights;
- with governed tools;
- on the organisation's chosen models;
- with checked answers;
- with durable, resumable runs;
- within limits;
- with a record of every step.

### 1. Agents are declared, not hand-coded

A component lists its agents in `meta.yaml`:

```yaml
agents:
  spec-architect:
    instructions: agents/spec-architect.md      # the system prompt, kept as a file
    model_task: chat                            # resolved per organisation (Settings → AI Models)
    mode: plan                                  # chat | task | plan
    tools: [registry.read, catalogue.schemas, catalogue.roles, catalogue.components]
    output: studio.spec#/properties/workflows/items   # a record type (or a JSON schema) the answer must match
    check: run.py:spec_check                    # optional code check after each step (e.g. requirement links)
    limits: {steps: 40, tokens: 400000, minutes: 20}
```

- The component supplies the instructions, tools, output shape and checks. The runtime supplies the loop.
- Declared agents are certified with the component, like its verbs. A new or changed agent is a new component version (ADR-0163).

### 2. Three ways to run an agent

| Mode | For | Behaviour |
|---|---|---|
| **chat** | the assistant, the requirements agent, Service Studio's expert | Interactive and short. The answer is streamed to the screen as it comes. A step limit applies. |
| **task** | the build and test agents, scheduled and proactive agents (ADR-0180) | A background run with progress. You can close the window, and it survives an app-host restart. |
| **plan** | the specs agent, and anything producing many items | Three stages: (1) a planning call lists the items; (2) each item gets its own short call, with only its own context; (3) code checks the whole result, and only failing items are re-run. |

The **plan** mode is the direct fix for the 145-second, no-answer specification call.

### 3. The runtime manages context

- **Records are the memory, not transcripts.** Each step's context is built from records by id: the requirement items an item serves, the catalogue entries that matter, and earlier results. This generalises ADR-0181's rule that the artifact is the truth.
- **A token budget per model:** the runtime knows each model's context size and reasoning needs, and builds the step to fit.
- **Long conversations are condensed:** older turns in chat runs are summarised. Facts that matter (decisions, ids) are kept as pinned notes.
- **No secrets and no other organisations' data enter the context.** Personal data follows the record type's sensitivity. Fields marked personal are left out unless the agent declares it needs them and the person may see them.

### 4. Tools are governed and act as the person

- **Tools are governed verbs and registry reads.** They are limited to the component's declared `reads` and `writes`, and they always run with the signed-in person's own rights (ADR-0151 *acts as* included). An agent can never do what the person couldn't.
- **Reads run directly. Writes become proposals:**
  - in chat mode, the person confirms on screen (as the assistant does today);
  - in task and plan mode, the run pauses and the proposal becomes a **Task Inbox task** (§7).
  - Agents never approve, publish or install by themselves (ADR-0181).
- **Tool results are marked as data, never instructions.** This protects against text inside a record or document steering the agent.
- **Tool calling:** providers that support tool calling natively use it. For models that don't (e.g. gemma), the runtime falls back to the text line, so components never see the difference.

### 5. Answers are checked, then repaired

- Every step's answer is checked against its declared `output` shape, then against the component's `check`, if it has one.
- On failure, the exact error goes back to the model for up to **two** corrected attempts. The step is then marked failed with the reason; nothing is guessed.
- One shared routine extracts JSON from model output, replacing the per-component copies.

### 6. Models go through the gateway only

- **The model** comes from the organisation's choice per task in Settings → AI Models (ADR-0180). The open question in ADR-0181 about which model runs each agent is answered here, per agent's `model_task`.
- **Per-model settings:** a reasoning budget added on top of the answer budget (the gateway already supports this per model), the model's own timeout, and whether thinking is on.
- **A fallback model per task** is optional. When the first model times out or fails twice, the step is retried on the fallback, and the record says so.

### 7. Durable runs that pause and resume

- **Each run is a record** (`platform.agent_run`). It holds the agent, component and version; who started it; the mode; its status (queued, running, waiting, done, failed, cancelled); progress (e.g. "6 of 14 items"); the result (the id of the record it produced); and its usage.
- **Each step is saved as it finishes** (`platform.agent_step`). A restart resumes from the last finished step. Failed steps are retried with back-off, and runs can be cancelled.
- **Runs execute in the Agent Runtime service, not in app-host threads.** An app-host restart no longer stops them. (`platform.background_run` can later move onto the same worker.)
- **Waiting for a person:** when an agent needs a question answered or a write approved, the run is set to **waiting** and a Task Inbox task goes out (the platform's own mechanism, never a side channel). The answer resumes the run. ADR-0181's `studio.question` becomes one use of this generic pause.

### 8. Limits and metering

- **Per run:** steps, tokens and minutes, as declared, with platform maximums.
- **Per organisation:** a daily token cap, set by its administrator.
- When a limit is reached, the run stops with a plain message. Usage goes into the existing metering.

### 9. Visible and testable

- **Every model call is recorded:** model, tokens (reasoning and answer), time, how it finished and the check result. This covers the step's structured result only, never hidden reasoning text.
- **Run view:** Studio and Agent Studio show a run's steps, so a developer can see why an agent did what it did. The existing `platform.agent_session` receipt (ADR-0081) stays the person-facing record, now written by the runtime for every agent.
- **Example cases:** each agent may ship a set of example inputs with expected properties. The runtime replays them whenever the agent, its instructions or the organisation's model changes, and reports the differences. Property Tax's reference requirements and specification (ADR-0181) are the specs agent's first cases.

### 10. The SDK client

Components use a small client (`aos.agents`):
- `start(agent, input)` → a run id;
- `status(run)` and `result(run)`;
- `stream(run)` for chat;
- `answer(run, task)`, used by the Task Inbox.

Apps call the same functions through `/bridge/agents/*`. A component never calls `/complete` directly for agent work.

## Build it, not adopt a framework

| Option | Strengths | Why not as the base |
|---|---|---|
| **LangGraph** | Durable step graphs, checkpoints | It brings its own state and storage model, which duplicates our records. It adds a large dependency to a platform whose components use the Python standard library. |
| **Pydantic AI** | Typed answers with repair attempts; works with any model | The best pattern to copy for §5. Could be adopted as a library inside the runtime later if our version falls short. |
| **OpenAI Agents SDK, Claude Agent SDK** | Well-built loops and tool use | Each is built mainly around its own vendor's models. Here each organisation picks its own model, mostly hosted open models. |

*(The assessment above is from the team's knowledge of these frameworks, not from a fresh evaluation of their current releases.)*

The hard parts are AirawatOS-specific, and no framework provides them:
- acting as the person;
- governed verbs and record types;
- approvals through the Task Inbox;
- receipts;
- each organisation's own model choice;
- certification.

A framework would sit under these and still leave them to us. So the runtime is **built in-house and kept small** (estimated 1,500–2,500 lines, standard library), borrowing the proven patterns.

## What already exists and is reused

- **The model gateway:** task routing, per-model reasoning budget, the thinking switch, provider keys in Vault, and the p195 timeouts.
- **Governed verbs and registry reads, and the on-behalf-of token path.** These become the tools.
- **Lifecycle engine, Task Inbox and routing.** Pauses and approvals use these.
- **`platform.agent_session` receipts** (ADR-0081).
- **The assistant's loop.** Its read/write split, proposals and "stop narrating" handling move into the runtime as its chat mode.
- **ADR-0181's agents.** The requirements agent moves as it is (chat mode); the specs agent becomes the first plan-mode agent.

## What does not change

- **Authority:** agents act only within the signed-in person's rights and the component's declared reads and writes. Writes are proposals until a person confirms or approves.
- **Governance:** record types are still approved by their domain owners, components and their declared agents are still certified, and organisations still install and upgrade their own copies.
- **Models:** each organisation still chooses its own models. The runtime never calls a provider except through the gateway.

## Build

| Slice | Work | Est. (days) |
|---|---|---|
| R1 | **The core.** Agent declarations in `meta.yaml`; the `agent-runtime` service with its worker; `platform.agent_run` and `platform.agent_step`; task and plan modes; check-and-repair; gateway models with reasoning budgets and fallback; a record for each call; the SDK client and `/bridge/agents/*`. **First user: the ADR-0181 specs agent** (C3 continues on R1). | 4–5 |
| R2 | **Chat mode.** Streamed answers, condensing, native tool calls with the text-line fallback; **the assistant's loop moves onto the runtime** (ending its 504s); the requirements agent moves too. | 3 |
| R3 | **Pause and resume.** Questions and write approvals as Task Inbox tasks; the answer resumes the run; `studio.question` uses it. | 2–3 |
| R4 | **Inspection and checks.** Run view in Studio and Agent Studio; example-case replays; per-organisation daily caps; usage in metering. | 3–4 |

Other components move onto the runtime as each one is next changed, not in one go.

## Acceptance tests

1. **A large plan completes.** On kimi-k3, the specs agent produces Property Tax's specification from its approved requirements as a plan-mode run. Every model call stays under the gateway's timeout. The window can be closed and reopened, and the result links every item to a requirement.
2. **Runs survive restarts.** Restarting the app-host, or the runtime itself, during a run resumes it from the last finished step, with no step run twice.
3. **The agent can't exceed the person.** An agent run by a person without write rights on a record type cannot write it, even if the model asks to. A write by a person with rights appears as a proposal, not a write.
4. **Bad answers are repaired or reported.** An answer missing a required field is repaired within two attempts or reported with the reason. It is never saved half-formed.
5. **It pauses for a person.** An agent that needs an answer puts a task in the right person's Task Inbox. Answering it resumes the run, and the answer appears in the result's history.
6. **Changing the model is visible.** Switching an organisation's chat model replays the agent's example cases and shows what changed.
7. **Limits hold.** A run that reaches its token or step limit stops with a plain message, and its usage is recorded.

## Owner decisions (2026-12-15)

Accepted as written. Where an open question below had a proposed answer, it is taken:
1. **The runtime is its own service**, so runs outlive app-host restarts.
2. **Daily caps:** no proposed default. This stays open until R4.
3. **Example cases replay automatically** whenever an organisation's model changes.
4. **Reasoning text is never stored**, only structured results and usage.

## Open questions (as proposed)

1. **Where the runtime runs:** its own service (proposed, so runs outlive app-host restarts), or inside the scheduler, which already runs components.
2. **Daily caps:** default per organisation, or none until an administrator sets one.
3. **Example-case replays:** automatic on every model change (proposed), or only when a developer asks. Replays cost model usage.
4. **Reasoning text:** never stored (proposed: only structured results and usage), or stored for developers in development organisations only.

## Alternatives considered

- **Each component keeps calling the model itself.** This is what produced the table in "The problem". Rejected.
- **Adopt an agent framework as the base.** See "Build it, not adopt a framework". Rejected as the base; kept as a source of patterns.
- **Put the harness inside the app-host.** It's simpler at first, but runs would still stop on every app-host restart, and the app-host is already the largest single program. Rejected.
