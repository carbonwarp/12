"""Main window: sidebar, tabs, nav buttons, session state, add-app dialog."""
from gi.repository import Adw, Gio, GLib, Gtk, Gdk, WebKit

from .. import _gi  # noqa: F401
from ..constants import APP_ICON, APP_NAME, SNAPSHOT_INTERVAL_S
from ..util import fmt_time, normalize_url, same_site
from . import media_prompt
from .offline_ctl import OfflineController

css = Gtk.CssProvider()
css.load_from_string("""
    .navigation-sidebar row {
        min-height: 48px;
        padding: 0;
    }

    headerbar.sidebar-header {
        min-height: 64px;
        padding: 0;
        box-shadow: none;
    }
""")
Gtk.StyleContext.add_provider_for_display(
    Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

# ---------------------------------------------------------------- window
class Window(Adw.ApplicationWindow):
    def __init__(self, app, first=None, primary=False):
        super().__init__(application=app, default_width=1200, default_height=800,
                         title=APP_NAME)
        self.app = app
        self.rows = []
        self.is_primary = primary  # only the primary window's tabs are restored
        self.restoring = self.closing = False
        self._save_src = 0
        self.pending_media = {}  # (host, kinds, display) -> [requests awaiting one prompt]

        # ---- icon-only sidebar ----
        self.listbox = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self.listbox.connect("row-activated", lambda _l, r: self.open_or_focus(r.provider))

        add_btn = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add App",
                             action_name="app.add-app",
                             margin_top=12, margin_bottom=6, margin_start=6, margin_end=6)
        side = Adw.ToolbarView(width_request=28)
        sidebar_header = Adw.HeaderBar(
            show_title=True,
            show_start_title_buttons=False,
            show_end_title_buttons=False,
            css_classes=["sidebar-header"],
        )

        icon_box = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        icon_box.set_size_request(32, 32)
        icon_box.append(Gtk.Image(icon_name=APP_ICON, pixel_size=32,
                                  hexpand=True, vexpand=True,
                                  halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER))
        sidebar_header.set_title_widget(icon_box)

        side.add_top_bar(sidebar_header)
        side.add_top_bar(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        side.set_content(Gtk.ScrolledWindow(child=self.listbox, vexpand=True,
                                            hscrollbar_policy=Gtk.PolicyType.NEVER))
        side.add_bottom_bar(add_btn)

        # ---- content: one header holding nav buttons + tabs ----
        # AdwTabView keeps every page's WebView alive, so switching tabs keeps
        # the conversation, scroll position and any half-typed input.
        self.tabs = Adw.TabView()
        self.tabs.connect("notify::n-pages", lambda *_: self.on_pages_changed())
        self.tabs.connect("notify::selected-page", lambda *_: self.on_selected())
        self.offline_ctl = OfflineController(self)

        self.back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Back")
        self.fwd = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Forward")
        self.reload = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Reload")
        self.back.connect("clicked", lambda *_: self.current() and self.current().go_back())
        self.fwd.connect("clicked", lambda *_: self.current() and self.current().go_forward())
        self.reload.connect("clicked", lambda *_: self.reload_current())

        menu = Gio.Menu()
        s0 = Gio.Menu()
        s0.append(f"Ask {APP_NAME}", "app.summon")
        s1 = Gio.Menu()
        s1.append("Add App…", "app.add-app")
        s1.append("Offline Conversations…", "app.offline")
        s2 = Gio.Menu()
        theme = Gio.Menu()
        for label, key in (("System", "system"), ("Light", "light"), ("Dark", "dark")):
            item = Gio.MenuItem.new(label, None)
            item.set_action_and_target_value("app.color-scheme", GLib.Variant.new_string(key))
            theme.append_item(item)
        s2.append_submenu("Theme", theme)
        s2.append("Preferences", "app.preferences")
        s2.append(f"About {APP_NAME}", "app.about")
        s3 = Gio.Menu()
        s3.append("Quit", "app.quit")
        for s in (s0, s1, s2, s3):
            menu.append_section(None, s)
        menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic", primary=True,
                                  menu_model=menu, tooltip_text="Main Menu")

        # expand_tabs=False: Chromium-like fixed-width tabs that shrink only when crowded
        self.tabbar = Adw.TabBar(view=self.tabs, autohide=False, expand_tabs=False,
                                 hexpand=True, css_classes=["inline"])
        header = Adw.HeaderBar()
        for b in (self.back, self.fwd, self.reload):
            header.pack_start(b)
        header.pack_end(menu_btn)
        header.set_title_widget(self.tabbar)

        self.banner = Adw.Banner(button_label="Retry")
        self.banner.connect("button-clicked", lambda *_: self.reload_current())

        empty = Adw.StatusPage(icon_name=APP_ICON, title=f"Ask {APP_NAME}",
                               description="Pick an assistant from the sidebar, or press "
                                           "the AI key.")
        start = Gtk.Button(label="Start Chatting", halign=Gtk.Align.CENTER,
                           css_classes=["suggested-action", "pill"])
        start.connect("clicked", lambda *_: self.summon())
        empty.set_child(start)
        self.stack = Gtk.Stack()
        self.stack.add_named(empty, "empty")
        self.stack.add_named(self.tabs, "tabs")

        content = Adw.ToolbarView(hexpand=True)
        content.add_top_bar(header)
        content.add_top_bar(self.banner)
        content.set_content(self.stack)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        box.append(side)
        box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        box.append(content)
        self.set_content(box)

        self.rebuild_sidebar()
        self._tick = GLib.timeout_add_seconds(SNAPSHOT_INTERVAL_S, self.offline_ctl.periodic_snapshot)
        self.connect("close-request", self.on_close_request)
        if first:
            self.open_or_focus(first)

    def on_close_request(self, *_):
        self.flush_session()
        self.closing = True
        if self._tick:
            GLib.source_remove(self._tick)
            self._tick = 0
        return False

    # ---- sidebar ----
    def make_row(self, p):
        tex = self.app.icon_texture(p)
        if tex is not None:
            icon = Gtk.Picture.new_for_paintable(tex)
            icon.set_size_request(28, 28)
            icon.set_can_shrink(True)
            icon.set_content_fit(Gtk.ContentFit.CONTAIN)
            icon.set_halign(Gtk.Align.CENTER)
            icon.set_valign(Gtk.Align.CENTER)
        else:
            icon = Adw.Avatar(size=28, text=p["name"], show_initials=True)
        dot = Gtk.Image(icon_name="media-record-symbolic", pixel_size=8, visible=False,
                        halign=Gtk.Align.END, valign=Gtk.Align.END, css_classes=["success"])
        overlay = Gtk.Overlay(child=icon, halign=Gtk.Align.CENTER)
        overlay.add_overlay(dot)
        row = Gtk.ListBoxRow(child=overlay, tooltip_text=p["name"])
        row.set_margin_top(4)
        row.set_margin_bottom(4)
        row.set_margin_start(6)
        row.set_margin_end(6)
        row.update_property([Gtk.AccessibleProperty.LABEL], [p["name"]])
        row.provider, row.dot = p, dot
        click = Gtk.GestureClick()
        click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        click.connect("pressed", self.on_row_pressed, p)
        row.add_controller(click)
        return row

    def rebuild_sidebar(self):
        while (row := self.listbox.get_row_at_index(0)) is not None:
            self.listbox.remove(row)
        self.rows = [self.make_row(p) for p in self.app.providers]
        for r in self.rows:
            self.listbox.append(r)
        self.on_pages_changed()

    # ---- helpers ----
    def current(self):
        page = self.tabs.get_selected_page()
        return page.get_child() if page else None

    def views_for(self, provider):
        out = []
        for i in range(self.tabs.get_n_pages()):
            page = self.tabs.get_nth_page(i)
            if page.get_child().provider is provider:
                out.append(page)
        return out

    def on_pages_changed(self):
        self.stack.set_visible_child_name("tabs" if self.tabs.get_n_pages() else "empty")
        for row in self.rows:
            row.dot.set_visible(bool(self.views_for(row.provider)))
        self.update_nav()

    def update_nav(self):
        v = self.current()
        self.back.set_sensitive(bool(v and v.can_go_back()))
        self.fwd.set_sensitive(bool(v and v.can_go_forward()))
        self.reload.set_sensitive(bool(v))
        offline = bool(v and v.offline)
        if offline:
            self.banner.set_title(f"Offline copy from {fmt_time(v.offline_saved_at)}")
        self.banner.set_revealed(offline)
        for row in self.rows:
            if v is not None and row.provider is v.provider:
                self.listbox.select_row(row)
                return
        self.listbox.unselect_all()

    def on_selected(self):
        self.load_pending(self.current())
        self.update_nav()
        self.schedule_save()

    def load_pending(self, view):
        """Restored tabs load lazily, on first selection."""
        if view is not None and view.pending_url:
            url, view.pending_url = view.pending_url, None
            view.load_uri(url)

    def session_state(self):
        selected, tabs, sel = self.tabs.get_selected_page(), [], 0
        for i in range(self.tabs.get_n_pages()):
            page = self.tabs.get_nth_page(i)
            v = page.get_child()
            url = v.pending_url or (v.target_url if v.offline else v.get_uri()) or ""
            if not url.startswith(("http://", "https://")):
                url = v.provider["url"]
            tabs.append({"provider": v.provider["id"], "url": url})
            if page is selected:
                sel = i
        return {"tabs": tabs, "selected": sel}

    def schedule_save(self):
        if not self.is_primary or self.closing or self.restoring:
            return
        if self._save_src:
            GLib.source_remove(self._save_src)
        self._save_src = GLib.timeout_add_seconds(1, self.flush_session)

    def flush_session(self):
        if self._save_src:
            GLib.source_remove(self._save_src)
        self._save_src = 0
        if self.is_primary and not self.closing and not self.restoring:
            self.app.save_session(self.session_state())
        return False

    def restore_session(self):
        state, opened = self.app.load_session(), []
        self.restoring = True
        for t in state["tabs"]:
            p = self.app.provider_by_id(t["provider"])
            if p and normalize_url(t["url"]) and same_site(p["url"], t["url"]):
                opened.append(self.new_tab(p, t["url"], lazy=True, select=False))
        if opened:
            self.tabs.set_selected_page(opened[min(max(state["selected"], 0), len(opened) - 1)])
        self.restoring = False
        if opened:
            self.load_pending(self.current())
        else:
            self.summon()  # first run / nothing saved: default assistant (duck.ai)
        self.schedule_save()

    def reload_current(self):
        v = self.current()
        if v is None:
            return
        if v.offline and v.target_url:
            v.load_uri(v.target_url)  # try the live service again
        else:
            v.reload()

    # ---- webviews / tabs ----
    def make_view(self, provider, related=None):
        if related is None:
            view = WebKit.WebView(network_session=self.app.session_for(provider))
        else:
            view = WebKit.WebView(related_view=related)
        view.provider = provider
        view.offline, view.offline_saved_at, view.target_url = False, 0, None
        view.status, view.snap_source, view.pending_url = 0, 0, None
        view.set_hexpand(True)
        view.set_vexpand(True)
        view.get_settings().set_enable_smooth_scrolling(True)
        self.app.apply_view_settings(view)
        view.connect("create", self.on_create)
        view.connect("permission-request",
                     lambda v, req: media_prompt.on_permission(self, v, req))
        view.connect("load-changed", self.offline_ctl.on_load_changed)
        view.connect("load-failed", self.offline_ctl.on_load_failed)
        return view

    def add_view(self, view, select=True):
        page = self.tabs.append(view)
        name = view.provider["name"]
        page.set_title(name)
        tex = self.app.icon_texture(view.provider)  # tab favicon until the page sets its own
        if tex is not None:
            try:
                page.set_icon(tex)
            except Exception:
                pass

        def on_title(v, _p):
            page.set_title(v.props.title or name)
            self.offline_ctl.schedule_snapshot(v)
        view.connect("notify::title", on_title)
        def on_uri(v, _p):
            self.offline_ctl.schedule_snapshot(v)
            self.schedule_save()
        view.connect("notify::uri", on_uri)
        view.connect("notify::is-loading", lambda v, _p: page.set_loading(v.is_loading()))

        def on_favicon(v, _p):
            tex = v.props.favicon
            if tex is None:
                return
            try:
                page.set_icon(tex)
            except Exception:
                pass
            try:
                self.app.cache_icon(v.provider, v.get_uri() or "", tex)
            except Exception:
                pass
        view.connect("notify::favicon", on_favicon)
        if select:
            self.tabs.set_selected_page(page)
        return page

    def new_tab(self, provider, url=None, lazy=False, select=True):
        view = self.make_view(provider)
        url = url or provider["url"]
        view.pending_url = url if lazy else None
        page = self.add_view(view, select=select)
        if not lazy:
            view.load_uri(url)
        return page

    def open_or_focus(self, provider):
        pages = self.views_for(provider)
        if pages:
            self.tabs.set_selected_page(pages[0])
        else:
            self.new_tab(provider)

    def summon(self):
        """Copilot-key behaviour: bring up the user's default assistant."""
        p = self.app.default_provider()
        if p:
            self.open_or_focus(p)
            v = self.current()
            if v:
                v.grab_focus()

    def on_create(self, view, _nav_action):  # OAuth popups, target=_blank -> tabs
        new = self.make_view(view.provider, related=view)
        new.connect("close", lambda v: self.tabs.close_page(self.tabs.get_page(v)))
        self.add_view(new)
        return new

    def all_views(self):
        return [self.tabs.get_nth_page(i).get_child() for i in range(self.tabs.get_n_pages())]

    # ---- double-click: another tab or window? ----
    def on_row_pressed(self, _g, n_press, _x, _y, provider):
        if n_press == 2 and self.views_for(provider):
            d = Adw.AlertDialog(heading=f"{provider['name']} is already open",
                                body="Open another copy?")
            d.add_response("cancel", "Cancel")
            d.add_response("tab", "New Tab")
            d.add_response("window", "New Window")
            d.set_response_appearance("tab", Adw.ResponseAppearance.SUGGESTED)
            d.set_default_response("tab")
            d.set_close_response("cancel")
            d.choose(self, None, self.on_choice, provider)

    def on_choice(self, dialog, result, provider):
        resp = dialog.choose_finish(result)
        if resp == "tab":
            self.new_tab(provider)
        elif resp == "window":
            Window(self.app, first=provider).present()

    # ---- add app ----
    def show_add_dialog(self, parent=None, name_text="", url_text="", error=None):
        group = Adw.PreferencesGroup()
        name = Adw.EntryRow(title="Name", text=name_text)
        url = Adw.EntryRow(title="Address, e.g. https://example.com", text=url_text)
        group.add(name)
        group.add(url)
        d = Adw.AlertDialog(heading="Add App",
                            body=error or "Show another website in the sidebar.")
        d.set_extra_child(group)
        d.add_response("cancel", "Cancel")
        d.add_response("add", "Add")
        d.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("add")
        d.set_close_response("cancel")

        def done(dlg, res):
            if dlg.choose_finish(res) != "add":
                return
            n, raw = name.get_text().strip(), url.get_text()
            u = normalize_url(raw)
            if not n or not u:
                self.show_add_dialog(parent, n, raw, "Enter a name and a valid web address.")
                return
            self.open_or_focus(self.app.add_provider(n, u))
        d.choose(parent or self, None, done)
