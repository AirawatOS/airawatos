# Implementation Instructions: University Tenant on AirawatOS

> Source brief from the product owner, saved verbatim on 2026-12-03 for reference. The implementation plan that
> responds to it is [`01-implementation-plan.md`](01-implementation-plan.md).

## 1. Objective

Set up a new tenant for a university on the existing version of AirawatOS.

The objective is to demonstrate how AirawatOS can function as an institutional operating system for a higher-education organisation by configuring and implementing 60 AI-enabled business processes across multiple institutional functions.

The implementation should demonstrate how the Information, Intelligence, Governance and Execution capabilities of AirawatOS can be composed to realise institutional workflows, AI agents, decision-support systems and governed actions.

This is also an exercise in validating the architectural completeness, configurability, composability and extensibility of AirawatOS.

Do not build a separate university management application or an independent Agentic AI platform.

Use the existing AirawatOS architecture, abstractions, components, APIs, configuration mechanisms, runtime and user interfaces wherever possible.

---

## 2. Understand the Existing AirawatOS Implementation

Before implementing any university-specific functionality, thoroughly inspect the existing repository.

Understand the current implementation of:

- Tenant creation, isolation and management.
- Identity, users, roles and organisational structures.
- Information Plane.
- Intelligence Plane.
- Governance Plane.
- Execution Plane.
- Kernel and shared platform services.
- Component Registry and component lifecycle.
- Information providers, drivers and enterprise adapters.
- Agent and intelligence components.
- Policy, authority and constraint mechanisms.
- Tasks, workflows, cases and plans.
- Governed actions and execution mechanisms.
- Events, evidence, effects, provenance and audit.
- Configuration schemas.
- Component SDK.
- Studio and existing configuration interfaces.
- Runtime and deployment mechanisms.
- Existing tenants, demonstration applications and seed data.
- Testing and evaluation infrastructure.

Use the actual terminology, abstractions, schemas and contracts implemented in the repository.

Do not assume that every conceptual capability described in this specification is already implemented.

Create a capability assessment classifying each requirement into one of four categories.

| Category | Description |
|---|---|
| Available | Already supported and can be configured directly. |
| Partially available | Existing capability requires enhancement. |
| Missing reusable capability | Requires a generic AirawatOS component or platform enhancement. |
| Tenant-specific configuration | Requires university-specific configuration or data. |

Document the assessment before commencing substantial implementation.

Inspect existing repository instructions, including CLAUDE.md and relevant architecture documents. Follow established coding conventions and preserve backward compatibility with existing tenants.

---

## 3. Implementation Principles

Follow these principles throughout the implementation.

### 3.1 Configuration over custom development

University business processes should be implemented predominantly through configuration and composition of existing AirawatOS components.

Do not create separate hardcoded services, APIs, agents or user interfaces for every university business process.

### 3.2 Separation of platform and tenant

Generic capabilities must remain part of AirawatOS.

University-specific entities, policies, workflows, prompts, roles, configurations and demonstration data must belong to the university tenant.

Do not introduce university-specific assumptions into the AirawatOS kernel or shared runtime.

### 3.3 Reuse before development

Before implementing a new capability:

1. Check whether an existing component can be reused.
2. Check whether existing components can be composed.
3. Check whether the requirement can be addressed through configuration.
4. If not, identify the missing reusable capability.
5. Implement the capability using existing platform extension mechanisms.

Modify the kernel or core abstractions only when necessary, documenting the architectural justification and impact on existing functionality.

### 3.4 Deterministic where possible, AI where necessary

Use deterministic rules for calculations, eligibility, validations, permissions and predictable workflows.

Use AI for activities requiring contextual understanding, natural language processing, document interpretation, recommendations, reasoning and exception analysis.

Use appropriate specialised algorithms for scheduling, optimisation and predictive analytics rather than assuming that an LLM should perform every intelligence function.

### 3.5 Autonomy does not confer authority

An AI agent may recommend or propose an action, but it must not acquire authority merely because it can reason about or execute the action.

Every consequential action must be governed by institutional authority, permissions, constraints and applicable policies.

### 3.6 Existing systems remain systems of record

AirawatOS must not unnecessarily replicate or replace enterprise systems.

Where institutional information is maintained by an external system, access it through appropriate information providers, adapters or governed tools.

### 3.7 Tenant isolation

University configurations, users, institutional information, knowledge, policies, credentials, execution state and audit records must be appropriately isolated from other tenants.

---

## 4. Set Up a University Tenant

Create a new demonstration tenant.

Suggested tenant configuration:

| Attribute | Value |
|---|---|
| Tenant ID | university |
| Tenant Name | Demo University |
| Institution Type | Higher Education |
| Region | Middle East |
| Supported Languages | English and Arabic |
| Default Language | English |

Use the actual tenant configuration mechanism supported by AirawatOS.

All institutional information should be synthetic and intended for demonstration purposes. Do not use real student, employee or financial information.

Make tenant setup repeatable and idempotent.

Where supported, create a tenant package or seed configuration that allows the entire university tenant to be recreated without manual database modifications.

Do not hardcode country-specific academic regulations, tax rules, employment regulations or data-residency requirements. These should be configurable institutional parameters.

---

## 5. Configure the Institutional Structure

### 5.1 Organisational Units

Configure an illustrative university organisational structure.

| Organisational Unit | Sub-units or functions |
|---|---|
| University Leadership | President, Provost, Executive Administration |
| Registrar's Office | Admissions, Enrolment, Academic Records, Examinations |
| Academic Affairs | Curriculum, Academic Planning, Academic Administration |
| Faculties and Schools | Engineering, Science, Business, Humanities |
| Student Affairs | Student Services, Scholarships, Welfare, Grievances |
| Research Office | Research Grants, Ethics, Publications |
| Finance Department | Budget, Accounts Payable, Accounts Receivable |
| Procurement Department | Purchasing, Tendering, Supplier Management |
| Human Resources | Recruitment, Employee Services, Performance Management |
| Campus Operations | Facilities, Maintenance, Accommodation, Inventory |
| Information Technology | IT Services, Identity Management, Security |
| Library | Library Services, Academic Resources |
| Quality and Compliance | Accreditation, Regulatory Reporting, Internal Audit |

Represent organisational hierarchy, reporting relationships and functional responsibilities using existing AirawatOS mechanisms.

### 5.2 Institutional Roles

Configure representative roles, including:

- University President.
- Provost.
- Dean.
- Registrar.
- Admissions Officer.
- Academic Administrator.
- Faculty Member.
- Student.
- Student Services Officer.
- Scholarship Officer.
- Research Administrator.
- Research Ethics Committee Member.
- Finance Officer.
- Finance Approver.
- Procurement Officer.
- Procurement Committee Member.
- HR Officer.
- Facilities Manager.
- IT Administrator.
- Library Officer.
- Compliance Officer.
- Internal Auditor.
- University Administrator.

Distinguish organisational roles, system permissions and institutional decision-making authority.

A person's authority may depend on their organisational unit, assigned responsibilities, applicable policies and the context of a particular action.

### 5.3 Demonstration Users

Create representative synthetic users for the institutional roles.

Ensure that different users can access only the information, workflows, tasks, recommendations and actions relevant to their responsibilities.

Use the existing identity and authentication mechanisms.

---

## 6. Configure the Information Plane

### 6.1 Institutional Information Entities

Configure or register the following institutional information entities using existing AirawatOS information abstractions.

| Domain | Information Entities |
|---|---|
| Organisation | Organisation, Department, School, Role, Position |
| Students | Student, StudentApplication, StudentProfile, Enrolment, AcademicRecord |
| Academics | Programme, Course, CourseOffering, Semester, AcademicCalendar, Attendance, Grade, Examination |
| Student Services | ServiceRequest, Grievance, Scholarship, ScholarshipApplication, AccommodationRequest |
| Faculty and HR | Employee, FacultyMember, EmploymentRecord, LeaveRequest, Candidate, TrainingProgramme |
| Research | ResearchProject, ResearchProposal, Grant, Publication, EthicsApplication |
| Finance | Budget, BudgetAllocation, Invoice, PaymentRequest, ExpenseClaim, FinancialTransaction |
| Procurement | Supplier, PurchaseRequisition, PurchaseOrder, GoodsReceipt, Tender, Bid |
| Campus Operations | Asset, Facility, Room, MaintenanceRequest, InventoryItem |
| IT | ITServiceRequest, Incident, AccessRequest, UserAccount |
| Governance | Policy, Regulation, ComplianceRequirement, AccreditationRequirement, AuditObservation |

These are conceptual entities, not an instruction to create a separate database table for every entity.

Determine which entities should be represented as:

- Tenant-maintained information.
- External system information.
- Reference data.
- Document-based information.
- Derived information.
- Runtime or workflow state.

Define appropriate schemas, relationships, identifiers, information ownership and provenance using existing platform capabilities.

### 6.2 Institutional Knowledge Sources

Configure representative knowledge collections for:

| Knowledge Collection | Example Contents |
|---|---|
| Admissions | Programme brochures, application requirements and admission policies |
| Academic Affairs | Academic regulations, course handbooks, credit and progression policies |
| Student Services | Student handbook, service policies and grievance procedures |
| Scholarships | Scholarship schemes, eligibility criteria and award policies |
| Finance | Financial delegation rules, reimbursement and payment policies |
| Procurement | Procurement policies, supplier requirements and tender guidelines |
| Human Resources | Employment policies, leave rules and employee handbook |
| Research | Grant guidelines, research policies and ethics requirements |
| Campus Operations | Facility policies, accommodation guidelines and maintenance procedures |
| Governance and Compliance | Institutional regulations, accreditation standards and audit procedures |

Generate representative synthetic documents to demonstrate knowledge ingestion and retrieval.

Include some bilingual English and Arabic examples where supported.

Knowledge retrieval must enforce source permissions and provide references to authoritative information.

Where knowledge is missing, outdated, contradictory or insufficient, the system should indicate this and route the issue for appropriate review rather than inventing institutional policy.

---

## 7. Configure Enterprise Systems and Integration

A university will typically operate multiple enterprise systems.

Represent the following ten logical enterprise systems.

| System | Primary Responsibilities |
|---|---|
| Student Information System | Student records, enrolment, attendance, grades and academic progression |
| Admissions and CRM | Applications, enquiries, admission decisions and offers |
| Learning Management System | Courses, learning activities and assessments |
| Finance and ERP | Budgets, fees, invoices, payments and financial records |
| HRMS | Employees, recruitment, leave, employment and payroll records |
| Procurement System | Suppliers, purchase requisitions, purchase orders and tenders |
| Research Management System | Grants, research projects, publications and ethics applications |
| Document Management System | Institutional policies, documents and supporting evidence |
| Facilities and IT Management System | Facilities, assets, maintenance, inventory and IT incidents |
| Library Management System | Catalogue, borrowing and academic resources |

Also assess shared identity, email and notification capabilities.

### 7.1 Simulated Enterprise Systems

Real university enterprise systems are not currently available for this demonstration.

Implement simulated enterprise systems or mock adapters using the existing AirawatOS integration framework.

The simulated systems should:

- Expose realistic information retrieval and transaction APIs.
- Maintain appropriate synthetic records and transaction state.
- Support read and write operations where applicable.
- Simulate success, validation errors, authorisation failures and temporary failures.
- Support repeatable testing.
- Be replaceable with real enterprise adapters without requiring fundamental changes to process configurations.

Clearly distinguish simulated enterprise integrations from actual external system integrations.

### 7.2 Register Reusable Enterprise Operations

Define reusable business operations rather than creating process-specific integrations.

Examples:

| Enterprise System | Representative Operations |
|---|---|
| Student Information System | GetStudent, GetAcademicRecord, GetAttendance, GetEnrolment, UpdateStudentRecord |
| Admissions | GetApplication, SearchApplications, UpdateApplicationStatus, CreateAdmissionOffer |
| LMS | GetCourse, GetLearningActivity, GetAssessmentResults |
| Finance | GetBudget, CheckBudgetAvailability, GetInvoice, GetPaymentStatus, CreatePaymentRequest |
| HRMS | GetEmployee, GetLeaveBalance, GetCandidate, CreateEmployeeRecord |
| Procurement | GetSupplier, GetPurchaseOrder, GetGoodsReceipt, CreatePurchaseRequisition |
| Research | GetGrant, GetResearchProject, CreateGrantApplication, GetPublicationRecords |
| Document Management | SearchDocuments, GetDocument, GetDocumentMetadata |
| Facilities and IT | GetAsset, CheckRoomAvailability, CreateMaintenanceRequest, CreateITServiceRequest |
| Library | SearchCatalogue, GetResourceAvailability, GetBorrowingRecord |

These are illustrative logical operation names. Use existing platform conventions for actual identifiers and API definitions.

Maintain an enterprise capability catalogue describing input schemas, output schemas, permissions, validation requirements, side effects, transaction limits, idempotency, errors and retry behaviour.

Ensure that enterprise operations can be reused across multiple business processes.

---

## 8. Configure Reusable Intelligence Components

Identify or implement reusable intelligence capabilities required across university business processes.

| Intelligence Capability | Description |
|---|---|
| Knowledge Retrieval | Retrieve authoritative institutional information and generate grounded responses. |
| Document Extraction | Convert unstructured documents into structured information. |
| Document Classification | Identify document type, category and purpose. |
| Document Verification | Identify missing information, inconsistencies and potential discrepancies. |
| Eligibility Assessment | Evaluate information against configured eligibility rules. |
| Policy Interpretation | Identify applicable institutional policies and explain their implications. |
| Classification and Routing | Categorise requests and identify responsible institutional units. |
| Recommendation | Generate contextual recommendations based on available information. |
| Matching and Reconciliation | Match records and identify inconsistencies across systems. |
| Summarisation | Summarise documents, cases, feedback and institutional information. |
| Anomaly Detection | Identify deviations, unusual transactions or operational exceptions. |
| Evidence Assessment | Compare supporting evidence against defined requirements. |
| Scheduling and Optimisation | Generate feasible schedules based on constraints. |
| Predictive Analytics | Generate risk estimates or forecasts where suitable data and models are available. |
| Report Generation | Assemble structured reports from authorised information sources. |

For each capability, determine whether it should be represented as an AI agent, model, rule, analytical component, deterministic function or specialised solver.

Use existing Intelligence Plane and component mechanisms.

Do not create one independent AI agent for every business process when reusable intelligence components can be composed.

Where predictive models are not available or have not been trained and validated, use clearly identified illustrative rule-based or synthetic-data demonstrations. Do not present such outputs as validated predictions.

---

## 9. Configure Governance and Institutional Authority

### 9.1 Institutional Policies

Configure illustrative policies covering:

- Admissions eligibility.
- Academic progression.
- Scholarship eligibility.
- Attendance requirements.
- Financial delegation of authority.
- Procurement thresholds.
- Expense reimbursement.
- Employee leave entitlement.
- Recruitment and employment approvals.
- Research ethics approval.
- Research grant expenditure.
- Information access.
- Institutional data retention.
- AI autonomy and human oversight.

Use synthetic institutional policies that can be modified through tenant configuration.

### 9.2 Institutional Authority

Represent institutional authority independently of the intelligence components that generate recommendations.

Examples:

| Institutional Action | Authorised Actor |
|---|---|
| Approve admission | Registrar or delegated Admissions Officer |
| Approve scholarship | Authorised Scholarship Committee |
| Approve academic progression exception | Authorised Academic Officer |
| Approve research ethics application | Research Ethics Committee |
| Approve purchase requisition | Designated Financial or Procurement Approver |
| Approve payment | Authorised Finance Approver |
| Approve employment decision | Authorised HR and institutional officers |
| Grant privileged IT access | Authorised IT or Security Administrator |

Where supported, model contextual authority, delegation, thresholds, segregation of duties and multi-stage approvals.

### 9.3 Agent Autonomy

Configure autonomy boundaries for intelligence components and actions.

| Level | Permitted Behaviour |
|---|---|
| L0 | Retrieve and present authorised information. |
| L1 | Analyse information and generate recommendations. |
| L2 | Prepare an action or transaction for review. |
| L3 | Execute an action following authorised approval. |
| L4 | Execute bounded actions autonomously within explicitly authorised constraints. |

Autonomy must be evaluated at the action level.

For example, a finance agent may autonomously retrieve invoice information and identify discrepancies but must not initiate payment without the required authority and approval.

Where possible, use deterministic policy enforcement outside the LLM execution path.

---

## 10. Configure the Execution Plane

Use existing execution abstractions to configure institutional processes.

Depending on the nature of the process, use appropriate combinations of:

- Tasks.
- Workflows.
- Cases.
- Plans.
- Human approvals.
- Intelligence invocations.
- Deterministic rules.
- Governed actions.
- Enterprise operations.
- Events.
- Notifications.
- Exception handling.
- Evidence and effects.

Support different execution patterns.

| Execution Pattern | Example |
|---|---|
| User-initiated request | Student requests a transcript. |
| Event-triggered process | New admission application is submitted. |
| Scheduled process | Daily attendance monitoring. |
| Long-running workflow | Employee onboarding. |
| Human-approved action | Scholarship approval and award. |
| Exception-driven case | Invoice discrepancy resolution. |
| Monitoring and intervention | Budget utilisation monitoring. |
| Multi-system coordination | Student enrolment and account provisioning. |

Use existing runtime capabilities to manage execution state, retries, timeouts, failure handling and recovery.

Ensure that consequential enterprise transactions are idempotent where applicable and that partial execution failures can be identified and reconciled.

---

## 11. Configure 60 University Business Processes

Implement the following reference portfolio.

The complexity classifications are initial planning assumptions. Refine them based on actual platform capabilities and process boundaries.

### 11.1 Admissions and Enrolment

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-001 | Admissions enquiry management | Grounded answers to prospective student enquiries | Simple |
| UNI-002 | Programme recommendation | Contextual recommendations of eligible academic programmes | Medium |
| UNI-003 | Application completeness verification | Identification of missing information and documents | Simple |
| UNI-004 | Academic credential verification | Extracted credentials and verification findings | Medium |
| UNI-005 | Admission eligibility assessment | Eligibility assessment against institutional rules | Medium |
| UNI-006 | Admission application processing | Coordinated assessment, recommendation and authorised admission decision | Complex |
| UNI-007 | Admission offer management | Approved offers issued and acceptance tracked | Medium |
| UNI-008 | Student enrolment and onboarding | Coordinated registration, fee verification and account provisioning | Complex |

### 11.2 Student Services and Welfare

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-009 | Student policy and services assistant | Grounded answers about university services and policies | Simple |
| UNI-010 | Student service request management | Requests classified, routed and tracked | Medium |
| UNI-011 | Certificate and transcript requests | Validated requests and authorised issuance initiation | Medium |
| UNI-012 | Scholarship discovery | Relevant scholarship opportunities identified | Simple |
| UNI-013 | Scholarship application processing | Eligibility assessment, verification, approval and award initiation | Complex |
| UNI-014 | Student grievance management | Grievances classified, assigned and tracked to resolution | Medium |
| UNI-015 | Student attendance alerts | Attendance exceptions identified and notifications generated | Simple |
| UNI-016 | Student retention and early intervention | Risk indicators and recommendations for human-led support | Complex |
| UNI-017 | Hostel and accommodation allocation | Allocation recommendations based on eligibility and availability | Medium |

### 11.3 Academic Administration

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-018 | Academic regulations assistant | Grounded answers about academic rules and requirements | Simple |
| UNI-019 | Course registration assistance | Registration recommendations and prerequisite validation | Medium |
| UNI-020 | Academic timetable generation | Feasible timetable recommendations subject to constraints | Complex |
| UNI-021 | Examination eligibility verification | Eligibility determined against configured examination rules | Medium |
| UNI-022 | Examination scheduling | Coordinated examination, room and invigilator schedules | Complex |
| UNI-023 | Grade submission validation | Missing, invalid or inconsistent grade submissions identified | Simple |
| UNI-024 | Academic progression assessment | Credit completion and academic progression assessed | Medium |
| UNI-025 | Course feedback analysis | Feedback summarised and recurring issues identified | Simple |
| UNI-026 | Curriculum and accreditation mapping | Course and programme outcomes mapped to requirements | Complex |

### 11.4 Faculty and Research Administration

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-027 | Research funding opportunity discovery | Relevant funding opportunities identified | Simple |
| UNI-028 | Research proposal compliance assessment | Proposal compliance gaps and recommendations identified | Medium |
| UNI-029 | Research grant application management | Proposal preparation, budget review and authorised submission coordinated | Complex |
| UNI-030 | Research grant expenditure monitoring | Expenditure compared against grant conditions | Medium |
| UNI-031 | Research ethics application processing | Applications assessed and routed to authorised committee members | Complex |
| UNI-032 | Research publications and impact reporting | Publication and research indicators consolidated | Simple |
| UNI-033 | Faculty workload assessment | Teaching, research and administrative workload analysed | Medium |
| UNI-034 | Research progress reporting | Project progress and deliverables consolidated | Simple |

### 11.5 Finance and Procurement

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-035 | Invoice information extraction | Structured invoice information extracted from documents | Simple |
| UNI-036 | Invoice verification and reconciliation | Invoices matched against purchase orders and goods receipts | Medium |
| UNI-037 | Payment request processing | Payment requests validated and routed for approval | Medium |
| UNI-038 | Employee expense reimbursement | Expense claims verified against reimbursement policies | Medium |
| UNI-039 | Budget variance analysis | Significant expenditure deviations identified and explained | Simple |
| UNI-040 | Purchase requisition processing | Requisitions validated against budget and procurement policies | Medium |
| UNI-041 | Supplier onboarding and verification | Supplier documents and registration requirements verified | Medium |
| UNI-042 | Procurement bid evaluation | Structured bid comparison and recommendations for authorised reviewers | Complex |

### 11.6 Human Resources

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-043 | Employee HR policy assistant | Grounded answers about employment policies and benefits | Simple |
| UNI-044 | Leave request assistance | Leave eligibility and exceptional requests identified | Simple |
| UNI-045 | Recruitment application assessment | Candidate qualifications extracted and eligibility assessed for human review | Medium |
| UNI-046 | Employee onboarding | Coordinated HR, payroll, IT access and facilities activities | Complex |
| UNI-047 | Employee record update processing | Validated and authorised employee information updates | Medium |
| UNI-048 | Employee learning and development recommendations | Role-based training recommendations generated | Simple |
| UNI-049 | Performance appraisal administration | Evidence consolidated and appraisal workflow supported | Medium |

### 11.7 Facilities, IT and Campus Operations

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-050 | Campus maintenance request management | Requests classified, prioritised and assigned | Medium |
| UNI-051 | Preventive maintenance scheduling | Maintenance schedules recommended using asset information | Medium |
| UNI-052 | Room and facility booking | Availability checked and booking conflicts resolved | Medium |
| UNI-053 | IT helpdesk and incident management | Common issues diagnosed and incidents routed | Medium |
| UNI-054 | Inventory replenishment alerts | Stock shortages identified and replenishment recommended | Simple |
| UNI-055 | Library services assistant | Academic resources and library information discovered | Simple |

### 11.8 Institutional Governance and Compliance

| ID | Business Process | Expected Outcome | Complexity |
|---|---|---|---|
| UNI-056 | Institutional policy change monitoring | Policy changes identified and affected stakeholders notified | Simple |
| UNI-057 | Regulatory reporting | Required institutional information collected and validated | Medium |
| UNI-058 | Accreditation evidence management | Evidence mapped to accreditation requirements and gaps identified | Complex |
| UNI-059 | Executive briefing preparation | Institutional indicators consolidated into leadership briefings | Simple |
| UNI-060 | Internal audit observation tracking | Audit findings classified and corrective actions monitored | Medium |

### Portfolio Summary

| Complexity | Processes |
|---|---:|
| Simple | 20 |
| Medium | 28 |
| Complex | 12 |
| Total | 60 |

All 60 processes must be represented in the university tenant's process catalogue.

A process must not be marked as implemented merely because its catalogue entry, description or agent prompt exists.

Each process must have executable configurations, appropriate information sources, intelligence components, governance controls, execution mechanisms and test scenarios.

Where processes overlap, reuse the same underlying capabilities. For example, application completeness verification, credential verification and eligibility assessment should also be reusable stages within admission application processing.

Do not duplicate these capabilities.

---

## 12. Establish a Standard Process Specification

For every business process, create a structured specification using the existing AirawatOS configuration schemas.

The specification should describe:

| Section | Content |
|---|---|
| Identity | Process ID, name, description and version |
| Ownership | Responsible organisational unit and process owner |
| Objective | Institutional outcome expected from the process |
| Trigger | User request, event, schedule or another process |
| Information | Required information entities, knowledge sources and access policies |
| Intelligence | Agents, models, rules, analytical components and tools |
| Governance | Institutional authority, policies, permissions and constraints |
| Execution | Workflow, tasks, cases, actions and enterprise operations |
| Human Oversight | Required decisions, approvals and exception handling |
| Experience | User interactions, forms, conversations and notifications |
| Evidence | Information supporting recommendations, decisions and actions |
| Effects | Expected changes to institutional or enterprise system state |
| Observability | Execution traces, operational metrics and audit |
| Evaluation | Functional, AI, security and business acceptance scenarios |
| Lifecycle | Configuration version, deployment and release status |

Do not introduce a parallel process-definition format if AirawatOS already provides appropriate abstractions.

Where information must be represented across multiple component definitions, compose those definitions using existing mechanisms.

---

## 13. First Implement Six Lighthouse Processes

Do not attempt to implement all 60 processes independently.

First establish six representative processes end to end.

### Lighthouse 1: Student Policy and Services Assistant

Process ID: UNI-009

Demonstrate:

- Institutional knowledge ingestion.
- Information access control.
- RAG and grounded responses.
- Source citations.
- English and Arabic interactions where supported.
- Handling of insufficient information.
- AI evaluation and observability.

### Lighthouse 2: Invoice Information Extraction

Process ID: UNI-035

Demonstrate:

- Document ingestion.
- OCR where required.
- Structured information extraction.
- Schema validation.
- Confidence and exception handling.
- Reusable intelligence components.
- Evaluation against expected structured outputs.

### Lighthouse 3: Student Grievance Management

Process ID: UNI-014

Demonstrate:

- User-initiated case creation.
- AI classification.
- Organisational routing.
- Human tasks.
- Authority and assignment.
- Escalation.
- Status tracking.
- Notifications and audit.

### Lighthouse 4: Invoice Verification and Reconciliation

Process ID: UNI-036

Demonstrate:

- Integration with multiple enterprise operations.
- Retrieval of invoices, purchase orders and goods receipts.
- Deterministic matching and financial validation.
- AI-assisted discrepancy analysis.
- Exception creation and human review.
- Evidence and provenance.

### Lighthouse 5: Scholarship Application Processing

Process ID: UNI-013

Demonstrate:

- Application and document processing.
- Student information retrieval.
- Deterministic eligibility rules.
- AI-assisted document assessment.
- Institutional policies and authority.
- Human-approved decisions.
- Governed financial actions.
- Evidence, effects and audit.

### Lighthouse 6: Employee Onboarding

Process ID: UNI-046

Demonstrate:

- Long-running workflow execution.
- Multi-system coordination.
- HRMS and identity integration.
- Human tasks and approvals.
- IT account provisioning.
- Access requests and facilities allocation.
- Partial execution failures.
- Retry, reconciliation and completion tracking.

Complete these lighthouse implementations through the existing runtime and user experience.

Use them to identify missing reusable capabilities.

Address platform gaps through generic extensions rather than university-specific workarounds.

---

## 14. Establish Reusable Process Templates

Following the lighthouse implementations, establish reusable implementation patterns.

| Template | Applicable Processes |
|---|---|
| Knowledge Assistant | Admissions, student services, academic regulations, HR, library |
| Document Processing | Invoices, certificates, applications, receipts |
| Eligibility Assessment | Admissions, scholarships, examinations |
| Verification Workflow | Credentials, suppliers, expenses |
| Request and Case Management | Grievances, maintenance, IT incidents |
| Approval Workflow | Finance, procurement, academic and HR processes |
| Reconciliation | Invoices, payments and research expenditure |
| Multi-system Onboarding | Student and employee onboarding |
| Scheduling and Optimisation | Academic timetables, examinations, facilities |
| Proactive Monitoring | Attendance, budgets, inventory and policy changes |
| Evidence Assessment | Accreditation, audit and research ethics |
| Recommendation | Programmes, scholarships, research grants and training |
| Reporting | Research, compliance and executive reporting |

Implement the remaining processes by configuring and composing these templates and shared intelligence components.

Every time new application code appears necessary, assess whether the requirement represents a missing reusable platform capability.

Document the decision.

---

## 15. Configure the University User Experience

Use the existing AirawatOS Studio, workspace, application framework or user experience capabilities.

Create a university-specific experience without building an independent frontend architecture.

### 15.1 University Home

Provide a tenant home page containing:

- University overview.
- Available institutional functions.
- Business process catalogue.
- AI assistants and intelligence capabilities.
- My tasks.
- Pending approvals.
- Active cases and workflows.
- Notifications.
- Relevant operational indicators.

### 15.2 Role-Based Workspaces

Configure representative workspaces for:

| Workspace | Capabilities |
|---|---|
| Student | Student services, academic information, applications and requests |
| Faculty | Academic activities, research support and institutional tasks |
| Registrar | Admissions, enrolment, academic records and approvals |
| Finance Officer | Invoices, reconciliation, budgets and payment requests |
| Procurement Officer | Purchase requests, suppliers and bid evaluation |
| HR Officer | Recruitment, employee services and onboarding |
| Research Administrator | Grants, research projects and ethics applications |
| Campus Operations | Facilities, maintenance, inventory and IT services |
| University Leadership | Institutional indicators, briefings, risks and exceptions |
| University Administrator | Tenant configuration, components, policies and operational management |

Users should be able to discover and initiate authorised processes, inspect relevant information, receive intelligence outputs and complete assigned tasks.

### 15.3 Process Catalogue

Provide a catalogue containing all 60 business processes.

For each process, display its:

- Name and institutional function.
- Description and objective.
- Complexity.
- Responsible role.
- Trigger or invocation mechanism.
- Implementation status.
- Required components and enterprise capabilities.
- Execution and evaluation status.

Where supported, allow authorised administrators to inspect the process configuration and relationships between its components.

### 15.4 Configuration Studio

Use and enhance the existing Studio capabilities so that authorised users can configure:

- Information sources.
- Intelligence components.
- Agent instructions.
- Rules.
- Institutional policies.
- Authority.
- Workflows and tasks.
- Enterprise tools.
- User interactions.
- Evaluation scenarios.
- Deployment configurations.

The objective is to demonstrate that a new university business process can be introduced without modifying application or runtime code when the required reusable capabilities are available.

---

## 16. Testing and Evaluation

Establish a repeatable evaluation framework.

Each process must have representative positive, negative and exception scenarios.

### 16.1 Functional Testing

Verify:

- Correct process initiation.
- Correct information retrieval.
- Workflow and state transitions.
- Deterministic validations.
- Enterprise operation execution.
- Human task creation.
- Approval and rejection.
- Notifications.
- Exception handling.
- Completion criteria.

### 16.2 AI Evaluation

Evaluate applicable intelligence components for:

- Answer correctness.
- Groundedness.
- Source citation accuracy.
- Structured output validity.
- Classification accuracy.
- Recommendation quality.
- Appropriate tool selection.
- Handling of missing information.
- Appropriate uncertainty and escalation behaviour.

### 16.3 Governance and Security Testing

Verify that:

- Users cannot access unauthorised information.
- Agents cannot invoke unauthorised tools.
- Institutional authority is enforced.
- Required human approvals cannot be bypassed.
- Financial and transaction limits are enforced.
- Prompts and retrieved documents cannot override runtime policies.
- Tenant isolation is maintained.
- Repeated requests do not create duplicate transactions.
- Sensitive information is appropriately protected.

Use human approval for consequential academic, employment, financial and welfare decisions.

### 16.4 Resilience Testing

Test:

- Enterprise API failures.
- Model unavailability.
- Invalid model outputs.
- Workflow interruption.
- Retry behaviour.
- Partial transaction failure.
- Recovery and reconciliation.
- Duplicate events.
- Timeout scenarios.

### 16.5 Configuration Testing

For representative processes, demonstrate that:

1. A new process can be created through configuration.
2. An institutional policy can be changed without modifying platform code.
3. A workflow approval stage can be modified without modifying the runtime.
4. An intelligence component can be reused by multiple processes.
5. A simulated enterprise adapter can be replaced by another compatible adapter.
6. A process configuration can be versioned and redeployed.

Preserve and run existing platform regression tests.

---

## 17. Observability and Institutional Audit

Every applicable process execution should provide appropriate visibility into:

- Initiating user or event.
- Information accessed.
- Intelligence components invoked.
- Relevant model interactions.
- Recommendations generated.
- Policies evaluated.
- Authority applied.
- Human decisions.
- Enterprise operations executed.
- Execution results and errors.
- Evidence and effects.
- Process status.
- Model consumption, latency and cost where supported.

Do not expose sensitive prompts, credentials, unnecessary personal information or private model reasoning in operational logs.

Use the existing evidence, provenance and audit mechanisms.

The institution should be able to establish what happened, who or what initiated it, under which authority, based on what evidence and with what institutional effect.

---

## 18. Implementation Sequence

Execute the implementation incrementally.

| Phase | Activities | Exit Criteria |
|---|---|---|
| Phase 0 | Repository inspection and capability assessment | Existing architecture understood and gaps documented |
| Phase 1 | University tenant, organisation, roles and demonstration users | Tenant operational with appropriate isolation |
| Phase 2 | Institutional information, knowledge and simulated enterprise systems | Required information sources and enterprise operations accessible |
| Phase 3 | Reusable intelligence, governance and execution components | Shared capabilities registered and executable |
| Phase 4 | Six lighthouse processes | Six processes demonstrated and tested end to end |
| Phase 5 | Reusable templates and configuration enhancements | Representative new processes can be configured without new application code |
| Phase 6 | Remaining 54 processes | Complete portfolio configured, executed and tested |
| Phase 7 | University experience and role-based workspaces | Authorised users can discover and interact with relevant processes |
| Phase 8 | Regression, security, evaluation and documentation | Demonstration environment repeatable and implementation status verified |

Implement a vertical slice early. Do not wait for every institutional entity, connector or component to be configured before demonstrating the first executable process.

Maintain a working application throughout implementation.

Commit changes incrementally following the repository's established development practices.

---

## 19. Architectural Gap Register

Maintain a register of missing AirawatOS capabilities discovered during implementation.

For every gap, capture:

| Attribute | Description |
|---|---|
| Gap ID | Unique identifier |
| Requirement | Capability required |
| Affected processes | University processes depending on the capability |
| Existing support | What AirawatOS currently provides |
| Limitation | Why existing capabilities are insufficient |
| Proposed enhancement | Generic reusable solution |
| Architectural impact | Affected abstractions and components |
| Reusability | Other domains that could benefit |
| Implementation status | Proposed, in development, implemented or deferred |
| Test evidence | Validation of the enhancement |

Distinguish between:

- Missing platform capability.
- Missing reusable component.
- Missing enterprise adapter.
- Missing tenant configuration.
- Missing demonstration data.
- Requirement that cannot yet be fulfilled safely or reliably.

Do not obscure platform gaps by implementing hardcoded university-specific workarounds.

---

## 20. Measure Configurability and Reuse

A key purpose of this implementation is to evaluate the effectiveness of AirawatOS as a configurable institutional operating system.

Track the following metrics.

| Metric | Description |
|---|---|
| Processes configured | Number of processes represented by executable configurations |
| Processes validated | Number of processes passing applicable acceptance tests |
| Configuration-only processes | Processes implemented without new process-specific application code |
| Reusable components | Number of shared components used across processes |
| Component reuse | Number of processes using each component |
| Enterprise operations | Number of reusable enterprise operations registered |
| Enterprise operation reuse | Number of processes sharing each operation |
| Generic platform enhancements | New reusable capabilities added to AirawatOS |
| Tenant-specific code | Custom executable code required specifically for the university |
| Configuration effort | Effort required to configure representative processes |
| Evaluation coverage | Functional, AI, governance and exception scenario coverage |
| Process execution reliability | Successful and failed process executions |

Track lighthouse implementation effort separately from subsequent configuration effort.

Do not claim configurability or productivity improvements without supporting implementation evidence.

---

## 21. Required Deliverables

At completion, provide:

1. Operational university tenant configuration.
2. Institutional organisational structure, roles and synthetic users.
3. Institutional information schemas and demonstration records.
4. Institutional knowledge collections and sample documents.
5. Ten simulated enterprise systems or adapters.
6. Reusable enterprise capability catalogue.
7. Reusable intelligence components.
8. Institutional policies, authority and governance configurations.
9. Reusable workflow and process templates.
10. Executable configurations for all 60 business processes.
11. University process catalogue and role-based workspaces.
12. Functional, AI, governance and security test scenarios.
13. Architectural capability assessment and gap register.
14. Documentation of generic AirawatOS enhancements.
15. Configurability and component reuse assessment.
16. Tenant setup, reset and demonstration instructions.
17. Implementation status report clearly distinguishing completed, partially implemented, simulated and blocked functionality.

Document actual repository paths, configuration files, commands and prerequisites.

Do not invent repository structures or commands before inspecting the existing implementation.

---

## 22. Definition of Done

The implementation will be considered complete when:

- The university tenant can be created or recreated using documented setup mechanisms.
- Existing tenants and platform functionality remain operational.
- Tenant isolation is verified.
- Representative university users can authenticate and access appropriate institutional capabilities.
- Institutional information and knowledge can be accessed through authorised mechanisms.
- Ten enterprise systems are represented by functional simulated integrations.
- All 60 business processes are configured and executable.
- Each process produces its defined outcome under representative scenarios.
- Consequential actions are subject to appropriate institutional authority.
- Human approvals and exception scenarios function correctly.
- Executions are observable and auditable.
- The applicable functional, AI and governance tests pass.
- Reusable components are demonstrably shared across business processes.
- Remaining platform gaps and limitations are transparently documented.

Do not represent simulated enterprise integrations as production integrations.

Do not represent unvalidated synthetic-data predictions as production-grade predictive capabilities.

Do not mark incomplete or blocked processes as successfully implemented.

---

## 23. Start Implementation

Begin by inspecting the existing AirawatOS repository and understanding how tenants, components, information, intelligence, governance and execution are currently represented.

Then:

1. Prepare the existing capability assessment.
2. Identify the correct mechanism for creating a new university tenant.
3. Establish a university-specific configuration package using existing conventions.
4. Configure the institutional structure, roles and demonstration users.
5. Identify the information sources, intelligence components, governance mechanisms and execution capabilities required for the six lighthouse processes.
6. Implement the first lighthouse process as a complete vertical slice.
7. Progressively implement the remaining lighthouse processes.
8. Establish reusable configuration patterns.
9. Implement the remaining 54 processes.
10. Complete testing, evaluation, documentation and the configurability assessment.

Proceed incrementally, using existing platform capabilities wherever possible.

The primary architectural objective is to demonstrate that AirawatOS can support a new institutional domain through tenant configuration and composition of reusable components, rather than through development of a separate domain-specific platform.
