# ADR-0168 — Post-quantum cryptography: hybrid key exchange now, algorithm agility, protection by lifespan, OpenBao

**Status:** Proposed (2026-12-06). Owner direction 2026-12-06; for approval.
**Related:** ADR-0167 (uses the same secrets store), ADR-0166 (retention), ADR-0024 (envelope confidentiality, not built), ADR-0124 (service identity), ADR-0144 (participation
credentials, network keys, rotation), ADR-0058 (provenance / receipts), SPEC-0003 (key records), ADR-0167 (short-lived
database credentials), `kernel/services/receipts/crypto.py` (signature suites).

## Context

**AirawatOS uses no post-quantum cryptography today.**

| Use | Algorithm | Where |
|---|---|---|
| Platform signatures: service and user tokens, records, receipts, certificates, network keys, participation credentials | Ed25519 (JWS `EdDSA`, JWK `OKP`) | Vault transit keys created as `ed25519` (`deploy/installer/_keys.py`); kernel, network, components |
| Tokens from external identity providers | RS256 | `kernel/services/authn.py`, network |
| Encryption between parties | none (X25519 envelopes are a later ADR-0024 track) | — |
| HTTPS | decided by whatever terminates TLS. Staging: `airos.airawat.org` → an nginx on AWS (terminates TLS) → the staging host's nginx on **port 80** | the AWS nginx |

A cryptographically relevant quantum computer would break all of these: it could forge Ed25519 and RSA signatures
and recover keys agreed with X25519. Two different threats follow, with different deadlines.

1. **Record now, decrypt later.** Encrypted traffic captured *today* can be decrypted once such a computer exists.
   This affects **key exchange** (TLS today, ADR-0024 envelopes later). The fix is mature and cheap: the hybrid
   **X25519MLKEM768** key exchange (ML-KEM, FIPS 203, combined with X25519) is the default in current browsers and is
   supported by OpenSSL 3.5, which staging already runs.
2. **Forgery later.** A signature is only at risk once such a computer exists, but AirawatOS signs things that must
   stay **trustworthy for years**: provenance receipts, certificates, governed records, participation credentials and
   network key snapshots. When that day comes, anything still verified with Ed25519 alone can be forged. The migration
   (to ML-DSA, FIPS 204) is slow, because every signer, every verifier and every stored signature format has to change.

What helps:
- Most formats already say **which** algorithm signed them. Receipts carry a named signature suite
  (`mdk-sig-ed25519-jcs-2025`), tokens carry `alg`, keys carry `kty`, and SPEC-0003 key records carry `algorithm`.

What does not:
- The **verifiers are hard-coded to Ed25519**: `receipts/crypto.verify()` and the token verifiers. So adding an
  algorithm today means code changes everywhere.
- ML-DSA signatures are large (ML-DSA-65: about 3.3 KB signature and 2 KB public key, against 64 B and 32 B for
  Ed25519). Tokens in headers, receipts on every record version, and the registry's 66 GB table will all feel that.

## Decision

### 1. Hybrid key exchange on every TLS endpoint, and on every hop, now

Every TLS endpoint AirawatOS ships or documents offers **X25519MLKEM768 first**, with classical X25519 as a fallback for
old clients. For staging (owner, 2026-12-06), the public endpoint is an nginx on AWS that terminates TLS and forwards to
the staging host's nginx on port 80:
- **The AWS nginx** gets `ssl_ecdh_curve X25519MLKEM768:X25519;` (needs OpenSSL ≥ 3.5 there). This is the change that
  matters for browsers.
- **The hop from AWS to the staging host is plain HTTP today.** If it crosses the public internet rather than a private
  VPC address, everything on it (session cookies, tokens, records) is readable now, quantum or not. It must become TLS
  (or move to a private network), with the same hybrid group on both ends.

In general:
- the edge (nginx) in the shipped compose files, when TLS is enabled there:
  `ssl_ecdh_curve X25519MLKEM768:X25519;` with OpenSSL ≥ 3.5 in the image;
- the deployment guide for a load balancer or CDN in front (AWS, Cloudflare and others offer hybrid post-quantum
  policies).

`make verify` checks the edge with `openssl s_client -groups X25519MLKEM768` when TLS is configured. Internal
service-to-service traffic stays on internal Docker networks. If it is ever encrypted, it uses the same hybrid group.

### 2. Algorithm agility: every signature says what made it; verifiers accept a configured set

- Every signed artifact names its **suite**: a receipt's `suite`, a JWS's `alg`, a credential's proof type, a key
  record's `algorithm`. A signature without one is rejected. (Most formats comply already; the remainder is an
  inventory task in step 1 of the rollout.)
- Signing and verifying go through **one shared crypto module** per language (Python: generalise
  `receipts/crypto.py`). It holds a registry of suites; no service calls an algorithm library directly.
- Each deployment declares **which suites it accepts** and **which it signs with** (`CRYPTO_ACCEPT`, `CRYPTO_SIGN`,
  published in its network key snapshot, ADR-0144), so peers know what they will get.
- `alg: none` and unknown suites are always rejected (as the existing tests require).

This step adds no new algorithm. It makes adding one a configuration change, not a code change in every service.

### 3. Protection by how long an artifact must stay trustworthy

| Tier | AirawatOS artifacts | Must verify for | Signature | Also |
|---|---|---|---|---|
| **Ephemeral** | access, service and run tokens; session cookies; internal mTLS certificates | minutes to days | Ed25519 (classical) | key exchange is hybrid (§1) |
| **Long** | component, runtime and certifier certificates; SBOM and build attestations; participation credentials; record-type definitions | 5–15 years | **hybrid** Ed25519 + ML-DSA-65 | re-issued at normal renewal |
| **Audit** | provenance receipts, audit logs, decision records, financial records | 7–10+ years (statutory) | **hybrid** | periodic hybrid timestamp over each period's receipts (§5) |
| **Root** | network root keys, the platform's certifier root, the trust anchors in key snapshots | 5–20+ years | **hybrid now**; SLH-DSA (hash-based, FIPS 205) considered for the roots themselves | issued early: roots deployed today will still be pinned when classical signatures are retired |
| **Permanent** | records an organisation keeps for decades: land, identity, legal and civil records | 30–100+ years | **hybrid**, with SLH-DSA as the conservative option | **re-attestation**: re-sign or re-timestamp with the then-current algorithms before the old ones age out, keeping the full chain |

The **Permanent** tier means no single signature lasts the record's life. The platform keeps the chain of attestations
and re-attests on a schedule (owned by the organisation's retention policy, ADR-0166).

### 3a. The hybrid suite

A new suite signs with **both Ed25519 and ML-DSA-65** over the same bytes: `mdk-sig-ed25519+mldsa65-jcs-2026`.
A verifier that accepts the hybrid suite requires **both** signatures to be valid. So the result is safe as long as
either algorithm holds: Ed25519 is safe against today's attackers, and ML-DSA against a future quantum one, without
trusting the newer algorithm alone yet.

Used for every tier above Ephemeral.

**Not** used for Ephemeral artifacts: access and service tokens (minutes to an hour), run tokens, session cookies.
Forging one of those after it has expired gains nothing, and the size cost (a token over 5 KB would not fit
comfortably in an HTTP header) is not worth paying. They move later, once a smaller post-quantum signature is
standardised or the threat timeline shortens.

**Size control:**
- Receipts store the ML-DSA signature once per receipt, not per field.
- The registry keeps signatures in the receipt record, not inside every version's `object`.
- Public keys are referenced by key id (SPEC-0003), never embedded.

### 4. Keys stay in the secrets store, which moves from HashiCorp Vault to OpenBao

ML-DSA keys live in the secrets store's Transit engine, like today's Ed25519 keys. HashiCorp Vault offers ML-DSA only
in its paid Enterprise edition. **OpenBao** (the Linux Foundation fork of Vault, MPL-licensed) has it free from
**v2.7**:
- Transit key types `mldsa-44`, `mldsa-65` and `mldsa-87` (create, sign, verify, import, export);
- ML-DSA in PKI from v2.7.1;
- ML-KEM on its own TLS listeners.

**Decision:** replace HashiCorp Vault with **OpenBao ≥ 2.7** (latest patch, digest-pinned, as today). What carries over:
- OpenBao keeps Vault's API, AppRole, KV v2, Transit and the database secrets engine (ADR-0167 depends on it), so service
  code and policies are largely unchanged.
- The hybrid suite uses two Transit keys per signer (`ed25519` and `mldsa-65`), and the shared crypto module asks for both
  signatures. Private keys never leave the store.

The migration is its own piece of work (rollout step 3):
- **Storage does not carry over.** OpenBao forked from Vault 1.14 and the platform pins Vault 2.2.1 on main (staging
  runs 1.15), so the stack is **re-provisioned** into OpenBao rather than upgraded in place. The installer already
  creates every policy, AppRole, mount and key idempotently. Stored secrets (KV) are exported and re-imported.
- **Signing keys are re-generated, not moved.** Transit signing keys are created non-exportable, which is correct, so
  they cannot be moved. Each one is **rotated** through the existing key-rotation path (ADR-0144 key snapshots publish
  the new key; old signatures stay verifiable against the old public key).
- `vault/declared.json` changes: it lists Vault 2.x built-ins (`agent-registry/`, the `default-ceiling` policy) that
  OpenBao does not have. The Vault scope conformance test, the renewer and the healthcheck are re-pointed and re-run.
- Image names, `VAULT_ADDR` and the `vault` CLI calls in the installer become their OpenBao equivalents (`bao`); OpenBao
  also accepts the `VAULT_*` environment variables, which eases the switch.

### 5. Existing signatures

Signatures already made with Ed25519 stay valid and verifiable; nothing is re-signed in place (it would rewrite
history). Long-lived artifacts that are still in force when the hybrid suite ships (current certificates, the
current network key snapshot) are **re-issued** under the hybrid suite at their next normal renewal or rotation.
Receipts are not re-issued. Instead, a periodic **timestamped attestation** signs a hash of each period's receipts with
the hybrid suite, so old receipts gain a post-quantum anchor without being rewritten.

## Rollout

1. **Hybrid TLS** (days): on staging, the AWS nginx gets the hybrid group, and the AWS → staging-host hop becomes TLS
   (or private). The shipped nginx image moves to OpenSSL ≥ 3.5 with the hybrid group; deployment guide for load
   balancers; `make verify` check.
2. **Agility** (weeks): inventory every signing and verifying site; move them behind the shared crypto module; reject
   signatures with no suite; declare `CRYPTO_ACCEPT` / `CRYPTO_SIGN`; publish them in key snapshots. No algorithm
   change; every existing test keeps passing.
3. **OpenBao** (weeks): re-provision local-dev on OpenBao ≥ 2.7; export/import KV; rotate every Transit signing key;
   update `declared.json` and the Vault conformance tests; then staging. Measure ML-DSA sizes and signing/verification
   times on the receipt path, and the registry growth.
4. **Hybrid suite for long-lived artifacts**, one type at a time, behind `CRYPTO_SIGN`: certificates → key
   snapshots and credentials → receipts → record-type definitions. Peers must accept the hybrid suite before anyone
   signs with it (accept first, sign second).
5. **Receipt anchoring** for receipts made before step 4.

## Consequences

**Better**
- Traffic captured from now on cannot be decrypted later (step 1).
- Adding or retiring an algorithm becomes configuration (step 2), which is also the defence against classical
  breaks.
- Long-lived signed artifacts survive the arrival of a quantum computer (steps 4–5).

**Costs**
- Larger signatures and keys on long-lived artifacts (roughly 3.3 KB more per hybrid signature). Bounded by step 3's
  measurements and by keeping tokens classical.
- A shared crypto module every service must use: a real refactor of the signing and verifying sites.
- A secrets-store migration (Vault → OpenBao) with a rotation of every signing key.
- Interoperability: every network participant must accept the hybrid suite before anyone signs with it, which needs
  a coordinated, announced change (ADR-0144 key snapshots carry the declaration).

## Alternatives considered

- **Do nothing until standards settle.** ML-KEM and ML-DSA have been FIPS standards since 2024, and hybrid TLS is
  already the browser default. Waiting leaves today's traffic exposed to record-now-decrypt-later and makes the
  signature migration bigger later. Rejected.
- **ML-DSA only (no hybrid).** Smaller than hybrid, but it bets everything on a young algorithm and its
  implementations. Rejected for now; revisit when ML-DSA has a longer record.
- **SLH-DSA (hash-based, FIPS 205)** for the longest-lived artifacts (root certificates, network roots). Very
  conservative security, but signatures of about 8–50 KB and slow signing. Kept as an option for a small number of
  root keys only.
- **Stay on HashiCorp Vault and buy Enterprise** for ML-DSA. Rejected: a licence cost and lock-in for a capability the
  open fork provides, and the platform's other dependencies are open source.
- **Keep Vault, sign ML-DSA outside it** (keys in KV, or a separate signing service). Rejected now that OpenBao has it:
  either the private key leaves the store, or there is one more component to run and certify.
- **Post-quantum tokens now.** The size cost is real and the threat is small (tokens expire in minutes). Deferred.

## Open questions

1. Does the AWS → staging-host hop cross the public internet? If so, closing it (§1) is urgent regardless of quantum.
2. What will terminate HTTPS in production deployments, and who configures it?
3. Retention horizons per organisation decide which records sit in the **Permanent** tier and how often they are
   re-attested.
4. Should network root keys use SLH-DSA instead of the hybrid suite?
5. OpenBao's transit signs "pure" ML-DSA (no pre-hash): confirm the receipt path's message sizes stay within its
   request limits.
