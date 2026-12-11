# JavaScript SDK reference — `AOS` (`/shared/aos.js`)

*The app library every AirawatOS app loads. It handles the plumbing — which app this is, which organisation it
runs in, reading and saving records, ids, errors, escaping, theme and language — so your page holds only its own
screens.*

An app is a web page that runs **as the signed-in person**, inside the desktop. It talks to the platform only
through the app host's `/bridge`, and only for the record types its `meta.yaml` lists (`required_schemas` to read,
`writes` to save). `AOS` is a thin, dependency-free layer over that bridge, served by the platform itself — no
build step, no npm.

- The [Studio Quickstart](/developer/get-started/quickstart/) builds a complete app with it (Step 4).
- [Writing components (by kind)](/developer/build/writing-components/) shows an app's `meta.yaml`.

## Load it

```html
<!doctype html>
<meta charset="utf-8">
<title>My App</title>
<link rel="stylesheet" href="/shared/aos.css">   <!-- the platform's look: themes, tables, forms, buttons -->
<script src="/shared/i18n.js"></script>          <!-- language + number/date formatting (recommended) -->
<script src="/shared/aos.js"></script>           <!-- the SDK: window.AOS -->
<div id="app">loading…</div>
<script>
  AOS.boot(async () => {
    const people = await AOS.query('demo.person_profile');
    AOS.page('app', { title: 'People', sub: people.length + ' records' },
      AOS.table(people, [{ key: 'name', label: 'Name' }, { key: 'age', label: 'Age', align: 'right' }]));
  });
</script>
```

`aos.css` follows each person's theme (dark, light, high contrast) and writing direction; `i18n.js` gives
`AOS.t`, `AOS.n`, `AOS.money` and `AOS.date` the person's language. Both are optional, but without `i18n.js`
the built-in labels ("Save", "Cancel") show as keys.

## Start-up

| | |
|---|---|
| `AOS.boot(fn)` | Reads the app's `config.json` and the person's session, sets the language and theme, fills `AOS.appId`, `AOS.tenant`, `AOS.locale`, then calls `fn({config, session})`. Call it once; put everything else inside. |
| `AOS.appId` | this app's id (the last part of its component id) — sent with every bridge call for you |
| `AOS.tenant` | the organisation the app is running in |
| `AOS.locale` | the person's language, e.g. `en`, `hi`, `ar` |
| `AOS.config()` / `AOS.session()` | the raw `config.json` and session (cached) |

## Records

| | |
|---|---|
| `await AOS.query(type, filter?)` | The records of a type the app may read, as plain objects. `filter` adds bridge options (e.g. `{limit: 50}`). If the platform refuses, you get `[]`, a ⚠ notice is shown, and `AOS.lastError` says why. |
| `await AOS.save(record)` | Saves one record **as the signed-in person, through this app**. `record` needs a `schema`; if it has no `id`, one is made for you (`AOS.newId`). Returns the platform's reply — check `r.error`, which is always a readable reason when the save was refused (wrong type, failed a house rule, missing role). |
| `AOS.newId(type)` | a new id for a record of that type: `ds:<organisation>:<type>/<random>` |
| `await AOS.run(verb, params)` | calls a platform verb through `/bridge/<verb>` (e.g. a workflow or engine action the app is allowed to use) |
| `await AOS.get(path)` / `await AOS.post(path, body)` | raw same-site calls, returning parsed JSON — for bridge routes the helpers above don't cover |

```js
const r = await AOS.save({ schema: 'demo.person_profile', name: 'Asha', age: '34' });
if (r.error) AOS.toast('⚠ ' + r.error); else AOS.toast('Saved');
```

## Screens

All of these produce elements styled by `aos.css`, and escape text for you.

| | |
|---|---|
| `AOS.page(mount, {title, sub, actions}, children)` | Clears `mount` (an element or its id) and draws a heading, a subtitle, buttons on the right (`actions: [{label, onClick, primary}]`) and the children. |
| `AOS.table(rows, columns, {empty, caption})` | A table. Each column: `{key, label}` plus optionally `align: 'right'`, `fmt` (one of `'num'`, `'money'`, `'date'`, `'pill'`), `bold: true`, or `render` (a function from the row to text or an element). `empty` is shown when there are no rows. |
| `AOS.form(title, fields, {onSave, submitLabel, onReady})` | A form in a dialog. Each field: `{id, label, type?, required?, value?, placeholder?, options?, rows?, hidden?, onChange?}` — `type` is any input type, `'select'` or `'textarea'`. Required fields are checked. `onSave(values)` may be async; if it returns `{error}`, the error is shown in the form and it stays open, otherwise it closes. |
| `AOS.modal(html)` | A dialog (focus kept inside, Esc closes). Returns `{q(selector), close(), el}`. |
| `AOS.toast(message)` | A short notice at the bottom; a message starting with ⚠ shows as an error. |
| `AOS.el(tag, attrs, children)` | Builds an element: `attrs` may include `class`, `onclick`-style handlers and `html` (trusted text only). |
| `AOS.btn(label, onClick, {primary, small, ariaLabel})` | A button. |
| `AOS.devBadge(record)` / `AOS.devBadgeHtml(record)` / `AOS.isDev(record)` | The "Under Development" badge for things built in a sandbox. |

```js
AOS.form('Add a person', [
  { id: 'name', label: 'Name', required: true },
  { id: 'age', label: 'Age', type: 'number', required: true }
], { onSave: async v => {
  const r = await AOS.save({ schema: 'demo.person_profile', name: v.name, age: v.age });
  if (!r.error) show();
  return r;                      // a refusal stays in the form, with its reason
} });
```

## Text, numbers and dates

| | |
|---|---|
| `AOS.esc(text)` | escapes text for HTML — use it whenever you build HTML strings yourself |
| `AOS.t(key, vars)` | a translated label (needs `i18n.js`) |
| `AOS.n(x)` / `AOS.money(x, currency)` / `AOS.date(d)` | formatted for the person's language and the organisation's settings |
| `AOS.theme(name)` / `AOS.themes` | switch the theme (`'dark'`, `'light'`, `'high-contrast'`, or `''` for the default) and remember it |

## Assistant and voice

| | |
|---|---|
| `AOS.assistant({title, system, context, chips, actions, run, language})` | Adds a ✨ button that opens an AI assistant grounded in **your** data: `system` is its instructions, `context` (text, or a function returning text) is what it may answer from, `chips` are suggested questions. Each entry of `actions: [{name, …}]` is something it may *propose*; the person confirms with a button, and `run(name, params)` carries it out. It never acts on its own. |
| `AOS.mic(button, textField, {language, status})` | Turns a button into dictation: the person speaks, the words are typed into `textField`. |

```js
AOS.assistant({
  title: 'People analyst',
  system: 'Answer only from the CONTEXT, briefly.',
  context: () => JSON.stringify(people.slice(0, 200)),
  chips: ['How many people are over 60?']
});
```

## What an app can and cannot do

- It acts **as the signed-in person**: it can read and save only what that person may, and only the record types
  in its `meta.yaml`. A refusal comes back as `r.error` (or `AOS.lastError` for reads).
- It reaches the platform only through `/bridge` on its own site — not other hosts, not the kernel directly.
- Links to other apps (`/apps/<id>/#…`) open as windows on the desktop; a preview opened with `window.open` does too.
