# University Tenant: Organisation, Roles and Demonstration Users (DRAFT for owner review)

Date: 2026-12-03. Responds to brief §5 ([`00-implementation-instructions.md`](00-implementation-instructions.md)).
Status: **draft**. Nothing is created until the owner approves it.

## 0. How this is built (no new mechanisms)

| Layer | What it is | Mechanism (existing) | Where it lives |
|---|---|---|---|
| **Organisation units** | The university's structure and reporting lines | `org.org_unit` records with `parent` (any depth), unit heads; Org Setup app | The university's own records, in each environment |
| **Organisation roles** | The jobs in *this* university (`university.registrar`, …) | Organisation roles (ADR-0151, patch 83), immediate, each `acts_as` one shared role | Each university tenant |
| **Shared roles** | The cross-institution vocabulary (`education.registrar`, …) | Governed roles. The dev team drafts them in `university-dev` (ADR-0158 rule 4), then proposes them. The domain owner decides; for these domains that is the standards body. | The network, identical in all environments |
| **Postings** | Person × unit × role: where someone works and in what capacity | `org.posting` → a scoped role grant (org-rbac-engine `posting-apply`) | Each university tenant |
| **System permissions** | What someone may operate in the platform | `platform.tenant-admin`, app visibility by role (Org Setup → "Which roles see each app") | Each tenant |
| **Decision authority** | What someone may *decide*, up to what limit, alone or in committee | Today: the lifecycle step role + unit scope + `guard.compute` limits. Thresholds, delegation, segregation of duties and quorum come with gap **G-20** (Phase 3c). | Governance records in each tenant |

The brief asks to keep these three things apart: **organisation role** (your job), **system permission** (what you can
operate), and **decision authority** (what you can decide). Roles never imply limits. Limits are separate authority
records (G-20), so a Finance Approver's ceiling can change without changing anyone's role.

## 1. Organisation units (13 units, 42 sub-units)

Codes are stable identifiers; names are bilingual. The hierarchy *is* the reporting line: a unit's parent is the office
it reports to.

| Code | Unit (en / ar) | Kind | Parent (reports to) | Sub-units (kind) |
|---|---|---|---|---|
| `DU` | Demo University / الجامعة التجريبية | board | — | (root; Board of Trustees) |
| `LEAD` | University Leadership / قيادة الجامعة | office | `DU` | `LEAD-PRES` President's Office, `LEAD-PROV` Provost's Office, `LEAD-EXEC` Executive Administration (office) |
| `REG` | Registrar's Office / عمادة القبول والتسجيل | department | `LEAD-PROV` | `REG-ADM` Admissions, `REG-ENR` Enrolment, `REG-REC` Academic Records, `REG-EXM` Examinations (division) |
| `ACAD` | Academic Affairs / الشؤون الأكاديمية | department | `LEAD-PROV` | `ACAD-CUR` Curriculum, `ACAD-PLN` Academic Planning, `ACAD-ADM` Academic Administration (division) |
| `FAC` | Faculties and Schools / الكليات | department | `LEAD-PROV` | `FAC-ENG` Engineering, `FAC-SCI` Science, `FAC-BUS` Business, `FAC-HUM` Humanities (unit) |
| `SA` | Student Affairs / شؤون الطلاب | department | `LEAD-PROV` | `SA-SVC` Student Services, `SA-SCH` Scholarships, `SA-WEL` Welfare, `SA-GRV` Grievances (division) |
| `RES` | Research Office / مكتب البحث العلمي | department | `LEAD-PROV` | `RES-GRT` Research Grants, `RES-ETH` Ethics, `RES-PUB` Publications (division) |
| `LIB` | Library / المكتبة | department | `LEAD-PROV` | `LIB-SVC` Library Services, `LIB-RES` Academic Resources (division) |
| `FIN` | Finance Department / الإدارة المالية | department | `LEAD-EXEC` | `FIN-BUD` Budget, `FIN-AP` Accounts Payable, `FIN-AR` Accounts Receivable (division) |
| `PROC` | Procurement Department / إدارة المشتريات | department | `LEAD-EXEC` | `PROC-PUR` Purchasing, `PROC-TND` Tendering, `PROC-SUP` Supplier Management (division) |
| `HR` | Human Resources / الموارد البشرية | department | `LEAD-EXEC` | `HR-REC` Recruitment, `HR-EMP` Employee Services, `HR-PRF` Performance Management (division) |
| `CAMP` | Campus Operations / عمليات الحرم الجامعي | department | `LEAD-EXEC` | `CAMP-FAC` Facilities, `CAMP-MNT` Maintenance, `CAMP-ACC` Accommodation, `CAMP-INV` Inventory (division) |
| `IT` | Information Technology / تقنية المعلومات | department | `LEAD-EXEC` | `IT-SVC` IT Services, `IT-IAM` Identity Management, `IT-SEC` Security (division) |
| `QC` | Quality and Compliance / الجودة والامتثال | department | `LEAD-PRES` | `QC-ACR` Accreditation, `QC-REG` Regulatory Reporting, `QC-AUD` Internal Audit (division) |

Choices to confirm:
- Quality and Compliance reports to the **President**, not the Provost, so internal audit stays independent of the
  units it audits. Internal Audit could instead report to the Board (`DU`).
- Executive Administration (the administrative vice-presidency) heads Finance, Procurement, HR, Campus and IT. The
  academic units report to the Provost.
- Committees (Procurement Committee, Research Ethics Committee, Scholarship Committee) are **not units**. They are
  groups of people from several units, with authority defined in G-20 (quorum, membership).

## 2. Roles: organisation role → shared role

**Reuse rule:** a university role acts as a shared role in the domain that owns the work (finance, procurement, hr,
governance, infra). Only academic work gets new `education.*` roles. Those domains exist on the network but hold no
roles yet (finance has only `finance.programme-manager`), so every shared role below is a **new proposal**.

| # | Brief role | Organisation role (university tenant) | Acts as (shared, proposed) | Typical unit scope |
|---|---|---|---|---|
| 1 | University President | `university.president` | `education.president` | `DU` |
| 2 | Provost | `university.provost` | `education.provost` | `LEAD-PROV` and below |
| 3 | Dean | `university.dean` | `education.dean` | one faculty (`FAC-*`) |
| 4 | Registrar | `university.registrar` | `education.registrar` | `REG` |
| 5 | Admissions Officer | `university.admissions-officer` | `education.admissions-officer` | `REG-ADM` |
| 6 | Academic Administrator | `university.academic-administrator` | `education.academic-administrator` | `ACAD-ADM` or a faculty |
| 7 | Faculty Member | `university.faculty-member` | `education.faculty-member` | one faculty |
| 8 | Student | `university.student` | `education.student` | own records only |
| 9 | Student Services Officer | `university.student-services-officer` | `education.student-services-officer` | `SA-SVC`, `SA-WEL`, `SA-GRV` |
| 10 | Scholarship Officer | `university.scholarship-officer` | `education.scholarship-officer` | `SA-SCH` |
| 11 | Research Administrator | `university.research-administrator` | `education.research-administrator` | `RES` |
| 12 | Research Ethics Committee Member | `university.research-ethics-member` | `education.research-ethics-member` | ethics cases (committee) |
| 13 | Finance Officer | `university.finance-officer` | `finance.finance-officer` | `FIN` |
| 14 | Finance Approver | `university.finance-approver` | `finance.approver` | `FIN` (limits: G-20) |
| 15 | Procurement Officer | `university.procurement-officer` | `procurement.officer` | `PROC` |
| 16 | Procurement Committee Member | `university.procurement-committee-member` | `procurement.committee-member` | tenders (committee) |
| 17 | HR Officer | `university.hr-officer` | `org.hr-officer` (was `hr.officer`; `hr` is owned by labour, option A 2026-12-03) | `HR` |
| 18 | Facilities Manager | `university.facilities-manager` | `infra.facilities-manager` | `CAMP` |
| 19 | IT Administrator | `university.it-administrator` | `infra.it-administrator` | `IT` |
| 20 | Library Officer | `university.library-officer` | `education.library-officer` | `LIB` |
| 21 | Compliance Officer | `university.compliance-officer` | `governance.compliance-officer` | `QC-ACR`, `QC-REG` |
| 22 | Internal Auditor | `university.internal-auditor` | `governance.internal-auditor` | `QC-AUD` (read across all units) |
| 23 | University Administrator | *(system permission, not a job)* | `platform.tenant-admin` (exists) | the tenant |

**Proposed new shared roles (13 + 9 = 22 proposals):**
- **`education.*` (13, new domain):** president, provost, dean, registrar, admissions-officer,
  academic-administrator, faculty-member, student, student-services-officer, scholarship-officer,
  research-administrator, research-ethics-member, library-officer.
- **Other domains (9):** `finance.finance-officer`, `finance.approver`, `procurement.officer`,
  `procurement.committee-member`, `org.hr-officer` (was `hr.officer`), `infra.facilities-manager`, `infra.it-administrator`,
  `governance.compliance-officer`, `governance.internal-auditor`.
- The domain owner decides each one. No owner is set for these domains, so the standards body decides (you, as
  steward), in the Task Inbox / Networks → commons.

Points to confirm:
- **Students as a role, or as members?** Students are not staff. The platform already has a member path: an
  organisation's public site, registration and member roles (ADR-0136, patches 23–28). I suggest `education.student`
  as a **member role** (registration on `/t/university`, mobile OTP) rather than a staff login, so 10,000 students do
  not become staff accounts. The demo students below use it.
- **IT Administrator ≠ University Administrator.** The IT Administrator runs identity and access support, but does
  **not** get `platform.tenant-admin`. Only the University Administrator holds that.
- **Approver and committee roles carry no limits.** Limits and quorum are G-20 authority records. Until G-20, the
  lighthouse workflows route by role + unit only (stated in demos).

## 3. System permissions (what each role sees and may operate)

| Role group | Desktop apps (shelf, by role) | Platform permission |
|---|---|---|
| University Administrator | everything; Org Setup, Settings, Service Studio | `platform.tenant-admin` |
| Leadership (President, Provost, Dean) | University Home, Task Inbox, Knowledge, Visualize/Reports | none |
| Registrar & admissions, academic administration | Task Inbox, Services (case work), Knowledge, Docs/Sheets | none |
| Student Affairs, scholarship | Task Inbox, Services, Knowledge | none |
| Finance, procurement, HR | Task Inbox, Services, Sheets, Knowledge | none |
| Campus, IT, library | Task Inbox, Services, Knowledge | none |
| Compliance, internal audit | Task Inbox, Knowledge, Visualize/Reports; audit read across units | none (read grants by posting scope) |
| Students (members) | the university site `/t/university`: services, assistant, my requests | none |

The **University Home** and the **10 role workspaces** replace these shelves in Phase 7 (gap G-04).

## 4. Demonstration users (synthetic)

Usernames are global across organisations (identity), so they carry a prefix: **`du-`** in production and
**`du-stg-`** in staging. Development uses the dev team's own accounts, not demo users. The bootstrap creates
each one with a temporary password that must be changed at first sign-in. Names are invented; any resemblance is
accidental.

| User (production) | Name (synthetic) | Organisation role | Posting (unit) | Reports to |
|---|---|---|---|---|
| `du-president` | Dr Layla Haddad | president | `LEAD-PRES` | — (Board) |
| `du-provost` | Prof. Omar Al-Saadi | provost | `LEAD-PROV` | du-president |
| `du-vp-admin` | Ms Rana Khoury | *(head, Executive Administration)*: finance-approver | `LEAD-EXEC` | du-president |
| `du-dean-eng` | Prof. Karim Nassar | dean | `FAC-ENG` | du-provost |
| `du-dean-bus` | Prof. Hana Yousef | dean | `FAC-BUS` | du-provost |
| `du-registrar` | Mr Tariq Mansour | registrar | `REG` | du-provost |
| `du-admissions` | Ms Noor Al-Amin | admissions-officer | `REG-ADM` | du-registrar |
| `du-acad-admin` | Mr Sami Darwish | academic-administrator | `ACAD-ADM` | du-provost |
| `du-faculty-eng` | Dr Yara Saleh | faculty-member (+ research-ethics-member) | `FAC-ENG` | du-dean-eng |
| `du-faculty-bus` | Dr Daniel Okafor | faculty-member | `FAC-BUS` | du-dean-bus |
| `du-student-svc` | Ms Mariam Hassan | student-services-officer | `SA-SVC` | du-provost |
| `du-scholarship` | Mr Faisal Rahman | scholarship-officer | `SA-SCH` | du-student-svc |
| `du-research` | Dr Aisha Karimi | research-administrator (+ research-ethics-member) | `RES` | du-provost |
| `du-ethics` | Prof. Ibrahim Zaki | research-ethics-member | `RES-ETH` | du-research |
| `du-finance` | Mr Adel Shams | finance-officer | `FIN-AP` | du-vp-admin |
| `du-finance-appr` | Ms Salma Barakat | finance-approver | `FIN` | du-vp-admin |
| `du-procurement` | Mr Ziad Fares | procurement-officer | `PROC-PUR` | du-vp-admin |
| `du-proc-committee` | Ms Dina Habib | procurement-committee-member | `PROC-TND` | du-vp-admin |
| `du-hr` | Ms Leen Qasim | hr-officer | `HR-EMP` | du-vp-admin |
| `du-facilities` | Mr Hamza Odeh | facilities-manager | `CAMP-FAC` | du-vp-admin |
| `du-it` | Mr Rami Aziz | it-administrator | `IT-IAM` | du-vp-admin |
| `du-library` | Ms Joud Sabbagh | library-officer | `LIB-SVC` | du-provost |
| `du-compliance` | Ms Reem Jaber | compliance-officer | `QC-ACR` | du-president |
| `du-auditor` | Mr Nabil Haddad | internal-auditor | `QC-AUD` | du-president |
| `du-admin` | University Administrator | *(system)* `platform.tenant-admin` | `IT` | du-vp-admin |
| *(members)* `du-student-ug` | Ahmad Khalil (undergraduate, Arabic) | student | Engineering | — |
| *(members)* `du-student-pg` | Priya Menon (international postgraduate, English) | student | Business | — |
| *(members)* `du-student-sch` | Fatima Al-Zahra (scholarship applicant, Arabic) | student | Science | — |

Two people hold a second role (faculty member + ethics committee), so segregation-of-duties checks (G-20) have real
cases: a researcher must not approve their own ethics application.

## 5. Order of work once approved

1. **Draft** the 22 shared roles in `university-dev` (sandbox, immediate; ADR-0158 rule 4), and build the
   organisation-roles mapping and the unit records there. The dev team works and tests against the drafts.
2. **Propose** the shared roles (`propose: true`). You, as the standards body, approve them in the Task Inbox.
3. **Package** units, organisation roles (`acts_as`), app visibility and postings as the university configuration
   solution (contributions). **Install in staging**, run the access tests: each demo user sees only their own work,
   and a student sees only their own records. The university's QA certifies fitness.
4. **Promote to production** (manual and recorded until E3), then create the production demo users.

## 6. Decisions for the owner

1. The unit structure (§1), especially Quality and Compliance → President, and committees as groups, not units.
2. The shared role names and domains (§2), especially `infra.*` for facilities and IT, `governance.*` for compliance
   and audit, and new `education.*` for the academic roles.
3. Students as **member** roles on the university site rather than staff logins.
4. The username prefixes (`du-`, `du-stg-`) and the synthetic names.
