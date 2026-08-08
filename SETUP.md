# Setup SOP — GHL Funnel CLI

Follow these steps once. After this, you control your GoHighLevel funnels and
pages by talking to Claude Code in plain English ("list my funnels", "push these
sections into my sales page", "clone the workshop funnel for September").

You do NOT need to know how to code. You'll install one Chrome extension, copy
a few values, and paste them into one file. Budget ~15 minutes.

> ⚠️ This uses GoHighLevel's internal API (the same calls the GHL website makes).
> It is unofficial and may be against GHL's terms of service. Use it on your own
> account, at your own risk. Never share your `.env` file, it holds keys to your account.

---

## What you need first
- A GoHighLevel account (any plan with at least one sub-account/location).
- Google Chrome.
- [Claude Code](https://claude.com/claude-code) installed.
- [Python 3.10+](https://www.python.org/downloads/) installed (during install, tick "Add Python to PATH").

---

## Step 1 — Get the code onto your computer
1. Download this repo (green "Code" button → "Download ZIP", then unzip), OR clone it.
2. Open the folder in Claude Code (open the folder, then start Claude Code there).

## Step 2 — Find your Location ID
1. Log into GoHighLevel in Chrome.
2. Look at the address bar. The URL has `/location/XXXXXXXX/` in it.
3. That `XXXXXXXX` (a long string of letters/numbers) is your **Location ID**. Copy it.

## Step 3 — Install the capture extension (one time)
This little extension grabs the login token your browser already has, so the
tool can act on your behalf. It runs only on GHL pages and never sends anything
anywhere; everything stays on your machine.

1. In Chrome go to `chrome://extensions`
2. Turn ON **Developer mode** (top-right toggle).
3. Click **Load unpacked**.
4. Select the `extension` folder inside this project.
5. Pin it (puzzle-piece icon → pin "GHL API Capture").

## Step 4 — Grab your tokens
1. Open (or refresh) any GoHighLevel page. Wait ~3 seconds.
2. Click the extension icon. You'll see "Tokens: captured ... ago".
3. Click **Copy .env refresh config** (recommended — this auto-renews so you
   rarely redo this). If that button says no token yet, refresh the GHL page and wait.

## Step 5 — Create your .env file
1. In the project folder, find `.env.example`.
2. Make a copy named exactly `.env` (no `.example`).
   - Easiest: tell Claude Code "copy .env.example to .env and open it".
3. Paste your **Location ID** into the `GHL_LOCATION_ID=` line.
4. Paste the **refresh config** you copied in Step 4 (the two `GHL_FIREBASE_...` lines).
5. Save.

## Step 6 — Test it
In Claude Code, say:

> **"List my funnels."**

If you see your funnels listed, you're done. 🎉

If it says "SETUP NEEDED", read the message, it tells you exactly which line is
missing. Usually it's the Location ID or the tokens. Fix that line and try again.

---

## Optional — enable delete
Everything except deleting funnels works with the steps above. To also **delete**
funnels, add one more value to `.env`:

- `GHL_USER_ID` — your user ID (ask Claude: "find my user ID from a captured
  call" after you've loaded a GHL page with the extension on, or it appears in
  network requests as the logged-in user id).

If you skip this, the tool will tell you when an action needs it.

---

## When tokens stop working
- If you used **Step 4 refresh config**: the tool renews itself. You should
  rarely see expiry. If a refresh ever fails (e.g. you logged out everywhere),
  just redo Step 4.
- If you used the simpler "Copy .env tokens" option instead: those last ~1 hour.
  When the tool says "Unauthorized", refresh a GHL page, click the extension →
  Copy .env tokens, paste over the old lines in `.env`, save, try again.

---

## What to ask Claude once it's working
- "List my funnels" / "search my funnels for workshop"
- "What pages are in funnel X?" / "show me the blocks on page Y"
- "Push the sections in this folder into my sales page" (it shows the plan first)
- "Build this page from my HTML files"
- "Clone my workshop funnel and call it September"
- "Create a new funnel called Fall Challenge with an opt-in page"
- "Delete that test funnel" (it always shows you what it is and asks first)

## How you'll actually use it (the workflow)
1. Write (or have Claude write) your page as numbered HTML section files:
   `01-hero.html`, `02-pain.html`, ... `12-faq.html`, one file per section.
2. In GHL, your page holds one **Custom Code** element per section (or start
   from an empty page and let the tool build the sections for you).
3. Say "push these into page X". Claude shows you which file lands in which
   element, you say yes, and the page updates.
4. Publish in the GHL builder when you're happy. Nothing goes live until you do.
