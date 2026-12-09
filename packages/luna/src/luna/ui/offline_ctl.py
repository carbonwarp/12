"""Offline fallback and snapshot logic."""
import json

from gi.repository import GLib, WebKit

from .. import _gi  # noqa: F401
from ..cache import render_offline_html
from ..constants import LOGIN_RE, OFFLINE_URI, SNAPSHOT_DELAY_S, SNAPSHOT_JS
from ..util import same_site

NETWORK_FAILURES = {int(WebKit.NetworkError.FAILED), int(WebKit.NetworkError.TRANSPORT)}

class OfflineController:
    """Offline fallback and snapshots for one window's tabs."""

    def __init__(self, win):
        self.win, self.app, self.tabs = win, win.app, win.tabs

    # ---- live loads, offline fallback ----
    @staticmethod
    def http_status(view):
        try:
            res = view.get_main_resource()
            resp = res.get_response() if res else None
            return int(resp.get_status_code()) if resp else 0
        except Exception:
            return 0

    def on_load_changed(self, view, event):
        if event == WebKit.LoadEvent.COMMITTED:
            view.status = self.http_status(view)
            if view.offline and (view.get_uri() or OFFLINE_URI) != OFFLINE_URI:
                view.offline = False  # user navigated away from the offline copy
        elif event == WebKit.LoadEvent.FINISHED:
            self.after_live_load(view)
        self.win.update_nav()

    def lookup_cached(self, view, url):
        entry = self.app.cache.get(url)
        home = view.provider["url"].rstrip("/")
        if entry is None and url.rstrip("/") == home:
            entry = self.app.cache.latest_for(view.provider["id"])
        return entry

    def after_live_load(self, view):
        if view.offline:
            return
        uri = view.get_uri() or ""
        if not same_site(view.provider["url"], uri):
            return
        if view.status in (404, 410):
            self.app.cache.invalidate(uri)  # the live conversation is gone
        elif view.status >= 500:
            entry = self.app.cache_enabled() and self.lookup_cached(view, uri)
            if entry:  # live service unavailable
                self.show_offline(view, entry, uri)
        elif view.status < 400:
            self.schedule_snapshot(view)

    def on_load_failed(self, view, _event, failing_uri, error):
        if not self.app.cache_enabled() or int(error.code) not in NETWORK_FAILURES:
            return False
        if not same_site(view.provider["url"], failing_uri):
            return False
        entry = self.lookup_cached(view, failing_uri)
        if entry is None:
            return False  # nothing saved: normal error page
        GLib.idle_add(self.show_offline, view, entry, failing_uri)
        return True

    def show_offline(self, view, entry, target):
        view.offline, view.offline_saved_at, view.target_url = True, entry["saved_at"], target
        view.load_html(render_offline_html(entry), None)
        return False

    def retry_offline_views(self):
        for i in range(self.tabs.get_n_pages()):
            v = self.tabs.get_nth_page(i).get_child()
            if v.offline and v.target_url:
                v.load_uri(v.target_url)

    # ---- snapshots (the only writer of the cache) ----
    def schedule_snapshot(self, view, delay=SNAPSHOT_DELAY_S):
        if view.offline or not self.app.cache_enabled():
            return
        if view.snap_source:
            GLib.source_remove(view.snap_source)
        view.snap_source = GLib.timeout_add_seconds(delay, self.take_snapshot, view)

    def periodic_snapshot(self):
        for i in range(self.tabs.get_n_pages()):
            v = self.tabs.get_nth_page(i).get_child()
            if not v.pending_url:  # skip restored tabs that were never loaded
                self.schedule_snapshot(v, 1)
        return True

    def take_snapshot(self, view):
        view.snap_source = 0
        uri = view.get_uri() or ""
        if (view.offline or view.is_loading() or view.status >= 400
                or not self.app.cache_enabled()
                or not same_site(view.provider["url"], uri)
                or LOGIN_RE.search(uri.split("://", 1)[-1])):
            return False
        # isolated JS world: the page's own scripts can neither see nor affect this read
        view.evaluate_javascript(SNAPSHOT_JS, -1, "luna", None, None, self.on_snapshot, uri)
        return False

    def on_snapshot(self, view, result, uri):
        try:
            data = json.loads(view.evaluate_javascript_finish(result).to_string())
        except (GLib.Error, ValueError, TypeError, AttributeError):
            return
        if view.offline or (view.get_uri() or "") != uri:
            return  # page changed while we were reading it
        self.app.cache.put(uri, view.provider["id"],
                           data.get("title") or view.get_title() or "", data.get("text") or "")
