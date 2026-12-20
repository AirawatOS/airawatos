# PR #91 review: `fix/component-uninstall-lifecycle`

Read-only review. Nothing was pushed, commented on or merged, and no server was contacted. Line numbers refer to the PR branch (`origin/fix/component-uninstall-lifecycle`).

## Verdict: merge after fixes

The direction is right. The kernel now owns uninstall, removes `INSTALLED` and the run token, and the network's field-name 500 is fixed. These close a real hole: an uninstalled component stayed admissible with a live token. But the endpoint is not atomic, the audit is written last and overwritten, and `complete` reports success in cases where the result is not complete. The automation service is never told that subscriptions were disabled, and a known scheduler write-back can turn a disabled schedule back on. None of this needs a redesign. Six fixes (F1 to F6 below) should land before merge. The rest can be follow-ups.

## Test results

| Run | Result |
|---|---|
| `tests/test_component_uninstall.py` (the PR's 7 tests) | 7 passed |
| Full kernel suite `tests/` on the PR branch (kvenv, py3.14) | exit 0: 304 passed, 3 skipped, 0 failed (log: `gate4/a3_pr91_fullsuite.log`) |
| Review probes `gate4/a3_pr91_probes.py` (8 tests, each asserts a **defect**) | 8 passed, so every defect below marked "probe" is reproduced |

The probes ran from `core/kernel/tests/` with `PYTHONPATH=...:tests`, and the worktree has since been removed. Copy the file back into `core/kernel/tests/` to re-run them.

## Findings (by severity)

### F1. High: the audit is written last, so a mid-way failure leaves no audit and a retry records an empty one (probe P1)
- **Where:** `core/kernel/api/app.py:2531-2535` (run token and `INSTALLED` removed), `:2536` / `:2508` (`REG.put` per automation, which can raise), `:2550-2556` (`UNINSTALLED[ikey] = audit`, the last step).
- **Scenario:** `INSTALLED` is deleted and the schedule is disabled. Then the `REG.put` for the subscription raises: strict schema validation fails on a legacy record, or Postgres times out. The request returns 500 and nothing is written to `UNINSTALLED` or the event outbox. The admin retries. Now `rec` is `None` and `prev` is `{}`, so the audit stores `version: null` and `certificate: null`. `disabled_automations` lists only the subscription: the schedule disabled by the first attempt is skipped as already disabled and never recorded. A later reinstall therefore cannot name, let alone re-enable, that schedule. The only trace left is `_require_admin`'s generic "allow" admin-audit row, which has no component, tenant or outcome.
- **Fix:** before any change, write an `UNINSTALLED` record with status `started`, a snapshot of `rec` minus the token, and the actor. Update it per step: record each automation id **before** disabling it. Set the final `complete`/`outcome` at the end. Wrap steps 4 and 5 so an exception is recorded, not raised as a bare 500. On retry, use the `started` snapshot when `rec` is gone.

### F2. High: concurrent install and uninstall can resurrect the revoked token or undo a reinstall (probe P6 emulates the interleaving)
- **Where:** `app.py:2429-2432` (`_install_one`: `INSTALLED.get(ikey)` reuses the existing token, then writes `RUN_TOKENS` and `INSTALLED`) against `app.py:2528-2535` (read `rec`, pop the token, delete). Both are sync FastAPI endpoints on the threadpool, with no lock. `INSTALLED` is a plain KV with no compare-and-set (`services/kv.py:62`).
- **Scenarios:**
  1. Install reads old token T. Uninstall pops T and deletes `INSTALLED`. Install writes `RUN_TOKENS[T]` and `INSTALLED{run_token: T}`. The token the uninstall promised was dead is live again, and any in-flight container that still holds it regains broker access.
  2. Uninstall reads `rec`, then the reinstall completes, then uninstall deletes `INSTALLED[ikey]`. The reinstall returned success, but the component is not installed.
  3. Uninstall's `revoke-for` (`:2539-2547`) runs after the reinstall's `grants/issue` and deletes the fresh grant. `_disable_automations` likewise disables what the reinstall just enabled.
- **Fix:** take a per-`ikey` lock for both install and uninstall: a process lock, plus `pg_advisory_xact_lock(hashtext(ikey))` for safety across replicas. Make the KV delete conditional on the token that was read (`DELETE ... WHERE value->>'run_token' = %s`). Have install refuse to reuse a token that is not present in `RUN_TOKENS` or that appears in a revoked-token list.

### F3. High: disabled subscriptions keep firing, because the automation service is never notified (probe P2)
- **Where:** `app.py:2508` writes with `REG.put` directly, with no `_emit_event`. `core/events/automation.py:127-129` caches `SUBS` (enabled ones only) and reloads only on a `platform.subscription` event (`:202-203`) or at startup.
- **Scenario:** the tenant uninstalls the decision router, and `ds:kmc:subscription/air-recommendation-to-action` is set to `enabled: false` in the registry. The automation process still holds it in `SUBS`. Every new `governance.recommendation` still POSTs `{component: decision-router, tenant: kmc}` to the bound verb until automation restarts or someone edits a subscription. If the verb goes through the scheduler, see F5.
- **Fix:** call `_emit_event(obj)` after each `REG.put` in `_disable_automations` (the `/v1/registry/objects` route already does this at `:197`), or POST automation's reload. Add a test asserting a `platform.event` with `subject_schema == "platform.subscription"` is emitted.

### F4. High: the scheduler's write-back can re-enable a schedule the uninstall disabled
- **Where:** `core/scheduler/scheduler.py:629-641`. `_fire` runs on its own thread and later calls `_put(s)` on the **cached** schedule dict, which still has `enabled: True`. `_put` (`:86-89`) overwrites the whole object.
- **Scenario:** a schedule fires at 10:00 and the run takes 4 minutes (LLM advisory). The admin uninstalls at 10:01, setting `enabled=false` in a new version. At 10:04 the run ends (it fails, since the token is gone) and `_fire` writes back the 10:00 copy with `enabled: true`. The schedule is enabled again, against the documented policy (step 6 says the admin re-enables). It fires each cron tick until reinstall, then runs silently, and the `UNINSTALLED` record wrongly lists it as disabled. This also breaks the "never overwrite records in use" rule.
- **Fix (in the scheduler, part of this lifecycle):** stamp only `last_run`, `last_status` and `next_run` onto the **latest** version: re-read, merge those three fields, write. Or use a separate run-status record. Then add a test with a schedule stamp after uninstall.

### F5. High (existing bug that uninstall now reaches): after uninstall, scheduler runs fall back to **another tenant's** install
- **Where:** `scheduler.py:111-119` (`_installed_for`, the legacy fallback `next(c for c in rows if c.component_id == cid)` over every tenant's installs), then `:393-394` (`_run_token_for(cid, inst["tenant"])`), then `:401` (`TENANT=kmc`).
- **Scenario:** kmc uninstalls component X, which bmc also has installed. A kmc schedule that is still enabled (F4) or a subscription that is still cached (F3) calls `/run {component: X, tenant: kmc}`. `_installed_for` finds no kmc record and returns bmc's. The scheduler fetches **bmc's run token** and runs X with `TENANT=kmc`, kmc's `SUBJECT_REF` and kmc's component config, under bmc's credentials. Before this PR, kmc's own install record survived uninstall, so this path was rarely reached. The PR makes it the normal path.
- **Fix:** remove the cross-tenant fallback, or limit it to records with no tenant at all. A run for (X, kmc) with no kmc install must fail closed.

### F6. Medium-High: `complete` reports success that did not happen
- **Where:** `app.py:2538-2549`, and `marketplace_routes.py:321-324`.
- **Scenarios:**
  - If `NETWORK_URL` is unset (a misconfigured deployment), grants are never revoked, yet `complete: true` (probe P3; the PR's own test asserts this).
  - Automations are not counted in `complete`: a `REG.put` failure becomes a 500, not `complete: false` (F1).
  - The kernel admits roles the network refuses. The kernel `_ADMIN_ROLES` includes `platform.admin` and `network.admin`, and `allow_service=True` adds `platform.service`, `platform.scheduler` and `platform.steward`. The network `_require_admin` (`network/api.py:436-438`) accepts only `platform.tenant-admin` and `platform.steward` from the home issuer. For such a caller, the kernel deletes locally, the network returns 403, and `complete: false` can **never** become true by retrying (probe P4).
  - The network returns `{revoked: []}` with HTTP 200 when it holds no grants; that is fine. But consumer-bound grants (`tenant = owner`, `consumer_tenant = kmc`, `network/api.py:2647-2654`) are not revoked and stay valid for a reinstall.
- **Fix:** `complete` must mean every step succeeded: local steps, automations, and grants actually revoked (or "none existed", confirmed). Fail with 503 or `complete: false` when `NETWORK_URL` is unset outside development. Align the kernel gate with the network gate: drop `allow_service` here, or have the kernel call `revoke-for` with its own service identity on the user's behalf. Decide what happens to consumer-bound grants.

### F7. Medium: credential revocation is process-local, and adjacent credentials survive
- **Where:** `app.py:76` (`RUN_TOKENS` is an in-memory dict), `:2381-2385` (rehydrated from `INSTALLED` at start), `:2532`.
- **Today the kernel runs one uvicorn process** (`core/kernel/deploy/Dockerfile:29`, no `--workers`), so `_run_spec` refuses the token immediately on that process, and a restart cannot resurrect it because `INSTALLED` is gone. Gaps:
  1. Adding workers or replicas silently breaks revocation. Other processes keep T until they restart. Add a startup assertion or a durable revoked-token set.
  2. Bundle members installed by the kernel fan-out (`:2462`) are not uninstalled. Their `INSTALLED` entries and tokens stay live (probe P7). The app-host sends members only when the client body says `kind == "solution"` and supplies `members` itself (`marketplace_routes.py:307-309`), so the member list is client-controlled.
  3. Dev tokens (`dev-...`, `:2212`) for the same component are untouched. Development tenants skip admission (`:1388`), so uninstalling in a dev tenant does not stop dev runs.
  4. Admission still passes for a legacy global `INSTALLED[cid]` key (`:1388`, `or cid in INSTALLED`).
  5. Warm connectors: `launcher.place_warm` (`sdk/launcher.py:459-475`) reuses a running `connector-<name>` container with its old token and the secrets materialised from Vault. Uninstall neither stops it nor stops the connector gateway routing to it.
- **Fix:** member cascade from the kernel's own install record (store `members` in `INSTALLED`). Revoke dev tokens for (cid, tenant). Remove or deprecate the global-key admission path. Ask the runtime-manager to stop the warm container (best effort, reported in `complete`).

### F8. Medium: in-flight runs are not tracked; their results stay without any marker
- **Where:** policy comment `app.py:2474-2475`, and scheduler `_INFLIGHT` (`scheduler.py:383-387`).
- **Scenario:** a run that started before the uninstall keeps executing until the runtime time limit. Its broker calls fail from the next call onward, which is correct and fails closed. Writes it made before the uninstall stay in the registry as `component://...` with nothing marking them as coming from a run that was later uninstalled. The scheduler then stamps `last_status=error` (and F4 applies). If F2 happens, the run regains access. The model gateway and other services that validate run tokens through the kernel are fine with one process.
- **Fix:** acceptable as documented, but return `in_flight` (from the scheduler or runtime-manager) in the response and the audit, so the admin knows a run may still be finishing. Optionally ask the runtime-manager to stop containers labelled with this cid@tenant.

### F9. Medium: the audit model is lossy
- **Where:** `app.py:2550-2556`, `:2557-2558`.
- **Problems:**
  - One KV key per `cid@tenant`, overwritten on every call. An install, uninstall, reinstall, uninstall cycle keeps only the last uninstall, and a no-op retry replaces `by`/`at` with the retrier.
  - Nothing records a failed or refused attempt with component and outcome. `_require_admin` writes only principal, issuer, endpoint and decision.
  - The lifecycle event's `subject` (`ds:<t>:component_lifecycle/uninstall-...`) is never written to the registry, so the event points at nothing (probe P2). Each retry emits another `uninstalled` event.
  - Uninstalling any made-up id writes an audit record and an event (probe P5).
- **Fix:** write an append-only, governed `platform.component_lifecycle` record (via `REG.put`, then `_emit_event`) per attempt, with actor, issuer, tenant, cid, version, certificate, each step's result, outcome and correlation id. Keep the KV only as a "latest" index. Return 404 for a cid that was never installed and has no automations (or record it as `noop`).

### F10. Low-Medium: reinstall gives no way back
- **Where:** policy step 6 (`app.py:2482-2484`). Install `_install_one` (`:2429`) ignores `UNINSTALLED`, and the marketplace default schedule (`marketplace_routes.py:209-213`) skips components already scheduled, so they stay disabled.
- **Scenario:** a reinstall mints a new token and new grants, which is good, but every automation stays disabled. There is no endpoint or UI that reads `UNINSTALLED.disabled_automations`. The stale `UNINSTALLED` record still says "uninstalled" while the component is installed, and the list may be incomplete (F1) or wrong (F4).
- **Fix:** on install, return `previously_disabled_automations` from `UNINSTALLED` so the Marketplace can offer "re-enable", and mark the `UNINSTALLED` entry `superseded_by_install_at`.

### F11. Low: authorisation details
- Tenant isolation holds: the tenant comes from the token (`:2522-2527`), a body `tenant` that differs gets 403, and `_disable_automations` is limited to the `ds:{tenant}:` prefix (`:2501`). A spoofed `component_id` only touches the caller's own tenant.
- `allow_service=True` (`:2518`) lets any home-issued `platform.service` or `platform.scheduler` principal uninstall from the tenant in its token (probe P4). That is wider than needed: the only caller is the app-host, acting with the admin's session token.
- A platform operator cannot uninstall on a tenant's behalf (for example, a compromised component in kmc) except by holding a kmc-tenant token. This may be intended, but it should be stated.
- `_disable_automations` misses automations whose ids are not under `ds:{tenant}:`: `app_host.py:5989` accepts a caller-supplied `id`.
- **Fix:** `allow_service=False`. Filter on `tenant` field OR prefix. Document the operator path, or add an audited one.

### F12. Low: missing-dependency handling
- No check for components that depend on this one: pipelines whose members include it (`scheduler._run_pipeline`), solutions, or subscriptions bound to its verb. Uninstalling a member breaks the dependent's runs at run time, and with F5 they may run with another tenant's token.
- An older kernel without the endpoint returns 404 or 405, and the app-host reports an error with no fallback, so the app-host and kernel images must be deployed together.
- Network down is handled: `complete: false` and retryable (the PR's test). Scheduler down is irrelevant to uninstall. If automation is down during the uninstall, its restart reloads `SUBS`, so F3 does not apply. F3 only bites when automation stays up through the uninstall.
- **Fix:** return `dependents` (a warning, or 409 unless `force`) from pipelines and solutions that list the cid.

## Missing tests (proposed)

1. **Partial failure atomicity:** `REG.put` raises on the 2nd automation. Assert a durable audit exists with `outcome: failed`, the snapshot keeps version and certificate, and after a retry `disabled_automations` lists **both** ids (P1 reversed).
2. **Install/uninstall race:** use a threading barrier with `_install_one`'s store resolve monkeypatched to block. Assert the old token is never valid after uninstall, and that the final state is either "installed with a new token" or "uninstalled", never a mix.
3. **Subscription reload:** after uninstall, a `platform.event` with `subject_schema: platform.subscription` exists for each disabled subscription (P2 reversed).
4. **Scheduler stamp after uninstall** (scheduler tests): `_fire` completing after a disable does not set `enabled` back to true.
5. **Scheduler fail-closed:** `run_component(X, "kmc")` with X installed only for bmc returns an error and never calls `/v1/components/run-token` for bmc.
6. **`complete` truthfulness:** `NETWORK_URL` unset in production mode leads to `complete: false` or 503. A network 403 for a `platform.admin` caller leads to a refusal before local changes (or a consistent outcome).
7. **Network `revoke-for`:** both field names work, neither gives 400, and a wrong-tenant admin gets 403. Consumer-bound grants: assert the decided behaviour. There is no network test in the PR.
8. **App-host route:** kernel returns `complete: false` → 200 with `errors` and `revoked: []`; kernel 500 → 502. Solution members fan out.
9. **Bundle cascade:** uninstalling an Expert removes member installs and tokens (P7 reversed).
10. **Broker refusal end-to-end:** with a token minted by the real `_install_one` (network resolve mocked), a broker `/v1/write` succeeds before uninstall and is refused after. This should go through the HTTP door, not `_run_spec`.
11. **Audit content:** actor, issuer, tenant, component, outcome and timestamp are present. Two uninstall cycles keep two records. The lifecycle event's subject resolves.
12. **Reinstall:** after install, uninstall and install through the endpoints (not by poking the dicts, as `test_reinstall_mints_a_new_token` does), the token is new, grants are issued, the previously disabled automations are reported, and `UNINSTALLED` is marked superseded.
13. **Dev-tenant uninstall** revokes dev tokens for that (cid, tenant).

## Note

The PR's `test_reinstall_mints_a_new_token` does not exercise reinstall. It pops the dicts by hand and calls `_mint_run_token` with `None`, which always mints. Replace it with test 12.
