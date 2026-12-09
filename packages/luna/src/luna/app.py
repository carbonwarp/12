"""Composition root: wiring, downloads, lifecycle (plus icons, theme, session.json)."""
import hashlib
import json
import os

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, WebKit

from . import _gi  # noqa: F401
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
        self.icons_seen = set()
        self.store = ProviderStore(os.path.join(CONFIG_DIR, "providers.json"))
        self.settings_store = Settings(os.path.join(CONFIG_DIR, "settings.json"))
        self.settings = self.settings_store.values
        self.net = NetworkSessions(self.settings, self.on_download)
        self.perms = PermissionStore(PERMS_PATH)
        if not os.path.exists(PERMS_PATH) and onboarding_done():
            self.perms.save()  # upgrader: pin today's behaviour (allow all) until they change it
        self.prefetch_view = self.prefetch_timer = 0
        self.prefetch_queue = []
        self.prefetch_current = None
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

    # ---- background favicon fetch (once per app, runs after the window is up) ----
    def start_icon_prefetch(self):
        queued = {p["id"] for p in self.prefetch_queue}
        queued.add(getattr(self, "prefetch_current", None))
        self.prefetch_queue += [
            p for p in self.providers
            if p["id"] not in queued
            and not os.path.isfile(self.icon_path(p))
            and not os.path.isfile(self.preset_icon_path(p))
        ]
        if not self.prefetch_view and Gio.NetworkMonitor.get_default().get_network_available():
            self.prefetch_next()
        return False

    def prefetch_next(self):
        if self.prefetch_view or not self.prefetch_queue:
            return False
        p = self.prefetch_queue.pop(0)
        self.prefetch_current = p["id"]          # <- new
        view = WebKit.WebView(network_session=self.net.session)  # hidden, shares sign-ins
        self.apply_view_settings(view)
        self.prefetch_view = view

        def on_favicon(v, _p):
            tex = v.props.favicon
            if tex is not None:
                try:
                    self.cache_icon(p, v.get_uri() or "", tex)
                except Exception:
                    pass
                if os.path.isfile(self.icon_path(p)):
                    self.finish_prefetch()
        view.connect("notify::favicon", on_favicon)
        self.prefetch_timer = GLib.timeout_add_seconds(ICON_PREFETCH_TIMEOUT_S,
                                                       self.finish_prefetch)
        view.load_uri(p["url"])
        return False

    def finish_prefetch(self):
        if self.prefetch_timer:
            GLib.source_remove(self.prefetch_timer)
        self.prefetch_timer = 0
        if self.prefetch_view:
            self.prefetch_view.stop_loading()
            self.prefetch_view = None
        self.prefetch_current = None             # <- new
        GLib.idle_add(self.prefetch_next)
        return False

    def windows(self):
        return [w for w in self.get_windows() if isinstance(w, Window)]

    def changed(self):
        self.store.save_providers()
        for w in self.windows():
            w.rebuild_sidebar()
        if self.prefs:
            self.prefs.refresh()

    # ---- icons: preset SVG by id -> cached favicon -> (caller shows initials) ----
    def preset_icon_path(self, p):
        return os.path.join(PRESET_ICON_DIR, p["id"] + ".svg")

    def icon_path(self, p):  # cached favicon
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

    def cache_icon(self, p, page_uri, tex):
        if not same_site(p["url"], page_uri):
            return  # ignore icons from sign-in / third-party pages
        ph = host_of(p["url"])
        if ph in self.icons_seen:
            return
        path = self.icon_path(p)
        existed = os.path.exists(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tex.save_to_png(path)
        self.icons_seen.add(ph)                  # <- moved here, only after a successful save
        if not existed and not os.path.isfile(self.preset_icon_path(p)):
            for w in self.windows():
                w.rebuild_sidebar()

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
