---
name: ghl-funnels
description: "Read, build, clone, edit, and delete the user's GoHighLevel funnels and pages via GHL's internal API. Use when the user says: 'list my funnels', 'push these sections into my page', 'build this page in GHL', 'clone the workshop funnel', 'update the copy on my sales page', 'what's on page X', '/ghl-funnels'. Engine: engine/ghl_funnels.py."
user-invocable: true
---

# GHL FUNNELS

Lets the user control their GoHighLevel funnels and pages in plain English. The public GHL API has NO write access to funnels or pages; this uses the internal API (the same calls the funnel builder makes) to list, read, build, push HTML, clone, and delete.

**Engine:** `engine/ghl_funnels.py` (run with `python engine/ghl_funnels.py <cmd>`)
**Setup:** the user must complete `SETUP.md` first (a `.env` with their tokens).

---

## STEP 0 — first run / setup check

Run `python engine/ghl_funnels.py funnels`. If it prints `SETUP NEEDED: ...`, the user hasn't finished setup. Read the exact message and walk them through it using `SETUP.md`. Do NOT try to work around missing config or expired tokens; point them at the capture extension and wait.

If tokens expired mid-session (`Unauthorized`), tell them: "Open/refresh any GHL page, click the capture extension → Copy .env refresh config (or Copy .env tokens), paste into .env, then say go." If they used the set-once refresh option, the engine self-heals and this rarely happens.

---

## SAFETY (do not skip)

Every write is **dry-run + confirm**. NEVER push, build, create, clone, or delete without first showing the user exactly what will change and getting an explicit "yes". The engine enforces this (writes no-op until `--confirm`); you must also surface the plan and wait. Delete needs `--confirm` AND `--allow-delete`. This is the user's live account.

---

## What you can do

### Read (safe)
- **List funnels:** `funnels [--search TERM]` / **folders:** `folders`
- **Inspect a funnel:** `funnel <funnelId>` (steps + pages) / `pages <funnelId>` (the pageIds you need)
- **Inspect a page:** `blocks <pageId>` → the Custom Code elements on the page, in order, with char counts and previews. `page <pageId>` dumps the raw document (big; use only when you need the tree).

### Push HTML into an existing page (the headline job — write, dry-run + confirm)
The user has a folder of numbered HTML section files (e.g. `01-hero.html` ... `12-faq.html`) and a GHL page whose sections are Custom Code elements.

1. `blocks <pageId>` — count the elements.
2. `push <pageId> <dir>` — dry run. Shows a per-block plan: which file lands in which element, before/after sizes, changed or not.
3. Show the user the plan. On yes: `push <pageId> <dir> --confirm`.

File N maps to element N in order (naturally sorted, so 01-, 02-, ... 10- line up). If the file count and element count differ the engine **refuses and reports** rather than guessing; fix by adding/removing Custom Code elements in the builder, then re-run. HTML comments are stripped by default (they're authoring notes, not page content); `--keep-comments` disables that.

### Build a whole page from scratch (write, dry-run + confirm)
For an EMPTY page: `build <pageId> <dir>` creates one full-bleed section per HTML file. Options: `--bg '#EEEAE6'` default section background (without it sections render transparent/white), `--dark 01-hero.html,12-footer.html` for dark section backgrounds behind specific files. If the page already has Custom Code elements, the engine says so; use `push` instead.

Programmatic extras (import `GHLFunnels` in Python): `build_two_column_section()` for checkout-style layouts (order form left, offer stack right, each column holding multiple custom-code elements so a native GHL element can be dropped between them).

### Create / clone (write, dry-run + confirm)
- `create-funnel "Name" [--parent <folderId>]` — new empty funnel (`folders` lists folder ids).
- `add-page <funnelId> "Page Name" [--url slug]` — new step + page, returns the new pageId. GHL rewrites the slug (appends "-page"); report the `actualUrl` from the response. **The page is NOT published** — it 404s on the live domain until published in the GHL builder. Always tell the user this.
- `clone <funnelId> "New Name"` — clones the whole funnel (all steps + pages) into the same location. The clone is async and the API doesn't return the new id; the engine looks it up by name. If `matches` is empty, wait a few seconds and `funnels --search "New Name"`.

### Delete (write — DOUBLE guard)
`delete-funnel <funnelId> --confirm --allow-delete`. Always: (1) name exactly what will be deleted (the dry run resolves the funnel name), (2) confirm it's not a live funnel with traffic, (3) get an explicit yes. Needs `GHL_USER_ID` in `.env`.

---

## The common jobs

**"Update the copy on my sales page":** find the funnel (`funnels --search`), find the page (`pages`), check `blocks`, edit the local HTML files, `push` dry-run, confirm, push.

**"Set up next month's workshop funnel":** `clone` the current one with the new name, find the new funnel id, `pages` to get the new pageIds, then `push` updated section files into each page. Remind the user to publish pages and check domain/path settings in the builder.

**"Build this page in GHL":** confirm there's a target page (or `create-funnel` + `add-page` first), then `build` from the section folder with the right `--bg`. Remind them to publish.

---

## Limits (be honest about these)

- Native GHL elements (order forms, calendars, surveys, videos) can't be authored from here. Build around them: push the custom-code sections, and have the user drop the native element in the builder. `build_two_column_section` leaves slots for exactly this.
- Publishing a page is builder-only. Everything written here lands as a draft.
- This is GHL's undocumented internal API; it can change without notice on any GHL release. If a call starts failing with odd errors, don't brute-force it — tell the user the API may have shifted and the affected call needs a fresh capture.

## Output style
- Concise. Tables, not raw JSON. After any write, state plainly what happened and what the user still has to do in the builder (publish, drop native elements, check domain).
