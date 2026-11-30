# Airawat in plain words

**A shared, trusted space where public agencies serve, work, decide and coordinate as one — safe by design, and with AI
any office can use, with no programmers needed.**

*Draft v0.5 · 30 November 2026 · For officials, partners, policymakers and anyone new to Airawat.
Engineers: see [Airawat for engineers](AIRAWAT-FOR-ENGINEERS.md).*

---

## Why this matters

A city is run by many agencies: the municipal corporation, the water board, the transport authority, the
pollution control board, the disaster management authority, the health department. Each keeps its own
records, on its own systems, inside its own boundary on the map.

That worked when problems stayed inside one agency. They don't any more.

- **Climate doesn't respect boundaries.** A flood starts with rain upstream, runs through drains owned by
  three agencies, and pools in the next town. Polluted air drifts across districts. A heatwave hits the
  whole region at once.
- **People move.** A family that moves for work has to prove who they are again, re-register everywhere,
  and start from zero with every office.

Today, agencies coordinate by phone calls and spreadsheets, and residents carry the burden of the gaps.

```text
   TODAY

   Water Board     Municipal Corp     Pollution Board     Disaster Authority     Health Dept
   [ own data ]    [ own data ]       [ own data ]        [ own data ]           [ own data ]

        no easy way to share          residents repeat themselves at every counter
        decisions made without the full picture       little record of who decided what
```

Airawat creates **shared, trusted spaces** where agencies can work together — without any agency giving up
its own systems or control of its own data.

---

## What Airawat helps with

Airawat helps public institutions **serve, work, decide and coordinate as one**:

| | For | In plain words |
|---|---|---|
| **Serve** | residents and businesses | One front door to every office's services. Apply, track your application, get your certificate — with an assistant that explains each service and helps fill the form, in your language, by voice. |
| **Work** | officers and staff | One place for all of an officer's work, whichever office it came from. Each application goes to the right person; every action is taken in that officer's own name. |
| **Decide** | leaders | The full picture, from the work itself and from data about the city: where things are delayed, where problems are building up, what is working. AI suggests; a named person decides, and the reasons are kept. |
| **Coordinate** | many organisations together | Departments, companies and NGOs working in a shared space under agreed rules — each keeping its own systems and data. |

Two things hold all of this up:

- **Trust nobody by default.** Every person and every piece of software has to prove who it is, every time, and can
  only do what it has been allowed to do. No shared logins. Every important action is signed and kept on record.
  Personal data never goes to an outside AI service.
- **AI for every organisation, with no programmers needed.** A small town office or an NGO with no IT staff can set
  up an online service from a ready-made template, give its website an assistant that answers residents' questions,
  and get an analysis of how its services are doing — by filling in forms in plain language.

---

## How it fits together

Think of Airawat as a building with five floors, two lifts that run through every floor, and a strong foundation.

```text
                    SERVE · WORK · DECIDE · COORDINATE
   +---------------------------------------------------------+  +--------+  +-----------+
   | 5  DOORS         websites, the assistant, apps, phones  |  | SHARED |  | BUILDING  |
   | 4  THINKING      see what's happening, predict, find    |  | SPACES |  | BLOCKS    |
   |    AND ACTING    problems, recommend, decide, act       |  | with   |  | from a    |
   | 3  MACHINERY     logins, permissions, workflows, tasks  |  | other  |  | shared    |
   | 2  RECORDS       every entry signed, dated, never erased|  |agencies|  | catalogue |
   | 1  SERVERS       computers, databases, the key vault    |  |        |  |           |
   +---------------------------------------------------------+  +--------+  +-----------+
           FOUNDATION: trust nobody by default · AI for everyone, no code
```

- The **records** floor is the shared register described below.
- The **thinking and acting** floor turns data into decisions and decisions into action — the monsoon story below
  walks through it.
- The **doors** are how people reach it: each office's own website, the assistant, apps and phones.
- **Shared spaces** connect agencies with each other, on every floor.
- **Building blocks** — ready-made tools, maps, models and services — come from a shared catalogue, like an app
  store. Each one says who made it and who checked it, and an office can install one without programmers.

---

## The five questions everyone asks

### 1. How can agencies share data without losing control of it?

Each agency **keeps its own data**. Nothing is pooled into someone else's system.

Agencies come together in a **shared space** for their region — an **Urban Network** — with its own charter
and its own authorised officers, like a joint committee. **Any agency can start one** (for example, the
state urban department), and others can join.

When one agency wants to use another's data, there must be a **data-sharing permission** on file — like a
sanction order. It says exactly who may see what, and it can be withdrawn at any time.

Everything goes through a **shared register**: think of a public records office where every entry is
signed and dated, nothing is ever erased, and every request to look is checked against the permissions on
file.

```text
   Water Board          Municipal Corp          Disaster Authority
       |                      |                         |
       | adds pump readings   | adds drain levels       | asks to see both
       v                      v                         v
   +---------------------------------------------------------------+
   |                      THE SHARED REGISTER                       |
   |   every entry: who added it, when, signed - never erased       |
   |   every look:  checked against the permissions on file         |
   +---------------------------------------------------------------+
                                |
                     permission on file?
                    /                    \
                  yes                     no
                   |                       |
          sees the data               refused
          (the look is noted)         (the refusal is noted)
```

### 2. How does an agency join — especially one that already has its own systems?

Joining a shared space works like **putting an organisation on the web**:

```text
   PUTTING YOUR ORGANISATION ON THE WEB        JOINING A SHARED SPACE ON AIRAWAT

   1  register a domain name           ->      register as a member -> get a MEMBER ID
                                               (the shared space records who you are,
                                                your role, and your digital signature)
   2  set up a web server              ->      set up Airawat - or use the connection kit
   3  connect your systems to it       ->      connect your existing systems
   4  follow web standards             ->      pass the shared space's checks for your role
                                               (tested before you go live)
   5  people trust your site           ->      other members trust you, because your
                                               membership and signature are on record
```

There are **three ways to join**, depending on what an agency already has:

```text
                        THE SHARED SPACE (e.g. Metro Urban Network)
                        member list · roles · signatures · checks passed
                         ^                    ^                     ^
                         | joins              | joins               | joins
   +---------------------+-----+   +----------+----------+   +------+-------------------+
   | 1  USE A HOSTED SPACE     |   | 2  RUN YOUR OWN     |   | 3  KEEP YOUR SYSTEM     |
   | a small municipality gets |   |    AIRAWAT          |   |    + CONNECTION KIT     |
   | space on the state's      |   | a large agency runs |   | a bank or transport     |
   | Airawat, ready to use     |   | its own copy,       |   | company plugs its       |
   |                           |   | connection built in |   | existing system in      |
   +---------------------------+   +---------------------+   +-------------------------+

   whichever way: register, connect, pass the checks for your role -> live
```

**Joining never means handing over your systems.** The shared space records that you are a member and what
you may do; your systems stay yours, wherever they run. And one agency can **start several shared spaces**
and **belong to many** — a health department might be in the Urban Network and a state health network at
the same time.

### 3. How can residents get services from many agencies without repeating themselves?

Each resident has **one account**, with an address like a UPI ID — say `meera@metro`. They prove who they
are **once**. They can use it from the city's app, an agency portal, or even an app they already use, such
as their employer's.

Their certificates and records sit in a **document locker**, like DigiLocker, that they control.

```text
                         meera@metro
                              |
      +-----------+-----------+-----------+-----------+
      |           |           |           |           |
    Water       School      Clinic      Bus pass    Relief
    connection  admission   registration            scheme

   she proves who she is ONCE · each agency sees only what she allows
   she sees all her requests, from all agencies, in one place
```

The apps are just doors. The account belongs to the resident, not to any agency or app.

### 4. Who can see my data — and can I say no?

Your personal data needs **two permissions** before anyone can see it:

```text
   1. the agency must be ALLOWED to see this kind of data   (permission on file)
   2. YOU must agree, for this purpose, for this long       (your permission)

   both present  -> they can see it
   either missing -> they can't
```

You can see every permission you've given, and **withdraw** any of them. Where the law requires, your
personal data can be **truly erased**.

Data that isn't about anyone personally — drain levels, air quality, bus locations — needs only the
agency's permission, and some of it is simply public.

### 5. When something goes wrong, how do we know who decided what?

Every important decision leaves **reasons on file**, like a file noting: who decided, on what basis, using
which information, at what moment.

These go into a **tamper-proof log** — think of a bound register with numbered pages, where removing or
changing a page would be noticed.

If a resident disagrees with a decision about them, they can **challenge** it. Someone other than the
original decision-maker reviews it, and the outcome is recorded alongside the original. Nothing is
quietly rewritten.

---

## A monsoon in the Metro region

```text
   1 THE SHARED SPACE IS STARTED       2 AGENCIES JOIN - EACH IN ITS OWN WAY
   the state urban department          Water Board, Health, Disaster Authority: hosted
   starts the Metro Urban Network      on the state's Airawat
   and appoints its officers           Neighbouring Municipality: from its own Airawat
                                       Bus company: its own system + connection kit
                                       -> all pass the checks for their roles
                                     |
                                     v
   3 THEY AGREE WHAT TO SHARE          4 DATA COMES IN
   Disaster Authority may see          drain sensors, pump status, rainfall forecasts -
   drains + pumps in the whole         each agency's own data stays its own
   region; Transport may see
   flood alerts; air quality is public
                                     |
                                     v
   5 THE PICTURE COMES TOGETHER                 6 PEOPLE DECIDE, AGENCIES ACT
   a flood-risk model combines rain,            the duty officer issues the alert;
   both cities' drains and pump status          Water Board moves pumps,
   -> ward-by-ward risk for the WHOLE region    buses are diverted,
   -> it recommends; it does not decide         crews clear drains,
                                                residents get the alert on any app
                                     |
                                     v
   7 AFTERWARDS: the register shows exactly what was known, and who decided what, hour by hour
```

The same arrangement works in a heatwave: the health department combines temperature, air quality and
heat-illness numbers to flag wards at risk; the city opens cooling centres; the water board adds supply.
Different hazard, same shared space, same rules.

**What the story shows.** The same ten steps run underneath every use of Airawat — from data about the city to a
better life in it:

```text
   SENSE and CHECK -> FILL IN GAPS -> PREDICT -> FIND HOTSPOTS -> RECOMMEND, DECIDE
         ^                                                              |
         |                                                              v
      MEASURE  <-  SERVE  <-  BUILD, REPAIR or MOVE  <-  DO THE WORK  <-  PLAN and FUND
```

- **Sense and check:** rain gauges, drain levels and pump status come in — each reading checked for where it came
  from, how reliable it is, and how recent.
- **Fill in gaps:** where there is no gauge, the rain is estimated from the ones nearby.
- **Predict and find hotspots:** which wards will flood tonight.
- **Recommend and decide:** move four pumps to ward 12; the duty officer agrees.
- **Do the work, move what can be moved:** crews move the pumps.
- **Serve:** the pumps drain the water.
- **Measure:** the water was gone in two hours, not six — and the prediction is checked against what really
  happened, so the next one is better.

That is the **fast loop**, in hours. There is also a **slow loop**, in years: the same streets flood every
monsoon, so a new storm drain is planned, funded, built and handed over — and the next monsoon shows fewer flooded
hours. Both loops use the same data.


---

## Meera moves to a new city

Meera, a construction worker, moves with her family from another state to the Metro region.

1. **She creates her account** on the city's app and proves who she is through an approved government
   source. Her ID number is never shown to the agencies.
2. **She applies for what she needs** — a water connection, school places for her children, a clinic, a bus
   pass — from one app, across four agencies.
3. **Her history can follow her — even from another system.** Her old city runs its own Airawat. With her
   permission, her children's school records and her clinic history are sent across. Each transfer needs both
   permissions: the agency's, and hers.
4. **She isn't shut out for lacking paperwork.** Where she has no document — say, for her income — she can
   declare it herself. The declaration is signed and marked as self-declared, so everyone knows what it
   rests on.
5. **The city sees what it needs to plan — not who she is.** Planners see how many new arrivals each ward
   has and what services they need, as totals, without tracking individuals.
6. **In the monsoon,** she gets the flood alert on her phone. If she qualifies for relief, it's approved by
   a named officer against the scheme's budget, and paid through the normal payment system.

---

## The same idea, other uses

The Urban Network is one shared space. The same arrangement works wherever independent organisations need to
trust each other — and any organisation can start one:

- **Livelihoods:** a delivery rider's training, certificates and work history travel with him from one
  employer to the next; a labour department funds training and can see where every rupee went.
- **Health:** clinics and labs share records, with the patient's permission.
- **Environment:** monitoring agencies across states share air and water data for the same airshed or river.

Many shared spaces can exist side by side, and one organisation can belong to several.

---

## Data and AI, used responsibly

Agencies bring in their own data — from sensors, existing systems and files — and build tools on top of it:
risk maps, dashboards, forecasts.

AI models can help, under clear rules:

- **Models recommend; people decide** — or an automatic rule that a named officer approved in advance, and
  remains accountable for.
- **Every recommendation records which model produced it,** so it can be explained and checked later.
- **Agencies choose approved AI providers** — for example, ones hosted in India.
- **A good tool can travel.** One city's flood early-warning kit can be checked and offered to other cities,
  so good work spreads.
- **Data is checked before it is trusted.** Every reading says where it came from, how reliable it is and how old;
  old or doubtful data is flagged, not silently used.
- **Predictions are checked afterwards** against what really happened, so everyone can see how good a model is.
- **No programmers needed.** Offices set up services, websites and assistants by filling in forms in plain
  language; the AI runs on the platform, so nothing has to be bought or connected.

---

## Ten promises

1. Your login proves who you are — it never, by itself, lets you do anything.
2. Every permission is written down, and says who gave it.
3. Belonging to an agency or a group doesn't, by itself, give you any power.
4. Your personal data needs the agency's permission **and** yours.
5. If anything needed to make a decision is missing, the answer is no.
6. Joining a shared space never means handing over your systems.
7. Records are never overwritten; the history is kept and signed.
8. Your personal data can be truly erased when the law or you require it.
9. Every important decision has its reasons on file, and can be challenged.
10. The people who run the servers can't decide who is allowed to do what.

---

## Where things stand (November 2026)

This describes where Airawat is heading. Honestly, today:

- **Working:** the shared register, with full history and signatures; bringing data in from sensors and
  systems; risk maps and dashboards; shared spaces for agencies with written permissions (on the development
  system); a test suite that checks the system against its own rules.
- **Working on the development system (since November 2026):** an organisation can register itself from the home
  page; offices build online services in plain language and list them on their own website; residents sign up and
  apply, with an assistant that answers questions and helps fill the form; each application goes step by step to
  the right officer, who picks it up and approves it in their own name; a dashboard shows how each service is doing,
  with AI analysis; tools are installed from a shared catalogue.
- **Partly working:** services across agencies; certificates and document lockers; residents' permissions
  (designed, not yet applied everywhere); the connection kit for organisations with their own systems.
- **Designed, not yet built:** members joining a shared space from their own copy of Airawat; resident
  accounts with their own addresses; records that follow residents between cities; budget tracking for
  relief and subsidies; erasure of personal data; joining up the ten steps into one loop — so a predicted
  hotspot becomes a decision, a dispatch or a funded project, and a finished drain or a moved pump shows up on
  the map (ADR-0157); a register of the city's assets, fixed and movable.
- **The live system** runs an older version; the improved version will be released in careful stages.

---

## Want to know more?

| If you want… | Read |
|---|---|
| What a word means | [Glossary](specs/GLOSSARY.md) |
| How it's built | [Airawat for engineers](AIRAWAT-FOR-ENGINEERS.md) · [Introducing AirawatOS](introduction-to-airawat.md) · [the architecture layers](ontology.md) (§1.1) |
| The exact rules | [Specifications](specs/README.md) |
