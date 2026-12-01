# Quickstart — your first solution (Hello World)

*Build a tiny working app on AirawatOS, install it as a solution in your own sandbox, and open it from your desktop — in about ten minutes. First by hand, so you see every moving part; then the AI-assisted way.*

This quickstart uses **Studio**, the platform's own in-browser build workspace — no toolchain to install, and you never touch the servers; the platform certifies, delivers, and runs your work for you. Prefer to build in your own editor? The same lifecycle runs from the command line — see the [**`aos` CLI quickstart**](/developer/build/quickstart/). Studio and the CLI are two front doors onto the *same* governed pipeline; use whichever fits you.

## Before you start

- **Sign in as a developer.** You need a developer login with its own **sandbox tenant** — a safe, walled-off workspace with test data, where nothing you do affects a real deployment. If you don't have one, ask your operator to provision a developer participant for you.
- **Know the shape of the goal.** A **component** is one building block (a driver, an engine, an app). A **solution** bundles components into something installable in one step. "Hello World" is the smallest possible version: one app, installed as a one-member solution.
- **Know where things go.** Everything in this quickstart stays **in your sandbox**: you publish, install and use your work there. Putting it in the shared **Marketplace**, for other organisations to install, is a separate, reviewed step — covered at the end.

That's the whole mental model. Now let's build it.

---

## Build it by hand

### 1 · Create a project

Open **Studio** from your desktop, then **Project → ＋ New Project…**. Studio asks a few questions about what you're building — only the **Name** is needed; for this quickstart:

- **Name:** `Hello World`
- **What are you building:** *A simple app that greets the signed-in user and shows which tenant they're in.*

Untick **Ask the Solution Expert to propose the component graph now** (we'll meet the Solution Expert later) and click **Create**. A project is your build workspace — it holds the components you're working on.

### 2 · Add an app

In the explorer on the left, **right-click Apps & Screens → ＋ New App**. Under **New**, complete the id — for example `ds:<your-developer-id>:app/hello-world` — and click **Add + scaffold**. Studio creates the app with two files: `meta.yaml` and `dist/index.html`.

### 3 · The description file (`meta.yaml`)

`meta.yaml` *is* your component's contract — its identity and everything it's allowed to touch. Studio wrote one for you; for an app it looks like this:

```
component_id: ds:<your-developer-id>:app/hello-world   # its unique, resolvable name
kind: app
version: 0.1.0
display_name: Hello World
entrypoint: index.html      # the page the desktop opens…
bundle: dist                # …from this folder
sandboxed: true
required_schemas: []        # the governed data this app reads — a greeter reads none
roles: []                   # who may see it on the desktop — empty means everyone in your tenant
```

An app lists the data it reads in **`required_schemas`**. A driver or engine declares more (data it **reads** / **writes**, outside sites it may **call**, **secrets** it needs) — but you don't hand-write those lists: you write the code against `ctx`, and `aos check` (or Studio) **derives** them into `meta.yaml` for you. See [What your code can touch](/developer/build/capabilities/) and [Anatomy of a component](/developer/build/anatomy/).

### 4 · Write the code

Right-click your app → **Open index.html**, replace its contents with this page, and save. It reads the platform-provided config (which tells it the signed-in user's tenant) and says hello:

```
<!doctype html><meta charset=utf-8>
<style>body{font-family:system-ui,sans-serif;background:#fff;color:#111;margin:0;padding:32px}</style>
<h1 id=greeting>Hello…</h1>
<script>
  fetch('config.json').then(r=>r.json()).then(c=>{
    document.getElementById('greeting').textContent = 'Hello — you are in tenant ' + (c.tenant || 'unknown');
  });
</script>
```

An **app holds no authority of its own** — it acts as the signed-in user and reaches data only through the platform, never a side channel. A **driver** or **engine** instead has a `run.py`: a driver marks its entrypoint with `@driver.main` (it runs to completion); an engine marks each action with `@engine.verb`. Both do all their I/O through the one `ctx` surface — backed by the **broker**, the single guarded door described in [Zero-Trust Architecture](/developer/deep-dives/zero-trust/).

### 5 · Try it (gate 1)

Right-click your app → **Preview**. A new tab opens your page, and it should say **Hello — you are in tenant** *your-sandbox*. (For a driver or engine, use **Test** instead: it runs the code in your sandbox, and it must finish green before you can publish — broken code stops here.)

### 6 · Publish it (gate 2)

Right-click your app → **Publish**. Studio **certifies** it — checks it conforms to the platform's rules and signs it — and installs it in **your sandbox**. The output panel says *"published LOCALLY to your development sandbox — installed in your tenant"*.

### 7 · Publish the project as a solution

**Project → ⬆ Publish as Solution.** Studio bundles the project's published components into one **solution**, certifies it, and **installs it in your sandbox** — apps go onto your desktop, and any drivers or engines get exactly the data access their certificates declare. The output panel says *"composed … and INSTALLED in your sandbox"*. (Yours has a single member for now; real solutions bundle several.)

### 8 · Open it

Go back to your **Desktop**: your app is there. Open it — *Hello — you are in tenant* *your-sandbox*. (A driver's results show in the **Data** app.) That's a working solution you built, certified, and installed — end to end.

---

## The fast path — with the AI copilot

Studio has a built-in AI assistant, the **Solution Expert** (the 🧠 panel on the right), and **✨ Generate code (AI)** on each component. They take you through the same steps, faster.

1. **New Project** — this time leave **Ask the Solution Expert to propose the component graph now** ticked. It reads your answers, checks the Marketplace for components it can **reuse**, and proposes the pieces your goal needs, each with a **Confirm** button. Nothing happens until you confirm.
2. **Read the proposal before confirming.** For a bigger goal it suggests several pieces — drivers for data, engines for decisions, an app for people. For a greeter you need just one app: confirm only what you want. *Reuse* adds an existing component instead of building yours; *Request schema* files a request with the platform's stewards — skip both for this quickstart.
3. **Generate the code.** Right-click a component → **✨ Generate code (AI)**. It drafts the code from your description. Read what it wrote — you're always in control; the AI drafts, you decide.
4. Then **Preview / Test → Publish → Publish as Solution → open it from the Desktop**, exactly as above.

You just used the full lifecycle: **describe → build → test → publish → install**. Everything you built is signed, sandboxed, and traceable, without you wiring any of that up.

---

## Share it on the Marketplace (optional)

Everything so far lives in your sandbox. To let other organisations install it, promote it:

1. Right-click each component → **📤 Submit for review**.
2. A **steward** of the network reviews and approves it (Network Admin → Publish Requests).
3. It appears in the **Marketplace**, where an organisation's administrator installs it into their own tenant.

---

## What you just learned

- A **solution** is a bundle of **components**; you build components in **Studio**, and **Publish as Solution** installs them together in your sandbox.
- Every component **declares what it may touch** in `meta.yaml`, and nothing else is reachable — trust rests on the certificate and the host, not your code.
- Two gates protect every release: it must **test green**, then it's **certified and signed** before it can be published or run.
- The **Marketplace** is a separate, reviewed step — your sandbox is yours to build and use in freely.
- The AI copilot is a shortcut through that same governed path — never a bypass of it.

## Where to go next

- **[Quickstart — the `aos` CLI](/developer/build/quickstart/)** — the same lifecycle from your own editor: `aos new → check → test → deploy --sandbox`.
- **[Tutorial — build a real solution (Air Intelligence)](/developer/tutorials/air-intelligence/)** — the next step up: a driver, an engine, a cited recommendation, and the Inbox, on a real running solution.
- **[What is a component?](/developer/build/what-is-a-component/)** and **[Anatomy of a component](/developer/build/anatomy/)** — the building block, in detail.
- **[Working with governed data](/developer/build/governed-data/)** — how a driver or engine reads and writes the shared record book.
- **[Build, test, publish](/developer/build/lifecycle/)** — the lifecycle and its two gates, spelled out.
- **[Deep Dives](/developer/deep-dives/)** — the concepts underneath: zero-trust, the shared vocabulary, components, runtimes, interaction, and more.
