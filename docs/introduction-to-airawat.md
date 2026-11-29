# Introducing AirawatOS

*An open platform that helps public institutions serve, work, decide and coordinate as one — securely by design, and
with AI that any organisation can use, without needing to code*

> This is the single canonical introduction to AirawatOS. It explains what the platform is, why it exists, and
> how its parts fit together. Deeper material — architecture, developer tutorials, kernel internals, and
> reference — lives in separate guides (see `README.md` in this folder). The canonical architecture view is in
> `ontology.md` §1.1.

## 1. What is AirawatOS?

AirawatOS is a shared digital platform that helps public institutions — municipalities, departments, agencies,
courts, NGOs and the companies that work with them — deliver services, run their work, make decisions from evidence,
and work with each other.

Think of it as an **operating system for institutions**.

Just as a computer operating system provides common capabilities that many applications can use, AirawatOS provides
common digital capabilities that many institutional services and applications can share.

### Four uses

| Use | For | What it gives them |
| --- | --- | --- |
| **Serve** — unified service delivery | people and businesses | One front door: find a service, apply, track it, receive a certificate. An assistant explains each service and helps fill forms from people's own words, in their language, by voice. |
| **Work** — a unified execution workbench | officers and staff | One place for all their work — services, projects, inspections, grievances — routed by role and place, picked up, delegated and escalated, and every act done under the officer's own authority. |
| **Decide** — decision intelligence | leaders and policymakers | Evidence from the work itself and from data about the city: delays, hotspots, outcomes, quality of life. AI recommends; decisions are recorded with who made them and why. |
| **Coordinate** — trusted ecosystems | many organisations together | Departments, platforms, employers, insurers and NGOs working on a shared network under shared rules — verified members, registries, listings, credentials and consent — while each keeps its own data and authority. |

### Two foundations

- **Secure by design (Zero Trust).** Nothing is trusted because of where it sits. Every person and component is
  identified; every request is authenticated and limited to its own organisation; there are no shared logins;
  consequential acts are signed and recorded; keys stay in a vault; sensitive data never goes to an outside AI.
- **AI for every organisation, without code.** A small municipality or NGO with no IT team can build a service from a
  template or by describing it, give its website an assistant, and get AI analysis of its own work — on models hosted
  by the platform, with nothing to set up. The AI only proposes; people decide.

For example, a municipal corporation needs services for property tax, water supply, grievances and building permits.
Each needs users, data, permissions, workflows, and connections to other systems. Instead of building these
separately for every service, AirawatOS provides them once, and what one organisation builds, others can reuse.

```
     USE CASES      Serve · Work · Decide · Coordinate
                                 |
                                 v
                  +-----------------------------+
                  |          AirawatOS          |
                  |  Access                     |
                  |  Intelligence and action    |   Network
                  |  Platform                   |   (between
                  |  Data                       |   organisations)
                  +-----------------------------+
                                 |
                                 v
                  Existing infrastructure
                  Servers / Cloud / Linux
```

AirawatOS does not replace Linux, databases, or cloud infrastructure. It runs on top of them.

It can be deployed for a small organisation or scaled to support many institutions.

The goal is simple: **make it easier for institutions to serve, work, decide and coordinate, without repeatedly
building the same foundations.**

## 2. Why do we need AirawatOS?

Most institutions already use multiple digital systems.

Consider a city government.

Its water department may have a complaint management system. Its revenue department may have a property tax system. Its planning department may maintain GIS maps. Its public works department may use spreadsheets to track infrastructure projects.

Each system may work well for its own purpose, but the systems often cannot easily work together.

```
             TODAY: DISCONNECTED SYSTEMS

    Water System             Property Tax System
         |                          |
      Database                   Database


    GIS System               Grievance System
         |                          |
      Database                   Database
```

This creates several problems.

When a new application is developed, teams often rebuild identity management, data storage, access controls, and integration logic.

When two departments need to share information, they create custom integrations or exchange spreadsheets.

When a government wants to analyze data across departments, it must first discover where the data is stored, understand different formats, and negotiate access.

As more systems are created, these problems become harder.

AirawatOS addresses them by providing shared infrastructure for managing data, running applications, and connecting systems.

```
             WITH AIRAWATOS

    Water      Property Tax      GIS      Grievances
      |             |             |           |
      +-------------+-------------+-----------+
                          |
                          v
                    AirawatOS
                          |
               Common governance
               and data interfaces
                          |
                          v
               Existing or new data
```

Existing systems do not necessarily have to be replaced.

They can continue operating while new applications access their data through governed interfaces.

There is a second problem. Most institutions — especially small ones — have no team to build software or to use AI.
They depend on vendors for every change. AirawatOS gives them studios and assistants that work in plain language, so
an administrator can set up a service, its office and its website without code.


## 3. Three Ways to Use AirawatOS

AirawatOS supports three important activities.

### A. Build new applications

An institution can develop new applications using shared platform capabilities.

For example, a municipality can build a building-permit application without creating its own data-governance and component-execution infrastructure.

The application focuses on the service it needs to deliver.

### B. Connect existing systems

An institution can connect software that it already uses.

For example, a city may have an existing water complaint system. A connector can make its records available through AirawatOS without requiring the city to migrate the entire system.

### C. Collaborate with other institutions

Two institutions can exchange information through agreed interfaces and trusted identities.

For example, a Labour Department may need to verify information issued by an Education Department before providing a benefit.

The institutions can collaborate without necessarily merging their databases or surrendering control of their systems.

These three activities can be summarized as:

```
                  BUILD NEW SYSTEMS
                         |
                         v
                 +---------------+
                 |   AirawatOS   |
                 +---------------+
                    ^         |
                    |         v
             CONNECT OLD   COLLABORATE
               SYSTEMS     WITH OTHERS
```

This is the main value of AirawatOS: **build, connect, and collaborate on a common foundation.**

Building does not have to mean writing code. Service Studio turns a service — its questions, documents, fees and the
officers who handle each step — into a working online service from a template, in plain language.

## 4. How it is built: the layers

AirawatOS is built in layers. Each layer relies on the one below it.

```
                 Serve · Work · Decide · Coordinate
 +--------------------------------------------------+ +---------+ +--------------+
 | ACCESS            websites, assistant, voice,    | |         | |              |
 |                   desktop, Tasks, APIs           | | NETWORK | | COMPONENTS   |
 | INTELLIGENCE      sense, predict, find hotspots, | |         | | AND          |
 |   AND ACTION      recommend, decide, act, measure| | shared  | | MARKETPLACE  |
 | PLATFORM          identity, checks, workflows,   | | meaning,| |              |
 |                   Tasks, AI gateway              | | trust,  | | the building |
 | DATA              governed records, history,     | | exchange| | blocks, and  |
 |                   provenance, maps, time series  | |         | | who vouches  |
 | INFRASTRUCTURE    servers, databases, vault      | |         | | for them     |
 +--------------------------------------------------+ +---------+ +--------------+
        ZERO TRUST  ·  AI FOR EVERY ORGANISATION, WITHOUT CODE
```

- **Infrastructure** — servers, databases, the vault that holds keys. Run by an operator.
- **Data** — every record is governed: it follows an agreed schema, keeps its history, and says who wrote it, where
  it came from, how confident it is and how fresh. Maps, time series and documents sit here too.
- **Platform** — who you are, what you may do, and the machinery that runs services: workflows, cases, Tasks, and the
  gateway to AI models.
- **Intelligence and action** — turning data into decisions and decisions into action (section 5).
- **Access** — how people reach it: each organisation's own website, the assistant and voice, the desktop and apps,
  Tasks for officers, and APIs for other systems.

Two parts cut across all the layers:

- The **Network** connects organisations: shared definitions of records and roles, a directory of participants and
  their keys, membership and credentials, listings, and the rules of each network (section 10).
- **Components and the Marketplace** are the building blocks that fill the layers — drivers feed data, engines run
  analysis, apps give access — together with who published each one and who certified it (section 9).

## 5. From city data to quality of life

The intelligence-and-action layer can be read as a loop:

```
 SENSE and CHECK -> INTERPOLATE -> PREDICT -> FIND HOTSPOTS -> RECOMMEND, DECIDE
       ^                                                             |
       |                                                             v
    MEASURE <- SERVE <- ASSETS: build, improve, move <- EXECUTE <- PLAN and FUND
```

1. **Sense and check** — data about the city arrives: natural infrastructure (lakes, drains, trees, terrain), built
   infrastructure (roads, buildings, utilities), environment (rain, heat, air), people and services. Each record is
   checked for provenance, confidence and freshness.
2. **Interpolate** — fill in what was not observed: between sensors, across areas, across missing hours.
3. **Predict** — what each place will look like in the next hours, days or years.
4. **Find hotspots** — where problems are now, and where they will be.
5. **Recommend and decide** — why it is happening and what to do, with how sure the recommendation is. A person decides.
6. **Plan and fund** — for bigger work: a proposal, a project, a budget.
7. **Execute** — the work is done, under officers' own roles.
8. **Assets** — something is built, repaired or moved.
9. **Serve** — the asset does its job, and people are served through channels they can reach.
10. **Measure** — did it work, and how good were the predictions?

The loop runs at two speeds. **Operational**, in hours: rain is forecast tonight, flooding is predicted in ward 12,
four pumps are moved there, and the water drains in two hours instead of six. **Capital**, in years: the same streets
flood every monsoon, a storm drain is planned, funded, tendered and built, and the next monsoon shows fewer flooded
hours.

Many of these pieces exist today as installable components — data drivers, flood, heat and air models, hotspot
engines, advisors, the decision service, project, finance and works management. Connecting them into one loop is
proposed in ADR-0157.


## 6. Three Important Roles

To understand how AirawatOS works, we need to distinguish three roles:

- The **Operator**, who runs the platform.
- The **Network**, which governs shared standards and participation.
- The **Tenant**, which manages its institutional data and services.

These roles may be handled by different organizations or by different teams within the same organization.

Separating them makes responsibilities clearer.

### The Operator: Who runs the infrastructure?

The Operator installs and operates AirawatOS.

The Operator is responsible for activities such as deployment, upgrades, backups, monitoring, and infrastructure availability.

For example, a state IT agency may operate AirawatOS infrastructure for several municipalities.

The Operator manages the platform, but this should not automatically grant application-level permission to read or change the municipalities' records.

AirawatOS separates operational administration from tenant data authorization.

There is an important limitation: someone with unrestricted control of the physical host may still be able to access its storage or memory. Strong isolation therefore also depends on infrastructure security and operational arrangements.

### The Network: Who defines the common rules?

The Network provides the shared standards that allow systems and institutions to work together.

For example, suppose several municipalities want to exchange grievance information.

They need to agree on questions such as:

- What information makes up a grievance?
- Which fields are mandatory?
- Which versions of the data format are supported?
- Which institutions and components are recognized as participants?

The Network governs these common definitions and participation rules.

It also maintains information about approved interfaces and certified components.

Think of the Network as a combination of a **standards body, participant directory, and component marketplace**.

It governs how participants work together, but it does not need to hold all their operational data.

### The Tenant: Who manages the data and services?

A Tenant is an institution or organizational unit using AirawatOS.

For example:

- A municipal corporation.
- A Labour Department.
- A Health Department.
- A court.
- A government agency.

Each tenant has its own authorized users, records, and services.

The Kernel enforces boundaries between tenants so that one institution cannot automatically access another institution's data.

Data can be shared through explicit permissions and governed mechanisms.

### Putting the roles together

```
                   NETWORK
          Shared schemas and standards
          Participants and components
                       |
                       v
    +--------------------------------------+
    |              AirawatOS               |
    |                                      |
    |  TENANT A              TENANT B      |
    |  Labour                Health        |
    |                                      |
    |  Users                 Users         |
    |  Applications          Applications  |
    |  Records               Records       |
    +--------------------------------------+
                       ^
                       |
                    OPERATOR
              Runs the infrastructure
```

The distinction is straightforward:

**The Operator runs the platform. The Network governs common rules. Tenants manage their services and data.**

## 7. The Kernel: The Trusted Core

The Kernel is the central part of AirawatOS that enforces its data and component-access rules.

It has two main responsibilities.

### Registry: Manage governed records

The Registry provides a common way to create, retrieve, update, and manage records.

For example, a municipality may store property records, complaints, or infrastructure assets.

The Registry checks that records follow their approved schemas and that callers have permission to access them.

It also maintains history for records stored natively in the Registry.

This allows applications to understand how information changed over time.

### Broker: Control component operations

AirawatOS allows developers to install components that perform different tasks.

Some components process data. Others connect external systems or run AI models.

The Broker controls which operations these components are allowed to perform.

For example, a data-processing component may be authorized to read geographic records and write derived analysis results, but not to access unrelated citizen records.

```
                  APPLICATIONS
                       |
                       v
                +-------------+
                |   KERNEL    |
                |             |
                |  REGISTRY   |
                |  Data       |
                |  governance |
                |             |
                |  BROKER     |
                |  Component  |
                |  operations |
                +-------------+
                   |       |
                   v       v
                 Data    External
                         Services
```

The Kernel is therefore responsible for enforcing the common rules that applications and components must follow.

For a detailed explanation of authentication, authorization, versioning, and request processing, developers can refer to *Under the Hood of the AirawatOS Kernel*.

## 8. Schemas: Agreeing on What Data Means

Suppose two cities maintain grievance records.

One system uses the field `complaint_no`. Another uses `grievance_id`.

One represents status as `OPEN`, while another uses `pending`.

Even if both systems are technically connected, their data may not be directly compatible.

AirawatOS uses governed schemas to define common data structures.

For example, a simplified grievance schema might contain:

```
{
  "complaint_id": "C-123",
  "category": "water",
  "status": "open",
  "ward": 42
}
```

A schema defines the expected fields, data types, and other rules.

The Network governs shared schemas and their versions.

This allows independent applications to use agreed definitions while leaving room for different institutions to maintain their own internal systems.

A shared schema does not mean every institution must use an identical database internally. Connectors can translate between local data formats and the agreed representation.

**Schemas make information understandable across applications and institutions.**

## 9. Components: Extending the Platform

AirawatOS is designed to grow by adding components rather than continuously modifying its Kernel.

There are four useful categories.

| Component | What it does                         | Example                        |
| --------- | ------------------------------------ | ------------------------------ |
| App       | Provides a user interface            | Grievance dashboard            |
| Driver    | Ingests or transforms data           | Import property records        |
| Engine    | Performs computation or analysis     | Predict water demand           |
| Connector | Communicates with an external system | Read an existing grievance API |

A **Solution** can bundle several components to deliver a complete capability.

For example, a Water Intelligence solution might include a complaint connector, a GIS-processing driver, a hotspot detection engine, and a dashboard.

```
              WATER INTELLIGENCE SOLUTION
             +---------------------------+
             | Dashboard App             |
             | Hotspot Analysis Engine   |
             | GIS Driver                |
             | Grievance Connector       |
             +---------------------------+
                          |
                          v
                       Kernel
                          |
                          v
                 Governed Data Access
```

Components can be developed independently and distributed through the platform's component ecosystem.

Certification and governance determine which components are trusted for particular production uses.

Components and solutions are found and installed through the **Marketplace**. Each listing is signed by its publisher;
certifiers state what each version has been tested against; and the installing organisation decides what it trusts.
An organisation installs a solution — for example, property tax services — in one step, without code.

This architecture allows the platform to gain new capabilities without requiring every feature to be built directly into the Kernel.

## 10. Federation: Connecting Institutions Without Merging Them

Consider two departments.

The Labour Department operates its own systems and manages its own data.

The Health Department does the same.

Now suppose a service requires information from both.

One approach would be to copy all the information into a central database.

But this introduces questions about ownership, access, synchronization, and responsibility.

AirawatOS supports another approach: **federation**.

Federation allows separate AirawatOS installations to communicate through agreed interfaces and trusted relationships.

```
        LABOUR DEPARTMENT           HEALTH DEPARTMENT

        +---------------+           +---------------+
        |   AirawatOS   |           |   AirawatOS   |
        |               |           |               |
        | Labour Data   |           | Health Data   |
        | Labour Apps   |           | Health Apps   |
        +-------+-------+           +-------+-------+
                |                           |
                +------ TRUSTED EXCHANGE ---+
```

For this to work, the participants need agreed data definitions, trusted identities, authorization rules, and a mechanism for exchanging requests and responses.

The departments can then cooperate without necessarily migrating their entire systems into one database.

Federation does not mean unrestricted sharing. Each participating institution must still authorize access to its information.

A useful way to think about this is:

**Institutions can remain independent while agreeing on how to work together.**

This is similar to the internet, where independent networks communicate using common protocols without becoming one centrally owned network.

On AirawatOS this happens through **networks**. The **Airawat Commons** is the network every organisation joins first
— an organisation can register itself from the home page — and it holds the shared definitions of records and roles,
the directory of participants and their keys, and the Marketplace. Domain networks (for example, a labour network of
workers, platforms, employers and insurers) add their own roles and rules. Members receive signed credentials, so
they can check each other without asking the network every time.

## 11. A Simple Example: A Labour Department

Let's bring the concepts together.

Imagine a Labour Department wants to modernize its digital services.

**Step 1: Deploy AirawatOS**

The department or its infrastructure partner installs AirawatOS on a server or cloud environment.

The Operator manages the infrastructure.

**Step 2: Establish governance**

A Network is configured with the schemas, component rules, and participant information required for the department's services.

The Network Administrator manages these shared definitions and approvals.

**Step 3: Create the tenant**

A Labour Department tenant is established.

It has its own authorized users, applications, and governed records.

**Step 4: Connect an existing system**

The department already has an HR system.

Instead of replacing it immediately, the department installs a driver or connector.

A driver can bring selected data into the Registry. A connector can retrieve data from the existing system when required.

**Step 5: Build a new application**

Developers create a workforce-services application using the common Kernel interfaces.

The application can access governed records without implementing all the underlying security and data-management mechanisms itself.

**Step 6: Add analytics**

The department installs an analysis engine that processes authorized workforce data and produces useful insights.

The engine interacts with governed data through the Broker.

**Step 7: Collaborate with another department**

Later, the Labour Department needs to verify selected information maintained by the Health Department.

The two institutions establish the necessary trust, schema mappings, and access permissions.

They exchange the required information through federated interfaces, while each retains control of its own systems.

This example illustrates how AirawatOS can support gradual modernization: start with existing systems, add new capabilities, and connect with other institutions when there is a reason to collaborate.

## 12. Putting It All Together

AirawatOS can be understood through its uses, its foundations and its layers.

| Part | Question it answers |
| --- | --- |
| Four uses — Serve, Work, Decide, Coordinate | What is it for, and for whom? |
| Two foundations — Zero Trust, AI without code | Why can it be trusted, and why can any organisation use it? |
| Data and Platform layers (Kernel, schemas) | How are records and operations governed? |
| Intelligence and action | How does data become decisions, action and better services? |
| Access | How do people reach it? |
| Network | How do independent institutions work together? |
| Components and Marketplace | How is it extended and reused? |
| Operator, Network, Tenant | Who runs it, who sets common rules, and who owns the data? |

These are not separate products. They are different aspects of the same platform.

An institution can start small, with one tenant and a few applications, and progressively add more services, components, data sources, and institutional relationships.

## Conclusion

AirawatOS is an open platform that helps public institutions serve, work, decide and coordinate as one.

It provides a common foundation — governed data, secure execution, shared schemas, and the loop from data to
decisions to action — on which services, work, analysis and networks are assembled from reusable components.

It is secure by design: every person and component is identified, every act is attributed, and no organisation can
see another's data without permission. And its AI is usable by any organisation, without code.

Existing systems can be connected rather than immediately replaced. New capabilities can be added as components.
Independent institutions can collaborate through networks.

**The long-term vision is simple: every institution, whatever its size, should be able to serve its people well, act
on evidence, and work with others — without losing control of its systems or its data.**
