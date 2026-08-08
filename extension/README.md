# GHL Workflow API Capture Extension

Tiny Chrome extension that records GHL's internal workflow API calls (URL, method, request body, response body, auth headers) from inside the cross-origin builder iframe. We need this because the builder is sandboxed cross-origin, so the calls can't be captured from the page console.

## Install (one time)
1. Chrome → `chrome://extensions`
2. Toggle **Developer mode** (top right)
3. Click **Load unpacked**
4. Select this folder: `scripts/ghl/workflow-capture-extension`
5. Pin the extension (puzzle icon → pin "GHL Workflow API Capture")

## Capture pass
1. Go to GroupFuel → Automation → Workflows.
2. Click the extension icon → **Clear captures** (start clean).
3. Now perform each action ONCE, slowly, letting each load:
   - **Open** an existing workflow (captures READ detail)
   - Click **Create workflow** → start from scratch (captures CREATE)
   - Add a **Trigger** (captures trigger shape)
   - Add an **Email** action step, set subject/body, save
   - Add a **Wait** step
   - Add an **If/Else** condition
   - Click **Save** (captures UPDATE)
   - Optionally **Publish** then unpublish (captures publish endpoints)
4. Click the extension icon → **Download captures JSON**.
5. Save the downloaded `ghl-workflow-captures.json` into
   `research/ghl/internal-api-spec/captures/` and tell Claude.

Claude reads the captures and builds the Python engine + `/ghl-workflows` skill from the real endpoint shapes.

## Refresh engine tokens (.env)
The Python engine (`scripts/ghl/ghl_internal.py`) needs the internal browser tokens, which expire ~60 min. To refresh:
1. Open/refresh any GHL page (so a fresh token is captured).
2. Click the extension icon → **Copy .env tokens**.
3. Paste into the repo `.env`, replacing the old `GHL_INTERNAL_BEARER` + `GHL_INTERNAL_TOKEN_ID` lines.

The popup shows how many minutes ago the token was captured so you know if it's stale.

## Notes
- Records ONLY URLs matching `workflow|automation|trigger` on `leadconnectorhq.com`. No other traffic is touched.
- Bodies are trimmed to 20KB each, last 500 calls kept.
- Local use only. Do not distribute.
