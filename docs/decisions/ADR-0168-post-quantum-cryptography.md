# ADR-0168 — Post-quantum cryptography: hybrid key exchange now, algorithm agility, hybrid signatures for what must last

**Status:** Proposed (2026-12-06). Owner direction 2026-12-06; for approval.
**Related:** ADR-0024 (envelope confidentiality, not built), ADR-0124 (service identity), ADR-0144 (participation
credentials, network keys, rotation), ADR-0058 (provenance / receipts), SPEC-0003 (key records), ADR-0167 (short-lived
database credentials), `kernel/services/receipts/crypto.py` (signature suites).

## Context

**AirawatOS uses no post-quantum cryptography today.**

| Use | Algorithm | Where |
|---|---|---|
| Platform signatures: service and user tokens, records, receipts, certificates, network keys, participation credentials | Ed25519 (JWS `EdDSA`, JWK `OKP`) | Vault transit keys created as `ed25519` (`deploy/installer/_keys.py`); kernel, network, components |
| Tokens from external identity providers | RS256 | `kernel/services/authn.py`, network |
| Encryption between parties | none (X25519 envelopes are a later ADR-0024 track) | — |
| HTTPS | decided by whatever terminates TLS in front of the deployment; on staging nothing on the host listens on 443 | — |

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

### 1. Hybrid key exchange on every TLS endpoint, now

Every TLS endpoint AirawatOS ships or documents offers **X25519MLKEM768 first**, with classical X25519 as a fallback for
old clients:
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

### 3. Hybrid signatures for what must last

A new suite signs with **both Ed25519 and ML-DSA-65** over the same bytes: `mdk-sig-ed25519+mldsa65-jcs-2026`.
A verifier that accepts the hybrid suite requires **both** signatures to be valid. So the result is safe as long as
either algorithm holds: Ed25519 is safe against today's attackers, and ML-DSA against a future quantum one, without
trusting the newer algorithm alone yet.

Used for artifacts expected to be relied on for **more than about 5 years**:
- provenance receipts;
- certificates (component, runtime and certifier certificates);
- network key snapshots and participation credentials;
- the signatures on governed record-type definitions.

**Not** used for short-lived artifacts: access and service tokens (minutes to an hour), run tokens, session cookies.
Forging one of those after it has expired gains nothing, and the size cost (a token over 5 KB would not fit
comfortably in an HTTP header) is not worth paying. They move later, once a smaller post-quantum signature is
standardised or the threat timeline shortens.

**Size control:**
- Receipts store the ML-DSA signature once per receipt, not per field.
- The registry keeps signatures in the receipt record, not inside every version's `object`.
- Public keys are referenced by key id (SPEC-0003), never embedded.

### 4. Keys stay in Vault

ML-DSA keys live in Vault's transit engine, like today's Ed25519 keys, if the pinned Vault version supports ML-DSA
in its open-source edition. **That is not confirmed.** Post-quantum key types reached Vault's transit engine first in
the Enterprise edition, and whether open-source 2.2.x has them must be checked in the spike. If it does not:
- **(a)** hold ML-DSA private keys in Vault's KV engine, encrypted under a transit key, with signing in the shared
  crypto module (weaker: the private key leaves Vault for the moment of signing); or
- **(b)** a small signing service in front of a library such as liboqs or OpenSSL 3.5's ML-DSA, holding its key
  material only in memory and fetching it from Vault at start.

The spike picks one. **(b)** is preferred if (a) would put a long-lived private key in a general service's memory.

### 5. Existing signatures

Signatures already made with Ed25519 stay valid and verifiable; nothing is re-signed in place (it would rewrite
history). Long-lived artifacts that are still in force when the hybrid suite ships (current certificates, the
current network key snapshot) are **re-issued** under the hybrid suite at their next normal renewal or rotation.
Receipts are not re-issued. Instead, a periodic **timestamped attestation** signs a hash of each period's receipts with
the hybrid suite, so old receipts gain a post-quantum anchor without being rewritten.

## Rollout

1. **Hybrid TLS** (days): nginx image on OpenSSL ≥ 3.5 with the hybrid group; deployment guide for load balancers;
   `make verify` check. Confirm what terminates HTTPS for staging and set it there too.
2. **Agility** (weeks): inventory every signing and verifying site; move them behind the shared crypto module; reject
   signatures with no suite; declare `CRYPTO_ACCEPT` / `CRYPTO_SIGN`; publish them in key snapshots. No algorithm
   change; every existing test keeps passing.
3. **Spike** (weeks): ML-DSA in Vault 2.2.x open source, or alternative (a) or (b); measure sizes and signing and
   verification times on the receipt path; measure the registry growth.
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
- Possibly a signing service (4b): one more component to run and certify.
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
- **Post-quantum tokens now.** The size cost is real and the threat is small (tokens expire in minutes). Deferred.

## Open questions

1. What terminates HTTPS on staging and in planned production deployments, and who configures it?
2. Does open-source Vault 2.2.x transit support ML-DSA, or does step 4 need alternative (a) or (b)?
3. What is the retention horizon for receipts and certificates? It decides which artifacts count as long-lived.
4. Should network root keys use SLH-DSA instead of the hybrid suite?
