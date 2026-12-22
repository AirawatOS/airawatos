# Draft notifications: security incident 2026-12-20 (for the owner to review and send)

These are drafts. They are sent by the platform owner (you), not by Airawat tooling. Adjust names and contacts before sending.

---

## A. Organisations whose credentials were used for other organisations (bmc; airawat platform)

**Subject:** AirawatOS staging: your component installation was used for runs requested by other organisations (Aug–Sep 2026)

Dear [administrator],

During a security review on 20 December 2026 we found a defect in the AirawatOS staging scheduler. When an organisation requested a component it had not installed, the scheduler could use **another organisation's installation of that component, and its run credential**.

**What involved your organisation:**
- **bmc:** your installation of `osm-roads` (OpenStreetMap road features) and `city-baseline` ran on behalf of new-delhi, kmc, amritsar, nashik and lucknow between 27 August and 9 September 2026.
- **airawat:** your installation of `embed-chunks` ran on behalf of kmc on 19–21 August 2026.

**What we know:**
- The runs wrote data only into the requesting organisation's own area. The data was public road data, and section embeddings of kmc's own documents.
- We found no copying of your organisation's data to another organisation.
- **Read activity is not logged on staging**, so we cannot prove which records these runs read using your credential. The components involved are not designed to read other organisations' data.

**What we have done:**
- On 20 December the defect was fixed and deployed. A run now uses only the requesting organisation's own installation, and runs can no longer be triggered from undeclared services.
- Security regression tests pass.
- Logs and a database copy are preserved.

**What we ask of you:**
- Reinstall these components to issue new credentials and cancel the old ones (Marketplace → component → Uninstall → Install): `osm-roads` and `city-baseline` (bmc), `embed-chunks` (airawat).
- We will then confirm that the old credentials are refused.

Contact: [owner contact]

---

## B. Organisations into which records were written by another organisation's installation (new-delhi, kmc, amritsar, nashik, lucknow)

**Subject:** AirawatOS staging: records in your area were written by a run using another organisation's installation (Aug–Sep 2026)

Dear [administrator],

During a security review on 20 December 2026 we found a defect in the AirawatOS staging scheduler. Runs requested for your organisation could execute using another organisation's installation and credential, where your organisation had not installed the component itself.

**Effect on your organisation:**

| Organisation | Records | Content | Dates |
|---|---|---|---|
| new-delhi | 234,360 | OpenStreetMap road features | 4–6 Sep |
| kmc | 36,063 + 4,046 | road features; embeddings of kmc's own document sections | 19–21 Aug, 27 Aug |
| amritsar | 20,793 | road features | 9 Sep |
| nashik | 16,645 | road features | 27 Aug |
| lucknow | 990 | road features | 2 Sep |

**What we know:**
- The records sit in your organisation's own area.
- Their content comes from public sources (OpenStreetMap), or from your own documents (kmc).
- They were **not authorised by an installation of yours**.
- We have **not deleted** anything.

**Your choice for these records:**
1. **Keep them,** with a provenance note recording the incident.
2. **Re-create them** under your own installation (you now have `osm-roads` installed), then retire the old ones.

We will act only on your decision.

**Fix:** deployed on 20 December and tested.

Contact: [owner contact]

---

## C. Internal note (owner / KMC)

**Regulatory or contractual notification** (for example, data-processing terms with KMC) is for the owner and the institutions to assess. The facts above, `security-incident-20261220.md` and the preserved evidence (`/data/backups/incident-20261220/`) support that assessment.
