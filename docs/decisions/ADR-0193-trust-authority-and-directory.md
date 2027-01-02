# ADR-0193 — The Trust Authority and its directory: who is registered, accredited and recognised, and who said so

**Status:** Proposed (2027-01-02). This is the owner's direction; the design needs approval before any build.

**Related:**
- ADR-0141: the commons network.
- ADR-0144: participation credentials, key snapshots, local verification.
- ADR-0147: mandates and the authority directory; more than one trust authority.
- ADR-0150: publishers, certifiers, marketplaces.
- ADR-0164 §6: the platform is a domain; its owner is airawatstandards.
- ADR-0192: cross-installation Marketplace. It depends on this ADR.
- FEDERATION-v0.1: FED3, FED5, FED6, FED7 and FED8.

## Owner direction (2027-01-02)

> There has to be a Trust Authority which has a directory of certified domain owners, operators, marketplaces,
> participants, developers etc. Anyone can install AirawatOS and build on it locally… but if they want to connect to the
> marketplace they must first register as a participant on the network. Participants must be from a registered
> operator… it is possible that the same organisation is the operator and the regular (tenant) participant on the
> network.

> Write ADR-0193 with airawat-trust. I think the airawat realm today acts as the trust authority.

## What happens today (staging)

The `airawat` realm holds several unrelated roles at once.

| Role it plays today | How |
|---|---|
| Operator of the installation | It runs staging. |
| Host of the commons network | ADR-0141: the directory of organisations and the Marketplace catalogue. |
| Signer of the directory | One **commons key** signs the directory. ADR-0147 names the problem: "the commons looks like the source of every organisation's legitimacy". |
| Reviewer of listings | `user://airawat/steward` approves publish requests; the app-host log shows "publish request … approve by user://airawat/steward". |
| First certifier of platform conformance | The steward was bootstrapped as the first certifier (ADR-0158, C1). |

Three gaps follow from this.
- **No register of operators.** An organisation is in the directory because it is on staging, not because an accountable
  operator vouched for it.
- **No second installation can join.** Without a register of operators, there is no route for one to connect (FED8 was
  deferred).
- **One realm holds too much.** "Who runs the server", "who vouches for identity", "who reviews listings" and "who
  certifies" are the same realm. A mistake or compromise in one affects all of them.

## Decision

1. **A Trust Authority: the organisation `airawat-trust`.**
   - It is a separate organisation, with its own keys, its own people and its own Task Inbox.
   - It operates **the directory**: the signed register of who is who, and who is accredited or recognised for what.
   - It is the first directory operator foreseen by ADR-0147 §5. More can be recognised later (decision 10).
   - The `airawat` realm keeps only two roles:
     - operator of staging;
     - host and listing reviewer of the Airawat commons network, a catalogue source under ADR-0192.
   - It stops signing identity and accreditation.

2. **The Trust Authority's job is small.** It registers, accredits, recognises and publishes.

   | The Trust Authority does | It does not |
   |---|---|
   | register operators, and participants vouched for by an operator (decisions 4–5) | run installations or host organisations |
   | register publishers (developers) who want to list components | review or certify components (certifiers do, ADR-0150) |
   | accredit marketplaces against the suite airawatstandards defines (ADR-0192 decision 0) | run a marketplace |
   | record **recognitions**: which body owns which domain, which authority may grant which mandates, which certifiers hold which mandates (ADR-0147 §3) | originate a domain's vocabulary (domain owners do, ADR-0164 §6), or a legal power (the authority that holds it does, ADR-0147 §2) |
   | sign the directory snapshots and publish status lists | decide who may join a particular network (that network's governing institution does, ADR-0144) |

3. **The directory lists every kind of party, each as a signed entry with a status list.**

   | Entry | Says | Granted or decided by | Published by |
   |---|---|---|---|
   | Legal entity | a real body: name, registration (for example company or government identifier), accountable contacts | the Trust Authority, after checking its evidence | Trust Authority |
   | Operator | this entity runs this installation: address, home issuer, key set, **operator key** | Trust Authority (registration) | Trust Authority |
   | Participant | this organisation, on this operator's installation, controls these domains and keys (ADR-0144 §1) | vouched for by its operator, checked and registered by the Trust Authority | Trust Authority |
   | Publisher | this participant, or this individual, publishes components with these signing keys | Trust Authority (registration) | Trust Authority |
   | Domain owner | this body owns this domain's vocabulary and specifications | recognised by the Trust Authority; airawatstandards for the platform domain | Trust Authority |
   | Certifier mandate | this certifier may certify this kind of conformance | the owner of what is certified: airawatstandards for platform conformance, the domain owner for a domain, the regulator for regulated areas (ADR-0150 §3) | Trust Authority (as a recognition) |
   | Marketplace accreditation | this participant may present components | Trust Authority, after the marketplace passes the airawatstandards suite | Trust Authority |

   The Trust Authority signs every entry.
   - Where the power comes from someone else (a mandate, a domain), the entry also carries **that grantor's own
     signature**.
   - **It never signs for a grantor.** The directory is a register that can be checked, not a source of power.

4. **Operators register first.**
   - An operator who wants to connect to any network applies to the Trust Authority with:
     - its legal entity;
     - its installation's address;
     - its home issuer and key set;
     - an operator key, separate from every organisation key;
     - accountable contacts.
   - The Trust Authority checks the evidence under its registration policy (decision 9), in its own Task Inbox, with
     two-person approval.
   - The result is an **operator credential**.
   - Staging's operator (`airawat`) is registered first.

5. **Participants are registered through a registered operator.**
   - An organisation on an installation applies from its Settings.
   - Its operator **vouches** for it with a signed endorsement, using the operator key: "this organisation is on my
     installation, and my issuer speaks for its people". This is FED6: a home issuer is trusted only for its own
     organisations.
   - The Trust Authority checks the organisation's domain proof and keys (ADR-0144 §1) and registers it.
   - Only then can the organisation apply to join networks. For example, it can become a catalogue reader of a
     marketplace's source (ADR-0192 decision 3). Each network still decides its own membership (ADR-0144 §2).
   - **An organisation whose operator is suspended or withdrawn** is marked as such. It keeps its registration, and can
     move to another operator by a new endorsement.

6. **One entity can be both operator and participant.**
   - For example, a state government runs its own installation and is also an organisation on it. This is allowed.
   - The directory shows **one legal entity with two role entries**, so everyone sees it is the same body.
   - **Separate credentials and separate keys.** The operator key can never sign as the participant, and the participant
     key can never vouch for organisations or act as the operator. Verifiers check the key against the role.
   - **Self-vouching gets a direct check.** When an operator vouches for itself as a participant, the Trust Authority
     verifies the organisation directly, instead of relying on the endorsement.

7. **Building locally needs no registration.**
   - Anyone can install AirawatOS and build, test and run components in development organisations with no directory
     entry.
   - This covers the developer sandbox and organisation-signed local installs (ADR-0163).
   - Registration is needed only to **connect**: to join a network, read a catalogue, publish a listing, certify or run a
     marketplace.

8. **Verification is local, from a signed copy.**
   - Every installation keeps a cached, signed snapshot of the directory and its status lists, as ADR-0144 does for
     network keys, and refreshes it on a schedule.
   - Checks are made locally against the snapshot.
   - **If the Trust Authority is unreachable,** installed components keep running and existing memberships keep working
     until their status entries are older than the policy allows. New registrations, connections and installs wait.
     This fails closed, as FED7 requires.

9. **Registration policy and accountability.**
   - The Trust Authority publishes its **registration policy**: what evidence each kind of entry needs, how long entries
     are valid, and how suspension, withdrawal and appeal work.
   - Every decision is a recorded act by a named person of `airawat-trust`, taken through its Task Inbox with two-person
     approval.
   - Its root key is held in Vault under its own policy, separate from every staging service key, and is rotated by
     signing the new key with the old one (ADR-0144 key snapshots).

10. **Governance now, and later.**
    - Airawat runs `airawat-trust` for now.
    - The directory already records which trust authority signed each entry (ADR-0147 §5), so later it can be:
      - handed to a consortium or a government body; or
      - joined by other trust authorities, for example one per country or sector, with **mutual recognition**.
    - Neither needs a format change.
    - Finding trust authorities and networks beyond the first (FED8) remains a later ADR. For now the Trust Authority's
      address and key fingerprint are shipped with AirawatOS and confirmed out of band.

## How the roles move on staging

| Today | After |
|---|---|
| `airawat` signs the directory with the commons key | `airawat-trust` signs it with its own key. During the transition verifiers accept both keys; the commons key is then retired for identity and accreditation. |
| Organisations are in the directory because they are on staging | Each is a participant vouched for by the operator `airawat`, and registered by `airawat-trust`. The existing ones are migrated in one reviewed batch. |
| The steward is the bootstrapped platform certifier | It stays a certifier, now recorded as holding a mandate from airawatstandards. |
| Marketplace = the commons network's catalogue, shown by the Marketplace tab | The Marketplace tab is the first **accredited** marketplace (ADR-0192 S0). The commons network is the first catalogue source. |
| No operator register | `airawat` is operator 1. The new EC2 test installation is operator 2, when registered. |

## Build slices

| Slice | What |
|---|---|
| T0 | Create the organisation `airawat-trust`: keys, people, Task Inbox, registration policy v0. Record types for the directory entries, reusing the commons directory types (ADR-0141, ADR-0144) where they exist. Types are filed by the platform domain owner. |
| T1 | Operator registration and credential. Staging (`airawat`) is registered as operator 1. |
| T2 | Participant registration through an operator's endorsement. Migrate staging's organisations (kmc, nashik, janaagraha, airawatdeveloper, the universities …) in one reviewed batch. |
| T3 | Directory snapshots signed by `airawat-trust`. Verifiers accept both keys during the transition, then retire the commons key for identity. |
| T4 | Recognitions and accreditations: domain owners, certifier mandates (the steward's platform mandate from airawatstandards) and the first marketplace accreditation. This is where ADR-0192 S0 joins. |
| T5 | A second installation (the EC2 test machine) registers as operator 2, registers one organisation through its own endorsement, and reads staging's catalogue (ADR-0192 S1–S5). |

## Acceptance tests

1. **A fresh installation works fully offline for development,** with no directory entry.
2. **An organisation on an unregistered installation cannot register as a participant.** The Trust Authority refuses it
   because no operator has vouched for it.
3. **Operator 2 registers** (two-person approval in `airawat-trust`). It vouches for one of its organisations, and that
   organisation is registered and can apply to join staging's commons.
4. **An entity that is both operator and participant:**
   - its operator key is refused when used as the participant;
   - its participant key is refused when used to vouch;
   - the directory shows both roles under one legal entity.
5. **Suspending an operator** marks its organisations. Other installations see this within one refresh of the snapshot.
   The organisations can move by a new endorsement.
6. **A marketplace without a current accreditation** cannot be added by any organisation (ADR-0192 test 9).
7. **The key transition is clean.**
   - During the transition, a snapshot signed with either the commons key or the `airawat-trust` key is accepted.
   - After retirement, identity or accreditation signed with the commons key is refused.
8. **If `airawat-trust` is unreachable,** installed components keep running and new installs and registrations wait. An
   expired status entry then blocks new acts under it.

## Open questions

1. **What evidence does registration need?** For government bodies, companies and individuals, and how is it checked?
   This is the registration policy v0.
2. **Individual developers who run their own laptop.** Must each register their laptop as an operator? Proposed: a light
   **development operator** class, which can publish as a publisher and read catalogues but cannot vouch for other
   organisations. An alternative is a developer account on a registered operator, such as Airawat's developer
   organisation.
3. **Fees, service levels and appeals** for registration.
4. **Who governs `airawat-trust` after Airawat:** a consortium, a government body, or several trust authorities with
   mutual recognition?
5. **Should the root key be held offline,** with a separate signing key for day-to-day snapshots?
