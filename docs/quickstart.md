# Quickstart — your first data app in Studio

*Build a record type, a driver that writes data into the registry, and an app that reads it and lets people add to it — in your development sandbox, in the browser, in about twenty minutes.*

This quickstart uses **Studio**, the platform's own in-browser build workspace — no toolchain to install. Prefer to build in your own editor? The same lifecycle runs from the command line — see the [**`aos` CLI quickstart**](/developer/build/quickstart/).

You'll build three things in your development sandbox (`airawatdeveloper`):

1. A **record type**, `demo.person_profile` — a person's name and age.
2. A **driver**, which writes 10 random profiles into the registry.
3. An **app**, which lists the profiles and lets you add one.

Everything stays in your sandbox. Nothing is filed to the network or the Marketplace.

> **You share the sandbox.** Everyone in `airawatdeveloper` builds in the same organisation, so component names and
> record ids must be your own. Wherever this tutorial shows **`yash`**, put **your username** instead (it is shown at
> the top right of the desktop). The record type `demo.person_profile` is shared: if someone already saved it, saving
> it again with the same definition is fine — and the app will list their profiles too.

## Before you start

- Sign in to `airawatdeveloper` and open **Studio** from the desktop.
- Creating a project and a record type needs a project-creating role: administrator, product manager or project manager. A business analyst can create record types but not projects. If you only have the developer role, ask one of them to create the project and add you under **Project ▾ → 👥 Team & roles…** (Studio tells you which role is missing if you try.)
- If you were given a role recently, sign out and back in so Studio shows the matching menus.
- The left side of Studio lists everything in your project. **＋ Add** at the top of that list (or right-clicking empty space in it) creates new things.

---

## Step 1: Create a project

1. Choose **Project ▾ → ＋ New Project…**
2. **Name:** `Profiles Tutorial`.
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

4. Press **💾 Save locally** (or Ctrl/Cmd-S). The type is saved in your project and, in a development organisation such as `airawatdeveloper`, also made usable in your sandbox: every write of `demo.person_profile` there is checked against this definition, and **Publish** to your sandbox accepts components that use it. Nothing is sent to the network. The message under the toolbar confirms it: *"✓ sandbox-only — installed in your sandbox and approved for your development organisation."*

What the definition says:
- every profile has a `name`;
- `age` is text of 1–3 digits;
- `tenant` and the `created_*` / `updated_*` fields are listed because the platform may add them when saving;
- `additionalProperties: false` refuses any field not listed here.

> **⬆ Publish** (in the same toolbar) is only for sharing the type with every organisation — see *Next steps*.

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

### 3.3 Test the driver and see the data

1. Press **Test**. The **Output** panel shows:

```
✓ ran OK
[launcher] dev run of ds:airawatdeveloper:driver/profile-generator-yash in airawatdeveloper …
10 profiles written to airawatdeveloper
```

2. Under the output, press **🔎 View demo.person_profile in Data**. The Data app opens in a new tab on `demo.person_profile`: your 10 profiles (ids `yash-1` … `yash-10`) and any that
other developers wrote. Click any row to see the full record and who wrote it.

Things to know:
- Test is a real run, so the 10 profiles are now in your sandbox's registry.
- Each record id starts with `ds:airawatdeveloper:`, because a run can only write into its own organisation.
- Running Test again rewrites the same 10 records (same ids), so they never duplicate — and never touches another developer's.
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
<style>
  body { font-family: -apple-system, system-ui, sans-serif; margin: 24px; background: #0d1117; color: #e6edf3; }
  table { border-collapse: collapse; width: 100%; max-width: 520px; }
  th, td { border-bottom: 1px solid #21262d; padding: 8px; text-align: left; font-size: 14px; }
  th { color: #8b949e; font-weight: 600; }
  td.n { text-align: right; }
  form { display: flex; gap: 8px; margin: 16px 0; max-width: 520px; }
  input { flex: 1; padding: 8px; background: #161b22; color: #e6edf3; border: 1px solid #30363d; border-radius: 6px; }
  button { padding: 8px 14px; border: 0; border-radius: 6px; background: #2f81f7; color: #fff; font-weight: 600; cursor: pointer; }
  #msg { color: #f85149; font-size: 13px; }
</style>
<h2>Profile Viewer</h2>
<form id="f">
  <input id="name" placeholder="Name" required>
  <input id="age" placeholder="Age" type="number" min="0" max="130" required style="flex:0 0 90px">
  <button>Add</button>
</form>
<div id="msg"></div>
<div id="app">loading…</div>
<script>
  const APP = 'profile-viewer-yash', SCHEMA = 'demo.person_profile';   // APP = the last part of your app's id
  const post = (p, b) => fetch(p, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(b)
  }).then(r => r.json());
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  let tenant = '';

  async function load() {
    const d = await post('/bridge/query', { app_id: APP, schema: SCHEMA });
    if (d.error) { document.getElementById('app').textContent = 'Error: ' + d.error; return; }
    const rows = (d.results || []).sort((a, b) => String(a.name).localeCompare(String(b.name)));
    document.getElementById('app').innerHTML = rows.length
      ? '<table><tr><th>Name</th><th style="text-align:right">Age</th></tr>' +
        rows.map(r => `<tr><td>${esc(r.name)}</td><td class="n">${esc(r.age)}</td></tr>`).join('') +
        `</table><p style="color:#8b949e;font-size:13px">${rows.length} people</p>`
      : '<p>No profiles yet.</p>';
  }

  document.getElementById('f').onsubmit = async e => {
    e.preventDefault();
    const name = document.getElementById('name').value.trim();
    const age = document.getElementById('age').value.trim();
    const r = await post('/bridge/save', {
      app_id: APP,
      object: { schema: SCHEMA, id: `ds:${tenant}:demo.person_profile/u${Date.now()}`, name, age }
    });
    if (r.error || r.detail) { document.getElementById('msg').textContent = r.error || r.detail; return; }
    document.getElementById('msg').textContent = '';
    document.getElementById('f').reset();
    load();
  };

  fetch('config.json').then(r => r.json()).then(c => { tenant = c.tenant; load(); });
</script>
```

### 4.3 How the page talks to the platform

- **`/bridge/query`** reads records of a type. The app may read only the types in its `required_schemas`.
- **`/bridge/save`** writes a record. It's saved as you, through this app. Every record needs a `schema` and an `id` starting with `ds:<your organisation>:`.
- **`config.json`** is provided by the platform and tells the page which organisation it's running in.
- `APP` must be the last part of the app's id (`profile-viewer-yash`, with your username).

---

## Step 5: Try it

1. With the app selected, press **Preview**. A new tab opens with a Name / Age table of every `demo.person_profile` in
   the sandbox — your 10, plus any other developers wrote — and the total ("N people") underneath.
   > Preview reads data only in a **development** organisation, such as `airawatdeveloper`. In staging or production the app has to be published first.
2. Add a person, for example your own name and age, and press **Add**. They appear in the table straight away, and the
   count goes up by one.
3. Run the driver's **Test** again, then **refresh the preview tab**: the people you added from the app are still there. The driver only rewrites `yash-1` … `yash-10`; app-added records have their own ids (`u…`).
4. Press **🔎 View demo.person_profile in Data** again. The Data app shows the person you added too. Open their record to see that it was written by you through the Profile Viewer app.

---

## Troubleshooting

| What you see | Meaning | Fix |
|---|---|---|
| **New Project** or **New record type** says a role is needed | You don't have the role, or Studio hasn't picked it up | Ask an administrator for the role, then sign out and back in |
| ⚠ "… is already a type on the network" under the type's toolbar | Someone already uses that id, with its own shape | Choose another name, e.g. under `demo.` |
| ⚠ "This run printed nothing after the launcher line" | The driver never started | Add `if __name__ == "__main__":` with `driver.run()` at the end of `run.py` |
| No **View … in Data** button after Test | The driver's `meta.yaml` doesn't list the type under `writes` | Put `demo.person_profile` in `writes` and `scopes` (Studio fills them in when you give **Type it writes** while adding the driver) |
| "Error: unknown app" in Preview | The page wasn't opened through Studio's Preview, or `APP` doesn't match the app's id | Open it with **Preview**; set `APP` to the last part of the id |
| "Error: schema '…' not in app allow-list" | The type isn't in `required_schemas` | Make `required_schemas` and `SCHEMA` match exactly (lower case) |
| "No profiles yet", although Test wrote them | The page reads a different type | Check that `SCHEMA`, `required_schemas` and the driver's type are the same |
| A save error under the form | The record was refused | Check the id starts with `ds:<your organisation>:`, the type name is right, and the age is 1–3 digits |

---

## Next steps (optional)

**Put the app on the desktop**
Press **Publish** on the app. Because you used **Save locally** on the type, Publish to your sandbox accepts it: in a development organisation it installs only in your sandbox, and a **Profile Viewer** tile appears on your desktop.

**Run the driver on a schedule**
**Publish** the driver (it needs a green Test first), then add it under **Settings → Schedule**, for example daily.

**Share the type with every organisation**
Open the `demo.person_profile` tab and press **⬆ Publish**. Studio asks *"Publish demo.person_profile to the network?"*; confirm, and it goes to the owner of the `demo` domain (the **airawatstandards** administrator, under **Networks → Airawat Commons → Vocabulary → Change requests**). Track it under **Contracts ▾ → 📥 My requests**. Your sandbox copy keeps working meanwhile.

**Open the Data app directly on a type**
Any link of the form `/apps/data/#schema=<type>` opens the Data app on that type, for example `/apps/data/#schema=demo.person_profile`. You can bookmark it or share it with your team.

## Where to go next

- **[Quickstart — the `aos` CLI](/developer/build/quickstart/)** — the same lifecycle from your own editor: `aos new → check → test → deploy --sandbox`.
- **[Tutorial — build a real solution (Air Intelligence)](/developer/tutorials/air-intelligence/)** — the next step up: a driver, an engine, a cited recommendation, and the Inbox, on a real running solution.
- **[What is a component?](/developer/build/what-is-a-component/)** and **[Anatomy of a component](/developer/build/anatomy/)** — the building block, in detail.
- **[Working with governed data](/developer/build/governed-data/)** — how a driver or engine reads and writes the shared record book.
- **[Build, test, publish](/developer/build/lifecycle/)** — the lifecycle and its two gates, spelled out.
- **[Deep Dives](/developer/deep-dives/)** — the concepts underneath: zero-trust, the shared vocabulary, components, runtimes, interaction, and more.
