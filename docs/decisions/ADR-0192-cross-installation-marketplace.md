# ADR-0192 — Cross-installation Marketplace: each organisation chooses its catalogue sources; many marketplaces

**Status:** Accepted (owner, 2027-01-02): "I agree with your recommendations". Open questions 1, 2, 3, 5 and 6 are settled
below; 4 and 7 stay open. Build starts with S0.
**Related:**
- ADR-0150 (listings, certificates, marketplace providers).
- ADR-0163 (each organisation keeps its own copy).
- ADR-0144 (participation credentials, status lists, local verification).
- ADR-0164 §6 (the network root never decides vocabulary).
- FEDERATION-v0.1, rules FED1–FED8, and the two-install trust recipe (`deploy/local/FEDERATION.md`).
- ADR-0176 (delegated authority, proposed).
- **ADR-0193 (the Trust Authority `airawat-trust` and its directory).** This ADR depends on it: registration, accreditation and the directory of keys come from there.

## Owner direction (2027-01-02)

> How can someone install AirawatOS on their machine and connect to the same Marketplace… can a tenant decide which
> marketplace (or places) it can connect to… can there be multiple marketplaces?

Both answers are **yes**. This ADR says how, and what has to be built.

> (Owner, 2027-01-02, follow-up) But all marketplaces must ensure components adhere to the standards.

That is decision 0: a standards minimum that holds in every marketplace and every installation, and that nobody can lower.

## What happens today

- **One installation (staging) has one commons network.** Its listings of type `network.certified_component` are the
  only catalogue. Every organisation on staging sees it through the Marketplace tab (Storefront app).
- **Installing copies the package into the organisation's own file store** (ADR-0163), with its certificate checked
  (ADR-0150 §5–6).
- **Only one installation has been tried.** Two installations trusting each other's sign-ins after "add network by
  URL" and an approval has been proven on one machine (`deploy/local/FEDERATION.md`). Nothing else works across
  installations:
  - a remote member registered in a network (FED3) is planned;
  - signed requests between installations (FED5) are planned;
  - reading the host's directory (FED7) is planned;
  - discovering networks on other installations (FED8) is deferred.
- **A new installation therefore starts with an empty Marketplace** and cannot reach staging's.

## Terms

| Term | Meaning |
|---|---|
| **Catalogue source** | A network that carries listings of `network.certified_component`. It also carries their certificates, the certificate status lists and the directory of publisher and certifier keys. Examples: the Airawat commons, a state government's network, a ministry's domain network, a vendor's own network. |
| **Marketplace (provider)** | Something that *presents* listings from one or more sources: search, curation, bundles and its own signed reviews (ADR-0150 §8). The Marketplace tab is the default one. |
| **Installation** | One AirawatOS deployment: one operator, one home issuer, one registry and one Vault. |
| **Organisation** | A tenant on an installation. It installs, holds its own copies, and decides when to upgrade. |

Sources and marketplaces are different things, and there can be many of each.

## Decision

0. **A standards minimum holds everywhere, and nobody can lower it.**
   - **What every component must carry.** No component reaches any organisation through any source or marketplace unless
     it has a **valid platform-conformance certificate** for that exact version and package digest. The certificate is
     issued by a certifier accredited by the platform's standards owner, **airawatstandards** (ADR-0164 §6: the platform
     is a domain with an owner). It is checked against the platform specifications the component claims (manifest,
     permissions, isolation, signing, SDK interfaces).
   - **Domain record types.** A component that reads or writes a domain's governed record types must also carry
     **domain conformance** from a certifier mandated by that domain's owner (ADR-0150 §3).
   - **Regulated domains.** The regulator's certificate is added on top where a regulator has set one.
   - **Who is bound by this minimum:**
     - every marketplace;
     - every operator's catalogue policy;
     - every organisation's own policy.
   - Policies can **add** requirements, never remove them.
   - **How it reaches new installations.** The minimum itself is a governed record owned by airawatstandards
     (`platform.conformance_floor`: the required certificate kinds and the specification versions accepted). It
     travels in the feed of every source, and each installation applies the newest version signed by the standards
     owner.
   - **Marketplaces must enforce it and are accredited to run.**
     - A marketplace is a **marketplace-provider** participant. It may present listings only while it holds an
       **accreditation** issued by the Trust Authority (`airawat-trust`, ADR-0193) after it passes the suite that
       airawatstandards defines.
     - To be accredited it must pass the **marketplace conformance suite** (FED4). The suite proves that the
       marketplace checks certificates and status lists, hides or marks anything below the minimum, and removes a
       revoked component within the set time.
     - Its accreditation has its own status list. A marketplace that shows non-conformant components is suspended,
       and installations stop showing its view.
   - **The installation checks again at install time** (decision 4), whatever the marketplace says. A marketplace's
     checks are a service to its users, never a replacement for the installation's own.
   - **Anything below the minimum stays in development.** A component that has not yet met the minimum (a draft, or one
     under test) can exist only in a development organisation: the developer sandbox and its own builds (ADR-0163). It
     is never offered through a marketplace.

1. **An organisation chooses its catalogue sources.**
   - Each source is a governed record `platform.catalogue_source` in that organisation. It holds:
     - the network's address and **pinned trust anchor** (the network's key fingerprint, checked when the source is added);
     - what the source may supply (apps, engines, drivers, solutions);
     - its status (active, paused, removed);
     - who added it and who approved it.
   - Adding or removing a source is an **authority change for that organisation**. It goes through the service workflow
     and is approved in the Task Inbox. The approver must be a different person from whoever proposed it, if the
     organisation's separation-of-duties setting says so.
   - Sources are managed in **Settings → Marketplace → Sources**.
   - Every organisation starts with one source: **its own installation's commons network**.

2. **The operator sets the outer limit; an organisation can only narrow it.**
   - Each installation has one policy record, `platform.catalogue_policy`. It sets:
     - which sources organisations may add: a named list, "any, with operator approval", or "any";
     - certificates it requires **beyond the minimum in decision 0** (for example a security audit for anything that
       holds personal data);
     - how long a source's status list may go unchecked before its installs are flagged.
   - An organisation's own policy can add requirements and remove sources, but never widen the operator's. Authority never
     widens when it crosses an installation boundary (FED6).

3. **Connecting to a source on another installation means joining that network as a catalogue reader.**
   - The organisation's administrator adds the network's address.
   - **The organisation must first be a registered participant,** vouched for by its registered operator (ADR-0193
     decisions 4–5). An organisation on an unregistered installation cannot connect; it can still build locally.
   - The organisation applies to join with the role that **uses** `network.certified_component` (the catalogue-reader
     role). Its identity and keys come from the directory entry (FED3).
   - The network's administrator approves in their own Task Inbox, as for any membership today.
   - The two sides then exchange trust: the network records the organisation's issuer, and the organisation pins the
     network's key.
   - Every request between them is signed with registered keys (FED5).
   - **Membership gives only read access to the catalogue:**
     - listings;
     - certificates;
     - status lists;
     - the key directory;
     - package downloads when the network hosts them.
   - It grants nothing else.

4. **Nothing is trusted because of where it came from.** Before showing an install button, and again at install time, the
   organisation's installation checks locally (ADR-0150 §6):
   - the package digest against the publisher's signed listing;
   - the publisher's key in the Trust Authority's directory (ADR-0193);
   - each certificate's signature, the certifier's mandate for that kind of certificate, and the certificate's status;
   - that the certificates meet the operator's policy and the organisation's own.

   If any check fails, the listing is shown with the reason and cannot be installed.

5. **Packages are fetched, checked, then copied into the organisation's file store.**
   - The listing says where the package is: the publisher, a mirror, or the source network.
   - The fetched copy is verified by its digest.
   - It is then stored in the organisation's own file store (ADR-0163), and the install record names the source it came
     from.
   - **Runs never reach back to the source**: an installed component keeps working if the source disappears.
   - The organisation's administrator accepts the licence and terms at install time.

6. **A component's identity is its publisher and id, not its source.**
   - **Same listing on two sources** (same publisher, id, version and digest): it is one entry, labelled with both sources.
   - **Same version with a different digest**: the installation **refuses it and flags it** as possible tampering.
   - **Same id from a different publisher**: it is a different component, shown with its publisher's name.

7. **Many marketplaces, chosen by the organisation.**
   - Any member whose role uses the listing type, **and who holds a marketplace accreditation** (decision 0), may run a
     marketplace (ADR-0150 §8). Examples:
     - a curated "urban air quality" store;
     - a state's approved list;
     - a vendor's shop.
   - A marketplace can combine listings from several sources. Its reviews and ratings are its own signed records, kept
     separate from the listings.
   - A marketplace can **present, never change,** a listing or a certificate.
   - The organisation chooses which **accredited** marketplaces appear in its Marketplace app. An unaccredited or
     suspended marketplace cannot be added. Whichever view it uses, installing still follows decision 0, decisions 4–5
     and the policies in decision 2.

8. **Reads fail closed; installed copies keep running** (FED7).
   - **If a source can't be reached,** nothing new can be installed or updated from it. Installed copies keep running.
   - **If a source's status list is older than the policy allows,** its installed components are flagged in
     Settings → Components and in the Operations app.
   - **If a revocation arrives from a certifier,** the installation acts on it according to the policy: warn, suspend, or
     uninstall after approval.

9. **Upgrades stay each organisation's own choice** (ADR-0163).
   - Updates from every source appear in the same Updates tab, with the same hold list.
   - Components from a remote source are **always pinned** to the installed version. The interim rule that an engine
     resolves the newest listing everywhere never applies across installations.

10. **Publishing.**
    - A publisher lists on its own source.
    - Appearing on another network is that network's decision, through its listing review.
    - Nobody can copy a listing onto a network in someone else's name: the publisher's signature travels with it.
    - Sharing with named organisations (D3c) is unchanged.

11. **Finding sources is by address for now** (FED8 stays deferred; ADR-0193 ships the Trust Authority's address and key
    with AirawatOS).
    - A source is added by its address, and its key fingerprint is confirmed through another channel, as with SSH host
      keys.
    - A directory of networks, and a root of trust above the networks, are a later ADR.

## What is built, in slices

| Slice | What | Where |
|---|---|---|
| S0 | Standards minimum: record type `platform.conformance_floor` (owned by airawatstandards); the marketplace-provider accreditation mandate; the first marketplace conformance suite; the default Marketplace tab accredited as the first marketplace; install refuses anything below the minimum. | platform-spec, conformance, network, app-host |
| S1 | Record types `platform.catalogue_source` and `platform.catalogue_policy`, filed by the platform domain owner (airawatstandards). Settings → Marketplace → Sources, with add and remove going through the Task Inbox. The local commons is seeded as the first source. | platform-spec, components (Settings) |
| S2 | Network: a catalogue-reader member from another installation (FED3); signed requests (FED5); the read-only catalogue feed, paged and fetched incrementally with `since` (listings, certificates, status lists, key directory), each item signed (FED7). | network |
| S3 | Marketplace app and app-host: read every active source, merge by publisher and id, label each listing with its source, show failed checks with their reason. Install: fetch, check the digest, copy into the file store, record the source. | components (Storefront), app-host |
| S4 | Status-list polling for each source, acting on the policy; Operations view for stale and unreachable sources. | app-host, scheduler |
| S5 | End-to-end test: a fresh installation on a new machine joins staging's commons and installs a simple app (Field Report). | ops |

## Acceptance tests

1. **A fresh installation can join staging's commons as a catalogue reader.**
   - It adds the source by address, with its fingerprint confirmed.
   - Staging's administrator approves the membership.
   - The Marketplace then shows staging's listings, labelled "Airawat commons (staging)".
2. **It can install a listed app.** The package is fetched, its digest and certificate are checked, and it lands in the
   organisation's file store. It still runs after staging is made unreachable.
3. **A listing whose digest was altered in transit is refused,** with the reason shown.
4. **A certificate revoked on staging is acted on** by the new installation within one polling period, according to its
   policy.
5. **An organisation cannot add a source the operator's policy forbids,** and cannot relax a certificate requirement the
   operator sets.
6. **Two sources listing the same publisher, id, version and digest show one entry.** The same version with a different
   digest is refused and flagged.
7. **Removing a source stops new installs and updates from it.** Installed copies stay, and are marked "source removed".
8. **A catalogue reader can do nothing else on the network.** Every non-catalogue call it makes is refused.
9. **Nobody can go below the standards minimum.**
   - A component without a valid platform-conformance certificate from an accredited certifier is shown by no accredited
     marketplace, and installing it is refused. Neither the operator nor the organisation can turn this off.
   - A marketplace that fails the marketplace conformance suite, or whose accreditation is suspended, cannot be added,
     and its view disappears from organisations that had it.
   - A new version of the minimum signed by airawatstandards is applied by every installation within one polling
     period.

## Safety notes

- **Exposing staging's network to another installation** means publishing only these paths, behind nginx, rate-limited:
  the membership application, signed catalogue reads and package downloads. Nothing else of staging becomes reachable.
- **Approving a remote organisation's membership is an authority change on the network.** So is trusting its issuer. Both
  are approved by the network's owner.

## Owner decisions (2027-01-02)

1. **Adding a source needs the operator's approval as well as the organisation's on a shared installation** (staging).
   On an organisation's own installation, the organisation's approval is enough.
2. **The default policy is the standards minimum** (decision 0) and nothing more; operators may add to it.
3. **Sources are pulled, with incremental reads.** Push (signed webhooks) may come later, for faster revocations.
4. **Keys are rotated by the network signing its new key with the old one** (ADR-0144 key snapshots), and each
   organisation confirms the change in its Task Inbox.
5. **A marketplace must remove a revoked component within one polling period** (at most 24 hours), or it fails its
   accreditation.

## Open questions (numbers as first proposed; 1, 2, 3, 5 and 6 settled above)

1. **Should adding a source need the operator's approval by default,** as well as the organisation's? Proposed: yes on
   shared installations (staging), no on an organisation's own installation.
2. **Settled by decision 0.** The default policy for a new installation is the standards minimum and nothing more;
   operators may add to it.
3. **Should sources pull, or also push?** Pulling, with incremental reads, is simpler. Push (signed webhooks) would make
   revocations arrive faster.
4. **How do mirrors work, and who pays for bandwidth** when a source hosts packages for many installations?
5. **How are a source's keys rotated?** They are pinned when the source is added. Proposed: the network signs its new key
   with the old one (ADR-0144 key snapshots), and the organisation confirms the change in the Task Inbox.
6. **How long may a marketplace take to remove a revoked component** before it fails its accreditation? Proposed: one
   polling period (at most 24 hours).
7. **Who accredits certifiers outside the platform level?** Domain owners accredit the certifiers for their own domain.
   For regulated domains, is the regulator always the one who mandates certifiers, or may it delegate that to a domain
   owner?
