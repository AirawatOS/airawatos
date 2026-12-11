# Python SDK reference — `aos`

*The `aos` package is how you write the code inside a component — drivers, engines, skills, adapters and
connectors — and the `aos` command that checks, tests and deploys it.*

You write plain functions. The SDK supplies the one object they work through, **`ctx`**: it reads and writes
governed records, reaches outside hosts through the broker, calls the AI gateway, and opens tasks and decisions.
It also works out from your code which record types the component reads and writes, so you never maintain those
lists by hand.

- New to components? Start with [**Writing components (by kind)**](/developer/build/writing-components/) — a worked
  example of each kind. This page is the reference behind it.
- Working from your own editor? [**Quickstart — the aos CLI**](/developer/build/quickstart/) walks through
  `aos new → check → test → deploy` end to end.
- Building in the browser? Studio uses the same SDK; see the [Studio Quickstart](/developer/get-started/quickstart/).

## Install

```bash
pip install --pre "airawatos-aos>=0.1.0a4"     # early alpha → --pre is required
python -m aos --help                           # or just `aos` if your scripts directory is on PATH
```

Python 3.9 or later. The core uses only the standard library (plus PyYAML for solution files).

## The three shapes of a component

```python
from aos import driver, engine, connector, ctx, egress, Reject
```

| Object | Use it for | Entry point |
|---|---|---|
| **`driver`** | A job that runs on its own — on a schedule, on a trigger or when you press Run: bring data in, send messages out, reason over records (drivers, skills, adapters). | `@driver.main` on one function, and end `run.py` with `if __name__ == "__main__": raise SystemExit(driver.run())` |
| **`engine`** | Logic other components and apps call by **verb** (`compute.score`, `intelligence.assess_effectiveness`, …). Runs inside the platform. | `@engine.verb("name", implements="domain.verb@version")` on each handler, then `HANDLERS = engine.handlers()` |
| **`connector`** | Answers governed queries from a system you don't move data out of — the platform asks, your reader fetches from the source. | `@connector.read("domain.type")` on a reader, then `connector.main()` |

### Drivers

```python
from aos import driver, ctx

@driver.main
def run():
    for i in range(10):
        ctx.write(schema="demo.person_profile", id=f"ds:{ctx.tenant}:demo.person_profile/p{i}", name=f"Person {i}")
    return {"written": 10}

if __name__ == "__main__":
    raise SystemExit(driver.run())     # @driver.main only REGISTERS run(); this line runs it
```

- `@driver.scheduled("0 6 * * *")` registers the function and records a cron schedule in one step.
- The value you return is shown as the run's result (in Studio's Output panel).

### Engines

```python
from aos import engine, ctx, Reject

@engine.verb("score", implements="compute.score@0.1.0")
def score(body):
    rows = ctx.facts("air.quality").where(lambda r: r.get("ward") == body.get("ward")).recent(n=24)
    if not rows:
        raise Reject("no readings for that ward")     # → a clean refusal, not a crash
    return {"mean_pm25": sum(r["pm25"] for r in rows) / len(rows)}

HANDLERS = engine.handlers()           # the platform looks for this name; no __main__ in an engine
```

- A handler receives the request body (a dict) and returns a dict — or raises `Reject("reason")`.
- `engine.verbs()` lists the verbs you registered.

### Connectors

```python
from aos import connector, ctx

@connector.read("water.complaint")
def complaints(q):                      # q: a ConnectorQuery — schema, tenant, where[], sort[], limit, cursor, as_of
    ward = q.get("ward")                # the first `where` value for that field, or None
    rows = ...                          # fetch from the source system
    return connector.page(rows)         # or connector.partial(rows, reason="source capped at 500 rows")

if __name__ == "__main__":
    connector.main()                    # a warm server when the platform runs it pooled; one-shot otherwise
```

`connector.page(rows, cursor=None, completeness=None, observed_at=None, source_ref=None)` builds the governed
answer; `completeness` says whether the source answered the whole query.

## `ctx` — the one object you work through

`ctx` is bound to the current run. It acts **as your component**, inside the organisation it runs in
(`ctx.tenant`), with only the reach its certificate grants.

### Reading records

| Call | Returns |
|---|---|
| `ctx.facts(schema, where=None)` | a **`Query`** over the records of that type in your organisation (plus shared national reference data) |
| `ctx.get(id)` | one record by id, or `None` |

A `Query` behaves like a list (iterate it, `len()`, index it) and chains:

| Method | Does |
|---|---|
| `.where(fn)` | keeps the records for which `fn(record)` is true |
| `.recent(field="observed_at", n=None)` | newest first by that field; the first `n` if given |
| `.first()` | the first record, or `None` |
| `.list()` | a plain list |
| `.by_id()` | a dict `{id: record}` |

### Writing records

| Call | Does |
|---|---|
| `ctx.write(obj)` or `ctx.write(schema=…, id=…, **fields)` | writes one record and returns it. Your organisation is filled in if missing. |
| `ctx.write_many(objs)` | writes many in one round trip — use it for bulk loads |
| `ctx.write(obj, valid_from=…, valid_to=…)` | records an **observation** true over a period of world time (e.g. a reading valid for the hour it was measured), instead of a latest-wins record. `asserted_at=` sets when the system learned it. `write_many(…, valid_from_field="observed_at")` does the same per record. |

Every record needs a `schema` and an `id` of the form `ds:<your organisation>:<schema>/<your key>`; the
platform checks it against the record type's definition.

### Files

| Call | Does |
|---|---|
| `ctx.file.put(bytes_or_text)` | stores it and returns its content id (a sha2-256 digest — the same bytes always get the same id) |
| `ctx.file.get(id)` | returns the bytes (`b""` if there is no such file) |

### Reaching outside hosts

Declare each outside host once, at the top of `run.py`, then call it through the broker:

```python
from aos import egress, ctx

egress("api.example.org", rate_per_min=60, user_agent="AirawatOS/my-driver", secret="EXAMPLE_API_KEY")

r = ctx.fetch("https://api.example.org/v1/readings", inject="EXAMPLE_API_KEY")
if r.ok:
    data = r.json()
```

- `egress(host, rate_per_min=, user_agent=, secret=, provides=, source_ref=)` declares the host; `aos check` turns
  the declarations into the component's egress and secrets lists. The platform still enforces them.
- `ctx.fetch(url, method="GET", body=None, inject=None, headers=None)` returns a **`FetchResult`** with `.status`,
  `.body`, `.headers`, `.ok` and `.json()`. `inject` names the secret the broker adds — your code never sees it.

### AI

| Call | Does |
|---|---|
| `ctx.ai(messages, max_tokens=900)` | asks the platform's model gateway; `messages` is a list of `{"role": …, "content": …}` |
| `ctx.embed(texts, kind="query")` | embeddings for retrieval (in-process engines) |

### Tasks, recommendations and decisions

| Call | Does |
|---|---|
| `ctx.recommend(title, action, evidence, rationale="", confidence=0.7)` | writes a `governance.recommendation` that cites its evidence |
| `ctx.route_to(role, title, ref=None, body="", case=None, actions=None)` | opens a task for everyone holding `role` — it appears in their Task Inbox |
| `ctx.decide(recommendation_ids, authority, outcome="approved", rationale="")` | records a `governance.decision` admitting recommendations |
| `ctx.open_case(workflow, payload)` | opens a case of a governed workflow |

### Other calls

| Call | Does |
|---|---|
| `ctx.call(engine_id, verb, payload)` | calls another engine's verb |
| `ctx.now()` / `aos.now()` | the current time, ISO-8601 UTC |
| `ctx.can(capability)` | whether this runtime offers a capability — check before using the ones below |

**In-process engines only** (a driver gets a clear `Reject` — check with `ctx.can(...)` first):
`ctx.facts_x(schema, tenant)` (another organisation's records, under that organisation's grant to your engine),
`ctx.http(method, url, …)` with `ctx.network_url` / `ctx.kernel_url`, `ctx.embed(…)`, `ctx.ensure_install(id)`,
`ctx.federate(…)` and `ctx.remote_status(…)`.

## Refusing cleanly

Raise **`Reject("reason")`** anywhere in a handler or driver. The caller gets the reason as a refusal — not a
stack trace — and nothing after it runs.

## Testing without the platform

`aos test` runs your component against an in-memory registry: no services, no network.

```python
from aos import Ctx, driver
import run                                    # your run.py registers its function on import

store = driver.run_local(tenant="you-dev")    # runs @driver.main against an in-memory registry: {id: record}
people = [r for r in store.values() if r["schema"] == "demo.person_profile"]
assert len(people) == 10
```

- `Ctx.in_memory(store=None, tenant="you-dev", body=None, fetches=None)` — a full `ctx` over a dict;
  `fetches={url: {"status": 200, "body": "…"}}` (or a function of `url, method, body, inject`) answers
  `ctx.fetch` offline. A fetch with no fixture is refused, so a test never reaches the internet by accident.
- `connector.run_local(query, fetches=…)` serves one query the same way.

## The `aos` command

| Command | Does |
|---|---|
| `aos new <kind> <id> [--verb …] [--implements …]` | scaffolds a component |
| `aos check [dir]` | validates it and derives its reads, writes, egress and secrets from the code |
| `aos meta [dir] --write` | rewrites `meta.yaml`'s derived fields from the code |
| `aos test [dir]` | runs it offline (above) |
| `aos login` / `aos logout` | signs you in to a deployment (browser, or `--device` on a headless machine) |
| `aos config set network=… kernel=… issuer=…` / `aos config list` | which deployment `aos` talks to |
| `aos deploy [dir] --sandbox` / `aos destroy [dir] --sandbox` | installs it in, or removes it from, your development sandbox |
| `aos upload <file>` | puts a large file into the filestore as a `platform.file` |
| `aos publish [dir] --target marketplace` | submits it for the Marketplace |

[Quickstart — the aos CLI](/developer/build/quickstart/) shows each step with real output.
