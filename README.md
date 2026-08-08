# GHL Funnel CLI

Control your GoHighLevel funnels and pages from Claude Code, in plain English.

GoHighLevel's official API has **no write access to funnels or pages at all**.
You can't list them, can't read a page, can't change a word of copy. This tool
uses GHL's **internal API** (the same calls the funnel builder itself makes)
so you can:

- **List & inspect** every funnel, its steps, and its pages
- **Push HTML sections** straight into a page's Custom Code elements (write your
  page as numbered HTML files, push, done — no copy-paste into the builder)
- **Build a whole page** from a folder of HTML files, one section per file
- **Clone** a funnel (all steps + pages) for next month's campaign
- **Create** new funnels and pages from scratch
- **Delete** funnels (safely, with double confirmation)

You do it all by talking to Claude Code: *"push these sections into my sales
page"*, *"clone the workshop funnel and call it September"*, *"update the copy
on the checkout page"*.

---

## ⚠️ Read this first
This uses GoHighLevel's **internal/unofficial API**. It is not supported by GHL
and may violate their terms of service. Use it on your own account, at your own
risk. Your tokens stay on your machine in a `.env` file that is never committed
or shared. There is no server, nothing leaves your computer except calls to GHL.

---

## Setup
See **[SETUP.md](SETUP.md)**. About 15 minutes, no coding required. You install a
small Chrome extension, copy a few values, paste them into one file.

## Safety
Every change (push / build / create / clone / delete) is **dry-run + confirm**.
Claude always shows you exactly what will happen — including a per-block plan of
which file lands in which page element — and waits for your "yes" before
anything touches your account. Deletes have an extra confirmation. Pages you
create or edit stay **drafts** until you publish them in the GHL builder, so
nothing goes live by accident.

## What's in here
```
engine/ghl_funnels.py     the tool (you don't edit this; Claude runs it)
engine/templates/         a real captured GHL section scaffold (used to build pages)
extension/                the Chrome extension that grabs your token
.claude/skills/           the Claude Code skill (the plain-English interface)
.env.example              copy to .env and fill in (see SETUP.md)
SETUP.md                  step-by-step setup
```

## How it works (for the curious)
The GHL web app authenticates with a Firebase token + a LeadConnector bearer
token. The capture extension reads those from your logged-in browser session.
The tool uses them to call `backend.leadconnectorhq.com` the same way the funnel
builder does: fetch the page's JSON tree, swap the HTML inside its Custom Code
elements, and save it back with `autosave`. With the "refresh config" option, it
renews its own tokens so you set it up once and forget it.

## Limits
- Native GHL elements (order forms, calendars, surveys) can't be authored from
  here — push your custom sections around them and drop the native element in
  the builder.
- Publishing is builder-only. Everything this writes lands as a draft.
- This is an undocumented API; GHL can change it without notice. If something
  breaks after a GHL update, it needs a re-capture, not a workaround.

---

*Not affiliated with or endorsed by GoHighLevel.*
