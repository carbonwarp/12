"""List of saved conversations."""
from gi.repository import Adw, GLib, Gtk

from .. import _gi  # noqa: F401
from ..constants import APP_ICON
from ..util import fmt_time


# ---------------------------------------------------------------- offline list UI
class OfflineDialog(Adw.Dialog):
    """Lists saved conversations. Opening one loads it LIVE; the saved copy is
    only shown if that live load fails (offline / service down)."""

    def __init__(self, win):
        super().__init__(title="Offline Conversations", content_width=480, content_height=520)
        self.win = win
        rows = [(m, win.app.provider_by_id(m["provider"])) for m in win.app.cache.entries()]
        rows = [(m, p) for m, p in rows if p]
        if rows:
            lb = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE,
                             margin_top=12, margin_bottom=12, margin_start=12, margin_end=12,
                             valign=Gtk.Align.START)
            for m, p in rows:
                row = Adw.ActionRow(
                    title=GLib.markup_escape_text(m.get("title") or m["url"]),
                    subtitle=GLib.markup_escape_text(f"{p['name']} · {fmt_time(m['saved_at'])}"),
                    activatable=True)
                row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
                row.connect("activated", self.on_open, p, m["url"])
                lb.append(row)
            child = Gtk.ScrolledWindow(child=lb)
        else:
            child = Adw.StatusPage(icon_name=APP_ICON, title="Nothing saved yet",
                                   description="Conversations you open in Luna are saved "
                                               "here for reading offline.")
        tv = Adw.ToolbarView()
        tv.add_top_bar(Adw.HeaderBar())
        tv.set_content(child)
        self.set_child(tv)

    def on_open(self, _row, provider, url):
        self.close()
        self.win.new_tab(provider, url)
