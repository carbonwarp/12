"""Preferences dialog."""
from gi.repository import Adw, GLib, Gtk

from .. import _gi  # noqa: F401
from ..constants import APP_NAME, IDENTITY_KEYS, IDENTITY_LABELS, MEDIA_KINDS
from ..util import norm_host


# ---------------------------------------------------------------- preferences
class Prefs(Adw.PreferencesDialog):
    def __init__(self, win):
        super().__init__(title="Preferences")
        self.win, self.app = win, win.app
        self.app_rows = []
        self.syncing = False

        page = Adw.PreferencesPage()

        luna = Adw.PreferencesGroup(title=APP_NAME)
        self.default_row = Adw.ComboRow(
            title="Default assistant",
            subtitle="Opened by the Copilot key and “Start Chatting”.")
        self.default_row.connect("notify::selected", self.on_default_changed)
        luna.add(self.default_row)
        cache_row = Adw.SwitchRow(
            title="Offline conversations",
            subtitle="Keep a text copy on this device, used only when an app can’t be "
                     "reached. Turning this off deletes saved copies.",
            active=self.app.cache_enabled())
        cache_row.connect("notify::active", self.on_cache_toggled)
        luna.add(cache_row)
        page.add(luna)

        self.apps_group = Adw.PreferencesGroup(title="Apps",
                                               description="Websites shown in the sidebar.")
        add = Gtk.Button(label="Add App…", css_classes=["flat"])
        add.connect("clicked", lambda *_: self.win.show_add_dialog(self))
        self.apps_group.set_header_suffix(add)
        page.add(self.apps_group)

        # ---- microphone and camera ----
        self.perm_rows = []
        self.perm_syncing = False
        self.perm_group = Adw.PreferencesGroup(
            title="Microphone and camera",
            description="A choice saved for a site always wins over the default.")
        self.perm_all = Adw.SwitchRow(
            title="Allow for all sites",
            subtitle="On: every site may use them. Off: each site asks the first time. "
                     "Flipping this resets the per-site choices below.")
        self.perm_all.connect("notify::active", self.on_perm_all)
        self.perm_group.add(self.perm_all)
        revoke = Adw.ActionRow(title="Remove all access",
                               subtitle="Forgets every saved choice; sites ask again. Pages "
                                        "already using them keep access until reloaded.")
        revoke_btn = Gtk.Button(label="Remove", valign=Gtk.Align.CENTER,
                                css_classes=["destructive-action"])
        revoke_btn.connect("clicked", self.on_perm_revoke)
        revoke.add_suffix(revoke_btn)
        self.perm_group.add(revoke)
        page.add(self.perm_group)

        # ---- advanced ----
        adv = Adw.PreferencesGroup(title="Privacy and compatibility")
        isolate = Adw.SwitchRow(
            title="Isolate each app",
            subtitle="Separate sign-ins and site data per app. Takes effect after restarting "
                     "Luna; isolated apps start signed out, and turning this off brings back "
                     "your shared sign-ins.",
            active=bool(self.app.settings["isolate_apps"]))
        isolate.connect("notify::active", self.on_isolate)
        adv.add(isolate)
        self.ident_row = Adw.ComboRow(
            title="Browser identity",
            subtitle="Some sites show “unsupported browser” to engines they don’t know. "
                     "Reload open apps after changing.",
            model=Gtk.StringList.new(IDENTITY_LABELS))
        cur = self.app.settings["identity"]
        self.ident_row.set_selected(IDENTITY_KEYS.index(cur) if cur in IDENTITY_KEYS else 0)
        self.ident_row.connect("notify::selected", self.on_identity)
        adv.add(self.ident_row)
        self.ua_row = Adw.EntryRow(title="Custom user agent (press Enter to apply)",
                                   text=self.app.settings["custom_ua"],
                                   show_apply_button=True,
                                   visible=(cur == "custom"))
        self.ua_row.connect("apply", self.on_custom_ua)
        adv.add(self.ua_row)
        page.add(adv)

        data = Adw.PreferencesGroup(title="Browsing data")
        off = Adw.ActionRow(title="Clear offline conversations",
                            subtitle="Deletes the saved copies. Sign-ins are kept.")
        off_btn = Gtk.Button(label="Clear", valign=Gtk.Align.CENTER)
        off_btn.connect("clicked", self.on_clear_offline)
        off.add_suffix(off_btn)
        data.add(off)
        row = Adw.ActionRow(title="Clear cookies and cache",
                            subtitle="Signs you out of every app and deletes offline "
                                     "conversations.")
        btn = Gtk.Button(label="Clear…", valign=Gtk.Align.CENTER,
                         css_classes=["destructive-action"])
        btn.connect("clicked", self.on_clear)
        row.add_suffix(btn)
        data.add(row)
        page.add(data)
        self.add(page)

        self.refresh()
        self.app.prefs = self
        self.connect("closed", lambda *_: setattr(self.app, "prefs", None))

    def refresh(self):
        for r in self.app_rows:
            self.apps_group.remove(r)
        self.app_rows = []
        providers = list(self.app.providers)
        for p in providers:
            row = Adw.ActionRow(title=GLib.markup_escape_text(p["name"]),
                                subtitle=GLib.markup_escape_text(p["url"]))
            rm = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                            css_classes=["flat"], tooltip_text="Remove")
            rm.connect("clicked", lambda _b, p=p: self.app.remove_provider(p))
            row.add_suffix(rm)
            self.apps_group.add(row)
            self.app_rows.append(row)
        self.syncing = True
        self.default_row.set_model(Gtk.StringList.new([p["name"] for p in providers]))
        dp = self.app.default_provider()
        if dp is not None:
            self.default_row.set_selected(providers.index(dp))
        self.syncing = False
        self.refresh_perms()

    PERM_CHOICES = ["Use default", "Allow", "Block"]
    PERM_VALUES = [None, "allow", "block"]

    def perm_summary(self, host):
        names = {"allow": "Allowed", "block": "Blocked", "ask": "Ask"}
        return " · ".join(f"{k.capitalize()}: {names[self.app.perms.effective(host, k)]}"
                          for k in MEDIA_KINDS)

    def refresh_perms(self):
        perms = self.app.perms
        for r in self.perm_rows:
            self.perm_group.remove(r)
        self.perm_rows = []
        self.perm_syncing = True
        self.perm_all.set_active(perms.mode == "allow_all")
        self.perm_syncing = False
        hosts = {norm_host(p["url"]) for p in self.app.providers} | set(perms.sites)
        for host in sorted(h for h in hosts if h):
            ex = Adw.ExpanderRow(title=GLib.markup_escape_text(host),
                                 subtitle=self.perm_summary(host))
            for kind in MEDIA_KINDS:
                combo = Adw.ComboRow(title=kind.capitalize(),
                                     model=Gtk.StringList.new(self.PERM_CHOICES))
                combo.set_selected(self.PERM_VALUES.index(perms.decision(host, kind)))
                combo.connect("notify::selected", self.on_perm_site, host, kind, ex)
                ex.add_row(combo)
            self.perm_group.add(ex)
            self.perm_rows.append(ex)

    def on_perm_site(self, combo, _p, host, kind, expander):
        self.app.perms.set_decision(host, kind, self.PERM_VALUES[combo.get_selected()])
        expander.set_subtitle(self.perm_summary(host))

    def on_perm_all(self, row, _p):
        if self.perm_syncing:
            return
        self.app.perms.reset_all("allow_all" if row.get_active() else "ask")
        self.refresh_perms()

    def on_perm_revoke(self, *_):
        self.app.perms.reset_all("ask")
        self.refresh_perms()
        self.add_toast(Adw.Toast.new("All microphone and camera access removed"))

    def on_isolate(self, row, _p):
        self.app.set_setting("isolate_apps", bool(row.get_active()))
        self.add_toast(Adw.Toast.new("Restart Luna to apply"))

    def on_identity(self, row, _p):
        key = IDENTITY_KEYS[row.get_selected()]
        self.app.set_setting("identity", key)
        self.ua_row.set_visible(key == "custom")
        self.app.apply_identity()
        self.add_toast(Adw.Toast.new("Reload open apps to apply"))

    def on_custom_ua(self, row):
        ua = row.get_text().strip()
        if any(c in ua for c in "\r\n\0"):
            self.add_toast(Adw.Toast.new("Invalid user agent"))
            return
        self.app.set_setting("custom_ua", ua)
        self.app.apply_identity()
        self.add_toast(Adw.Toast.new("Reload open apps to apply"))

    def on_default_changed(self, row, _p):
        if self.syncing:
            return
        i = row.get_selected()
        if 0 <= i < len(self.app.providers):
            self.app.set_setting("default_assistant", self.app.providers[i]["id"])

    def on_cache_toggled(self, row, _p):
        self.app.set_setting("offline_cache", bool(row.get_active()))
        if not row.get_active():
            self.app.cache.clear()

    def on_clear_offline(self, *_):
        self.app.cache.clear()
        self.add_toast(Adw.Toast.new("Offline conversations deleted"))

    def on_clear(self, *_):
        d = Adw.AlertDialog(heading="Clear browsing data?",
                            body="All cookies and cached files will be removed, offline "
                                 "conversations deleted, and you will be signed out of "
                                 "every app.")
        d.add_response("cancel", "Cancel")
        d.add_response("clear", "Clear")
        d.set_response_appearance("clear", Adw.ResponseAppearance.DESTRUCTIVE)
        d.set_close_response("cancel")

        def done(dlg, res):
            if dlg.choose_finish(res) != "clear":
                return
            self.app.cache.clear()
            self.app.clear_all_data(lambda ok: self.add_toast(Adw.Toast.new(
                "Browsing data cleared" if ok else "Could not clear data")))
        d.choose(self, None, done)
