"""
GHL Funnel CLI — control your GoHighLevel funnels and pages from Claude Code.

Create, clone, read, and edit GoHighLevel funnels and PAGES via GHL's internal
API (the same endpoints the funnel builder itself calls). The public API has no
write access to funnels or pages at all; this does.

The headline feature is push_html_blocks(): take a folder of numbered HTML
section files (01-hero.html, 02-pain.html, ...) and push them straight into the
Custom Code elements of a GHL page. No copy-paste. build_page_from_html() goes
further and builds a whole page from scratch, one section per file.

You should not need to read this file. Talk to Claude Code in plain English
("list my funnels", "push these sections into my sales page", "clone the
workshop funnel for next month") and it runs this for you. This docstring is
here so Claude knows how it works.

SETUP (one time): see SETUP.md. You need a .env file with:
    GHL_LOCATION_ID             your sub-account id
    GHL_FIREBASE_REFRESH_TOKEN  } from the capture extension, set-once auto-refresh
    GHL_FIREBASE_API_KEY        }
  (or, per-session instead of the two Firebase lines:)
    GHL_INTERNAL_BEARER
    GHL_INTERNAL_TOKEN_ID
  optional but needed to DELETE funnels:
    GHL_USER_ID

SAFETY: every write is dry-run + confirm. Nothing changes your account until
confirm=True is passed. Deleting a funnel needs confirm=True AND
allow_delete=True. The Claude skill always shows you the plan and waits for
your yes. push_html_blocks() additionally shows a per-block diff summary in its
dry run so you see exactly which element gets which file before it writes.
"""

import argparse
import glob
import json
import os
import re
import string
import sys
import uuid
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

BASE = "https://backend.leadconnectorhq.com"
SECURETOKEN_URL = "https://securetoken.googleapis.com/v1/token"
LOGIN_TOKEN_URL = f"{BASE}/oauth/2/login/token"


class GHLAuthError(RuntimeError):
    """Tokens missing or expired."""


class GHLConfigError(RuntimeError):
    """Required .env config missing."""


def _refresh_firebase_id_token(refresh_token, api_key):
    r = requests.post(SECURETOKEN_URL, params={"key": api_key},
                      data={"grant_type": "refresh_token", "refresh_token": refresh_token},
                      timeout=30)
    if not r.ok:
        raise GHLAuthError(
            "Token refresh failed. Your refresh token may have been revoked. "
            "Re-grab it from the capture extension ('Copy .env refresh config')."
        )
    j = r.json()
    return j.get("id_token"), j.get("refresh_token")


# GHL node ids are `{prefix}-{nanoid10}`; alphabet observed in captures.
_NANO_ALPHABET = string.ascii_letters + string.digits + "_-"


def _nanoid(n=10):
    """Client-side id generator matching GHL's observed format.

    Verified in the capture pass that the server never mints or rewrites node
    ids, so generating them locally is safe.
    """
    return "".join(_NANO_ALPHABET[b % len(_NANO_ALPHABET)] for b in os.urandom(n))


def node_id(prefix):
    return f"{prefix}-{_nanoid()}"


def _natural_key(s):
    """Sort 01-, 02-, ..., 10- correctly instead of lexicographically."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def strip_html_comments(html):
    """Remove build-instruction comments from section files.

    Section files often start with a comment block telling a human which GHL row
    settings to use. That's authoring guidance, not page content, so it should
    not ship into the live page.
    """
    return re.sub(r"<!--.*?-->", "", html, flags=re.S).strip()


class GHLFunnels:
    """Funnel + page operations over GHL's internal API."""

    def __init__(self):
        self.location_id = os.environ.get("GHL_LOCATION_ID", "")
        self.user_id = os.environ.get("GHL_USER_ID", "")
        self.bearer = os.environ.get("GHL_INTERNAL_BEARER", "")
        self.token_id = os.environ.get("GHL_INTERNAL_TOKEN_ID", "")
        self.refresh_token = os.environ.get("GHL_FIREBASE_REFRESH_TOKEN", "")
        self.firebase_key = os.environ.get("GHL_FIREBASE_API_KEY", "")
        self._refreshed = False

        if not self.location_id:
            raise GHLConfigError(
                "GHL_LOCATION_ID is not set in .env. See SETUP.md step 2 "
                "(it's the long ID in your GHL URL after /location/)."
            )
        if not self.bearer and not (self.refresh_token and self.firebase_key):
            raise GHLAuthError(
                "No auth tokens in .env. Open the capture extension and either:\n"
                "  - click 'Copy .env refresh config' (recommended, set-once), or\n"
                "  - click 'Copy .env tokens' (lasts ~1 hour)\n"
                "then paste into .env. See SETUP.md steps 3-4."
            )

    # ---- auth ----
    def _can_autorefresh(self):
        return bool(self.refresh_token and self.firebase_key)

    def _do_refresh(self):
        new_id, new_rt = _refresh_firebase_id_token(self.refresh_token, self.firebase_key)
        if not new_id:
            raise GHLAuthError("Token refresh returned nothing usable.")
        self.token_id = new_id
        if new_rt:
            self.refresh_token = new_rt
        r = requests.post(LOGIN_TOKEN_URL,
                          headers={"token-id": new_id, "channel": "APP", "source": "WEB_USER",
                                   "version": "2021-07-28", "content-type": "application/json"},
                          json={}, timeout=30)
        if r.ok:
            try:
                d = r.json()
                tok = d.get("access_token") or d.get("accessToken") or d.get("token") or ""
                if tok:
                    self.bearer = tok
            except ValueError:
                pass
        self._refreshed = True

    def _persist_refresh(self):
        if not self.refresh_token:
            return
        env = ROOT / ".env"
        try:
            lines = env.read_text(encoding="utf-8").splitlines()
        except OSError:
            return
        out, found = [], False
        for ln in lines:
            if ln.startswith("GHL_FIREBASE_REFRESH_TOKEN="):
                out.append(f"GHL_FIREBASE_REFRESH_TOKEN={self.refresh_token}"); found = True
            else:
                out.append(ln)
        if not found:
            out.append(f"GHL_FIREBASE_REFRESH_TOKEN={self.refresh_token}")
        try:
            env.write_text("\n".join(out) + "\n", encoding="utf-8")
        except OSError:
            pass

    def _headers(self):
        h = {
            "authorization": self.bearer if self.bearer.lower().startswith("bearer ")
            else f"Bearer {self.bearer}",
            "channel": "APP", "source": "WEB_USER", "version": "2021-07-28",
            "accept": "application/json, text/plain, */*", "content-type": "application/json",
        }
        if self.token_id:
            h["token-id"] = self.token_id
        return h

    def _req(self, method, path, params=None, body=None, _retry=True):
        if not self.bearer and self._can_autorefresh() and not self._refreshed:
            self._do_refresh(); self._persist_refresh()
        r = requests.request(method, f"{BASE}{path}", headers=self._headers(),
                             params=params, json=body, timeout=60)
        if r.status_code == 401:
            if _retry and self._can_autorefresh():
                self._refreshed = False
                self._do_refresh(); self._persist_refresh()
                return self._req(method, path, params=params, body=body, _retry=False)
            raise GHLAuthError(
                "Unauthorized (tokens expired). Re-grab from the capture extension "
                "and update .env. See SETUP.md."
            )
        if not r.ok:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        if r.text:
            try:
                return r.json()
            except ValueError:
                return r.text
        return None

    def _require(self, *fields):
        missing = [f for f in fields if not getattr(self, f)]
        if missing:
            names = {"user_id": "GHL_USER_ID"}
            raise GHLConfigError(
                "This action needs: " + ", ".join(names.get(m, m) for m in missing) +
                " in .env. See SETUP.md (optional config section)."
            )

    def _dry(self, action, detail):
        return {"dryRun": True, "action": action, "detail": detail,
                "note": "Pass confirm=True (or --confirm) to execute."}

    # ---------------- READ ----------------

    def list_folders(self):
        """Funnel folders. `parentId` on create_funnel is one of these ids."""
        data = self._req("GET", "/funnels/funnel/folder/list",
                         params={"locationId": self.location_id,
                                 "type": "funnel"}) or []
        # Bare array, same as /funnels/page/list.
        if isinstance(data, dict):
            folders = data.get("folders") or data.get("data") or []
        else:
            folders = data
        return [{"id": f.get("_id") or f.get("id"), "name": f.get("name")}
                for f in folders]

    def list_funnels(self, search=None, category=None, parent_id=None,
                     page_size=100, max_pages=40):
        """Every funnel in the location.

        Two traps here, both found the hard way:
        - /funnels/lookup/list is NOT the list endpoint. It needs a funnelId and 422s
          without one.
        - Passing `category=all` FILTERS RESULTS OUT rather than including everything
          (78 returned with it vs 100+ without). So category defaults to None here.
          Do not "helpfully" add it back.
        """
        out, offset = [], 0
        for _ in range(max_pages):
            params = {"locationId": self.location_id, "type": "funnel",
                      "offset": offset, "limit": page_size}
            if category:
                params["category"] = category
            if parent_id:
                params["parentId"] = parent_id
            data = self._req("GET", "/funnels/funnel/list", params=params) or {}
            batch = data.get("funnels") or data.get("data") or []
            if not batch:
                break
            for f in batch:
                out.append({
                    "id": f.get("_id") or f.get("id"),
                    "name": f.get("name"),
                    "type": f.get("type"),
                    "updated": f.get("dateUpdated") or f.get("date_updated"),
                })
            if len(batch) < page_size:
                break
            offset += len(batch)
        if search:
            s = search.lower()
            out = [f for f in out if s in (f.get("name") or "").lower()]
        return out

    def get_funnel(self, funnel_id):
        """Funnel detail including its steps and their pages."""
        return self._req("GET", f"/funnels/funnel/fetch/{funnel_id}",
                         params={"locationId": self.location_id})

    def find_funnel_by_name(self, name, exact=True):
        """Look a funnel up by name.

        Needed because clone-funnel-to-locations returns only {"ok":true} and does
        NOT hand back the new funnel's id.
        """
        matches = []
        for f in self.list_funnels():
            n = f.get("name") or ""
            if (n == name) if exact else (name.lower() in n.lower()):
                matches.append(f)
        return matches

    def get_page(self, page_id):
        """The full page document (pageData.sections tree)."""
        return self._req("GET", "/funnels/builder/page/data",
                         params={"pageId": page_id, "locationId": self.location_id})

    def list_pages(self, funnel_id):
        """Pages in a funnel as [{step, pageId, page}]."""
        data = self._req("GET", "/funnels/page/list",
                         params={"funnelId": funnel_id,
                                 "locationId": self.location_id}) or []
        # This endpoint returns a bare array, unlike the funnel list which wraps it.
        if isinstance(data, dict):
            pages = data.get("pages") or data.get("data") or []
        else:
            pages = data
        rows = [{"pageId": p.get("_id") or p.get("id"),
                 "page": p.get("name"),
                 "step": p.get("stepId") or p.get("step_id"),
                 "url": p.get("url")} for p in pages]
        if rows:
            return rows
        # Fallback: dig the steps out of the funnel document.
        f = self.get_funnel(funnel_id) or {}
        funnel = f.get("funnel") if isinstance(f, dict) and "funnel" in f else f
        steps = (funnel or {}).get("steps", []) if isinstance(funnel, dict) else []
        for st in steps:
            for pg in st.get("pages", []) or []:
                if isinstance(pg, str):
                    rows.append({"step": st.get("name"), "pageId": pg, "page": None})
                else:
                    rows.append({"step": st.get("name"),
                                 "pageId": pg.get("_id") or pg.get("id"),
                                 "page": pg.get("name")})
        return rows

    # ---------------- CUSTOM CODE BLOCKS ----------------

    @staticmethod
    def _iter_custom_code(page_data):
        """Yield every custom-code node in document order.

        The tree is sections -> elements(row) -> child(col) -> elements, and the
        exact nesting varies, so walk generically rather than assuming depth.
        """
        found = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("meta") == "custom-code":
                    found.append(node)
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)

        walk(page_data)
        return found

    @staticmethod
    def _read_custom_code(node):
        """Current HTML in a custom-code node.

        Handles BOTH observed shapes: an untouched element serializes
        customCode.value as "" (plain string); once it holds content the value
        becomes {"rawCustomCode": "..."}.
        """
        val = ((node.get("extra") or {}).get("customCode") or {}).get("value")
        if isinstance(val, dict):
            return val.get("rawCustomCode") or ""
        if isinstance(val, str):
            return val
        return ""

    @staticmethod
    def _write_custom_code(node, html):
        node.setdefault("extra", {}).setdefault("customCode", {})
        node["extra"]["customCode"]["value"] = {"rawCustomCode": html}

    def get_blocks(self, page_id):
        """Report the custom-code elements on a page, in order."""
        doc = self.get_page(page_id) or {}
        nodes = self._iter_custom_code(doc)
        rows = []
        for i, n in enumerate(nodes):
            cur = self._read_custom_code(n)
            preview = re.sub(r"\s+", " ", cur)[:70]
            rows.append({"index": i, "id": n.get("id"),
                         "chars": len(cur), "preview": preview})
        return rows

    def make_custom_code_element(self, html=""):
        """Build a fresh custom-code element, ready to drop into a column.

        Shape copied from a real captured element; ids generated locally.
        """
        nid = node_id("custom-code")
        return {
            "id": nid,
            "type": "element",
            "meta": "custom-code",
            "tagName": "c-custom-code",
            "title": "Custom Code",
            "tag": "",
            "child": [],
            "class": {},
            "styles": {},
            "customCss": [],
            "wrapper": {
                "marginTop": {"unit": "px", "value": 0},
                "marginBottom": {"unit": "px", "value": 0},
                "marginLeft": {"unit": "px", "value": 0},
                "marginRight": {"unit": "px", "value": 0},
                "width": {"value": "auto", "unit": ""},
                "height": {"value": "auto", "unit": ""},
            },
            "extra": {
                "nodeId": f"c{nid}",
                "visibility": {"value": {"hideDesktop": False, "hideMobile": False}},
                "customCode": {"value": {"rawCustomCode": html}},
                "customClass": {"value": []},
            },
        }

    # ---------------- BUILD A PAGE FROM SCRATCH ----------------

    _TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "ghl_section_template.json"

    @classmethod
    def _section_template(cls):
        """Section/row/col/custom-code shells, captured from a real GHL page.

        Lifted verbatim rather than hand-written: these carry dozens of style and
        animation keys, and inventing them risks a page the builder renders oddly.
        """
        return json.loads(cls._TEMPLATE_PATH.read_text(encoding="utf-8"))

    @staticmethod
    def _section_css(section_id, row_id, col_id, el_id, bg=None):
        """The generated CSS GHL stores alongside a section.

        Mirrors the pattern seen in captures: node-id selectors under
        .hl_page-preview--content carrying the box model for each node.
        """
        bg_rule = f"background-color:{bg};" if bg else "background-color:var(--transparent);"
        # Zero padding on section/row/col. Our HTML blocks carry a full-bleed
        # wrapper that paints its own background and owns its own padding; any
        # padding GHL adds here sits OUTSIDE that wrapper and renders as a white
        # stripe between every section.
        return (
            f".hl_page-preview--content .{col_id},"
            f".hl_page-preview--content .{row_id},"
            f".hl_page-preview--content .{section_id}"
            "{box-shadow:none;padding:0;margin:0;"
            f"{bg_rule}"
            "backdrop-filter:none;border-color:var(--black);border-width:0;"
            "border-style:none;border-radius:0}"
            f".hl_page-preview--content .{col_id},"
            f".hl_page-preview--content .{row_id}"
            "{margin:0 auto;padding:0;width:100%}"
            f".hl_page-preview--content .{col_id}" "{margin:0}"
            f".hl_page-preview--content .{el_id}" "{margin:0;width:auto;height:auto}"
        )

    def build_custom_code_section(self, html, sequence, page_id, funnel_id, bg=None):
        """One full section holding a single Custom Code element.

        `elements` is a FLAT list (row, col, element) wired by `child` id arrays,
        not a nested tree. That is how GHL serializes it.
        """
        tpl = self._section_template()
        sec_id, row_id = node_id("section"), node_id("row")
        col_id, el_id = node_id("col"), node_id("custom-code")

        def zero_padding(node):
            """Strip the template's default 20px/10px padding.

            GHL regenerates sectionStyles from these style objects, so zeroing the
            CSS string alone is not enough. Our HTML wrapper owns all spacing.
            """
            st = node.setdefault("styles", {})
            for side in ("Top", "Bottom", "Left", "Right"):
                st[f"padding{side}"] = {"unit": "px", "value": 0}
                st[f"margin{side}"] = {"unit": "px", "value": 0}
            return node

        meta = zero_padding(tpl["section_metaData"])
        meta["id"] = sec_id
        meta["type"] = "section"
        meta["child"] = [row_id]
        if bg:
            meta.setdefault("styles", {})["backgroundColor"] = {"value": bg}

        row = zero_padding(tpl["row"]); row["id"] = row_id; row["child"] = [col_id]
        col = zero_padding(tpl["col"]); col["id"] = col_id; col["child"] = [el_id]

        el = tpl["custom_code"]
        el["id"] = el_id
        el["child"] = []
        el.setdefault("extra", {})["nodeId"] = f"c{el_id}"
        el["extra"].setdefault("customCode", {})["value"] = {"rawCustomCode": html}

        general = tpl.get("general") or {}
        general["sectionStyles"] = self._section_css(sec_id, row_id, col_id, el_id, bg)

        return {
            "id": sec_id,
            "metaData": meta,
            "elements": [row, col, el],
            "sequence": sequence,
            "pageId": page_id,
            "funnelId": funnel_id,
            "locationId": self.location_id,
            "general": general,
        }

    def build_two_column_section(self, left_blocks, right_blocks, sequence,
                                 page_id, funnel_id, bg=None,
                                 left_pct=55, right_pct=45):
        """A section with two columns, each holding one or more custom-code elements.

        Useful for checkout pages: order form + trust on the left, offer stack on
        the right. `left_blocks`/`right_blocks` are lists of HTML strings; each
        becomes its own custom-code element inside that column, so a native GHL
        element (e.g. the order form) can be dropped BETWEEN them in the builder.
        """
        import copy as _copy
        tpl = self._section_template()

        def zero_padding(node):
            st = node.setdefault("styles", {})
            for side in ("Top", "Bottom", "Left", "Right"):
                st[f"padding{side}"] = {"unit": "px", "value": 0}
                st[f"margin{side}"] = {"unit": "px", "value": 0}
            return node

        sec_id, row_id = node_id("section"), node_id("row")
        meta = zero_padding(tpl["section_metaData"])
        meta["id"] = sec_id
        meta["type"] = "section"
        meta["child"] = [row_id]
        if bg:
            meta.setdefault("styles", {})["backgroundColor"] = {"value": bg}

        row = zero_padding(_copy.deepcopy(tpl["row"]))
        row["id"] = row_id

        elements = [row]
        col_ids = []
        for idx, (blocks, pct, title) in enumerate(
                [(left_blocks, left_pct, "1st Column"),
                 (right_blocks, right_pct, "2nd Column")]):
            col_id = node_id("col")
            col_ids.append(col_id)
            col = zero_padding(_copy.deepcopy(tpl["col"]))
            col["id"] = col_id
            col["title"] = title
            col["noOfColumns"] = 2
            col.setdefault("styles", {})["width"] = {"value": pct, "unit": "%"}
            child_ids = []
            col_els = []
            for html in blocks:
                el = _copy.deepcopy(tpl["custom_code"])
                el_id = node_id("custom-code")
                el["id"] = el_id
                el["child"] = []
                el.setdefault("extra", {})["nodeId"] = f"c{el_id}"
                el["extra"].setdefault("customCode", {})["value"] = {
                    "rawCustomCode": html}
                child_ids.append(el_id)
                col_els.append(el)
            col["child"] = child_ids
            elements.append(col)
            elements.extend(col_els)

        row["child"] = col_ids

        general = tpl.get("general") or {}
        bg_rule = (f"background-color:{bg};" if bg
                   else "background-color:var(--transparent);")
        sel = ",".join(f".hl_page-preview--content .{c}" for c in col_ids)
        general["sectionStyles"] = (
            f"{sel},.hl_page-preview--content .{row_id},"
            f".hl_page-preview--content .{sec_id}"
            "{box-shadow:none;padding:0;margin:0;" + bg_rule +
            "backdrop-filter:none;border-width:0;border-style:none;border-radius:0}"
        )

        return {
            "id": sec_id,
            "metaData": meta,
            "elements": elements,
            "sequence": sequence,
            "pageId": page_id,
            "funnelId": funnel_id,
            "locationId": self.location_id,
            "general": general,
        }

    def build_page_from_html(self, page_id, source, confirm=False,
                             strip_comments=True, backgrounds=None,
                             default_bg=None):
        """Create a full page from a directory of HTML files, one section each.

        Use this on an EMPTY page. To update a page that already has Custom Code
        elements, use push_html_blocks() instead.

        `backgrounds` optionally maps filename -> CSS color for the section behind
        that block (e.g. a dark bar top and bottom of a sales page).
        """
        if isinstance(source, (list, tuple)):
            files = [Path(p) for p in source]
        else:
            files = sorted((Path(p) for p in glob.glob(str(Path(source) / "*.html"))),
                           key=lambda p: _natural_key(p.name))
        if not files:
            raise RuntimeError(f"No .html files found in {source}")

        doc = self.get_page(page_id) or {}
        existing = self._iter_custom_code(doc)
        if existing and not confirm:
            return {"error": "page not empty",
                    "customCodeElements": len(existing),
                    "hint": "Use push_html_blocks() to update an existing page."}

        backgrounds = backgrounds or {}
        funnel_id = doc.get("funnelId")
        sections, plan = [], []
        for i, f in enumerate(files):
            html = f.read_text(encoding="utf-8")
            if strip_comments:
                html = strip_html_comments(html)
            # default_bg matters: without it sections inherit the template's
            # var(--transparent) and the page renders white, which kills any
            # design that relies on a tinted ground behind white cards.
            bg = backgrounds.get(f.name, default_bg)
            sections.append(self.build_custom_code_section(
                html, i, page_id, funnel_id, bg=bg))
            plan.append({"sequence": i, "file": f.name,
                         "chars": len(html), "background": bg})

        if not confirm:
            return {"dryRun": True, "action": "build_page_from_html",
                    "pageId": page_id, "sections": len(sections), "plan": plan,
                    "note": "Pass confirm=True to write."}

        doc["sections"] = sections
        res = self.save_page(page_id, doc, confirm=True)
        return {"ok": True, "pageId": page_id, "sections": len(sections),
                "plan": plan, "response": res}

    # ---------------- WRITE ----------------

    # The GET returns these at the TOP level; the POST wants them nested under
    # "pageData". The two shapes are NOT symmetric, which is easy to get wrong.
    _PAGE_DATA_KEYS = ("sections", "settings", "general", "pageStyles",
                       "trackingCode", "fontsForPreview", "popups", "popupsList")

    def get_page_meta(self, page_id):
        """Page metadata, including the current version number."""
        return self._req("GET", f"/funnels/page/{page_id}",
                         params={"locationId": self.location_id}) or {}

    def _page_version(self, page_id):
        """Current page_version. autosave 422s without it, and it must advance."""
        meta = self.get_page_meta(page_id)
        page = meta.get("page") if isinstance(meta, dict) and "page" in meta else meta
        for k in ("pageVersion", "page_version", "version"):
            v = (page or {}).get(k)
            if isinstance(v, int):
                return v
        return 1

    def save_page(self, page_id, doc, confirm=False, manual=True,
                  page_type="draft", integrations=None):
        """POST the page document back. This is what persists a page.

        `doc` is what get_page() returned (flat). We re-nest it into pageData and
        bump pageVersion, which the API requires.
        """
        if "pageData" in doc and isinstance(doc["pageData"], dict) and doc["pageData"]:
            page_data = doc["pageData"]
        else:
            page_data = {k: doc[k] for k in self._PAGE_DATA_KEYS if k in doc}

        version = self._page_version(page_id) + 1
        body = {
            "funnelId": doc.get("funnelId"),
            "pageData": page_data,
            "pageVersion": version,
            "pageType": page_type,
            "manualSave": manual,
            "integrations": integrations if integrations is not None else {
                "videoBackground": False,
                "blogMeta": {"selectedBlogCategories": [],
                             "categoryNavigationList": []},
                "customCode": 1,
                "popup": False,
            },
        }
        if not confirm:
            return self._dry("save_page", {
                "pageId": page_id,
                "pageVersion": version,
                "sections": len(page_data.get("sections", []) or []),
                "bytes": len(json.dumps(body)),
            })
        return self._req("POST", f"/funnels/builder/autosave/{page_id}", body=body)

    def push_html_blocks(self, page_id, source, confirm=False, strip_comments=True):
        """Push HTML files into the page's custom-code elements, in order.

        `source` is either a directory of .html files (sorted naturally, so
        01-, 02-, ... 10- order correctly) or an explicit list of file paths.

        Element N on the page receives file N. Counts must match, otherwise this
        refuses rather than guessing which block goes where.
        """
        if isinstance(source, (list, tuple)):
            files = [Path(p) for p in source]
        else:
            files = sorted(Path(p) for p in glob.glob(str(Path(source) / "*.html")))
            files = sorted(files, key=lambda p: _natural_key(p.name))
        if not files:
            raise RuntimeError(f"No .html files found in {source}")

        blocks = []
        for f in files:
            html = f.read_text(encoding="utf-8")
            if strip_comments:
                html = strip_html_comments(html)
            blocks.append((f.name, html))

        doc = self.get_page(page_id) or {}
        nodes = self._iter_custom_code(doc)

        if len(nodes) != len(blocks):
            return {
                "error": "count mismatch",
                "customCodeElementsOnPage": len(nodes),
                "htmlFiles": len(blocks),
                "files": [b[0] for b in blocks],
                "hint": ("Add or remove Custom Code elements in the GHL builder so the "
                         "count matches, then re-run. Refusing to guess the mapping."),
            }

        plan = []
        for node, (fname, html) in zip(nodes, blocks):
            before = self._read_custom_code(node)
            plan.append({
                "elementId": node.get("id"),
                "file": fname,
                "beforeChars": len(before),
                "afterChars": len(html),
                "changed": before.strip() != html.strip(),
            })

        if not confirm:
            return {"dryRun": True, "action": "push_html_blocks",
                    "pageId": page_id, "plan": plan,
                    "note": "Pass confirm=True to write."}

        for node, (_, html) in zip(nodes, blocks):
            self._write_custom_code(node, html)

        res = self.save_page(page_id, doc, confirm=True)
        return {"ok": True, "pageId": page_id, "pushed": len(blocks),
                "plan": plan, "response": res}

    def create_funnel(self, name, parent_id=None, ftype="funnel", confirm=False):
        body = {"locationId": self.location_id, "name": name, "type": ftype}
        if parent_id:
            body["parentId"] = parent_id
        if not confirm:
            return self._dry("create_funnel", body)
        return self._req("POST", "/funnels/funnel/create", body=body)

    def add_page(self, funnel_id, name, url=None,
                 page_type="optin_funnel_page", confirm=False):
        """Add a step (and its page) to a funnel. Returns the new pageId."""
        slug = url or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        step = {
            "id": str(uuid.uuid4()),          # step ids are client-generated UUID4
            "name": name,
            "url": slug,
            "pages": [],
            "type": page_type,
            "split": False,
            "control_traffic": 100,
        }
        body = {"step": step, "funnelId": funnel_id}
        if not confirm:
            return self._dry("add_page", body)
        res = self._req("POST", "/funnels/funnel/create-step", body=body) or {}
        page = res.get("page") or {}
        page_id = page.get("_id")
        if not page_id:
            segs = ((page.get("_ref") or {}).get("_path") or {}).get("segments") or []
            if len(segs) >= 2:
                page_id = segs[1]
        # GHL rewrites the slug (it appends "-page" to what you ask for), so report
        # the URL the server actually assigned, never the one we requested.
        actual_url = (page.get("_data") or {}).get("url") or page.get("url")
        return {"ok": True, "funnelId": funnel_id, "stepId": step["id"],
                "pageId": page_id, "name": name,
                "requestedUrl": f"/{slug}", "actualUrl": actual_url,
                "note": ("Page is created but NOT published. It will 404 on the live "
                         "domain until you publish it in the GHL builder.")}

    def delete_funnel(self, funnel_id, confirm=False, allow_delete=False):
        """Delete a funnel. Double-guarded: needs confirm=True AND allow_delete=True.

        Note the verb: this is a POST to /funnels/funnel/delete, NOT an HTTP DELETE
        (DELETE /funnels/funnel/{id} 404s).

        Resolves the name first so the dry run tells you what you are about to remove
        instead of just echoing an opaque id.
        """
        name = None
        try:
            for f in self.list_funnels():
                if f.get("id") == funnel_id:
                    name = f.get("name")
                    break
        except Exception:
            pass
        if confirm and allow_delete:
            self._require("user_id")
        body = {"funnelId": funnel_id, "locationId": self.location_id,
                "userId": self.user_id}
        if not (confirm and allow_delete):
            return self._dry("delete_funnel", {
                "funnelId": funnel_id,
                "name": name or "(not found in list, may already be deleted)",
                "guard": "needs confirm=True AND allow_delete=True",
            })
        res = self._req("POST", "/funnels/funnel/delete", body=body)
        return {"ok": True, "deleted": funnel_id, "name": name, "response": res}

    def clone_funnel(self, funnel_id, new_name, confirm=False):
        """Clone a funnel into this same location.

        The API responds only {"ok":true}, so we look the clone up by name
        afterwards to recover its id.
        """
        body = {"funnelId": funnel_id, "funnelName": new_name,
                "locationIds": [self.location_id]}
        if not confirm:
            return self._dry("clone_funnel", body)
        res = self._req("POST", "/funnels/funnel/clone-funnel-to-locations", body=body)
        found = self.find_funnel_by_name(new_name)
        return {"ok": True, "response": res, "newName": new_name,
                "matches": found,
                "note": ("Clone is async on GHL's side. If matches is empty, wait a few "
                         "seconds and run `funnels --search` to get the new id.")}


# ---------------- CLI ----------------
def _print(obj):
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description="GHL Funnel CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    pf = sub.add_parser("funnels", help="list funnels"); pf.add_argument("--search")
    sub.add_parser("folders", help="list funnel folders")
    pg = sub.add_parser("funnel", help="funnel detail"); pg.add_argument("funnel_id")
    pp = sub.add_parser("pages", help="pages in a funnel"); pp.add_argument("funnel_id")
    pd = sub.add_parser("page", help="raw page document"); pd.add_argument("page_id")
    pb = sub.add_parser("blocks", help="custom-code elements on a page")
    pb.add_argument("page_id")

    ph = sub.add_parser("push", help="push HTML files into a page's custom-code elements")
    ph.add_argument("page_id"); ph.add_argument("source")
    ph.add_argument("--confirm", action="store_true")
    ph.add_argument("--keep-comments", action="store_true")

    pbu = sub.add_parser("build", help="build a whole page from a dir of HTML files")
    pbu.add_argument("page_id"); pbu.add_argument("source")
    pbu.add_argument("--confirm", action="store_true")
    pbu.add_argument("--keep-comments", action="store_true")
    pbu.add_argument("--dark", default="",
                     help="comma-separated filenames to give a dark (#1a1a1a) section bg")
    pbu.add_argument("--bg", default="",
                     help="default section background for every other file, e.g. #EEEAE6")

    pc = sub.add_parser("create-funnel"); pc.add_argument("name")
    pc.add_argument("--parent"); pc.add_argument("--confirm", action="store_true")

    pa = sub.add_parser("add-page"); pa.add_argument("funnel_id"); pa.add_argument("name")
    pa.add_argument("--url"); pa.add_argument("--confirm", action="store_true")

    pn = sub.add_parser("clone"); pn.add_argument("funnel_id"); pn.add_argument("new_name")
    pn.add_argument("--confirm", action="store_true")

    px = sub.add_parser("delete-funnel"); px.add_argument("funnel_id")
    px.add_argument("--confirm", action="store_true")
    px.add_argument("--allow-delete", action="store_true")

    a = p.parse_args()
    try:
        api = GHLFunnels()

        if a.cmd == "funnels":
            fs = api.list_funnels(search=a.search)
            print(f"{len(fs)} funnels" + (f" matching '{a.search}'" if a.search else ""))
            for f in fs:
                print(f"  {str(f.get('id')):24} {f.get('name')}")
        elif a.cmd == "folders":
            rows = api.list_folders()
            print(f"{len(rows)} folders")
            for r in rows:
                print(f"  {str(r.get('id')):24} {r.get('name')}")
        elif a.cmd == "funnel":
            _print(api.get_funnel(a.funnel_id))
        elif a.cmd == "pages":
            rows = api.list_pages(a.funnel_id)
            print(f"{len(rows)} pages")
            for r in rows:
                print(f"  {str(r.get('pageId')):24} {r.get('step')} / {r.get('page')}")
        elif a.cmd == "page":
            _print(api.get_page(a.page_id))
        elif a.cmd == "blocks":
            rows = api.get_blocks(a.page_id)
            print(f"{len(rows)} custom-code elements")
            for r in rows:
                print(f"  [{r['index']}] {r['id']:26} {r['chars']:6} chars  {r['preview']}")
        elif a.cmd == "push":
            _print(api.push_html_blocks(a.page_id, a.source, confirm=a.confirm,
                                        strip_comments=not a.keep_comments))
        elif a.cmd == "build":
            bgs = {n.strip(): "#1a1a1a" for n in a.dark.split(",") if n.strip()}
            _print(api.build_page_from_html(a.page_id, a.source, confirm=a.confirm,
                                            strip_comments=not a.keep_comments,
                                            backgrounds=bgs,
                                            default_bg=(a.bg or None)))
        elif a.cmd == "create-funnel":
            _print(api.create_funnel(a.name, parent_id=a.parent, confirm=a.confirm))
        elif a.cmd == "add-page":
            _print(api.add_page(a.funnel_id, a.name, url=a.url, confirm=a.confirm))
        elif a.cmd == "clone":
            _print(api.clone_funnel(a.funnel_id, a.new_name, confirm=a.confirm))
        elif a.cmd == "delete-funnel":
            _print(api.delete_funnel(a.funnel_id, confirm=a.confirm,
                                     allow_delete=a.allow_delete))
    except (GHLAuthError, GHLConfigError) as e:
        print(f"\nSETUP NEEDED: {e}\n", file=sys.stderr); sys.exit(2)


if __name__ == "__main__":
    main()
