# ADR-0168 — Post-quantum cryptography: hybrid key exchange now, algorithm agility, protection by lifespan, OpenBao

**Status:** Proposed (2026-12-06). Owner direction 2026-12-06; for approval.
**Related:** ADR-0167 (uses the same secrets store), ADR-0166 (retention), ADR-0024 (envelope confidentiality, not built), ADR-0124 (service identity), ADR-0144 (participation
credentials, network keys, rotation), ADR-0058 (provenance / receipts), SPEC-0003 (key records), ADR-0167 (short-lived
database credentials), `kernel/services/receipts/crypto.py` (signature suites).

## Context

**AirawatOS uses no post-quantum cryptography today.**

| Use | Algorithm | Where |
|---|---|---|
| Identity tokens and the network authority | Ed25519 (JWS `EdDSA`, JWK `OKP`) | Vault transit keys `airawat-identity` and `airawat-authority`, created as `ed25519` (`deploy/installer/_keys.py`) |
| Receipts, and the kernel's federation participant and authority keys | Ed25519 | **generated in memory at every kernel start** (`api/app.py`, `services/receipts/crypto.py`), never stored: a restart changes the key |
| Tokens from external identity providers | RS256 | `kernel/services/authn.py`, network |
| Encryption between parties | none (X25519 envelopes are a later ADR-0024 track) | — |
| HTTPS | **none in the shipped stack** (plain HTTP edge). Staging: `airos.airawat.org` → a separate host terminates TLS → the staging host's nginx over plain HTTP on **port 80**, between two public addresses (13.61.56.103 → 13.205.13.220) | — |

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
- **Receipt verification is hard-coded to Ed25519** (`receipts/crypto.verify()`). Token verifiers already accept an
  allow-list (EdDSA and RS256, chosen by key type), but only those two. Adding an algorithm means code changes in each.
- **Receipt and federation keys are not in the secrets store at all**: a new key is generated in memory at every kernel
  start, so a signature cannot be checked against a stable, published key over time. Long-lived receipts need a
  managed key before any algorithm question matters.
- ML-DSA signatures are large (ML-DSA-65: about 3.3 KB signature and 2 KB public key, against 64 B and 32 B for
  Ed25519). Tokens in headers, receipts on every record version, and the registry's 66 GB table will all feel that.

## Decision

### 1. AirawatOS terminates TLS itself, with hybrid key exchange

**Assumption (owner, 2026-12-06): organisations deploy AirawatOS directly on the internet**, not behind a proxy someone
else runs. Today the shipped edge has **no TLS at all**: the local-dev nginx publishes `127.0.0.1:8080` over plain
HTTP, and the release compose's nginx listens on port 80. Staging works only because a **separate public host**
(13.61.56.103) terminates TLS and forwards to the staging host (13.205.13.220) over **plain HTTP on port 80**. That hop
crosses the public internet, so sessions, tokens and records on it are readable today, quantum or not
(`deploy/ec2/nginx/README.md`).

**Decision.** The shipped edge is a complete, internet-facing HTTPS endpoint:
- **It listens on 443 with TLS 1.3**, offering `X25519MLKEM768` first and `X25519` as a fallback
  (`ssl_ecdh_curve X25519MLKEM768:X25519;`). The edge image must have OpenSSL ≥ 3.5; `make verify` checks the version
  and does a handshake with `openssl s_client -groups X25519MLKEM768`.
- **Port 80 only redirects to HTTPS** and answers ACME challenges. HSTS is on.
- **Certificates:**
  - by default obtained and renewed automatically via ACME (Let's Encrypt or any ACME CA) for the configured hostname;
  - or supplied by the operator (path in install config);
  - a self-signed certificate only in `AIRAWAT_ENV=development`.
- **Production refuses to start without TLS.** The baked entrypoint guard (gateflags) fails closed when the edge has
  no certificate, unless the operator explicitly declares `AIRAWAT_TLS_UPSTREAM=<proxy address>`. That declaration
  says a proxy in front terminates TLS; then the edge accepts plain HTTP **only from that address and only on a
  private network**, and the installer warns that the proxy must offer the hybrid group too.
- **Internal traffic** stays on the internal Docker networks (no route out, ADR flow map). Any traffic that leaves the
  host (federation between organisations' deployments, calls to external providers) is TLS with the hybrid group
  where the other side supports it.

**Staging (this instance), until it is redeployed in the standard way:**
- the separate edge host gets the hybrid group;
- the hop from it to the staging host becomes TLS (or a private network);
- the staging host's port 80 accepts connections only from the edge host.

### 2. Algorithm agility: every signature says what made it; verifiers accept a configured set

- Every signed artifact names its **suite**: a receipt's `signature_suite`, a JWS's `alg`, a credential's proof type, a key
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
  signatures. Private keys never leave the store. This includes the receipt and federation keys, which move **into**
  the store as part of this work (today they are generated in memory at each start).

The migration is its own piece of work (rollout step 3):
- **Storage does not carry over.** OpenBao forked from Vault 1.14 and the platform pins Vault 2.2.1 on main (staging
  runs 1.15), so the stack is **re-provisioned** into OpenBao rather than upgraded in place. The installer already
  creates every policy, AppRole, mount and key idempotently. Stored secrets (KV) are exported and re-imported.
- **Signing keys are re-generated, not moved.** The transit keys (`airawat-identity`, `airawat-authority`) are created
  non-exportable, which is correct, so they cannot be moved. Each one is **rotated** through the existing key-rotation path (ADR-0144 key snapshots publish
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

1. **TLS in the product** (1–2 weeks): the edge listens on 443 with the hybrid group, ACME certificates, a
   redirect-only port 80 and HSTS; the production guard refuses plain HTTP unless `AIRAWAT_TLS_UPSTREAM` is declared;
   `make verify` checks the handshake. **Staging now** (days): hybrid group on the edge host, TLS (or a private
   network) on the hop to the staging host, port 80 restricted to the edge host.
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

1. Which ACME client: nginx with a small renewer, or an edge that does ACME natively (for example Caddy)? Either must
   offer the hybrid group and pass `make verify`.
2. Deployments with no public hostname (an organisation's internal network): operator-supplied certificates from the
   organisation's own CA. Should the installer help create that CA, on OpenBao PKI with ML-DSA?
3. Retention horizons per organisation decide which records sit in the **Permanent** tier and how often they are
   re-attested.
4. Should network root keys use SLH-DSA instead of the hybrid suite?
5. OpenBao's transit signs "pure" ML-DSA (no pre-hash): confirm the receipt path's message sizes stay within its
   request limits.
