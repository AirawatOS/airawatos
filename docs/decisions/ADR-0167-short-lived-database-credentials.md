# ADR-0167 — Short-lived database credentials from Vault

**Status:** Proposed (2026-12-06). Owner direction 2026-12-06; for approval.
**Related:** ADR-0124 (service identity), ADR-0166 (capacity — the declared-index builder), FIX-PLAN L1 4b (split
database roles), slice-1j / DEBT-B138 (declared Vault configuration), slice-1i / DEBT-B131 (grant audit by effective
privilege), AirawatOS/kernel#9 and AirawatOS/airawatos#35 (declared-index builder service).

## Context

Every database account AirawatOS uses has a **long-lived password**:

| Account | Who uses it | What it may do | Password |
|---|---|---|---|
| `kernel`, the superuser (`POSTGRES_USER`) | installer only | everything | generated once into the host's gitignored `.env` |
| `migrator` | installer; from #35 the always-on `index-builder` | owns every table except `identity_login_fails` (created by the superuser; an audited exception); all DDL | Vault KV `secret/data/<inst>/migrator/password` |
| `kernel_app` | kernel | DML on the registry, KV, audit tables (append-only) | Vault KV `…/kernel-app/password` |
| `network_app` | network | DML on `network_kv` | Vault KV `…/network-app/password` |
| `identity_lockout` | identity | lockout table only | Vault KV `…/identity-lockout/password` |

The passwords are stored in Vault, and each service reads only its own (per-service AppRole and policy). That limits
**who can read** a password. It does not limit **how long a password is worth having**. Anyone who obtains one
(a compromised container, a leaked log, a backup of Vault's storage, a copied `.env`) can use it until someone notices
and changes it by hand. Rotation today is manual and touches the installer, Vault and a restart of every service
(the restore runbook already has to "re-sync every DB-role password from Vault" after a volume restore).

Adding the declared-index builder (#35) made the gap concrete: an always-running container can now fetch the
**migrator** password, the one that can change or drop any table, whenever it wants. #35 keeps that narrow (its own
AppRole, a policy that reads only that one secret, every read in Vault's audit log). This ADR is the longer-term
answer for that account and for every other database account.

## Decision

> **Secrets store.** "Vault" below means the platform's secrets store. ADR-0168 proposes moving it from HashiCorp Vault
> to **OpenBao ≥ 2.7** (free ML-DSA). OpenBao keeps the database secrets engine, AppRole and the API this ADR uses, so
> the design is the same on either; if both are approved, build this on OpenBao rather than migrating it twice.


### 1. Database credentials are issued by Vault, per use, with an expiry

Vault's **database secrets engine** (PostgreSQL plugin) becomes the only source of database credentials for running
services. On request, Vault creates a new login role with a random name and password and a fixed lifetime (a
*lease*), and drops it when the lease ends or is revoked. No service stores or is configured with a database password.

- Vault connects to Postgres as a dedicated **`vault_dbadmin`** role: `LOGIN CREATEROLE`, not superuser, and a member
  of `pg_signal_backend` (so revocation can end that role's sessions). Its password is set at install and then
  **rotated by Vault itself** (`rotate-root`), so after install no person and no file knows it.
- The superuser stays **install-time only**, as now. Its `.env` password is unchanged by this ADR (see Open questions).

### 2. Privileges belong to fixed group roles; Vault's roles only borrow them

The privileges that today sit on `migrator`, `kernel_app`, `network_app` and `identity_lockout` move, unchanged, to
**`NOLOGIN` group roles** of the same purpose: `aos_owner`, `aos_kernel`, `aos_network`, `aos_identity_lockout`.
Every table stays owned by `aos_owner` (except `identity_login_fails`, as today's grant audit allows).

Each Vault *role* (the template for a credential) creates a login role that is a member of **exactly one** group,
with `VALID UNTIL` set to the lease's end:

```sql
CREATE ROLE "{{name}}" LOGIN PASSWORD '{{password}}' VALID UNTIL '{{expiration}}' NOINHERIT;
GRANT aos_owner TO "{{name}}";
ALTER ROLE "{{name}}" SET role = 'aos_owner';   -- every session acts AS the group
```

`SET role` on login matters most for the owner. Anything the session creates (an index, a table) is owned by the
group, not by the temporary role. So the temporary role can always be dropped, and ownership never drifts.

Revocation ends the role's sessions and removes it:

```sql
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = '{{name}}';
REVOKE aos_owner FROM "{{name}}";
DROP ROLE IF EXISTS "{{name}}";
```

### 3. Lifetimes by use

| Vault role | Group | Lease | Renewable | Used by |
|---|---|---|---|---|
| `owner-task` | `aos_owner` | 20 min | no | installer migrations; the index builder (one credential per pass) |
| `kernel` | `aos_kernel` | 1 h | yes, up to 24 h | kernel |
| `network` | `aos_network` | 1 h | yes, up to 24 h | network |
| `identity-lockout` | `aos_identity_lockout` | 1 h | yes, up to 24 h | identity |

The owner credential is never held between uses. The index builder asks for one per pass and lets it expire.

Each service's Vault policy changes from `read secret/data/<inst>/<role>/password` to
`read database/creds/<its vault role>` (and `update sys/leases/renew` for its own leases). That keeps the door one
credential wide.

### 4. Services rotate their connections

A service:
- obtains a credential at start;
- renews the lease before it ends (the same pattern as the existing Vault token renewer);
- before the maximum lifetime, obtains a **new** credential, opens new pool connections with it, lets the old ones
  drain, and then revokes the old lease.

The kernel has two pools with a fixed DSN: the registry's (`services/registry/pg_store.py`, behind `_conn()`) and the
key-value store's (`services/kv.py`). Both become rotating pools behind their existing interfaces, so no query code
changes. A connection refused because a credential expired is retried once with
a fresh credential, and never surfaces to a caller as an error.

### 5. Audits and conformance follow the new shape

- **`verify/db_grant_audit.py`.** Today it requires the login roles to be exactly the declared set, and service roles
  to be members of no role. That becomes:
  - the declared **groups** are `NOLOGIN` and members of nothing;
  - every login role other than `vault_dbadmin` (and the install-time superuser) matches Vault's name pattern
    (`v-<vault role>-…`), has `VALID UNTIL` in the future, and is a member of **exactly one** declared group, the one
    its name says;
  - effective privileges per group equal the allow-list, as now.
- **`vault/declared.json`** declares the `database/` mount, the connection, the four Vault roles and their TTLs, and the
  changed service policies. The Vault scope test checks them like everything else.
- **Traceability.** Vault's audit log records which AppRole obtained which lease. Postgres's `log_connections`
  records the temporary role name, which matches the lease, so every database session traces back to a service.

## Rollout

1. **Spike in local-dev with the index builder only** (lowest blast radius: one always-on consumer, no pool).
   Prove four things:
   - creation and revocation;
   - ownership stays with `aos_owner`;
   - an expired lease cannot log in;
   - `pg_terminate_backend` revocation works under `CREATEROLE` + `pg_signal_backend` on Postgres 16.

   Then #35's `svc-index-builder` policy reads `database/creds/owner-task` instead of the migrator password.
2. **Installer migrations** use `owner-task` too. The static `migrator` password is then used by nothing.
3. **Kernel, network, identity**: rotating pools, one service at a time, each behind `make verify` (grant audit, Vault
   scope, renewal, a forced-expiry test: shorten a lease to 2 min and prove no request fails).
4. **Remove the static accounts.** Drop the `migrator` / `kernel_app` / `network_app` / `identity_lockout` login
   roles and their KV secrets; `_split_roles.py` creates groups only. Update the restore runbook: there is no longer a
   password to re-sync after a restore, because Vault issues new credentials against the restored database.

## Consequences

**Better**
- A stolen database credential is worth at most its lease: 20 minutes for the owner, ≤ 24 h for services, and
  revocable at once by revoking the lease.
- No person or file holds a database password after install (the superuser's aside).
- Rotation stops being a manual, risky operation; it happens all the time.
- Every database session traces to a Vault lease and an AppRole.

**Costs**
- **Vault becomes a runtime dependency for database access, not just for start-up.** If Vault is unreachable for
  longer than a service's remaining lease, that service loses the database. Leases (1 h, renewable) and a renewal margin
  bound this. Vault's own availability (it is a single container today) becomes a production concern this ADR surfaces
  but does not solve.
- More moving parts in each service (lease renewal and pool rotation), and a conformance audit that understands
  temporary roles.
- Postgres sees a steady churn of roles (one owner role per builder pass; one per service per day). The volume is
  small, but it shows in `pg_authid` and the logs.

## Alternatives considered

- **Keep #35 as is (chosen for now).** A narrow AppRole, one secret, every read audited. It is acceptable while the
  migrator is the only long-lived high-privilege credential in a running container. It is not the end state.
- **Vault *static* roles.** Vault keeps the existing named accounts and rotates their passwords on a schedule.
  Simpler: no group roles, no pool rotation beyond a reconnect, the grant audit is unchanged. But a password is still
  valid for a whole rotation period, and services still read a standing password at any time. **Fallback** for the
  always-on services (step 3) if the spike shows pool rotation is too disruptive; not for the owner account.
- **Run the index builder on a timer instead of always on.** This narrows *when* the migrator password can be fetched,
  but the password stays long-lived. It is complementary, not a replacement.
- **Certificate (mTLS) authentication to Postgres with short-lived certificates from Vault PKI.** This gives the same
  lifetime benefit without role churn, but needs Postgres TLS, client certificates in every service, and
  `pg_ident` mapping. It is a larger change for little extra gain over dynamic roles.

## Open questions

1. **The superuser.** Should its password move into Vault (rotated, read only by the installer), or should the superuser
   be disabled for remote login after install (`pg_hba` local-only)?
2. **Vault high availability** before production: integrated storage with three nodes, or an operator-run Vault.
3. **Lease lengths** for services: is 24 h the right maximum, or shorter with more frequent pool rotation?
