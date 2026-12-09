"""WebKit network sessions (shared and per-app) and browser identity."""
import os
import shutil

from gi.repository import GLib, WebKit

from . import _gi  # noqa: F401
from .constants import CHROME_UA, SAFARI_UA
from .paths import CACHE_DIR, DATA_DIR, PROFILES_CACHE_DIR, PROFILES_DIR
from .util import profile_name


class NetworkSessions:
    def __init__(self, settings, on_download):
        self.settings = settings  # the live settings dict
        self.on_download = on_download
        self.session = None  # shared session, created by open_shared()
        self.sessions = {}  # per-app NetworkSessions, only used when isolation is on

    def open_shared(self):
        self.session = WebKit.NetworkSession.new(DATA_DIR, CACHE_DIR)
        self.configure_session(self.session, os.path.join(DATA_DIR, "cookies.sqlite"))

    # ---- sessions / identity ----
    def configure_session(self, session, cookie_path):
        cm = session.get_cookie_manager()
        cm.set_persistent_storage(cookie_path, WebKit.CookiePersistentStorage.SQLITE)
        cm.set_accept_policy(WebKit.CookieAcceptPolicy.ALWAYS)  # needed for sign-in flows
        session.connect("download-started", self.on_download)
        try:  # needed for WebKit to report site favicons
            session.get_website_data_manager().set_favicons_enabled(True)
        except Exception:
            pass

    def session_for(self, provider):
        if not self.settings["isolate_apps"] or provider is None:
            return self.session
        name = profile_name(provider["id"])
        s = self.sessions.get(name)
        if s is None:
            data_dir = os.path.join(PROFILES_DIR, name)
            cache_dir = os.path.join(PROFILES_CACHE_DIR, name)
            os.makedirs(data_dir, mode=0o700, exist_ok=True)
            os.makedirs(cache_dir, mode=0o700, exist_ok=True)
            s = WebKit.NetworkSession.new(data_dir, cache_dir)
            self.configure_session(s, os.path.join(data_dir, "cookies.sqlite"))
            self.sessions[name] = s
        return s

    def all_sessions(self):
        return [self.session] + list(self.sessions.values())

    def clear_all_data(self, done):
        """Clear cookies/cache of the shared session and every isolated profile."""
        for base in (PROFILES_DIR, PROFILES_CACHE_DIR):  # profiles not opened this run
            try:
                for name in os.listdir(base):
                    if name not in self.sessions:
                        shutil.rmtree(os.path.join(base, name), ignore_errors=True)
            except OSError:
                pass
        sessions = self.all_sessions()
        state = {"left": len(sessions), "ok": True}

        def one(m, r):
            try:
                m.clear_finish(r)
            except GLib.Error:
                state["ok"] = False
            state["left"] -= 1
            if state["left"] == 0:
                done(state["ok"])
        for s in sessions:
            s.get_website_data_manager().clear(WebKit.WebsiteDataTypes.ALL, 0, None, one)

    def forget_profile(self, pid):
        """Delete an isolated app's stored data (used when the app is removed)."""
        name = profile_name(pid)

        def wipe():
            for base in (PROFILES_DIR, PROFILES_CACHE_DIR):
                shutil.rmtree(os.path.join(base, name), ignore_errors=True)
        s = self.sessions.pop(name, None)
        if s is None:
            wipe()
            return

        def finished(m, r):
            try:
                m.clear_finish(r)
            except GLib.Error:
                pass
            wipe()
        s.get_website_data_manager().clear(WebKit.WebsiteDataTypes.ALL, 0, None, finished)

    def user_agent(self):
        """The UA string to send, or None to keep WebKit's own."""
        ident = self.settings["identity"]
        if ident == "safari":
            return SAFARI_UA
        if ident == "chrome":
            return CHROME_UA
        if ident == "custom":
            return self.settings["custom_ua"].strip() or SAFARI_UA
        return None

    def apply_view_settings(self, view):
        st = view.get_settings()
        st.set_user_agent(self.user_agent())  # None restores WebKit's default
        for name in ("set_enable_media_stream", "set_enable_webrtc"):  # voice/video pages
            try:
                getattr(st, name)(True)
            except Exception:
                pass
