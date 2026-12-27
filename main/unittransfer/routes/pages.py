"""The page itself: index.html, its scripts, pictures and translations."""
from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

from .. import config, i18n
from ..webstate import WEB_DIR, web_stamp
from .table import get


class PagesRoutes:
    """The page itself: index.html, its scripts, pictures and translations."""

    @get("/", "/index.html")
    def _get_index(self, u, q):
        page = WEB_DIR / "index.html"
        if not page.exists():
            return self._err(404, "missing index.html")
        stamp = web_stamp()
        html = re.sub(r'(<script src="js/[^"?#]+\.js)"', r'\g<1>?v=' + stamp + '"',
                      page.read_text(encoding="utf-8"))
        return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                          {"Cache-Control": "no-store"})

    @get(prefix="/js/")
    def _get_js(self, u, q):
        return self._web_asset(u.path, stamped="v" in q)

    @get(prefix="/vendor/")
    def _get_vendor(self, u, q):
        # 125: third-party files the page loads on demand (CodeMirror 5)
        return self._web_asset(u.path)

    @get("/favicon.ico")
    def _get_favicon_ico(self, u, q):
        # 2026-11-26: Jopero's icon, which a browser asks for on its own
        return self._web_asset("/img/guitoolkit.ico")

    @get(prefix="/img/")
    def _get_img(self, u, q):
        # 2026-11-24: the card maker's experience and unit count overlay
        return self._web_asset(u.path)

    @get(prefix="/whatsnew/")
    def _get_whatsnew(self, u, q):
        # What's new: the release notes as pages, and their pictures (dev/release/whatsnew.py)
        return self._web_asset(u.path)

    @get("/lua/guide.html")
    def _get_lua_guide_html(self, u, q):
        # 125: the Lua scripts guide, which also opens on its own from web/lua/
        page = WEB_DIR / "lua" / "guide.html"
        if not page.is_file():
            return self._err(404, "no lua/guide.html")
        return self._send(200, page.read_bytes(), "text/html; charset=utf-8",
                          {"Cache-Control": "no-store"})

    @get(prefix="/i18n/")
    def _get_i18n(self, u, q):
        if not u.path.endswith(".json"):
            return self._err(404, "not found")
        return self._web_asset(u.path)

    @get("/api/i18n/words")
    def _get_i18n_words(self, u, q):
        # 96f: every word of the tool for a translator, as <tag>.json
        tag = (q.get("lang") or ["en"])[0]
        if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", tag or ""):
            return self._err(400, "bad language tag")
        blob = json.dumps(i18n.words_to_translate(tag), ensure_ascii=False, indent=1).encode("utf-8")
        return self._send(200, blob, "application/json; charset=utf-8",
                          {"Content-Disposition": f'attachment; filename="{tag}.json"'})

    @get("/i18n/catalogue.js")
    def _get_i18n_catalogue_js(self, u, q):
        # Phase 88: English and the interface language's catalogue,
        # loaded before any module so every string is there at once
        lang = i18n.pick(str(config.load_settings().get("ui_lang") or ""),
                         self.headers.get("Accept-Language", ""))
        return self._send(200, i18n.catalogue_js(lang).encode("utf-8"),
                          "application/javascript; charset=utf-8",
                          {"Cache-Control": "no-store"})

    @get("/preview_image")
    def _get_preview_image(self, u, q):
        # Preview of a file the user just picked in the native browse
        # dialog - it lives outside the mod, so /icon (mod + unit) can't
        # reach it. Decoded to PNG rather than served raw, and only for
        # image extensions, so this can't be used to read arbitrary files.
        return self._preview_image((q.get("path") or [""])[0])

    # ---- what the routes above call ----
    #: What a URL path under web/ is allowed to be. The UI is the only thing
    #: served from disk, so this stays deliberately short.
    WEB_TYPES = {".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8",
                 ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".jpg": "image/jpeg", ".webp": "image/webp",
                 ".json": "application/json; charset=utf-8"}

    def _web_asset(self, url_path: str, stamped: bool = False):
        """Serve a file from web/ - the UI's own scripts, nothing else.

        The path is resolved and then checked to be *inside* web/, so `..` or an
        absolute path cannot walk out of it and turn the tool into a file reader
        for whatever the browser asks for.
        """
        rel = urllib.parse.unquote(url_path.lstrip("/"))
        p = (WEB_DIR / rel).resolve()
        try:
            p.relative_to(WEB_DIR.resolve())
        except ValueError:
            return self._err(403, "outside web/")
        ctype = self.WEB_TYPES.get(p.suffix.lower())
        if not ctype or not p.is_file():
            return self._err(404, f"no such asset: {rel}")
        # A stamped script (index.html adds ?v=web_stamp()) may be kept for
        # good; anything else is never stored, so a script kept from an older
        # build can never run against a newer index.html.
        self._send(200, p.read_bytes(), ctype,
                   {"Cache-Control": "max-age=31536000, immutable" if stamped else "no-store"})

    #: what the browse dialog is allowed to preview - the formats a card can be
    #: imported from, and nothing that would turn this into a file reader
    PREVIEW_EXTS = {".tga", ".dds", ".png", ".jpg", ".jpeg", ".bmp", ".gif"}

    def _preview_image(self, path: str):
        """Decode an off-mod image to PNG for the editor's card preview.

        Same never-500 rule as :meth:`_icon`: a failure paints a blank, because a
        broken-image glyph in the editor reads as "your file is corrupt".
        """
        try:
            p = Path(path)
            if (path and p.is_file()
                    and p.suffix.lower() in self.PREVIEW_EXTS
                    and p.stat().st_size <= 64 * 1024 * 1024):
                return self._send(200, self.registry.icons.png_bytes(p), "image/png")
        except Exception:
            pass
        try:
            self._send(200, self.registry.icons.png_bytes(None), "image/png")
        except Exception:
            pass
