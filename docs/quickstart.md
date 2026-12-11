# Quickstart — your first data app in Studio

*Build a record type, a driver that writes data into the registry, and an app that reads it and lets people add to it — in your development sandbox, in the browser, in about twenty minutes.*

This quickstart uses **Studio**, the platform's own in-browser build workspace — no toolchain to install. Prefer to build in your own editor? The same lifecycle runs from the command line — see the [**`aos` CLI quickstart**](/developer/build/quickstart/).

You'll build three things in your development sandbox (`airawatdeveloper`):

1. A **record type**, `demo.person_profile` — a person's name and age.
2. A **driver**, which writes 10 random profiles into the registry.
3. An **app**, which lists the profiles and lets you add one.

Then you bundle them into a **solution**, publish it to the Marketplace, and install it from there.

Steps 1–5 stay in your sandbox. In Step 6 you publish the result to the Marketplace and install it from there.

> **You share the sandbox.** Everyone in `airawatdeveloper` builds in the same organisation, so everything you name
> must be your own. Wherever this tutorial shows **`yash`**, put **your username** instead (it is shown at the top
> right of the desktop).

- **Components** (apps, drivers, engines): end the id with `-<your username>`, for example `ds:airawatdeveloper:app/profile-viewer-yash`.
- **Projects:** include your username in the name, for example `Profiles Tutorial yash`. The name becomes the id of the project's solution.
- **Record types you create:** end the name with `_<your username>`, for example `demo.person_profile_yash`. Record-type names allow only lower-case letters, digits and underscores, so it is `_`, not `-`.
- **Record ids your code writes:** include your username, for example `yash-1`, `yash-2`. Otherwise you will overwrite someone else's data.
- **The one exception** is this tutorial's record type, `demo.person_profile`, which everyone shares on purpose. If someone already saved it, saving it again with the same definition is fine, and the app will list their profiles too.

## Debug, Run, Certify, Publish

Every component you build in Studio has four buttons in its toolbar, also on its right-click menu. They take it from
your screen to the Marketplace, one step at a time; most of your work happens in the first two.

| Button | What it does | Who can use the result | Checks |
|---|---|---|---|
| **▶ Debug** | Runs it **once, here in Studio**. A driver or engine runs and shows its output in the **Output** panel; an app opens in a **🐞 Debug** window on your desktop. Press it again after every change. | Only you, while you look at it | None |
| **🚀 Run** | **Installs it in your development sandbox.** An app gets a tile on your desktop; a driver or engine can be run on a schedule. | Everyone in your development organisation | None needed. *For now, Run also has the network check the component on the way, so a failed check stops it; an update removes that step.* |
| **✔ Certify** | The **network checks** it — the record types it reads and writes are governed, it follows the house rules — and **certifies this exact version**. Nothing is installed or listed. A driver or engine needs a passing Debug run first. | — (a certificate, not an installation) | All of them |
| **⬆ Publish** | **Submits a certified version to the Marketplace**, where other organisations can find and install it. It is listed once it is approved. | Other organisations, after approval | Needs a certificate for this version |

A typical day: **Debug** while you write, **Run** when you want to use it, and — when it is ready for others —
**Certify**, then **Publish**.

> **The certified badge.** After Certify, a **✔** appears next to the component in the list. Hover over it to see when
> it was certified, by whom, and how many checks passed. If you change the code afterwards it turns to **✔⚠** —
> *modified since it was certified* — and you certify again before you publish. A **✖** means the certificate was
> withdrawn.

Record types have their own button: **⬆ Propose** sends a new type to the owner of its domain, who decides whether every
organisation may use it. Until then, **💾 Save locally** makes it usable in your sandbox.

## Before you start

- Sign in to `airawatdeveloper` and open **Studio** from the desktop.
- Creating a project and a record type needs a project-creating role: administrator, product manager or project manager. A business analyst can create record types but not projects. If you only have the developer role, ask one of them to create the project and add you under **Project ▾ → 👥 Team & roles…** (Studio tells you which role is missing if you try.)
- If you were given a role recently, sign out and back in so Studio shows the matching menus.
- The left side of Studio lists everything in your project. **＋ Add** at the top of that list (or right-clicking empty space in it) creates new things.

---

## Step 1: Create a project

1. Choose **Project ▾ → ＋ New Project…**
2. **Name:** `Profiles Tutorial yash` (with your username). The project's name becomes its solution's id in Step 6 (`solution/profiles-tutorial-yash`), so it must be your own too.
3. Untick **"Ask the Solution Expert to propose the component graph now"**.
4. Press **Create**.

---

## Step 2: Define the record type

Your records need a type, named `<domain>.<name>`. Use the `demo` domain for experiments, with a name nobody has used. Some names are already taken on the network with a different shape; `civic.profile`, for example, is the citizen profile.

1. Press **＋ Add → 🧱 New record type**. The type opens as a tab in the main editor, like code.
2. In the tab's toolbar, set the **schema id** to `demo.person_profile` and the **version** to `0.1.0`. If the id is already used on the network, Studio warns you under the toolbar — pick another name.
3. Replace the definition in the editor with:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "title": "Person profile",
  "x-kind": "entity",
  "description": "A person's name and age — the Studio tutorial's record type (demo data).",
  "required": ["schema", "id", "name"],
  "properties": {
    "schema":     {"const": "demo.person_profile"},
    "id":         {"type": "string", "pattern": "^ds:[a-z0-9-]+:\\S+$"},
    "tenant":     {"type": ["string", "null"]},
    "name":       {"type": "string", "title": "Name"},
    "age":        {"type": ["string", "null"], "title": "Age", "pattern": "^[0-9]{1,3}$"},
    "created_at": {"type": ["string", "null"]},
    "created_by": {"type": ["string", "null"]},
    "updated_at": {"type": ["string", "null"]},
    "updated_by": {"type": ["string", "null"]}
  },
  "additionalProperties": false
}
```

4. Press **💾 Save locally** (or Ctrl/Cmd-S). The type is saved in your project and, in a development organisation such as `airawatdeveloper`, also made usable in your sandbox: every write of `demo.person_profile` there is checked against this definition, and **🚀 Run** accepts components that use it in your sandbox. Nothing is sent to the network. The message under the toolbar confirms it: *"✓ sandbox-only — installed in your sandbox and approved for your development organisation."*

What the definition says:
- every profile has a `name`;
- `age` is text of 1–3 digits;
- `tenant` and the `created_*` / `updated_*` fields are listed because the platform may add them when saving;
- `additionalProperties: false` refuses any field not listed here.

> **⬆ Propose** (in the same toolbar) is only for sharing the type with every organisation — see *Next steps*.

---

## Step 3: Write the driver that generates data

### 3.1 Create and configure the driver

1. Press **＋ Add → 🔌 New Driver**.
2. Under **New — id**, enter `ds:airawatdeveloper:driver/profile-generator-yash` (with your username); under **Type it writes**, enter `demo.person_profile`. Press **Add + scaffold**.
3. Open **meta.yaml** to see what was generated: `writes` and `scopes` already name `demo.person_profile`, and `egress: []` because this driver calls no outside site. Nothing to change.

### 3.2 Implement the driver

Open **run.py**. The scaffold already has the right shape — it writes three sample records. Replace everything with the following, which writes 10 profiles with a name and age, and press **Save**. Change
`OWNER` to your username — it keeps your record ids (`yash-1` … `yash-10`) apart from other developers':

```python
from aos import driver, ctx
import random

@driver.main
def run():
    OWNER = "yash"   # your username
    names = ["Asha", "Ravi", "Meena", "Arjun", "Priya", "Kiran", "Divya", "Suresh"]
    rows = [{"schema": "demo.person_profile",
             "id": f"ds:{ctx.tenant}:demo.person_profile/{OWNER}-{i}",
             "name": random.choice(names), "age": str(random.randint(18, 80))}
            for i in range(1, 11)]
    print(f"{ctx.write_many(rows)} profiles written to {ctx.tenant}")

if __name__ == "__main__":
    driver.run()
```

> **Important:** don't leave out the last two lines. `@driver.main` only *registers* the function, and `driver.run()` starts it. Without them the run does nothing, and Studio warns: *"This run printed nothing after the launcher line…"*

### 3.3 Debug the driver and see the data

1. Press **▶ Debug**. The **Output** panel shows:

```
✓ ran OK
[launcher] dev run of ds:airawatdeveloper:driver/profile-generator-yash in airawatdeveloper …
10 profiles written to airawatdeveloper
```

2. Under the output, press **🔎 View demo.person_profile in Data**. The Data app opens in a new tab on `demo.person_profile`: your 10 profiles (ids `yash-1` … `yash-10`) and any that
other developers wrote. Click any row to see the full record and who wrote it.

Things to know:
- Debug is a real run, so the 10 profiles are now in your sandbox's registry.
- Each record id starts with `ds:airawatdeveloper:`, because a run can only write into its own organisation.
- Running Debug again rewrites the same 10 records (same ids), so they never duplicate — and never touches another developer's.
- The **View … in Data** button appears for every type listed under `writes` in the driver's `meta.yaml`.

---

## Step 4: Write the app that reads and adds profiles

### 4.1 Create and configure the app

1. Press **＋ Add → 📱 New App**.
2. Under **New — id**, enter `ds:airawatdeveloper:app/profile-viewer-yash` (with your username); under **Type it reads**, enter `demo.person_profile`. Press **Add + scaffold**.
3. Open **meta.yaml**. `required_schemas` already names the type; set the display name and the type the app may save:

```yaml
display_name: Profile Viewer
required_schemas: [demo.person_profile]   # the types this app reads
writes: [demo.person_profile]             # the types this app may save
```

   Press **Save**.

### 4.2 Implement the app

Open **dist/index.html**, replace everything with the following, and press **Save**:

```html
<!doctype html>
<meta charset="utf-8">
<title>Profile Viewer</title>
<link rel="stylesheet" href="/shared/aos.css">
<script src="/shared/i18n.js"></script>
<script src="/shared/aos.js"></script>
<div id="app">loading…</div>
<script>
  const TYPE = 'demo.person_profile';

  async function show() {
    const people = (await AOS.query(TYPE)).sort((a, b) => String(a.name).localeCompare(String(b.name)));
    AOS.page('app', { title: 'Profile Viewer', sub: people.length + ' people',
                      actions: [{ label: 'Add', primary: true, onClick: add }] },
      AOS.table(people, [{ key: 'name', label: 'Name' }, { key: 'age', label: 'Age', align: 'right' }],
                { empty: 'No profiles yet.' }));
  }

  function add() {
    AOS.form('Add a person', [
      { id: 'name', label: 'Name', required: true },
      { id: 'age', label: 'Age', type: 'number', required: true }
    ], { onSave: async v => {
      const r = await AOS.save({ schema: TYPE, name: v.name, age: v.age });
      if (!r.error) show();
      return r;                     // a refusal is shown in the form, with its reason
    } });
  }

  AOS.boot(show);
</script>
```

### 4.3 How the page talks to the platform

The page uses the platform's app library, **`/shared/aos.js`**, and its stylesheet, **`/shared/aos.css`**:

- **`AOS.boot(show)`** finds out which app this is and which organisation it runs in, then calls `show`.
- **`AOS.query(type)`** reads records of a type. The app may read only the types in its `required_schemas`.
- **`AOS.save(record)`** writes a record. It's saved as you, through this app. The library gives a new record its
  `id` (`ds:<your organisation>:demo.person_profile/…`); if the platform refuses it, `r.error` says why.
- **`AOS.page`**, **`AOS.table`** and **`AOS.form`** draw the heading, the table and the "Add a person" form in the
  platform's look, which follows each person's theme (dark, light or high contrast) and language.

The library also has `AOS.toast`, `AOS.modal`, number and date formatting, and more; the comment at the top of
`/shared/aos.js` lists everything.

---

## Step 5: Try it

1. With the app selected, press **▶ Debug**. A window opens on your desktop with a Name / Age table of every `demo.person_profile` in
   the sandbox — your 10, plus any other developers wrote — and the total ("N people") under the heading.
   > Debug reads data only in a **development** organisation, such as `airawatdeveloper`. Elsewhere the app has to be certified and published first.
2. Press **Add**, enter a person (for example your own name and age) and press **Save**. They appear in the table
   straight away, and the count goes up by one.
3. Press **▶ Debug** on the driver again, then press **▶ Debug** on the app again: the people you added from the app are still there. The driver only rewrites `yash-1` … `yash-10`; records added from the app get their own ids from the library.
4. Press **🔎 View demo.person_profile in Data** again. The Data app shows the person you added too. Open their record to see that it was written by you through the Profile Viewer app.

---

## Step 6: Publish it to the Marketplace and install it from there

So far everything lives in your sandbox. Now share it the way a real solution is shared: bundle the driver and the
app into one **solution**, publish it to the Marketplace, and install it back from there.

1. **Bundle it and install it locally.** Choose **Project ▾ → 🚀 Install locally (as a solution)**. Studio builds one
   solution from your project's components, certifies it and installs it in your sandbox:
   *"✓ composed ds:airawatdeveloper:solution/profiles-tutorial-yash (2 members, verified=true) and INSTALLED in your
   sandbox — open your app from the Desktop."*
   > If Studio warns that a record type is "not governed yet", that type has to be proposed and approved first (see
   > *Share the type with every organisation* below) — the Marketplace only carries governed types.
   > `demo.person_profile` is already governed.
2. **Publish it.** Choose **Project ▾ → ⬆ Publish solution to the Marketplace**. Studio confirms:
   *"✓ profiles-tutorial-yash submitted to the Marketplace — certified. It is listed once it is approved."*
3. **Wait for approval.** A reviewer approves each submission before it is listed.
4. **Install it from the Marketplace.** Open **Marketplace** on the desktop, find **Profiles Tutorial yash**, and press
   **Install**. The Profile Viewer now comes from the Marketplace — check that it works as it did in your sandbox.
5. **Publish a change.** Each version is listed only once. After a change, choose **🚀 Install locally** again — it
   makes the next version — and then **⬆ Publish solution to the Marketplace**.

---

## Troubleshooting

| What you see | Meaning | Fix |
|---|---|---|
| **New Project** or **New record type** says a role is needed | You don't have the role, or Studio hasn't picked it up | Ask an administrator for the role, then sign out and back in |
| ⚠ "… is already a type on the network" under the type's toolbar | Someone already uses that id, with its own shape | Choose another name, e.g. under `demo.` |
| ⚠ "This run printed nothing after the launcher line" | The driver never started | Add `if __name__ == "__main__":` with `driver.run()` at the end of `run.py` |
| No **View … in Data** button after Debug | The driver's `meta.yaml` doesn't list the type under `writes` | Put `demo.person_profile` in `writes` and `scopes` (Studio fills them in when you give **Type it writes** while adding the driver) |
| "unknown app", or the table stays on "loading…" | The page wasn't opened through Studio | Open it with **▶ Debug** on the app |
| "Error: schema '…' not in app allow-list" | The type isn't in `required_schemas` | Make `required_schemas` and `TYPE` match exactly (lower case) |
| "No profiles yet", although Debug wrote them | The page reads a different type | Check that `TYPE`, `required_schemas` and the driver's type are the same |
| A save error under the form | The record was refused | Check the id starts with `ds:<your organisation>:`, the type name is right, and the age is 1–3 digits |

---

## Next steps (optional)

**Put the app on the desktop**
Press **🚀 Run** on the app. Because you used **Save locally** on the type, Run accepts it: it installs only in your sandbox, and a **Profile Viewer** tile appears on your desktop. When you want others to use it, press **✔ Certify**, then **⬆ Publish** to submit it to the Marketplace.

**Run the driver on a schedule**
**🚀 Run** the driver, then add it under **Settings → Schedule**, for example daily.

**Share the type with every organisation**
Open the `demo.person_profile` tab and press **⬆ Propose**. Studio asks *"Propose demo.person_profile to the domain owner?"*; confirm, and it goes to the owner of the `demo` domain (the **airawatstandards** administrator, under **Networks → Airawat Commons → Vocabulary → Change requests**). Track it under **Contracts ▾ → 📥 My requests**. Your sandbox copy keeps working meanwhile.

**Open the Data app directly on a type**
Any link of the form `/apps/data/#schema=<type>` opens the Data app on that type, for example `/apps/data/#schema=demo.person_profile`. You can bookmark it or share it with your team.

## Where to go next

- **[Quickstart — the `aos` CLI](/developer/build/quickstart/)** — the same lifecycle from your own editor: `aos new → check → test → deploy --sandbox`.
- **[Tutorial — build a real solution (Air Intelligence)](/developer/tutorials/air-intelligence/)** — the next step up: a driver, an engine, a cited recommendation, and the Inbox, on a real running solution.
- **[What is a component?](/developer/build/what-is-a-component/)** and **[Anatomy of a component](/developer/build/anatomy/)** — the building block, in detail.
- **[Working with governed data](/developer/build/governed-data/)** — how a driver or engine reads and writes the shared record book.
- **[Build, test, publish](/developer/build/lifecycle/)** — the lifecycle and its two gates, spelled out.
- **[Deep Dives](/developer/deep-dives/)** — the concepts underneath: zero-trust, the shared vocabulary, components, runtimes, interaction, and more.
