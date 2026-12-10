"""Composition root: wiring, downloads, lifecycle (plus icons, theme, session.json)."""
import hashlib
import json
import os
import re
import time
from urllib.parse import urljoin, urlparse

from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk, Soup

from . import _gi  # noqa: F401  (in _gi.py also require Soup 3.0 and GdkPixbuf 2.0)
from .cache import ConversationCache
from .constants import (
    APP_FULL_NAME,
    APP_ICON,
    APP_ID,
    APP_NAME,
    ICON_PREFETCH_TIMEOUT_S,
    PRESET_ICON_DIR,
    SUMMON_ACCELS,
    VERSION,
)
from .fsutil import atomic_write_json, migrate_legacy_dirs, onboarding_done
from .netsessions import NetworkSessions
from .paths import CACHE_DIR, CONFIG_DIR, DATA_DIR, PERMS_PATH, SESSION_PATH
from .permissions import PermissionStore
from .providers import ProviderStore
from .settings import Settings
from .ui.offline_dialog import OfflineDialog
from .ui.onboarding import Onboarding
from .ui.prefs import Prefs
from .ui.window import Window
from .util import host_of, same_site

COLOR_SCHEMES = {"system": Adw.ColorScheme.DEFAULT,
                 "light": Adw.ColorScheme.FORCE_LIGHT,
                 "dark": Adw.ColorScheme.FORCE_DARK}

# Icon pipeline: fetch -> rasterize -> one PNG per host.
ICON_PX = 64                      # render size: 2x your largest displayed size (32px @2x)
ICON_MAX_AGE_S = 14 * 24 * 3600   # refresh cached icons after two weeks
ICON_MAX_BYTES = 2 * 1024 * 1024
ICON_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/605.1.15 "
           "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
_LINK_RE = re.compile(r"<link\b[^>]*>", re.I)
_ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))')


# ---------------------------------------------------------------- application
class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        migrate_legacy_dirs()  # must run before anything reads config/data
        self.add_main_option("summon", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
                             f"Bring up {APP_NAME} (bind this to the Copilot key)", None)
        self.prefs = None
        self.cache = None
        self.onboarding = None
        self.store = ProviderStore(os.path.join(CONFIG_DIR, "providers.json"))
        self.settings_store = Settings(os.path.join(CONFIG_DIR, "settings.json"))
        self.settings = self.settings_store.values
        self.net = NetworkSessions(self.settings, self.on_download)
        self.perms = PermissionStore(PERMS_PATH)
        if not os.path.exists(PERMS_PATH) and onboarding_done():
            self.perms.save()  # upgrader: pin today's behaviour (allow all) until they change it
        self.icon_session = None
        self.icon_queue = []
        self.icon_current = None
        self.icon_busy = False
        self.icon_failed = set()   # hosts that failed this run: don't retry in a loop
        self.prefetch_started = False

    # ---- facade over the stores (used by the UI) ----
    @property
    def providers(self):
        return self.store.providers

    def provider_by_id(self, pid):
        return self.store.provider_by_id(pid)

    def default_provider(self):
        return self.store.default_provider(self.settings["default_assistant"])

    def add_provider(self, name, url):
        p = self.store.add(name, url)
        self.changed()
        GLib.idle_add(self.start_icon_prefetch)
        return p

    def remove_provider(self, p):
        if self.store.remove(p):
            self.cache.invalidate_provider(p["id"])
            self.net.forget_profile(p["id"])
            self.changed()

    def set_setting(self, key, value):
        self.settings_store.set(key, value)

    def session_for(self, provider):
        return self.net.session_for(provider)

    def apply_view_settings(self, view):
        self.net.apply_view_settings(view)

    def clear_all_data(self, done):
        self.net.clear_all_data(done)

    def apply_identity(self):
        for w in self.windows():
            for v in w.all_views():
                self.apply_view_settings(v)

    def cache_enabled(self):
        return self.settings["offline_cache"]

    def sync_webkit_color_scheme(self):
        """Keep WebKit's prefers-color-scheme synchronized with Luna."""
        style_manager = Adw.StyleManager.get_default()
        gtk_settings = Gtk.Settings.get_default()

        if gtk_settings is None:
            return

        dark = style_manager.get_dark()

        # GTK 4.20+: explicitly synchronize the interface color scheme.
        # WebKitGTK 2.54 reads this property for prefers-color-scheme.
        if gtk_settings.find_property("gtk-interface-color-scheme"):
            scheme = (
                Gtk.InterfaceColorScheme.DARK
                if dark
                else Gtk.InterfaceColorScheme.LIGHT
            )
            gtk_settings.set_property("gtk-interface-color-scheme", scheme)

        # Compatibility workaround for WebKitGTK versions that fail
        # to observe gtk-interface-color-scheme changes.
        gtk_settings.notify("gtk-theme-name")

    def apply_color_scheme(self):
        """Apply Luna's saved preference and synchronize embedded websites."""
        style_manager = Adw.StyleManager.get_default()

        style_manager.set_color_scheme(
            COLOR_SCHEMES[self.settings["color_scheme"]]
        )

        self.sync_webkit_color_scheme()

    def on_style_scheme_changed(self, *_):
        """Follow effective GNOME appearance changes."""
        self.sync_webkit_color_scheme()

    def on_color_scheme(self, action, value):
        action.set_state(value)
        self.set_setting("color_scheme", value.get_string())
        self.apply_color_scheme()

    # ---- session (open tabs) ----
    def load_session(self):
        try:
            with open(SESSION_PATH) as f:
                data = json.load(f)
            tabs = [t for t in data["tabs"] if isinstance(t, dict)
                    and isinstance(t.get("provider"), str) and isinstance(t.get("url"), str)]
            return {"tabs": tabs, "selected": int(data.get("selected", 0))}
        except (OSError, ValueError, KeyError, TypeError):
            return {"tabs": [], "selected": 0}

    def save_session(self, state):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            atomic_write_json(SESSION_PATH, state)
        except OSError:
            pass

    def main_window(self):
        wins = self.windows()
        if wins:
            return wins[0]
        win = Window(self, primary=True)
        win.restore_session()
        return win

    def windows(self):
        return [w for w in self.get_windows() if isinstance(w, Window)]

    def changed(self):
        self.store.save_providers()
        for w in self.windows():
            w.rebuild_sidebar()
        if self.prefs:
            self.prefs.refresh()

    # ---- icons: preset SVG by id -> cached PNG (fetched + rasterized) -> initials ----
    def preset_icon_path(self, p):
        return os.path.join(PRESET_ICON_DIR, p["id"] + ".svg")

    def icon_path(self, p):  # cached, rasterized icon (one per host)
        h = hashlib.sha1(host_of(p["url"]).encode()).hexdigest()[:16]
        return os.path.join(DATA_DIR, "icons", h + ".png")

    def icon_texture(self, p):
        for path in (self.preset_icon_path(p), self.icon_path(p)):
            if os.path.isfile(path):
                try:
                    return Gdk.Texture.new_from_filename(path)
                except GLib.Error:
                    continue  # unreadable/invalid image: try the next source
        return None

    def icon_stale(self, p):
        if os.path.isfile(self.preset_icon_path(p)):
            return False
        try:
            return time.time() - os.path.getmtime(self.icon_path(p)) > ICON_MAX_AGE_S
        except OSError:
            return True  # missing

    def start_icon_prefetch(self):
        """Queue every provider whose icon is missing or old, then start fetching."""
        if self.icon_session is None:
            self.icon_session = Soup.Session(user_agent=ICON_UA,
                                             timeout=ICON_PREFETCH_TIMEOUT_S)
        seen = {host_of(q["url"]) for q in self.icon_queue} | self.icon_failed
        if self.icon_current:
            seen.add(self.icon_current)
        for p in self.providers:
            h = host_of(p["url"])
            if h not in seen and self.icon_stale(p):
                seen.add(h)
                self.icon_queue.append(p)
        if Gio.NetworkMonitor.get_default().get_network_available():
            self.icon_next()
        return False

    def icon_next(self):
        if self.icon_busy or not self.icon_queue:
            return
        p = self.icon_queue.pop(0)
        self.icon_busy = True
        self.icon_current = host_of(p["url"])
        self.icon_get(p["url"], lambda msg, data: self.icon_on_page(p, msg, data))

    def icon_done(self):
        self.icon_busy = False
        self.icon_current = None
        GLib.idle_add(self.icon_next)

    def icon_get(self, url, cb):
        """GET url with libsoup; cb(message, bytes_or_None)."""
        try:
            msg = Soup.Message.new("GET", url)
        except (TypeError, GLib.Error):
            msg = None
        if msg is None:
            cb(None, None)
            return

        def done(sess, res):
            try:
                data = bytes(sess.send_and_read_finish(res).get_data())
            except GLib.Error:
                cb(msg, None)
                return
            ok = msg.get_status() == Soup.Status.OK and 0 < len(data) <= ICON_MAX_BYTES
            cb(msg, data if ok else None)

        self.icon_session.send_and_read_async(msg, GLib.PRIORITY_LOW, None, done)

    @staticmethod
    def icon_candidates(base, html):
        """<link rel=icon / apple-touch-icon> URLs, SVG first, then largest declared size."""
        scored = []
        for tag in _LINK_RE.findall(html):
            a = {m[0].lower(): (m[1] or m[2] or m[3]) for m in _ATTR_RE.findall(tag)}
            rel = a.get("rel", "").lower().split()
            href = a.get("href")
            if not href or not any(r == "icon" or r.startswith("apple-touch-icon") for r in rel):
                continue
            url = urljoin(base, href)
            if urlparse(url).scheme not in ("http", "https"):
                continue
            sizes = [int(n) for n in re.findall(r"(\d+)x\d+", a.get("sizes", ""))]
            is_svg = (a.get("type", "") == "image/svg+xml"
                      or urlparse(url).path.lower().endswith(".svg")
                      or a.get("sizes", "").lower() == "any")
            scored.append((100000 if is_svg else max(sizes, default=0), url))
        scored.sort(key=lambda t: -t[0])
        return [u for _, u in scored]

    def icon_on_page(self, p, msg, data):
        base, cands = p["url"], []
        if data and msg is not None:
            final = msg.get_uri().to_string()
            if same_site(p["url"], final):          # ignore redirects to a sign-in host
                base = final
                cands = self.icon_candidates(base, data[:300_000].decode("utf-8", "replace"))
        u = urlparse(base)
        cands.append(f"{u.scheme}://{u.netloc}/favicon.ico")
        self.icon_try(p, list(dict.fromkeys(cands))[:5])

    def icon_try(self, p, cands):
        if not cands:
            self.icon_failed.add(host_of(p["url"]))
            self.icon_done()
            return

        def got(_msg, data):
            pix = self.rasterize_icon(data) if data else None
            if pix is None:
                self.icon_try(p, cands[1:])
                return
            try:
                self.store_icon(p, pix)
            except (OSError, GLib.Error):
                self.icon_failed.add(host_of(p["url"]))
            self.icon_done()

        self.icon_get(cands[0], got)

    @staticmethod
    def rasterize_icon(data):
        """Decode PNG/ICO/SVG/WebP and return a pixbuf no larger than ICON_PX."""
        try:
            stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data))
            if b"<svg" in data[:4096].lower():
                # vector: render directly at the target size so it stays crisp
                return GdkPixbuf.Pixbuf.new_from_stream_at_scale(
                    stream, ICON_PX, ICON_PX, True, None)
            pix = GdkPixbuf.Pixbuf.new_from_stream(stream, None)
        except GLib.Error:
            return None
        w, h = pix.get_width(), pix.get_height()
        if max(w, h) > ICON_PX:
            k = ICON_PX / max(w, h)
            pix = pix.scale_simple(max(1, round(w * k)), max(1, round(h * k)),
                                   GdkPixbuf.InterpType.HYPER)
        return pix

    def store_icon(self, p, pix):
        path = self.icon_path(p)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        pix.savev(tmp, "png", [], [])
        os.replace(tmp, path)                       # atomic: never a half-written PNG
        if not os.path.isfile(self.preset_icon_path(p)):
            for w in self.windows():
                w.rebuild_sidebar()

    def cache_icon(self, p, page_uri, tex):
        """Fallback only: a live tab saw a favicon and nothing is cached yet."""
        path = self.icon_path(p)
        if os.path.isfile(path) or not same_site(p["url"], page_uri):
            return  # keep the rasterized icon; ignore sign-in / third-party pages
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tex.save_to_png(path)

    # ---- lifecycle ----
    def do_handle_local_options(self, options):
        if options.contains("summon"):
            self.register(None)
            self.activate_action("summon", None)  # forwarded to a running instance
            return 0 if self.get_is_remote() else -1
        return -1

    def do_startup(self):
        Adw.Application.do_startup(self)
        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(CACHE_DIR, exist_ok=True)
        self.cache = ConversationCache(os.path.join(DATA_DIR, "offline"))
        self.net.open_shared()

        monitor = Gio.NetworkMonitor.get_default()
        monitor.connect("network-changed", self.on_network_changed)

        for name, cb in (("add-app", self.on_add_app), ("preferences", self.on_prefs),
                         ("about", self.on_about), ("summon", self.on_summon),
                         ("offline", self.on_offline), ("quit", self.on_quit)):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            self.add_action(act)
        scheme = Gio.SimpleAction.new_stateful(
            "color-scheme", GLib.VariantType.new("s"),
            GLib.Variant.new_string(self.settings["color_scheme"]))
        scheme.connect("change-state", self.on_color_scheme)
        self.add_action(scheme)

        # Follow effective appearance changes from the desktop when the
        # preference is set to "system". This also updates already-open WebViews.
        Adw.StyleManager.get_default().connect(
            "notify::dark", self.on_style_scheme_changed
        )
        self.apply_color_scheme()

        self.set_accels_for_action("app.summon", SUMMON_ACCELS)
        self.set_accels_for_action("app.preferences", ["<Control>comma"])
        self.set_accels_for_action("app.add-app", ["<Control>n"])
        self.set_accels_for_action("app.quit", ["<Control>q"])

    def on_quit(self, *_):
        for w in self.windows():
            w.flush_session()  # quit() skips close-request
        self.quit()

    def on_network_changed(self, monitor, _available):
        if monitor.get_connectivity() == Gio.NetworkConnectivity.FULL:
            for w in self.windows():
                w.offline_ctl.retry_offline_views()  # swap offline copies back to live pages
            GLib.idle_add(self.start_icon_prefetch)

    def on_summon(self, *_):
        win = self.props.active_window
        if not isinstance(win, Window):
            win = self.main_window()
        win.present()
        win.summon()

    def on_add_app(self, *_):
        w = self.props.active_window
        if w:
            w.show_add_dialog(self.prefs)

    def on_prefs(self, *_):
        w = self.props.active_window
        if w and not self.prefs:
            Prefs(w).present(w)

    def on_offline(self, *_):
        w = self.props.active_window
        if isinstance(w, Window):
            OfflineDialog(w).present(w)

    def on_about(self, *args):
        d = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon=APP_ICON,
            version="Bring your LLMs into one place. ",
            developer_name="Carbonwarp",
            comments=f"""{APP_FULL_NAME} \n
A desktop web-frame for accessing (web) applications directly. It is primarily build for accessing AI / LLM chats.
            """, # eee
            website="https://carbonwarp.com",
            issue_url="https://github.com/carbonwarp/12/issues/new",
            # support_url="https://carbonwarp.example/support",
            copyright="© 2026 Carbonwarp, Community, and Contributors",
            # license_type=Gtk.License.GPL_3_0,
            # developers=["Carbonwarp https://carbonwarp.com"],
            # designers=[""],
            # artists=[""],
            # documenters=["Carbonwarp and Contributors https://cc.com"],
            # translator_credits=("translator-credits"),

            release_notes_version=VERSION,
            release_notes="""
                <p>What's new:</p>
                <ul>
                  <li>Support adding any apps</li>
                </ul>
            """,                                                 # adds the "What's New" page
            # debug_info="",
            # debug_info_filename="luna-debug.txt",
        )

        # Extra links in the Details page
        d.add_link("Documentation", "https://carbonwarp.com/docs")
        d.add_link("Legal", "https://carbonwarp.com/legal")
        d.add_link("Source Code (GPL-v3", "https://github.com/carbonwarp/12/tree/main/packages/luna")
        d.add_legal_section(
            "Notice",
            "", # section title
            Gtk.License.CUSTOM,
            "Luna is a part of Carbonwarp Eco-system. "
            "Provided as fully open-source under the terms of GPLv3.\n\n"
            "Names and trademarks belong to their respective owners.",
        )

        # d.add_credit_section("Contributors", ["At Github https://github.com/carbonwarp/12/graphs/contributors"])
        # d.add_legal_section("Legal", None, Gtk.License.LGPL_2_1, None)

        d.present(self.props.active_window)

    def on_download(self, _session, download):
        def decide(dl, suggested):
            # basename + strip leading dots/control chars (also covers issue #3 from the review)
            name = os.path.basename((suggested or "").replace("\\", "/")).lstrip(".")
            name = "".join(c for c in name if c.isprintable()) or "download"
            folder = (GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
                      or os.path.expanduser("~"))
            dialog = Gtk.FileDialog(title="Save File", initial_name=name,
                                    initial_folder=Gio.File.new_for_path(folder))

            def done(d, res):
                try:
                    path = d.save_finish(res).get_path()
                except GLib.Error:      # user cancelled the dialog
                    path = None
                if path:
                    dl.set_destination(path)
                else:
                    dl.cancel()

            dialog.save(self.props.active_window, None, done)
            return True
        download.connect("decide-destination", decide)

    def do_activate(self):
        win = self.props.active_window or self.main_window()
        win.present()
        if not self.prefetch_started:
            self.prefetch_started = True
            GLib.timeout_add_seconds(3, self.start_icon_prefetch)  # after the UI is up
        if not onboarding_done() and self.onboarding is None:
            self.onboarding = Onboarding(self.perms)
            self.onboarding.connect("closed", lambda *_: setattr(self, "onboarding", None))
            self.onboarding.present(win)
