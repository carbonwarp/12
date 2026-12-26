import json
import os
import platform
import re
import shlex
import shutil
import subprocess

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from . import catalog, flatpak, model, progress, rpmostree, screenshots
from .config import Config
from .model import AppEntry
from .runner import Runner, capture
from .storefront import Promo

APP_ID = "com.carbonwarp.software"
VERSION = "Get your favorite apps."
PAGE = 36             # tiles rendered per batch
MAX_COLS = 3          # at most three tiles per row
MIN_TILE = 240        # lower bound for a tile; the real minimum is measured at runtime
GAP = 12
LIST_MARGIN = 16      # side margin of the tile grid
MAX_CONTENT = 1240    # content never gets wider than this, so tiles stay a sensible size
THEMES = ["system", "light", "dark"]
SCHEMES = {
    "system": Adw.ColorScheme.DEFAULT,
    "light": Adw.ColorScheme.FORCE_LIGHT,
    "dark": Adw.ColorScheme.FORCE_DARK,
}
SECTION_TITLES = {0: "Applications", 1: "Command-line tools", 2: "Other RPM packages"}
PREVIEW = 12          # tiles per store section before "Show all" (12 fills 1-3 column rows)

CSS = b"""
.store-toolbar {
    padding-top: 22px;
    padding-bottom: 12px;
}

/* Navigation */
.navigation-sidebar {
    padding: 12px 8px;
    background: @view_bg_color;
    border-right: 1px solid alpha(currentColor, 0.09);
}

.navigation-sidebar-title {
    padding: 12px 10px 5px;
    color: alpha(currentColor, 0.52);
    font-size: 0.72em;
    font-weight: 750;
    letter-spacing: 0.07em;
}

.navigation-sidebar button {
    min-height: 38px;
    border-radius: 7px;
    padding: 4px 12px;
    font-weight: 550;
}

.navigation-sidebar button:checked {
    background: alpha(@accent_bg_color, 0.13);
    color: @accent_color;
}

/* Operation status */
.operation-status {
    padding: 10px 16px;
    background: @headerbar_bg_color;
    border-bottom: 1px solid alpha(currentColor, 0.09);
}

.operation-progress {
    min-width: 180px;
}

.operation-progress text {
    font-size: 0.8em;
    font-weight: 700;
}

.operation-progress trough,
.operation-progress progress {
    min-height: 5px;
    border-radius: 4px;
}

/* Typography */
.store-heading {
    font-size: 2.15em;
    font-weight: 800;
    letter-spacing: -0.045em;
}

.store-subheading {
    color: alpha(currentColor, 0.62);
    font-size: 1em;
}

.store-section-title {
    font-size: 1.4em;
    font-weight: 750;
    letter-spacing: -0.025em;
}

.app-title {
    font-size: 1.02em;
    font-weight: 700;
}

.details-title {
    font-size: 2em;
    font-weight: 800;
    letter-spacing: -0.04em;
}

/* Search */
.store-search {
    min-height: 42px;
    border-radius: 10px;
}

/* Filters */
.store-filters {
    padding-top: 3px;
}

.chip {
    border-radius: 6px;
    padding: 4px 14px;
    min-height: 31px;
    font-weight: 600;
}

.chip:checked {
    background: alpha(@accent_bg_color, 0.14);
    color: @accent_color;
}

/* Action buttons */
.store-action {
    border-radius: 7px;
    padding: 4px 15px;
    min-height: 33px;
    font-weight: 650;
}

/* Tags */
.tag {
    border-radius: 5px;
    padding: 3px 8px;
    font-size: 0.74em;
    font-weight: 650;
    background: alpha(currentColor, 0.07);
}

.tag-rpm,
.tag-flathub {
    color: @accent_color;
    background: alpha(@accent_bg_color, 0.12);
}

.tag-reboot {
    color: @warning_color;
    background: alpha(@warning_color, 0.13);
}

.tag-uptodate {
    color: @success_color;
    padding: 3px 8px;
    border-radius: 5px;
    font-size: 0.76em;
    font-weight: 650;
    background: alpha(@success_color, 0.09);
}

/* App cards */
.app-card {
    padding: 17px;
    border-radius: 13px;
    border: 1px solid alpha(currentColor, 0.085);
    background: @card_bg_color;
    transition:
        border-color 180ms ease,
        background-color 180ms ease;
}

.app-card:hover {
    border-color: alpha(@accent_color, 0.38);
    background: alpha(@accent_color, 0.025);
}

.app-icon-well {
    min-width: 68px;
    min-height: 68px;
    border-radius: 14px;
    background: alpha(currentColor, 0.045);
    padding: 6px;
}

.tile-summary {
    min-height: 2.6em;
    line-height: 1.4;
}

/* Sections */
.store-section {
    margin-top: 20px;
    margin-bottom: 4px;
}

/* Screenshots */
.screenshot {
    border-radius: 10px;
}

/* Details */
.details-hero {
    padding: 5px 0;
}

.details-icon-well {
    min-width: 112px;
    min-height: 112px;
    border-radius: 20px;
    padding: 8px;
    background: alpha(currentColor, 0.045);
}

/* Facts */
.facts-strip {
    border-top: 1px solid alpha(currentColor, 0.09);
    border-bottom: 1px solid alpha(currentColor, 0.09);
    padding: 13px 0;
}

.fact-title {
    font-size: 0.7em;
    font-weight: 750;
    letter-spacing: 0.075em;
    color: alpha(currentColor, 0.54);
}

.fact-value {
    font-weight: 700;
    font-size: 1.05em;
}

.details-description {
    font-size: 1.02em;
    line-height: 1.55;
}

.info-row {
    padding: 12px 0;
    border-bottom: 1px solid alpha(currentColor, 0.09);
}

/* Primary buttons */
button.store-pill,
menubutton.store-pill > button {
    background: @accent_bg_color;
    color: @accent_fg_color;
    border-radius: 8px;
    padding: 6px 23px;
    min-height: 36px;
    font-weight: 700;
    box-shadow: none;
}

/* Destructive buttons */
button.store-pill-tonal,
menubutton.store-pill-tonal > button {
    background: alpha(@error_color, 0.10);
    color: @error_color;
    border-radius: 8px;
    padding: 6px 21px;
    min-height: 36px;
    font-weight: 700;
    box-shadow: none;
}

/* Button hover and interaction */
button.store-pill:hover,
menubutton.store-pill > button:hover {
    background: shade(@accent_bg_color, 1.08);
}

button.store-pill-tonal:hover,
menubutton.store-pill-tonal > button:hover {
    background: alpha(@error_color, 0.17);
}

button:focus-visible {
    outline: 2px solid @accent_color;
    outline-offset: 2px;
}

/* Actions */
.install-action,
.open-action {
    color: @accent_color;
}

.uninstall-action {
    color: @error_color;
}
"""

# ---------------------------------------------------------------- helpers

def gather(starters, done):
    """Run async starters {key: fn(cb)}; call done(results) once every cb fired."""
    results, remaining = {}, [len(starters)]
    if not starters:
        done(results)
        return
    for key, start in starters.items():
        def cb(val, key=key):
            results[key] = val
            remaining[0] -= 1
            if remaining[0] == 0:
                done(results)
        start(cb)


def clear_box(box):
    """Remove all children (works for Box, Grid and anything with remove())."""
    while (c := box.get_first_child()) is not None:
        box.remove(c)


def initial_window_size():
    """Returns (width, height, small). Fits the SMALLEST connected screen (logical pixels,
    so HiDPI scaling is included). Small screens open maximized so nothing overflows."""
    width, height, small = 1120, 780, False
    try:
        monitors = Gdk.Display.get_default().get_monitors()
        geos = [monitors.get_item(i).get_geometry() for i in range(monitors.get_n_items())]
        if geos:
            screen_w = min(g.width for g in geos)
            screen_h = min(g.height for g in geos)
            width = max(480, min(width, screen_w - 96))
            height = max(360, min(height, screen_h - 120))
            small = screen_w < 1200 or screen_h < 720
    except (AttributeError, TypeError):
        pass
    return width, height, small


class Console(Gtk.ScrolledWindow):
    def __init__(self):
        super().__init__(min_content_height=130, margin_start=12, margin_end=12,
                         margin_bottom=12, margin_top=6)
        self.add_css_class("card")
        self.view = Gtk.TextView(editable=False, cursor_visible=False, monospace=True,
                                 wrap_mode=Gtk.WrapMode.WORD_CHAR, left_margin=8,
                                 right_margin=8, top_margin=6, bottom_margin=6)
        self.set_child(self.view)
        self.buf = self.view.get_buffer()
        self.mark = self.buf.create_mark(None, self.buf.get_end_iter(), False)

    def clear(self):
        self.buf.set_text("")

    def append(self, line):
        self.buf.insert(self.buf.get_end_iter(), line + "\n")
        self.buf.move_mark(self.mark, self.buf.get_end_iter())
        self.view.scroll_to_mark(self.mark, 0, False, 0, 0)


_DESKTOP_APP_CACHE = None


def _all_desktop_apps():
    global _DESKTOP_APP_CACHE
    if _DESKTOP_APP_CACHE is None:
        try:
            _DESKTOP_APP_CACHE = tuple(Gio.AppInfo.get_all())
        except (GLib.Error, TypeError):
            _DESKTOP_APP_CACHE = ()
    return _DESKTOP_APP_CACHE


def _desktop_apps(e, package_files=False):
    """Find only launchers belonging to this app, never package helper utilities."""
    ids = {v.removesuffix(".desktop").casefold()
           for v in (e.appstream_id, e.flatpak_id, e.rpm_pkg) if v}
    name = (e.name or "").strip().casefold()
    apps = []

    def add(app, source_rank=0):
        if not app:
            return
        try:
            app_id = (app.get_id() or "").removesuffix(".desktop").casefold()
            app_name = (app.get_name() or "").strip().casefold()
            command = (app.get_commandline() or "").casefold()
            # Helpers such as nautilus-autorun-software are not user-facing apps.
            if "nautilus-autorun-software" in command or "nautilus-autorun-software" in app_id:
                return
            if not (app_id in ids or (name and app_name == name)):
                return
            try:
                if not app.should_show():
                    return
            except (AttributeError, GLib.Error):
                pass
            apps.append((0 if app_id in ids else 1, source_rank, app))
        except (GLib.Error, TypeError, AttributeError):
            return

    for app in _all_desktop_apps():
        add(app)

    # Some base-image launchers are absent from normal discovery. Resolve the
    # package's desktop files, but only accept an ID/name match for this app.
    if package_files and e.rpm_pkg:
        try:
            result = subprocess.run(
                ["rpm", "-ql", "--", e.rpm_pkg], capture_output=True, text=True,
                timeout=5, check=False,
            )
            for path in result.stdout.splitlines():
                if (path.endswith(".desktop") and
                        path.startswith(("/usr/share/applications/",
                                         "/usr/local/share/applications/"))):
                    add(Gio.DesktopAppInfo.new_from_filename(path), 1)
        except (OSError, subprocess.SubprocessError, GLib.Error):
            pass

    unique, seen = [], set()
    for _rank, _source_rank, app in sorted(apps, key=lambda item: (item[0], item[1])):
        key = app.get_id() or app.get_name() or str(id(app))
        if key not in seen:
            seen.add(key)
            unique.append(app)
    return unique


def _icon_exists(icon, theme):
    """Return whether a GIcon can actually be rendered on this system."""
    if icon is None:
        return False
    try:
        if isinstance(icon, Gio.ThemedIcon):
            return any(theme and theme.has_icon(name) for name in icon.get_names())
        if isinstance(icon, Gio.FileIcon):
            file = icon.get_file()
            return bool(file and os.path.isfile(file.get_path() or ""))
    except (AttributeError, GLib.Error, TypeError):
        return False
    # For other GIcon implementations, let GTK try rendering it.
    return True


def _has_real_icon(win, e):
    """Best-effort icon probe used for ordering; never let it break the store."""
    try:
        display = Gdk.Display.get_default()
        theme = Gtk.IconTheme.get_for_display(display) if display else None
        for app in _desktop_apps(e, package_files=False):
            try:
                if _icon_exists(app.get_icon(), theme):
                    return True
            except (GLib.Error, TypeError, AttributeError):
                continue
        try:
            path = model.icon_path(e, win.config["remote"], win.config["scope"])
            if path and os.path.isfile(path):
                return True
        except (GLib.Error, OSError, KeyError, TypeError, AttributeError):
            pass
        return bool(theme and any(name and theme.has_icon(name)
                                  for name in (e.appstream_id, e.flatpak_id, e.rpm_pkg)))
    except (GLib.Error, OSError, KeyError, TypeError, AttributeError):
        return False


def make_icon(win, e, size=48):
    # Desktop entries provide the real installed icon; IDs often differ from icon names.
    display = Gdk.Display.get_default()
    theme = Gtk.IconTheme.get_for_display(display) if display else None
    for app in _desktop_apps(e, package_files=True):
        icon = app.get_icon()
        if _icon_exists(icon, theme):
            img = Gtk.Image(pixel_size=size, valign=Gtk.Align.CENTER)
            img.add_css_class("icon-dropshadow")
            img.set_from_gicon(icon)
            return img

    path = model.icon_path(e, win.config["remote"], win.config["scope"])
    if path and os.path.isfile(path):
        img = Gtk.Image(pixel_size=size, valign=Gtk.Align.CENTER)
        img.add_css_class("icon-dropshadow")
        img.set_from_file(path)
        return img
    for name in (e.appstream_id, e.flatpak_id, e.rpm_pkg):
        if name and theme and theme.has_icon(name):
            img = Gtk.Image(pixel_size=size, valign=Gtk.Align.CENTER)
            img.add_css_class("icon-dropshadow")
            img.set_from_icon_name(name)
            return img
    return Adw.Avatar(size=size, text=e.name, show_initials=True, valign=Gtk.Align.CENTER)


def open_url(win, url):
    if not url.startswith(("http://", "https://")):
        return
    if hasattr(Gtk, "UriLauncher"):
        Gtk.UriLauncher.new(url).launch(win, None, lambda *_: None)
    else:
        Gtk.show_uri(win, url, Gdk.CURRENT_TIME)


# Every label that sits in a tile is ellipsized, so a tile can shrink: its minimum width
# must stay small or the grid forces the window (or the page) wider than the screen.

def tag(text, css, installed=False):
    full = ("✓ " if installed else "") + text
    lbl = Gtk.Label(label=full, ellipsize=Pango.EllipsizeMode.END, tooltip_text=full)
    lbl.add_css_class("tag")
    lbl.add_css_class(css)
    return lbl


def dim_label(text, tooltip=None):
    lbl = Gtk.Label(label=text, tooltip_text=tooltip, ellipsize=Pango.EllipsizeMode.END)
    lbl.add_css_class("dim-label")
    lbl.add_css_class("caption")
    return lbl


def up_to_date_label(tooltip=None):
    """Non-clickable green indicator."""
    lbl = Gtk.Label(label="✓ Up to date", tooltip_text=tooltip or "Up to date",
                    ellipsize=Pango.EllipsizeMode.END)
    lbl.add_css_class("tag-uptodate")
    return lbl


def make_action(options, label, accent=False, big=False):
    """Compact chip-like action (or an App-Store style pill when big=True);
    multiple choices are shown in a popover."""
    if len(options) == 1:
        text, fn = options[0]
        btn = Gtk.Button(label=label, valign=Gtk.Align.CENTER, tooltip_text=text)
        btn.connect("clicked", lambda _b: fn())
    else:
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for text, fn in options:
            b = Gtk.Button(label=text)
            b.add_css_class("flat")
            b.connect("clicked", lambda _b, fn=fn, pop=pop: (pop.popdown(), fn()))
            box.append(b)
        pop.set_child(box)
        btn = Gtk.MenuButton(label=label, popover=pop, valign=Gtk.Align.CENTER,
                             always_show_arrow=True)
    if big:
        btn.add_css_class("store-pill-tonal" if label == "Uninstall" else "store-pill")
        return btn
    btn.add_css_class("flat")
    btn.add_css_class("store-action")
    if label == "Install":
        btn.add_css_class("install-action")
    elif label == "Uninstall":
        btn.add_css_class("uninstall-action")
    return btn


# ---------------------------------------------------------------- launching installed apps

def _spawn(argv):
    """Start a program directly (no D-Bus activation); GIO reaps the child."""
    Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE)


def _desktop_argv(app):
    """Return a safe executable argv from a desktop entry, excluding field codes."""
    command = app.get_commandline()
    if not command:
        return None
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    argv = [a for a in argv if not (a.startswith("%") and len(a) == 2)]
    if argv and os.path.basename(argv[0]) == "env":
        argv = argv[1:]
        while argv and "=" in argv[0] and not argv[0].startswith("/"):
            argv.pop(0)
    if not argv or os.path.basename(argv[0]) == "nautilus-autorun-software":
        return None
    # Avoid trying to launch a missing executable and reporting a misleading success.
    if not (os.path.isabs(argv[0]) and os.access(argv[0], os.X_OK)) and not shutil.which(argv[0]):
        return None
    return argv


def launch_installed(win, e):
    """Launch Flatpaks normally and RPM apps via their real desktop Exec command."""
    if e.flatpak_installed and e.flatpak_id:
        try:
            _spawn(["flatpak", "run", e.flatpak_id])
        except GLib.Error as exc:
            win.toast(f"Could not open app: {exc.message}")
        return

    ident = " ".join((e.appstream_id or "", e.rpm_pkg or "", e.name or "")).casefold()
    if "nautilus" in ident and shutil.which("nautilus"):
        try:
            _spawn([shutil.which("nautilus")])
            return
        except (GLib.Error, OSError, ValueError):
            pass

    apps = _desktop_apps(e, package_files=True)

    # Prefer the actual Exec command. Gio.AppInfo.launch() can route certain desktop
    # entries through helper programs (e.g. nautilus-autorun-software) rather than
    # opening the application window requested by the user.
    for app in apps:
        argv = _desktop_argv(app)
        if not argv:
            continue
        try:
            _spawn(argv)
            return
        except (GLib.Error, OSError, ValueError):
            continue

    for app in apps:
        try:
            if app.launch([], None):
                return
        except (GLib.Error, ValueError, TypeError):
            continue
    win.toast("Could not find a runnable desktop entry for this RPM app. "
              "The package may not provide a graphical launcher.")


# ---------------------------------------------------------------- app state on tiles / pages

RPM_STATE_TEXT = {
    "base": "Included in the system image",
    "layered": "Installed (layered)",
    "pending-install": "Installed · reboot required",
    "pending-removal": "Removed · reboot required",
}


class Details(Gtk.Box):
    """Description and information of an app page. Flathub metadata is preferred when the
    app exists as both Flathub and RPM. on_loaded(values) receives the collected facts."""

    def __init__(self, win, entry, on_loaded=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        self.win, self.e, self.on_loaded = win, entry, on_loaded
        self.values, self.info_rows = {}, []
        self.has_desc, self.expanded = False, False
        self.app_info, self.runtime = {}, ""
        self.runtime_info, self.runtime_present = None, None

        self.desc = Gtk.Label(label="Loading details…", wrap=True, xalign=0, yalign=0,
                              lines=6, ellipsize=Pango.EllipsizeMode.END)
        self.desc.add_css_class("details-description")
        self.more = Gtk.Button(label="more", halign=Gtk.Align.END, visible=False)
        self.more.add_css_class("flat")
        self.more.connect("clicked", self._toggle_more)
        desc_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        desc_box.append(self.desc)
        desc_box.append(self.more)

        self.info_section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        heading = Gtk.Label(label="Information", xalign=0)
        heading.add_css_class("title-3")
        self.info_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.info_section.append(heading)
        self.info_section.append(self.info_list)
        self.info_section.set_visible(False)

        self.append(desc_box)
        self.append(self.info_section)
        self._load()

    def _set_desc(self, text):
        self.has_desc = bool(text)
        self.desc.set_label(text or "No description available.")
        self.more.set_visible(len(text or "") > 300)

    def _toggle_more(self, _b):
        self.expanded = not self.expanded
        self.desc.set_lines(-1 if self.expanded else 6)
        self.desc.set_ellipsize(Pango.EllipsizeMode.NONE if self.expanded
                                else Pango.EllipsizeMode.END)
        self.more.set_label("less" if self.expanded else "more")

    def _add_info(self, title, value, link=False):
        if not value:
            return None
        self.values[title] = value
        row = Gtk.Box(spacing=16)
        row.add_css_class("info-row")
        key = Gtk.Label(label=title, xalign=0, valign=Gtk.Align.START)
        key.add_css_class("dim-label")
        key.set_size_request(120, -1)
        val = Gtk.Label(label=value, xalign=1, justify=Gtk.Justification.RIGHT, hexpand=True,
                        wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        if link:
            val.add_css_class("accent")
            val.set_cursor_from_name("pointer")
            click = Gtk.GestureClick()
            click.connect("released", lambda *_: open_url(self.win, value))
            val.add_controller(click)
        else:
            val.set_selectable(True)
        row.append(key)
        row.append(val)
        self.info_list.append(row)
        self.info_rows.append(row)
        self.info_section.set_visible(True)
        return val

    @staticmethod
    def _set_row(label, text, ok=False):
        label.set_label(text)
        if ok:
            label.add_css_class("success")
        else:
            label.remove_css_class("success")

    def _app_size(self):
        """Facts-strip size: disk use once installed, otherwise what has to be downloaded."""
        first, second = (("installed", "download") if self.e.flatpak_installed
                         else ("download", "installed"))
        return self.app_info.get(first) or self.app_info.get(second) or ""

    def refresh_state(self):
        """Re-check what changes with installs: the app size shown and the runtime rows."""
        if not self.runtime:
            return
        if self._app_size():
            self.values["Size"] = self._app_size()
            self._notify()
        flatpak.runtime_installed(self.runtime, self._got_runtime_state)

    def _got_runtime_state(self, present):
        self.runtime_present = present
        self._show_runtime()

    def _show_runtime(self):
        info, present = self.runtime_info, self.runtime_present
        if info is not None:
            self._set_row(self.required_row, info.get("installed") or "Unavailable")
        if present:
            self._set_row(self.missing_row, "✓ All runtimes present", ok=True)
        elif present is False and info is not None:
            sizes = [f"{info[k]} {word}" for k, word in
                     (("download", "download"), ("installed", "on disk")) if info.get(k)]
            self._set_row(self.missing_row, " · ".join(sizes) or "Unavailable")

    def _load_runtime(self, ref):
        self.runtime = ref
        self.required_row = self._add_info("Required runtime size", "Checking…")
        self.missing_row = self._add_info("Runtime to install", "Checking…")

        def got(info):
            self.runtime_info = info
            self._show_runtime()
        flatpak.remote_info(self.win.config["scope"], self.win.config["remote"],
                            f"runtime/{ref}", got)
        flatpak.runtime_installed(ref, self._got_runtime_state)

    def _notify(self):
        if self.on_loaded:
            self.on_loaded(self.values)

    def _load(self):
        e, win = self.e, self.win
        if e.flatpak_id:
            scope, remote = win.config["scope"], win.config["remote"]
            gather({"meta": lambda cb: catalog.in_thread(
                        lambda: catalog.flatpak_component(remote, e.flatpak_id), cb),
                    "info": lambda cb: flatpak.remote_info(scope, remote, e.flatpak_id, cb)},
                   self._got_flatpak)
        elif e.rpm_pkg and win.rpm_enabled:
            self._load_rpm()
        else:
            self._set_desc(e.summary)

    def _got_flatpak(self, r):
        e = self.e
        meta, info = r.get("meta"), r.get("info") or {}
        if isinstance(meta, Exception):
            meta = None
        meta = meta or {}
        self._set_desc(meta.get("description", "") or meta.get("summary", ""))
        version = info.get("version") or (meta.get("release") or ("", ""))[0]
        self.app_info = info
        self._add_info("Developer", meta.get("developer", ""))
        verified = meta.get("verified")
        if verified is not None:
            via = f" · {meta['verified_by']}" if verified and meta.get("verified_by") else ""
            row = self._add_info("Verified developer",
                                 f"✓ Verified{via}" if verified else "Not verified")
            self._set_row(row, row.get_label(), ok=verified)
        self._add_info("Version", version)
        self._add_info("License", meta.get("license") or info.get("license", ""))
        self._add_info("Download size", info.get("download", ""))
        self._add_info("Installed size", info.get("installed", ""))
        runtime = info.get("runtime", "")
        self._add_info("Runtime", runtime)
        if runtime.count("/") == 2:
            self._load_runtime(runtime)
        if self._app_size():
            self.values["Size"] = self._app_size()
        self._add_info("Categories", ", ".join(c for c in meta.get("categories", []) if c))
        self._add_info("Website", (meta.get("urls") or {}).get("homepage", ""), link=True)
        self._add_info("Source", f"Flathub · {self.win.config['remote']}")
        self._add_info("App ID", e.flatpak_id)
        self._notify()
        if not self.has_desc:
            if e.rpm_pkg and self.win.rpm_enabled:
                self._load_rpm()  # description fallback only
            else:
                self._set_desc(e.summary)

    def _load_rpm(self):
        e = self.e
        argv = catalog.rpm_info_argv(e.rpm_pkg, e.rpm_state in ("base", "layered"))
        if argv is None:
            self._rpm_loaded(-1, "", "")
            return
        capture(argv, self._rpm_loaded, env={"LC_ALL": "C"})

    def _rpm_loaded(self, status, out, err):
        e = self.e
        info = catalog.parse_pkg_info(out) if status == 0 else {}
        if not self.has_desc:
            self._set_desc(info.get("description") or e.summary)
        if e.flatpak_id:
            return  # Flathub details take precedence; RPM only supplied the description
        version = "-".join(x for x in (info.get("version"), info.get("release")) if x)
        self._add_info("Version", version)
        self._add_info("License", info.get("license", ""))
        size = (info.get("download size") or info.get("installed size")
                or info.get("size", ""))
        if size.isdigit():  # `rpm -qi` prints plain bytes
            size = GLib.format_size(int(size))
        self._add_info("Size", size)
        self._add_info("Repository", info.get("repository") or info.get("repo")
                       or info.get("from repo", ""))
        self._add_info("Website", info.get("url", ""), link=True)
        self._add_info("Source", "RPM · rpm-ostree")
        self._add_info("Package", e.rpm_pkg)
        self._notify()


def update_options(win, e):
    opts = []
    if e.flatpak_installed and e.flatpak_update:
        opts.append(("Flathub", lambda: win.act(e, "update", "flatpak")))
    if e.rpm_update:
        if e.rpm_state == "base":
            opts.append(("RPM · updated with the system (System tab)",
                         lambda: win.act(e, "update", "rpm")))
        else:
            opts.append(("RPM · rpm-ostree updates layered packages together with the system "
                         "(reboot required)", lambda: win.act(e, "update", "rpm")))
    return opts


def fill_state(win, e, tags, slot, installed_view=False, big=False):
    """Source tags + the one contextual action: Install / Update / Up to date."""
    clear_box(tags)
    clear_box(slot)
    rpm_on = bool(e.rpm_pkg) and win.rpm_enabled
    if installed_view:
        # Installed view: only show the source(s) the app is actually installed from.
        if e.flatpak_installed:
            tags.append(tag("Flathub", "tag-flathub"))
        if rpm_on and e.rpm_state in model.INSTALLED_RPM:
            tags.append(tag("System (Non-remove)" if e.rpm_state == "base"
                            else "System", "tag-rpm"))
    else:
        if e.flatpak_id:
            tags.append(tag("Flathub", "tag-flathub", e.flatpak_installed))
        if rpm_on:
            tags.append(tag("RPM", "tag-rpm", e.rpm_state in model.INSTALLED_RPM))
            if not e.rpm_gui and not e.discovered:
                tags.append(tag("CLI", "tag"))
    if e.rpm_state in ("pending-install", "pending-removal") or e.rpm_staged:
        tags.append(tag("Reboot required", "tag-reboot"))

    if model.installed(e):
        status = win.update_status(e)
        if status == "update":
            slot.append(make_action(update_options(win, e), "Update", accent=True, big=big))
        elif status == "current":
            # Left of the Flathub / RPM tags, not on the action side.
            tags.prepend(up_to_date_label(
                "Part of the system image; updated from the System tab"
                if e.rpm_state == "base" and not e.flatpak_installed else None))
        else:
            # Update checks need the network and may be slow: never block or nag the tile.
            if not win.checking_updates:
                slot.append(dim_label("Update status unknown"))
    else:
        inst = []
        if e.flatpak_id:
            inst.append(("Flathub", lambda: win.act(e, "install", "flatpak")))
        if rpm_on and e.rpm_state != "pending-removal":
            inst.append(("RPM (reboot required)", lambda: win.act(e, "install", "rpm")))
        if inst:
            slot.append(make_action(inst, "Install", accent=True, big=big))
        elif e.rpm_state == "pending-removal":
            slot.append(dim_label("Reboot to finish removal"))


class Card(Gtk.Box):
    """Store tile. Source tags on the left, a compact action on the right.
    Clicking the tile opens the app's own page."""

    def __init__(self, win, entry, installed_view=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)
        self.win, self.e, self.installed_view = win, entry, installed_view
        self.set_cursor_from_name("pointer")
        self.add_css_class("card")
        self.add_css_class("app-card")

        top = Gtk.Box(spacing=12)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True,
                       valign=Gtk.Align.CENTER)
        title = Gtk.Label(label=entry.name, xalign=0, ellipsize=Pango.EllipsizeMode.END,
                          max_width_chars=1, hexpand=True)
        title.add_css_class("app-title")
        summary = Gtk.Label(label=entry.summary or (entry.rpm_pkg or entry.flatpak_id or ""),
                            xalign=0, yalign=0, wrap=True, lines=2, max_width_chars=1,
                            ellipsize=Pango.EllipsizeMode.END)
        summary.add_css_class("dim-label")
        summary.add_css_class("caption")
        summary.add_css_class("tile-summary")
        text.append(title)
        text.append(summary)
        icon_well = Gtk.Box(halign=Gtk.Align.START, valign=Gtk.Align.CENTER,
                            homogeneous=True)
        icon_well.add_css_class("app-icon-well")
        icon_well.append(make_icon(win, entry, 52))
        top.append(icon_well)
        top.append(text)

        bottom = Gtk.Box(spacing=6)
        self.tags = Gtk.Box(spacing=6, hexpand=True, valign=Gtk.Align.CENTER)
        self.tags.set_overflow(Gtk.Overflow.HIDDEN)
        self.slot = Gtk.Box(valign=Gtk.Align.CENTER, halign=Gtk.Align.END)
        bottom.append(self.tags)
        bottom.append(self.slot)
        self.append(top)
        self.append(bottom)

        click = Gtk.GestureClick()
        click.connect("released", lambda _g, n, _x, _y: win.show_details(self.e) if n == 1 else None)
        self.add_controller(click)
        self.update()

    def update(self):
        fill_state(self.win, self.e, self.tags, self.slot, self.installed_view)


def make_carousel(paths, height=280):
    """Horizontally scrolling row of screenshots (None when no image could be loaded)."""
    row = Gtk.Box(spacing=12)
    count = 0
    for p in paths:
        try:
            tex = Gdk.Texture.new_from_filename(p)
        except GLib.Error:
            continue
        pic = Gtk.Picture.new_for_paintable(tex)
        pic.set_can_shrink(True)
        pic.set_size_request(int(height * tex.get_width() / max(1, tex.get_height())), height)
        pic.set_overflow(Gtk.Overflow.HIDDEN)
        pic.add_css_class("screenshot")
        row.append(pic)
        count += 1
    if not count:
        return None
    return Gtk.ScrolledWindow(vscrollbar_policy=Gtk.PolicyType.NEVER,
                              hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
                              propagate_natural_height=True, child=row)


class DetailsPage(Adw.NavigationPage):
    """App page in the style of an app-store product page: hero with pill buttons,
    a facts strip, screenshot preview, description and an information list."""

    def __init__(self, win, entry):
        super().__init__(title=entry.name, tag="details")
        self.win, self.e = win, entry

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=22, margin_top=18,
                      margin_bottom=28, margin_start=20, margin_end=20)

        # Hero: big rounded icon, name, subtitle, pill buttons.
        head = Gtk.Box(spacing=24)
        head.add_css_class("details-hero")
        well = Gtk.Box(halign=Gtk.Align.START, valign=Gtk.Align.START, homogeneous=True)
        well.add_css_class("details-icon-well")
        well.append(make_icon(win, entry, 96))
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True,
                       valign=Gtk.Align.CENTER)
        title = Gtk.Label(label=entry.name, xalign=0, wrap=True)
        title.add_css_class("details-title")
        subtitle = Gtk.Label(label=entry.summary or "", xalign=0, wrap=True)
        subtitle.add_css_class("dim-label")
        self.actions = Gtk.Box(spacing=8, margin_top=10)
        self.variants = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=8)
        for w in (title, subtitle, self.actions, self.variants):
            side.append(w)
        head.append(well)
        head.append(side)

        # Facts strip (filled once details are loaded). Created before Details,
        # which may report back synchronously.
        self.facts = Gtk.Box(spacing=12, hexpand=True)
        self.facts_scroll = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
            vscrollbar_policy=Gtk.PolicyType.NEVER,
            propagate_natural_height=True, visible=False, child=self.facts)
        self.facts_scroll.add_css_class("facts-strip")

        self.shots = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.shots.set_visible(False)
        self.body = Details(win, entry, on_loaded=self._facts_loaded)
        for w in (head, self.facts_scroll, self.shots, self.body):
            box.append(w)

        # EXTERNAL: the page content never sets the window's minimum width.
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL,
                                      propagate_natural_width=False,
                                      child=Adw.Clamp(maximum_size=900, child=box))
        toolbar = Adw.ToolbarView(content=scroller)
        toolbar.add_top_bar(Adw.HeaderBar())
        self.set_child(toolbar)
        self.update()
        self._load_shots()

    # ----- facts strip -----
    def _fact(self, title, value):
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True,
                      margin_start=8, margin_end=8)
        t = Gtk.Label(label=title.upper())
        t.add_css_class("fact-title")
        v = Gtk.Label(label=value, ellipsize=Pango.EllipsizeMode.END, max_width_chars=18,
                      tooltip_text=value)
        v.add_css_class("fact-value")
        col.append(t)
        col.append(v)
        return col

    def _facts_loaded(self, values):
        clear_box(self.facts)
        picks = []
        for key in ("Developer", "Version", "Size"):
            value = values.get(key)
            if value:
                picks.append((key, value.split(" · ")[0]))
        for i, (label, value) in enumerate(picks):
            if i:
                self.facts.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL,
                                                margin_top=4, margin_bottom=4))
            self.facts.append(self._fact(label, value))
        self.facts_scroll.set_visible(bool(picks))

    def _variant(self, src, lead=None):
        e = self.e
        if src == "flathub":
            installed = e.flatpak_installed
            chip = tag("Flathub", "tag-flathub", installed)
            sub = f"{e.flatpak_id} · " + ("Installed" if installed else "Not installed")
        else:
            state = e.rpm_state
            installed = state in model.INSTALLED_RPM
            chip = tag("RPM", "tag-rpm", installed)
            sub = f"{e.rpm_pkg} · " + RPM_STATE_TEXT.get(
                state, "Not installed · needs a reboot to apply")
        row = Gtk.Box(spacing=12)
        chip.set_valign(Gtk.Align.CENTER)
        lbl = Gtk.Label(label=sub, xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        lbl.add_css_class("dim-label")
        lbl.add_css_class("caption")
        if lead is not None:
            row.append(lead)
        row.append(chip)
        row.append(lbl)
        return row

    def update(self):
        clear_box(self.variants)
        clear_box(self.actions)
        e, win = self.e, self.win
        if not win.busy:
            self.body.refresh_state()
        installed = (model.installed(e) or e.flatpak_installed
                     or e.rpm_state in model.INSTALLED_RPM)
        status = win.update_status(e) if installed else None
        lead = None
        if status == "current":
            lead = up_to_date_label(
                "Part of the system image; updated from the System tab"
                if e.rpm_state == "base" and not e.flatpak_installed else None)
            lead.set_valign(Gtk.Align.CENTER)
        if e.flatpak_id:
            self.variants.append(self._variant("flathub", lead))
            lead = None
        if e.rpm_pkg and win.rpm_enabled:
            self.variants.append(self._variant("rpm", lead))
            lead = None
        if e.rpm_staged or e.rpm_state in ("pending-install", "pending-removal"):
            reboot = tag("Reboot required", "tag-reboot")
            reboot.set_halign(Gtk.Align.START)
            self.variants.append(reboot)

        if installed:
            open_btn = Gtk.Button(label="Open", valign=Gtk.Align.CENTER)
            open_btn.add_css_class("store-pill")
            open_btn.connect("clicked", lambda _b: launch_installed(self.win, self.e))
            self.actions.append(open_btn)

            if status == "update":
                opts = update_options(win, e)
                if opts:
                    self.actions.append(make_action(opts, "Update", big=True))
            remove_options = []
            if e.flatpak_installed:
                remove_options.append(("Uninstall from Flathub",
                                       lambda: win.act(e, "uninstall", "flatpak")))
            if e.rpm_state in ("layered", "pending-install") and win.rpm_enabled:
                remove_options.append(("Uninstall RPM (reboot required)",
                                       lambda: win.act(e, "uninstall", "rpm")))
            if remove_options:
                self.actions.append(make_action(remove_options, "Uninstall", big=True))

            if lead is not None:      # no source row to host it: keep it visible anyway
                self.actions.prepend(lead)
            elif status not in ("current", "update"):
                self.actions.append(dim_label(
                    "Checking…" if win.checking_updates else "Update status unknown"))
        else:
            install_options = []
            if e.flatpak_id:
                install_options.append(("Flathub", lambda: win.act(e, "install", "flatpak")))
            if e.rpm_pkg and win.rpm_enabled and e.rpm_state != "pending-removal":
                install_options.append(("RPM · reboot required",
                                        lambda: win.act(e, "install", "rpm")))
            if install_options:
                self.actions.append(make_action(install_options, "Install", big=True))

    # screenshots (AppStream; cached, refreshed only from the menu)
    def _load_shots(self):
        e, win = self.e, self.win
        sources = []
        if e.flatpak_id:
            remote = win.config["remote"]
            sources.append(("Flathub", f"flathub:{remote}:{e.flatpak_id}",
                            lambda: (catalog.flatpak_component(remote, e.flatpak_id) or {})
                            .get("screenshots", [])))
        if e.rpm_pkg and win.rpm_enabled:
            sources.append(("RPM", f"rpm:{e.rpm_pkg}", lambda: catalog.rpm_screenshots(e.rpm_pkg)))
        for label, key, finder in sources:
            catalog.in_thread(lambda key=key, finder=finder: screenshots.load(key, finder),
                              lambda paths, label=label: self._got_shots(label, paths, len(sources)))

    def _got_shots(self, label, paths, nsources):
        if isinstance(paths, Exception) or not paths:
            return
        carousel = make_carousel(paths, 320)
        if carousel is None:
            return
        if not self.shots.get_visible():
            head = Gtk.Label(label="Preview", xalign=0)
            head.add_css_class("title-3")
            self.shots.append(head)
            self.shots.set_visible(True)
        if nsources > 1:   # app exists as Flathub and RPM: show both
            cap = Gtk.Label(label=label, xalign=0)
            cap.add_css_class("dim-label")
            cap.add_css_class("caption")
            self.shots.append(cap)
        self.shots.append(carousel)


# ---------------------------------------------------------------- feed

class Feed(Gtk.Box):
    """Searchable tile feed. mode: all (unified) | flathub | rpm.

    Layout: a Gtk.Grid with equal-width columns. The number of columns (1..MAX_COLS) is
    derived from the viewport width and the *measured* minimum width of a tile, and is
    recomputed whenever the viewport width changes. The scroller uses the EXTERNAL
    horizontal policy, so the tiles can never push the window wider."""

    def __init__(self, win, mode="all"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.win, self.mode = win, mode
        self.term, self.installed_only = "", False
        self.results, self.shown, self.cards, self.items = [], 0, [], []
        self.extra = []              # live RPM search hits that are not in the index
        self._cols = 1
        self._disc_src = 0
        self._sec, self._mixed = None, False
        self.grouped = False         # store sections (Productivity, Gaming, ...) when not searching
        self.selected_group = None   # optional category selected from the navigation sidebar
        self.expanded = set()        # store sections the user opened with "Show all"
        self.counts = {}             # entries per store section (before the preview cut)

        hint = {"all": "Search apps", "flathub": "Search Flathub apps",
                "rpm": "Search RPM packages"}[mode]
        self.entry = Gtk.SearchEntry(placeholder_text=hint, hexpand=True)
        self.entry.connect("search-changed", self._on_search)
        self.entry.connect("stop-search", lambda e: e.set_text(""))

        self.chip_all = Gtk.ToggleButton(label="All", active=True)
        self.chip_inst = Gtk.ToggleButton(label="Installed")
        self.chip_inst.set_group(self.chip_all)
        chips = Gtk.Box(spacing=8)
        for c in (self.chip_all, self.chip_inst):
            c.add_css_class("chip")
            c.connect("toggled", self._on_chip)
            chips.append(c)

        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=12,
                       margin_bottom=6, margin_start=LIST_MARGIN, margin_end=LIST_MARGIN)
        head.add_css_class("store-toolbar")
        heading = Gtk.Label(label="Discover", xalign=0)
        self.heading = heading
        heading.add_css_class("store-heading")
        subtitle = Gtk.Label(label="Find your next favorite app.", xalign=0)
        subtitle.add_css_class("store-subheading")
        self.entry.add_css_class("store-search")
        chips.add_css_class("store-filters")
        head.append(heading)
        head.append(subtitle)
        head.append(self.entry)
        head.append(chips)
        self.append(head)

        self.grid = Gtk.Grid(column_homogeneous=True, column_spacing=GAP, row_spacing=GAP,
                             hexpand=True, valign=Gtk.Align.START, margin_top=6,
                             margin_bottom=LIST_MARGIN, margin_start=LIST_MARGIN,
                             margin_end=LIST_MARGIN)
        # Recommended banner (feed integration) sits above the grid on the unified tab.
        self.promo = None
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        if mode == "all":
            self.promo = Promo(win, win.promo_icon, win.open_feed_item)
            self.promo.set_visible(False)
            column.append(self.promo)
        column.append(self.grid)
        clamp = Adw.Clamp(maximum_size=MAX_CONTENT, tightening_threshold=MAX_CONTENT,
                          child=column)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL,
                                           propagate_natural_width=False, child=clamp)
        self.scroller.connect("edge-reached", self._on_edge)
        # Re-flow when the viewport width changes (window resize). Event driven: no
        # per-frame callback, so an idle window costs no CPU.
        self.scroller.get_hadjustment().connect("notify::page-size", self._on_width)
        self.connect("map", self._on_width)
        self.status = Adw.StatusPage()
        self.stack = Gtk.Stack(vexpand=True)
        self.stack.add_named(self.scroller, "feed")
        self.stack.add_named(self.status, "status")
        self.append(self.stack)
        self.show_loading()

    # --- states ---
    def show_loading(self):
        self.status.set_icon_name(None)
        self.status.set_title("Loading apps…")
        self.status.set_description("")
        self.status.set_child(Gtk.Spinner(spinning=True, width_request=32, height_request=32,
                                          halign=Gtk.Align.CENTER))
        self.stack.set_visible_child_name("status")

    def _show_empty(self, icon, title, desc=""):
        self.status.set_child(None)
        self.status.set_icon_name(icon)
        self.status.set_title(title)
        self.status.set_description(desc)
        self.stack.set_visible_child_name("status")

    # --- search ---
    def _on_search(self, entry):
        self.term = entry.get_text()
        self.refilter()
        self._schedule_discovery()

    def _schedule_discovery(self):
        """Read-only live RPM lookup, so packages missing from the cached index are found too.
        This only ever *lists* packages; installing needs an explicit Install click."""
        if self._disc_src:
            GLib.source_remove(self._disc_src)
            self._disc_src = 0
        term = self.term.strip()
        if (self.mode == "flathub" or self.installed_only or len(term) < 2
                or not self.win.rpm_enabled or not catalog.dnf_available()):
            return
        self._disc_src = GLib.timeout_add(400, self._discover, term)

    def _discover(self, term):
        self._disc_src = 0
        if term == self.term.strip():
            catalog.in_thread(lambda: catalog.search_rpm(term),
                              lambda rows: self._discovered(term, rows))
        return False

    def _discovered(self, term, rows):
        if term != self.term.strip() or isinstance(rows, Exception):
            return
        known = {e.rpm_pkg for e in self.win.entries if e.rpm_pkg}
        fresh = [AppEntry(name=n, summary=s, rpm_pkg=n, rpm_gui=False, discovered=True)
                 for n, s in rows if n not in known]
        self.extra = model.search(fresh, term)[:30]
        self.win.apply(self.extra)
        self.refilter()

    # --- filtering / paging ---
    def _on_chip(self, btn):
        if btn.get_active():
            self.installed_only = btn is self.chip_inst
            self.refilter()
            self._schedule_discovery()

    def _on_edge(self, _sw, pos):
        if pos == Gtk.PositionType.BOTTOM:
            self._render_more()

    def _in_mode(self, e):
        if self.mode == "flathub":
            return bool(e.flatpak_id)
        if self.mode == "rpm":
            return bool(e.rpm_pkg)
        return True

    def _update_promo(self):
        """Recommendations show only on the plain, unfiltered Apps view."""
        if self.promo is None:
            return
        show = (not self.term.strip() and not self.installed_only
                and self.selected_group is None)
        self.promo.set_visible(show)
        if show:
            self.promo.rebuild()

    def refilter(self, soft=False):
        """Rebuild the list. soft=True keeps the tiles (and scroll position) if nothing changed."""
        win = self.win
        if not win.catalog_ready:
            return
        self._update_promo()
        base = [e for e in win.entries if self._in_mode(e)]
        if self.term.strip():
            base += [e for e in self.extra if self._in_mode(e)]
        if self.installed_only:
            base = [e for e in base if model.installed(e)]
        self.grouped = not self.term.strip()
        results = model.by_section(model.search(base, self.term), self.grouped)
        if self.selected_group is not None:
            results = [e for e in results
                       if model.section(e) == 0 and e.group == self.selected_group]
            self.heading.set_label(model.GROUPS[self.selected_group])
        else:
            self.heading.set_label("Discover")
        # Keep the existing section/group order; within each group show real icons first.
        icon_status = {id(e): _has_real_icon(win, e) for e in results}
        results.sort(key=lambda e: (
            model.section(e),
            e.group if self.grouped and model.section(e) == 0 else 0,
            # Keep iconless apps last, then put the recognizable flagship apps first
            # among apps with usable icons so they appear in the initial preview.
            not icon_status.get(id(e), False),
            model.featured_rank(e) if self.grouped and model.section(e) == 0 else 1,
            (e.name or "").casefold()))
        if self.grouped:
            self.counts, shown, seen = {}, [], {}
            for e in results:
                key = model.feed_key(e, True)
                self.counts[key] = self.counts.get(key, 0) + 1
            for e in results:
                key = model.feed_key(e, True)
                seen[key] = seen.get(key, 0) + 1
                if key[0] or key in self.expanded or seen[key] <= PREVIEW:
                    shown.append(e)
            results = shown

        if soft and self.cards and [id(e) for e in results] == [id(e) for e in self.results]:
            for c in self.cards:
                c.update()
            return

        self.results = results
        clear_box(self.grid)
        self.items, self.cards, self.shown, self._sec = [], [], 0, None
        self._mixed = len({model.section(e) for e in results}) > 1
        if not results:
            if self.installed_only and not self.term:
                self._show_empty("view-grid-symbolic", "Nothing installed here yet")
            elif self.term:
                self._show_empty("edit-find-symbolic", "No apps found", "Try a different search term.")
            else:
                self._show_empty("view-grid-symbolic", "No apps available",
                                 "Use Menu › Refresh Package Data.")
            return
        self.stack.set_visible_child_name("feed")
        self.scroller.get_vadjustment().set_value(0)
        self._render_more()

    def _render_more(self):
        chunk = self.results[self.shown:self.shown + PAGE]
        for e in chunk:
            sec = model.feed_key(e, self.grouped)
            if sec != self._sec:
                if self._mixed or sec[0] or self.grouped:
                    self.items.append(("hdr", self._header(sec)))
                self._sec = sec
            card = Card(self.win, e, self.installed_only)
            self.items.append(("card", card))
            self.cards.append(card)
        self.shown += len(chunk)
        self._layout()                    # tiles must be in the window to be measured
        if self._update_cols():
            self._layout()

    def _header(self, key):
        """Section title; store sections with more than PREVIEW apps get a Show all / Show less."""
        sec, grp = key
        title = SECTION_TITLES[sec] if sec or not self.grouped else model.GROUPS[grp]
        hdr = Gtk.Box(spacing=8, margin_top=18, margin_bottom=4)
        hdr.add_css_class("store-section")
        label = Gtk.Label(label=title, xalign=0, hexpand=True)
        label.add_css_class("store-section-title")
        hdr.append(label)
        total = self.counts.get(key, 0)
        if self.grouped and not sec and total > PREVIEW:
            opened = key in self.expanded
            btn = Gtk.Button(label="Show less" if opened else f"Show all ({total})")
            btn.add_css_class("flat")
            btn.connect("clicked", lambda _b, k=key: self._toggle(k))
            hdr.append(btn)
        return hdr

    def _toggle(self, key):
        self.expanded ^= {key}
        adj = self.scroller.get_vadjustment()
        pos = adj.get_value()
        self.refilter()
        GLib.idle_add(lambda: adj.set_value(pos) or False)

    # --- responsive columns ---
    def _content_width(self):
        """Width the tiles can use: the scroller's own allocation, never a child's width."""
        w = self.scroller.get_width()
        if w <= 0:
            w = self.win.get_width()
        if w <= 0:
            w = self.win.get_default_size()[0]
        return min(w, MAX_CONTENT)

    def _tile_min(self):
        """Real minimum width of a tile (CSS padding, buttons and tags included)."""
        best = MIN_TILE
        for c in self.cards:
            best = max(best, c.measure(Gtk.Orientation.HORIZONTAL, -1)[0])
        return best

    def _update_cols(self):
        """1..MAX_COLS columns that really fit: a tile is never narrower than its own
        minimum, so rows cannot overflow. Returns True when the count changed."""
        available = max(MIN_TILE, self._content_width() - 2 * LIST_MARGIN)
        cols = max(1, min(MAX_COLS, (available + GAP) // (self._tile_min() + GAP)))
        changed = cols != self._cols
        self._cols = cols
        return changed

    def _on_width(self, *_args):
        """Viewport width changed (or the page became visible): re-flow the columns."""
        if self._update_cols() and self.items:
            self._layout()

    def _layout(self):
        """Place tiles in equal-width columns; section headers span the full row."""
        clear_box(self.grid)
        row = col = 0
        for kind, w in self.items:
            if kind == "hdr":
                if col:
                    row, col = row + 1, 0
                self.grid.attach(w, 0, row, self._cols, 1)
                row += 1
            else:
                self.grid.attach(w, col, row, 1, 1)
                col += 1
                if col == self._cols:
                    row, col = row + 1, 0

    def update_cards(self):
        """Refresh install/update state on visible tiles without losing scroll position."""
        self.win.apply(self.extra)
        self.refilter(soft=True)
        if self._update_cols() and self.items:   # an Update button etc. can widen tiles
            self._layout()


# ---------------------------------------------------------------- system tab

class SystemPage(Gtk.ScrolledWindow):
    """Operating system updates through rpm-ostree, separate from application updates."""

    def __init__(self, win):
        # EXTERNAL: this page never sets the window's minimum width.
        super().__init__(hscrollbar_policy=Gtk.PolicyType.EXTERNAL,
                         propagate_natural_width=False)
        self.win = win
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=10,
                      margin_bottom=16, margin_start=12, margin_end=12)
        self.set_child(Adw.Clamp(maximum_size=640, child=box))

        # Compact GNOME Settings-style header: distribution logo on the left,
        # OS identity on the right, followed by hardware details.
        release = self._os_release()
        os_name = release.get("PRETTY_NAME") or release.get("NAME", "Linux")
        os_name = re.sub(r"\s*\((?:Silverblue)\)", "", os_name, flags=re.IGNORECASE).strip()
        self._os_names = (os_name, release.get("PRETTY_NAME", ""))
        # Quick fallback now; the full deployment version is read asynchronously below.
        os_version = win.info.get("booted_version") or release.get("VERSION_ID") \
            or release.get("VERSION", "")

        identity = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20,
                           margin_top=2, margin_bottom=4)
        identity_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True,
                                valign=Gtk.Align.CENTER)
        name_label = Gtk.Label(label=os_name, xalign=0, wrap=True)
        name_label.add_css_class("title-1")
        self.version_label = Gtk.Label(xalign=0, wrap=True)
        self.version_label.add_css_class("dim-label")
        identity_text.append(name_label)
        identity_text.append(self.version_label)
        self._set_version(os_version)
        self.os_logo = self._make_os_logo(release)
        self.os_logo.set_pixel_size(112)
        self.os_logo.set_size_request(112, 112)
        self.os_logo.set_halign(Gtk.Align.START)
        self.os_logo.set_valign(Gtk.Align.CENTER)
        identity.append(self.os_logo)      # logo on the left
        identity.append(identity_text)     # OS name and version on the right
        box.append(identity)

        about_group = Adw.PreferencesGroup()
        for title, value in self._hardware_details():
            row_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3,
                              margin_top=8, margin_bottom=8, margin_start=12, margin_end=12)
            label = Gtk.Label(label=title, xalign=0)
            label.add_css_class("dim-label")
            label.add_css_class("caption")
            value_label = Gtk.Label(label=value, xalign=0, wrap=True, selectable=True)
            row_box.append(label)
            row_box.append(value_label)
            row = Adw.PreferencesRow()
            row.set_child(row_box)
            about_group.add(row)
        box.append(about_group)

        group = Adw.PreferencesGroup(title="System updates",
                                     description="Manage the system updates "
                                                 "system updates update system and system packages. Make sure to update to keep your system secure")
        self.row_state = Adw.ActionRow(title="This update", use_markup=False)
        self.spinner = Gtk.Spinner(valign=Gtk.Align.CENTER)
        self.btn_check = Gtk.Button(label="Check for Updates", valign=Gtk.Align.CENTER,
                                    tooltip_text="Check for a new deployment")
        self.btn_check.connect("clicked", lambda _b: win.refresh_updates())
        self.btn_update = Gtk.Button(label="Update", valign=Gtk.Align.CENTER)
        self.btn_update.add_css_class("suggested-action")
        self.btn_update.connect("clicked", lambda _b: win.update_system())
        for w in (self.spinner, self.btn_check, self.btn_update):
            self.row_state.add_suffix(w)
        group.add(self.row_state)
        self.row_size = Adw.ActionRow(title="OS update size", use_markup=False, visible=False)
        group.add(self.row_size)
        box.append(group)

        self.progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.bar = Gtk.ProgressBar(show_text=False)
        self.phase = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.phase.add_css_class("dim-label")
        self.phase.add_css_class("caption")
        self.progress_box.append(self.bar)
        self.progress_box.append(self.phase)
        box.append(self.progress_box)

        self.error = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.error.add_css_class("error")
        box.append(self.error)

        self.reboot_group = Adw.PreferencesGroup()
        self.row_reboot = Adw.ActionRow(title="Reboot required", use_markup=False)
        btn_reboot = Gtk.Button(label="Reboot", valign=Gtk.Align.CENTER)
        btn_reboot.add_css_class("destructive-action")
        btn_reboot.connect("clicked", lambda _b: win.reboot())
        self.row_reboot.add_suffix(btn_reboot)
        self.reboot_group.add(self.row_reboot)
        box.append(self.reboot_group)

        self._load_full_version()
        self.refresh()

    def _set_version(self, text):
        text = re.sub(r"\s*\([^)]*\)", "", text or "").strip()
        show = bool(text) and text not in self._os_names
        self.version_label.set_label(text if show else "")
        self.version_label.set_visible(show)

    def _load_full_version(self):
        """Full version of the booted deployment, read without blocking the UI."""
        def done(status, out, err):
            if status != 0:
                return
            try:
                deployments = json.loads(out).get("deployments", [])
            except (ValueError, AttributeError):
                return
            booted = next((d for d in deployments if d.get("booted")), None)
            if not booted:
                return
            version = booted.get("version")
            if not version:
                meta = booted.get("base-commit-meta")
                version = meta.get("version") if isinstance(meta, dict) else ""
            if version:
                self._set_version(str(version))

        capture(["rpm-ostree", "status", "--json"], done, env={"LC_ALL": "C"})

    @staticmethod
    def _os_release():
        """Parse os-release according to its shell-style value rules."""
        values = {}
        try:
            with open("/etc/os-release", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    try:
                        parsed = shlex.split(value, posix=True)
                        values[key] = parsed[0] if parsed else ""
                    except ValueError:
                        values[key] = value.strip().strip('"\'')
        except OSError:
            pass
        return values

    @staticmethod
    def _make_os_logo(release):
        """Use the distro logo from os-release ICON, falling back to the computer icon."""
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())

        # Prefer the ICON field from /etc/os-release.
        icon = release.get("ICON", "").strip()
        if icon:
            # Look only for SVG files in scalable icon directories.
            for base in (
                "/usr/share/icons/hicolor/scalable/apps",
                "/usr/share/icons/hicolor/scalable",
                "/usr/share/icons",
            ):
                path = os.path.join(base, icon if icon.endswith(".svg") else f"{icon}.svg")
                if os.path.isfile(path):
                    return Gtk.Image.new_from_file(path)

        # Fall back to the distro's icon theme entry.
        logo = release.get("LOGO", "").strip()
        if logo and theme.has_icon(logo):
            return Gtk.Image.new_from_icon_name(logo)

        return Gtk.Image.new_from_icon_name("computer-symbolic")
    
    @staticmethod
    def _hardware_details():
        details = []

        def read_first(*paths):
            for path in paths:
                try:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        value = f.read().strip()
                    if value and value.lower() not in {
                        "unknown", "none", "to be filled by o.e.m.",
                        "system product name", "default string", "not specified"
                    }:
                        return value
                except OSError:
                    continue
            return ""

        vendor = read_first("/sys/class/dmi/id/sys_vendor", "/sys/devices/virtual/dmi/id/sys_vendor")
        model_name = read_first("/sys/class/dmi/id/product_name",
                                "/sys/devices/virtual/dmi/id/product_name")
        if model_name:
            hw = (f"{vendor} {model_name}".strip()
                  if vendor and vendor.lower() not in model_name.lower() else model_name)
            details.append(("Hardware model", hw))
        elif vendor:
            details.append(("Manufacturer", vendor))

        # "model name" is meaningful on x86; ARM often reports it as Hardware or Processor.
        cpu = ""
        try:
            with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if ":" not in line:
                        continue
                    key, value = (part.strip() for part in line.split(":", 1))
                    if key.lower() in ("model name", "hardware") and value:
                        cpu = value
                        break
                    if key.lower() == "processor" and value and not value.isdigit() and not cpu:
                        cpu = value
        except OSError:
            pass
        if not cpu:
            cpu = platform.processor().strip()
        if cpu:
            details.append(("Processor", cpu))

        try:
            with open("/proc/meminfo", encoding="utf-8") as f:
                first = f.readline().split()
            if len(first) >= 2 and first[0] == "MemTotal:":
                details.append(("Memory", f"{int(first[1]) / 1024 / 1024:.1f} GiB"))
        except (OSError, ValueError):
            pass

        architecture = platform.machine().strip()
        if architecture:
            details.append(("Architecture", architecture))
        return details

    def on_line(self, line, fraction):
        """Real progress of the running rpm-ostree upgrade."""
        if fraction is None:
            self.bar.pulse()
        else:
            self.bar.set_show_text(True)
            self.bar.set_fraction(fraction)
        m = re.search(r"Will download: \d+ packages? \((.+)\)", line)
        if m:
            self.win.sys["size"] = f"{m.group(1)} to download"
            self.row_size.set_subtitle(self.win.sys["size"])
            self.row_size.set_visible(True)
        text = line.strip()
        if text:
            self.phase.set_label(text[:120])

    def refresh(self):
        w = self.win
        info, sysinfo = w.info, w.sys
        working = w.busy and w.op_kind == "system"
        checking = sysinfo["checking"]
        package_work = w.busy and w.op_kind == "package"
        pending_os = info.get("pending_os", info["pending"])

        # Show the real booted deployment checksum when the status parser provides it.
        deployment_id = info.get("booted_checksum") or info.get("booted_id")
        self.row_state.set_title(f"This update ({deployment_id})" if deployment_id else "This update")
        self.row_reboot.set_subtitle(
            f"Version {info['head_version']} is staged and will be used on the next boot"
            if info.get("head_version") else "A new deployment will be used on the next boot")
        self.reboot_group.set_visible(info["pending"])

        err = sysinfo["error"] or w.status_error
        if not w.rpm_enabled:
            state = "rpm-ostree is not available on this system"
        elif working:
            state = "Downloading and staging the update…"
        elif package_work:
            state = "Waiting for the package change to finish"
        elif checking:
            state = "Checking for updates…"
        elif pending_os:
            state = ("Update staged" if info.get("staged") else "Update ready") + " · restart to apply it"
        elif sysinfo["available"]:
            state = "Update available" + (f": {sysinfo['version']}" if sysinfo["version"] else "")
        elif info["pending"]:
            state = "Package changes staged · restart to apply them"
        elif sysinfo["available"] is False:
            state = "Your system is up to date"
        else:
            state = "Not checked yet"
        self.row_state.set_subtitle(state)

        self.spinner.set_spinning(working or checking)
        self.spinner.set_visible(working or checking)
        self.btn_check.set_sensitive(w.rpm_enabled and not w.busy and not checking)
        self.btn_update.set_visible(bool(sysinfo["available"]) and not pending_os)
        size = sysinfo.get("size")
        self.row_size.set_subtitle(size or ("Calculating…" if size is None else
                                            "Known once the download starts"))
        self.row_size.set_visible(bool(sysinfo["available"]))
        self.btn_update.set_sensitive(not w.busy and not checking)
        self.progress_box.set_visible(working)
        if not working:
            self.bar.set_fraction(0)
            self.bar.set_show_text(False)
            self.phase.set_label("")
        shown_err = err if (err and not working and not checking) else ""
        self.error.set_label(shown_err)
        self.error.set_visible(bool(shown_err))


# ---------------------------------------------------------------- window

class StoreWindow(Adw.ApplicationWindow):
    def __init__(self, app, config):
        width, height, small = initial_window_size()
        super().__init__(application=app, title="Software", default_width=width,
                         default_height=height)
        # Resizable with a small minimum (HiDPI laptops can have ~680x380 logical pixels).
        # Nothing inside may request more width than the window gives (see Feed).
        self.set_resizable(True)
        self.set_size_request(480, 360)
        if small:
            self.maximize()
        self.config = config
        # One-time reset: the split Flathub/RPM tabs and the command output are hidden by
        # default and only appear after the user enables them in Preferences.
        if not getattr(config, "data", {}).get("ui_defaults_v2"):
            config.set("separate_feeds", False)
            config.set("show_console", False)
            config.set("ui_defaults_v2", True)

        # state (defined before any widget that reads it)
        self.busy = False
        self.op_kind = None            # "app" | "system" while busy
        self.runner = None
        self._syncing = False
        self.entries = []
        self.catalog_ready = False
        self.rpm_enabled = rpmostree.available()
        self.info = {"pending": False, "staged": False, "head_version": "", "booted_version": "",
                     "head_req": set(), "booted_req": set()}
        self.fp_installed, self.rpm_names = set(), set()
        self.fp_updates = None         # None = not (successfully) checked
        self.rpm_upgrades = None
        self.sys = {"checking": False, "available": None, "version": "", "error": None,
                    "size": None}     # size: None = being calculated, "" = unknown
        self.checking_updates, self._recheck = False, False
        self.details = None
        self.status_error = None       # last `rpm-ostree status` failure

        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        for name, cb in (("preferences", self._open_prefs), ("about", self._show_about),
                         ("refresh", self._on_refresh)):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            self.add_action(act)

        self.console = Console()
        self.console_revealer = Gtk.Revealer(child=self.console,
                                             reveal_child=bool(config["show_console"]))
        self.banner = Adw.Banner(title="Reboot required to apply changes", button_label="Reboot")
        self.banner.connect("button-clicked", lambda _b: self.reboot())

        self.feed_all, self.feed_fp, self.feed_rpm = (Feed(self, "all"), Feed(self, "flathub"),
                                                      Feed(self, "rpm"))
        self.feeds = [self.feed_all, self.feed_fp, self.feed_rpm]
        self.system_page = SystemPage(self)
        self.stack = Adw.ViewStack(vexpand=True, hexpand=True)
        self.stack.set_hhomogeneous(False)      # a wide page must not widen the others
        self.stack.add_titled_with_icon(self.feed_all, "all", "Apps", "view-grid-symbolic")
        self.stack.add_titled_with_icon(self.feed_fp, "flathub", "Flathub", "package-x-generic-symbolic")
        self.stack.add_titled_with_icon(self.feed_rpm, "rpm", "RPM", "computer-symbolic")
        self.stack.add_titled_with_icon(self.system_page, "system", "System",
                                        "emblem-system-symbolic")

        # Header: retain the native Adwaita header bar. The sidebar toggle sits on the
        # left; the sidebar itself slides in over the content from the left edge.
        self.header = Adw.HeaderBar()
        self.sidebar_toggle = Gtk.ToggleButton()
        self.sidebar_toggle.set_child(Gtk.Image.new_from_icon_name("sidebar-show-symbolic"))
        self.sidebar_toggle.set_tooltip_text("Show or hide navigation")
        self.sidebar_toggle.add_css_class("flat")
        self.sidebar_toggle.connect("toggled", self._toggle_sidebar)
        self.header.pack_start(self.sidebar_toggle)
        self.switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        self.window_title = Adw.WindowTitle(title="Software", subtitle="")
        self.window_title.set_visible(True)
        # Navigation is handled by the slide-in sidebar, not duplicated in the header.
        self.switcher.set_visible(False)
        self.header.set_title_widget(self.window_title)
        self.header.pack_end(self._build_menu_button())
        self.spinner = Gtk.Spinner()
        self.header.pack_end(self.spinner)

        # Shared progress area for install, uninstall, update and refresh commands. It lives
        # under the header (not in it), so a running command can never widen the header.
        self.operation_status = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12,
                                        margin_start=LIST_MARGIN, margin_end=LIST_MARGIN,
                                        margin_top=6, margin_bottom=2)
        self.operation_label = Gtk.Label(label="", xalign=0, hexpand=True,
                                         ellipsize=Pango.EllipsizeMode.END)
        self.operation_label.add_css_class("dim-label")
        self.operation_label.add_css_class("caption")
        self.operation_progress = Gtk.ProgressBar(show_text=False, valign=Gtk.Align.CENTER)
        self.operation_progress.set_size_request(180, -1)
        self.operation_progress.set_pulse_step(0.12)
        self.operation_status.add_css_class("operation-status")
        self.operation_progress.add_css_class("operation-progress")
        self.operation_status.append(self.operation_label)
        self.operation_status.append(self.operation_progress)
        self.operation_status.set_visible(True)
        self.operation_status_revealer = Gtk.Revealer(
            child=self.operation_status,
            transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
            transition_duration=160,
            reveal_child=False,
        )
        self._op_pulse_id = 0
        self._op_progress_determinate = False

        # Native slide-in navigation on the LEFT. It is an overlay (collapsed split view),
        # so it never reserves layout space and can never leave a gap next to the feed.
        # It is closed by default; picking a destination or clicking outside closes it.
        self.sidebar = self._build_sidebar()
        self.sidebar_scroll = Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            vscrollbar_policy=Gtk.PolicyType.AUTOMATIC,
            child=self.sidebar,
        )
        main_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        main_col.append(self.banner)
        main_col.append(self.stack)
        main_col.append(self.console_revealer)

        self.split = Adw.OverlaySplitView(
            collapsed=True, show_sidebar=False,
            sidebar_position=Gtk.PackType.START,      # left side
            min_sidebar_width=210, max_sidebar_width=240,
            sidebar=self.sidebar_scroll, content=main_col,
        )
        # Keep the header toggle in sync (scrim click / Escape also close the sidebar).
        self.split.connect("notify::show-sidebar",
                           lambda s, _p: self.sidebar_toggle.set_active(s.get_show_sidebar()))
        # Select the default item only after the split view exists.
        self.sidebar_buttons["all"].set_active(True)
        self.sidebar_toggle.set_active(False)
        self.split.set_show_sidebar(False)

        toolbar = Adw.ToolbarView(content=self.split)
        toolbar.add_top_bar(self.header)
        self._setup_narrow_mode(toolbar)

        self.prefs_page = self._build_prefs_page()
        self.nav = Adw.NavigationView(vexpand=True, hexpand=True)
        self.nav.push(Adw.NavigationPage(child=toolbar, title="Software", tag="main"))
        self.nav.connect("popped", lambda _n, page: setattr(self, "details", None)
                         if page is self.details else None)
        # Keep operation feedback outside NavigationView so it remains visible while
        # a DetailsPage (or another pushed page) is on screen.
        window_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        # This is deliberately outside NavigationView: it remains visible above both
        # the store and pushed app-detail pages while an operation is running.
        window_content.append(self.operation_status_revealer)
        window_content.append(self.nav)
        self.toasts = Adw.ToastOverlay(child=window_content)
        self.set_content(self.toasts)

        self.apply_feed_mode()
        self.set_theme(config["theme"])
        self.load_catalog()
        self.refresh_updates()

    def _build_sidebar(self):
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sidebar.add_css_class("navigation-sidebar")
        discover = Gtk.Label(label="DISCOVER", xalign=0)
        discover.add_css_class("navigation-sidebar-title")
        sidebar.append(discover)
        self.sidebar_buttons = {}

        def add_item(name, title, icon, section):
            button = Gtk.ToggleButton()
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            image = Gtk.Image.new_from_icon_name(icon)
            image.set_pixel_size(18)
            label = Gtk.Label(label=str(title), xalign=0.0, hexpand=True)
            row.append(image)
            row.append(label)
            button.set_child(row)
            button.add_css_class("flat")
            button.set_halign(Gtk.Align.FILL)
            button.connect("toggled", self._sidebar_item_toggled, name)
            self.sidebar_buttons[name] = button
            sidebar.append(button)

        add_item("all", "All Apps", "view-grid-symbolic", "discover")
        categories = Gtk.Label(label="CATEGORIES", xalign=0)
        categories.add_css_class("navigation-sidebar-title")
        categories.set_margin_top(8)
        sidebar.append(categories)
        # GROUPS is a mapping of stable group indexes to display names.
        # Iterate over its items rather than its integer keys.
        group_items = (model.GROUPS.items() if isinstance(model.GROUPS, dict)
                       else enumerate(model.GROUPS))
        for index, title in group_items:
            add_item(f"group:{index}", title, "folder-symbolic", "categories")
        sources = Gtk.Label(label="SOURCES", xalign=0)
        sources.add_css_class("navigation-sidebar-title")
        sources.set_margin_top(8)
        sidebar.append(sources)
        add_item("flathub", "Flathub", "package-x-generic-symbolic", "sources")
        add_item("rpm", "RPM Packages", "computer-symbolic", "sources")
        separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        separator.set_margin_top(8)
        separator.set_margin_bottom(5)
        sidebar.append(separator)
        manage = Gtk.Label(label="MANAGE", xalign=0)
        manage.add_css_class("navigation-sidebar-title")
        sidebar.append(manage)
        add_item("system", "System", "emblem-system-symbolic", "manage")
        # The default selection is applied by StoreWindow after the split view is built.
        self.sidebar_buttons["flathub"].set_visible(bool(self.config["separate_feeds"]))
        self.sidebar_buttons["rpm"].set_visible(bool(self.config["separate_feeds"] and self.rpm_enabled))
        return sidebar

    def _toggle_sidebar(self, button):
        # Toggle signals can fire during widget construction; never dereference
        # the split view until StoreWindow has created it.
        split = getattr(self, "split", None)
        if split is not None:
            split.set_show_sidebar(button.get_active())

    def _sidebar_item_toggled(self, button, name):
        if not button.get_active():
            # Clicking the active item must not leave nothing selected.
            if not any(b.get_active() for b in self.sidebar_buttons.values()):
                button.set_active(True)
            return
        for key, other in self.sidebar_buttons.items():
            if key != name:
                other.set_active(False)
        if name.startswith("group:"):
            index = int(name.split(":", 1)[1])
            self.feed_all.selected_group = index
            self.feed_all.refilter()
            self.stack.set_visible_child(self.feed_all)
        else:
            if name in ("all", "flathub", "rpm"):
                self.feed_all.selected_group = None
                self.feed_all.heading.set_label("Discover")
                self.feed_all.refilter()
            target = {"all": self.feed_all, "flathub": self.feed_fp,
                      "rpm": self.feed_rpm, "system": self.system_page}.get(name)
            if target is not None:
                self.stack.set_visible_child(target)
        # Selecting a destination closes the sidebar.
        if hasattr(self, "split"):
            self.split.set_show_sidebar(False)

    def _setup_narrow_mode(self, toolbar):
        """The sidebar remains the sole section navigator at every window size."""
        return

    # ----- recommendations (feed.py items -> catalog entries) -----

    def find_entry(self, item):
        """Catalog entry for a feed item (matched by Flatpak id, AppStream id, RPM name or name)."""
        key = (item.get("id") or "").casefold()
        name = (item.get("name") or "").casefold()
        for e in self.entries:
            ids = {(e.flatpak_id or "").casefold(), (e.appstream_id or "").casefold(),
                   (e.rpm_pkg or "").casefold()}
            if key and key in ids:
                return e
        for e in self.entries:
            if name and (e.name or "").casefold() == name:
                return e
        return None

    def promo_icon(self, item, size):
        e = self.find_entry(item)
        if e is not None:
            return make_icon(self, e, size)
        img = Gtk.Image.new_from_icon_name(item.get("icon") or "application-x-executable")
        img.set_pixel_size(size)
        return img

    def open_feed_item(self, item):
        e = self.find_entry(item)
        if e is not None:
            self.show_details(e)

    # ----- app page -----

    def show_details(self, entry):
        page = self.nav.get_visible_page()
        if page is not None and page.get_tag() in ("details", "preferences"):
            return
        self.details = DetailsPage(self, entry)
        self.nav.push(self.details)

    # ----- feed modes -----

    def apply_feed_mode(self):
        sep = self.config["separate_feeds"]
        self.stack.get_page(self.feed_fp).set_visible(sep)
        self.stack.get_page(self.feed_rpm).set_visible(sep and self.rpm_enabled)
        if hasattr(self, "sidebar_buttons"):
            self.sidebar_buttons["flathub"].set_visible(sep)
            self.sidebar_buttons["rpm"].set_visible(sep and self.rpm_enabled)
        if not sep and self.stack.get_visible_child_name() in ("flathub", "rpm"):
            self.stack.set_visible_child(self.feed_all)
            if hasattr(self, "sidebar_buttons"):
                self.sidebar_buttons["all"].set_active(True)

    # ----- catalog / state -----

    def load_catalog(self, force=False):
        self.catalog_ready = False
        for f in self.feeds:
            f.show_loading()
        scope, remote, cli = self.config["scope"], self.config["remote"], self.config["show_cli"]
        starters = {"flatpak": lambda cb: flatpak.list_remote(scope, remote, cb),
                    "fpcats": lambda cb: catalog.in_thread(
                        lambda: catalog.load_flatpak_categories(remote), cb)}
        if self.rpm_enabled:
            starters["appstream"] = lambda cb: catalog.in_thread(catalog.load_appstream, cb)
            if catalog.dnf_available():
                starters["pkgs"] = lambda cb: catalog.in_thread(
                    lambda: catalog.load_dnf(cli, force), cb)
            elif cli:
                starters["pkgs"] = lambda cb: catalog.in_thread(catalog.load_primary, cb)
        gather(starters, self._catalog_loaded)

    def _catalog_loaded(self, r):
        ap, pk = r.get("appstream", []), r.get("pkgs", [])
        if isinstance(ap, Exception):
            ap = []
        if isinstance(pk, Exception):
            self.toast("RPM index failed: " + (str(pk)[:120] or "unknown error"))
            pk = []
        elif self.rpm_enabled and not ap and not pk:
            self.toast("No RPM packages found. Check that 'dnf repoquery' works, "
                       "then use Menu › Refresh Package Data.")
        fc = r.get("fpcats", {})
        self.entries = model.build(r.get("flatpak", []), ap, pk, self.config["show_cli"],
                                   self.rpm_enabled, {} if isinstance(fc, Exception) else fc)
        for f in self.feeds:
            f.extra = []
        self.catalog_ready = True
        self.refresh_state(rebuild=True)

    def apply(self, entries):
        """Stamp installed + update state from the real package managers onto entries."""
        model.apply_state(entries, self.fp_installed, self.rpm_names, self.info)
        model.apply_updates(entries, self.fp_updates, self.rpm_upgrades, self.info,
                            self.sys["available"])

    def update_status(self, e):
        return model.update_status(e, self.fp_updates is not None, self.rpm_upgrades is not None)

    def refresh_state(self, rebuild=False):
        """Installed state (local, fast)."""
        scope = self.config["scope"]
        starters = {"fp": lambda cb: flatpak.installed_ids(scope, cb)}
        if self.rpm_enabled:
            starters["status"] = lambda cb: rpmostree.status(lambda info, err: cb((info, err)))
            starters["names"] = rpmostree.installed_names
        gather(starters, lambda r: self._state_loaded(r, rebuild))

    def _state_loaded(self, r, rebuild):
        info, err = r.get("status") or (None, None)
        if info is not None:
            self.info = info
        self.status_error = err
        self.fp_installed = r.get("fp", set())
        self.rpm_names = r.get("names", set())
        if self.rpm_enabled and self.catalog_ready:
            rebuild = model.ensure_layered(self.entries,
                                           self.info["head_req"] | self.info["booted_req"]) or rebuild
        self.apply(self.entries)
        self.banner.set_revealed(self.info["pending"])
        self._redraw(rebuild)

    def _redraw(self, rebuild=False):
        for f in self.feeds:
            if rebuild:
                self.apply(f.extra)
                f.refilter()
            else:
                f.update_cards()
        self.system_page.refresh()
        if self.details:
            self.details.update()

    # ----- update availability (flatpak remotes, dnf repos, rpm-ostree) -----

    def refresh_updates(self, refresh_md=False):
        if self.checking_updates:
            self._recheck = True
            return
        self.checking_updates = True
        scope = self.config["scope"]
        starters = {"fp": lambda cb: flatpak.updates(scope, cb)}
        if self.rpm_enabled:
            if catalog.dnf_available():
                starters["rpm"] = lambda cb: catalog.in_thread(
                    lambda: catalog.dnf_upgrades(refresh_md), cb)
            # A check during our own rpm-ostree command would collide with its transaction.
            if not (self.busy and self.op_kind != "app"):
                starters["sys"] = lambda cb: rpmostree.check_update(lambda a, v, e: cb((a, v, e)))
                self.sys["checking"] = True
        self.system_page.refresh()
        for f in self.feeds:
            f.update_cards()
        gather(starters, self._updates_loaded)

    def _updates_loaded(self, r):
        self.fp_updates = r.get("fp")
        rpm = r.get("rpm")
        self.rpm_upgrades = None if (rpm is None or isinstance(rpm, Exception)) else set(rpm)
        if "sys" in r:
            available, version, err = r["sys"]
            self.sys["checking"] = False
            if available is not None or err:     # None without error: daemon was busy
                self.sys.update(available=available, version=version, error=err, size=None)
                if available:
                    rpmostree.update_size(self._got_update_size)
        self.checking_updates = False
        self.apply(self.entries)
        self._redraw()
        if self._recheck:
            self._recheck = False
            self.refresh_updates()

    def _got_update_size(self, text):
        self.sys["size"] = text
        self.system_page.refresh()

    # ----- install / update / uninstall (only ever from an explicit button) -----

    def act(self, e, op, fmt):
        if op == "uninstall":
            source = "Flathub" if fmt == "flatpak" else "RPM package"
            dialog = Adw.MessageDialog(
                transient_for=self,
                heading="Uninstall this application?",
                body=f"Do you want to uninstall {e.name} from {source}?",
                close_response="cancel",
            )
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("uninstall", "Uninstall")
            dialog.set_response_appearance("uninstall", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")
            dialog.connect(
                "response",
                lambda _d, response: self._perform_action(e, op, fmt)
                if response == "uninstall" else None,
            )
            dialog.present()
            return
        self._perform_action(e, op, fmt)

    def _perform_action(self, e, op, fmt):
        scope, remote = self.config["scope"], self.config["remote"]
        if fmt == "flatpak":
            if not flatpak.valid_term(e.flatpak_id or ""):
                self.toast("Invalid Flathub app id")
                return
            argv = {"install": lambda: flatpak.install_argv(e.flatpak_id, remote, scope),
                    "update": lambda: flatpak.update_argv(e.flatpak_id, scope),
                    "uninstall": lambda: flatpak.uninstall_argv(e.flatpak_id, scope)}[op]()
            self.run_command(argv)
            return
        if not rpmostree.valid_pkg(e.rpm_pkg):
            self.toast("Invalid package name")
            return
        if op == "update":
            if e.rpm_state == "base":  # base packages change with the system deployment
                self.stack.set_visible_child(self.system_page)
                self.toast("This package is part of the system image. Update it from the System tab.")
                return
            self.update_system()
            return
        argv = (rpmostree.install_argv(e.rpm_pkg) if op == "install"
                else rpmostree.uninstall_argv(e.rpm_pkg))
        self.run_command(argv, reboot=True, kind="package")

    def update_system(self):
        self.run_command(rpmostree.update_argv(), reboot=True, kind="system")

    # ----- command-line / launcher-action entry points -----

    def _feed_view(self, installed=False, term=""):
        self.nav.pop_to_tag("main")
        self.stack.set_visible_child(self.feed_all)
        feed = self.feed_all
        (feed.chip_inst if installed else feed.chip_all).set_active(True)
        feed.entry.set_text(term)
        feed.entry.grab_focus()
        return feed

    def run_cli(self, args):
        """Execute `cw-software <args>` inside the running window. Returns an error text or None.
        Explicit commands (system update, update all...) start right away: typing them is the
        confirmation. Package-manager polkit prompts still apply."""
        a = [x.lower() for x in args[:2]]
        rest = args[1:]
        if not args or a[0] in ("apps", "home", "store"):
            self._feed_view()
        elif a[0] == "search":
            self._feed_view(term=" ".join(rest))
        elif a[0] == "installed":
            self._feed_view(installed=True, term=" ".join(rest))
        elif a[0] in ("show", "open") and rest:
            term = " ".join(rest).strip().casefold()
            self._feed_view()
            hit = next((e for e in self.entries
                        if term in {(e.flatpak_id or "").casefold(), (e.appstream_id or "").casefold(),
                                    (e.rpm_pkg or "").casefold(), (e.name or "").casefold()}), None)
            if hit is None:
                self._feed_view(term=" ".join(rest))
                if not self.catalog_ready:      # still loading: the search will fill in
                    return None
                return f"no app named '{' '.join(rest)}' - showing search results"
            self.show_details(hit)
        elif a[0] in ("updates", "check"):
            self._feed_view(installed=True)
            self.refresh_updates()
        elif a[0] == "update" and (len(a) < 2 or a[1] == "all"):      # update [all]
            self._feed_view(installed=True)
            self.update_all()
        elif a[0] == "update" and a[1] in ("apps", "flatpak"):
            self._feed_view(installed=True)
            self.run_command(flatpak.update_all_argv(self.config["scope"]))
        elif a[0] == "update" and a[1] == "system":
            self.run_cli(["system", "update"])
        elif a[0] == "system":
            self.nav.pop_to_tag("main")
            self.stack.set_visible_child(self.system_page)
            sub = a[1] if len(a) > 1 else ""
            if sub in ("update", "upgrade"):
                if not self.rpm_enabled:
                    return "rpm-ostree is not available on this system"
                self.update_system()
            elif sub == "check":
                self.refresh_updates()
            elif sub == "reboot":
                self.reboot()
            elif sub:
                return f"unknown system command '{sub}' (try: update, check, reboot)"
        elif a[0] == "refresh":
            self._on_refresh()
        elif a[0] in ("preferences", "prefs", "settings"):
            self._open_prefs()
        elif a[0] == "about":
            self._show_about()
        else:
            return f"unknown command '{args[0]}'"
        return None

    def update_all(self):
        """Flatpak apps first, then the system (rpm-ostree)."""
        flat = flatpak.available()
        if flat and self.rpm_enabled:
            self.run_command(flatpak.update_all_argv(self.config["scope"]), after=self.update_system)
        elif flat:
            self.run_command(flatpak.update_all_argv(self.config["scope"]))
        elif self.rpm_enabled:
            self.update_system()

    def _pulse_operation_progress(self):
        if not self.busy or self._op_progress_determinate:
            self._op_pulse_id = 0
            return GLib.SOURCE_REMOVE
        self.operation_progress.pulse()
        return GLib.SOURCE_CONTINUE

    def _set_operation_indeterminate(self, reset=True):
        """Show motion, not a misleading 0%, while a package manager has no useful %."""
        self._op_progress_determinate = False
        self.operation_progress.set_show_text(False)
        if reset:
            self.operation_progress.set_fraction(0)
        if self.busy and not self._op_pulse_id:
            self.operation_progress.pulse()
            self._op_pulse_id = GLib.timeout_add(100, self._pulse_operation_progress)

    def set_busy(self, busy, kind=None):
        self.busy = busy
        self.op_kind = kind if busy else None
        self.spinner.set_spinning(busy)
        self.system_page.refresh()
        self.operation_status_revealer.set_reveal_child(busy)
        if not busy:
            if self._op_pulse_id:
                GLib.source_remove(self._op_pulse_id)
                self._op_pulse_id = 0
            self._op_progress_determinate = False
            self.operation_progress.set_fraction(0)
            self.operation_progress.set_show_text(False)
            self.operation_label.set_label("")

    def _show_fraction(self, fraction):
        if fraction is None:
            return
        if fraction <= 0:
            self._set_operation_indeterminate(reset=True)
            return
        self._op_progress_determinate = True
        if self._op_pulse_id:
            GLib.source_remove(self._op_pulse_id)
            self._op_pulse_id = 0
        self.operation_progress.set_show_text(True)
        self.operation_progress.set_fraction(fraction)
        self.operation_progress.set_text(f"{int(fraction * 100)}%")

    def run_command(self, argv, reboot=False, after=None, kind="app"):
        if self.busy:
            self.toast("Another operation is still running")
            return
        command = " ".join(argv)
        words = argv[1:2]
        verb = {"install": "Installing", "uninstall": "Uninstalling", "update": "Updating",
                "upgrade": "Updating", "refresh-md": "Refreshing package data"}.get(
                    words[0] if words else "", "Working")
        ostree = argv[0] == "rpm-ostree"
        real_argv = (rpmostree.pty_argv(argv) if ostree
                     else flatpak.progress_argv(argv, self.config["remote"]))
        self.set_busy(True, kind)
        self.operation_label.set_label(f"{verb}…")
        if self._op_pulse_id:
            GLib.source_remove(self._op_pulse_id)
            self._op_pulse_id = 0
        self._set_operation_indeterminate(reset=True)
        self.console.clear()
        self.console.append("$ " + command)
        state = {"error": "", "busy": False, "last": "", "waited": 0, "retries": 0}

        def on_line(line):
            text = line.strip()
            if not text or text == state["last"]:
                return
            state["last"] = text
            self.console.append(text)
            if rpmostree.BUSY_TEXT in text:
                state["busy"] = True
            if text.casefold().startswith("error:"):
                state["error"] = text[6:].strip()
            fraction = progress.fraction(text)
            # A new phase without a figure must not keep the previous percentage on screen.
            if fraction is None and progress.new_phase(text):
                self._set_operation_indeterminate(reset=True)
            self._show_fraction(fraction)
            self.operation_label.set_label(f"{verb}…  {text[:140]}")
            if kind == "system":
                self.system_page.on_line(text, fraction)

        def done(status):
            self.console.append(f"[exit {status}]")
            # Someone else grabbed the daemon between our idle check and the start: wait again.
            if status != 0 and ostree and state["busy"] and state["retries"] < 5:
                state["retries"] += 1
                state["busy"], state["error"] = False, ""
                GLib.timeout_add_seconds(3, lambda: start() and False)
                return
            finish(status)

        def finish(status):
            self.set_busy(False)
            if status != 0:
                why = state["error"] or f"exit {status}"
                self.toast(f"{verb} failed: {why[:160]}")
                if kind == "system":
                    self.sys["error"] = f"The update failed: {why}"
            else:
                self.toast("Done. Reboot required to apply changes." if reboot else "Done")
                if kind == "system":
                    self.sys["error"] = None
            if after and status == 0:
                after()
            else:
                self.refresh_state()
                self.refresh_updates()

        def launch():
            state["last"] = ""
            self.runner = Runner(on_line, done)  # keep a reference
            self.runner.run(real_argv)

        def start():
            if not ostree:
                launch()
                return
            rpmostree.active_transaction(when_checked)

        def when_checked(title):
            if title is None:
                launch()
                return
            if state["waited"] >= 600:
                state["error"] = f"rpm-ostree stayed busy ({title}). Try again later."
                finish(-1)
                return
            state["waited"] += 3
            self.operation_label.set_label(f"Waiting for rpm-ostree to finish: {title}…")
            GLib.timeout_add_seconds(3, lambda: start() and False)

        start()

    def _on_refresh(self, *_):
        """Manual refresh: re-download AppStream (Flathub) and repo metadata (rpm-ostree),
        forget cached screenshots, rebuild the catalog and re-check updates."""
        def finish():
            screenshots.clear()
            self.load_catalog(force=True)
            self.refresh_updates(True)

        def rpm_step():
            if self.rpm_enabled:
                self.run_command(rpmostree.refresh_md_argv(), kind="metadata", after=finish)
            else:
                finish()

        if flatpak.available():
            self.run_command(flatpak.refresh_appstream_argv(self.config["scope"]), after=rpm_step)
        else:
            rpm_step()

    # ----- menu -----

    def _build_theme_box(self):
        box = Gtk.Box(spacing=18, halign=Gtk.Align.CENTER, margin_top=6, margin_bottom=6)
        self.theme_btns, first = {}, None
        for key, icon, tip in (("system", "video-display-symbolic", "Follow system style"),
                               ("light", "weather-clear-symbolic", "Light style"),
                               ("dark", "weather-clear-night-symbolic", "Dark style")):
            b = Gtk.ToggleButton(icon_name=icon, tooltip_text=tip)
            b.add_css_class("circular")
            if first is None:
                first = b
            else:
                b.set_group(first)
            b.connect("toggled", self._on_theme_toggled, key)
            self.theme_btns[key] = b
            box.append(b)
        return box

    def _build_menu_button(self):
        menu = Gio.Menu()
        theme_item = Gio.MenuItem.new(None, None)
        theme_item.set_attribute_value("custom", GLib.Variant.new_string("theme"))
        s1 = Gio.Menu()
        s1.append_item(theme_item)
        s2 = Gio.Menu()
        s2.append("New Window", "app.new-window")
        s2.append("Refresh Package Data", "win.refresh")
        s3 = Gio.Menu()
        s3.append("Preferences", "win.preferences")
        s3.append("About Software", "win.about")
        for s in (s1, s2, s3):
            menu.append_section(None, s)
        pop = Gtk.PopoverMenu.new_from_model(menu)
        pop.add_child(self._build_theme_box(), "theme")
        return Gtk.MenuButton(icon_name="open-menu-symbolic", popover=pop, primary=True,
                              tooltip_text="Main Menu")

    # ----- preferences -----

    def _build_prefs_page(self):
        cfg = self.config
        page = Adw.PreferencesPage()

        g_look = Adw.PreferencesGroup(title="Appearance")
        self.theme_row = Adw.ComboRow(title="Color scheme",
                                      model=Gtk.StringList.new(["Follow system", "Light", "Dark"]))
        self.theme_row.connect("notify::selected", self._on_theme_row)
        g_look.add(self.theme_row)

        g_feed = Adw.PreferencesGroup(title="Feed")
        sep = Adw.SwitchRow(title="Separate feeds",
                            subtitle="Add Flathub and RPM tabs next to the unified feed")
        sep.set_active(bool(cfg["separate_feeds"]))
        sep.connect("notify::active", self._on_separate)
        g_feed.add(sep)

        g_rpm = Adw.PreferencesGroup(title="RPM")
        cli = Adw.SwitchRow(title="Show command-line tools",
                            subtitle="List RPM packages without a desktop entry in their own section")
        cli.set_active(bool(cfg["show_cli"]))
        cli.connect("notify::active", self._on_cli)
        if not self.rpm_enabled:
            g_rpm.set_sensitive(False)
        g_rpm.add(cli)

        g_gen = Adw.PreferencesGroup(title="General")
        console_row = Adw.SwitchRow(title="Show command output",
                                    subtitle="Live output of install and update commands")
        console_row.set_active(bool(cfg["show_console"]))
        console_row.connect("notify::active", self._on_console)
        g_gen.add(console_row)

        for g in (g_look, g_feed, g_rpm, g_gen):
            page.add(g)
        nav_page = Adw.NavigationPage(title="Preferences", tag="preferences")
        tv = Adw.ToolbarView(content=page)
        tv.add_top_bar(Adw.HeaderBar())
        nav_page.set_child(tv)
        return nav_page

    def _open_prefs(self, *_):
        if self.nav.get_visible_page() is not self.prefs_page:
            self.nav.push(self.prefs_page)

    def _on_separate(self, row, _p):
        self.config.set("separate_feeds", row.get_active())
        self.apply_feed_mode()

    def _on_cli(self, row, _p):
        self.config.set("show_cli", row.get_active())
        self.load_catalog()

    def _on_console(self, row, _p):
        self.config.set("show_console", row.get_active())
        self.console_revealer.set_reveal_child(row.get_active())

    # ----- theme -----

    def _on_theme_toggled(self, btn, key):
        if btn.get_active() and not self._syncing:
            self.set_theme(key)

    def _on_theme_row(self, row, _p):
        if not self._syncing:
            self.set_theme(THEMES[row.get_selected()])

    def set_theme(self, key):
        if key not in SCHEMES:
            key = "system"
        self._syncing = True
        self.config.set("theme", key)
        Adw.StyleManager.get_default().set_color_scheme(SCHEMES[key])
        self.theme_btns[key].set_active(True)
        self.theme_row.set_selected(THEMES.index(key))
        self._syncing = False

    # ----- about / reboot / toast -----
    def _show_about(self, *_):
        kwargs = dict(
            application_name="Software",
            application_icon=APP_ID,
            developer_name="Carbonwarp",
            version=VERSION,
            # copyright="© 2026 Carbonwarp",
            comments=(
                "Software store for Carbonwarp, "
                "providing easy access to RPM packages, Flathub applications, "
                "and system updates.\n\n"
                "For more information, visit <a href=\"https://carbonwarp.com\">carbonwarp.com</a>."
                "\nBrowse the source code on "
                "<a href=\"https://github.com/carbonwarp/software\">Github</a>."
            ),
            website="https://carbonwarp.com",
            support_url="https://github.com/carbonwarp/software/issues",
            issue_url="https://github.com/carbonwarp/software/issues",
        )
        if hasattr(Adw, "AboutDialog"):
            Adw.AboutDialog(**kwargs).present(self)
        else:
            Adw.AboutWindow(transient_for=self, **kwargs).present()

    def reboot(self):
        try:
            Gio.Subprocess.new(["systemctl", "reboot"], Gio.SubprocessFlags.NONE)
        except GLib.Error as e:
            self.toast(e.message)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast.new(text))


CLI_HELP = f"""Software {VERSION} - Flathub + RPM app store for rpm-ostree systems

Usage: cw-software [COMMAND]

  (none) | apps            open the store
  search TERM              open the store with a search
  installed [TERM]         show installed apps
  show APP                 open an app's page (name, Flatpak ID or RPM package)
  updates | check          check for app + system updates
  update [all]             update Flatpak apps, then the system
  update apps              update Flatpak apps only
  update system            same as: system update
  system                   open the System tab
  system update            start the rpm-ostree update now
  system check             check for a new system deployment
  system reboot            reboot
  refresh                  re-download package data
  preferences | about
  --version | --help
"""


class StoreApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.config = Config()

    def do_startup(self):
        Adw.Application.do_startup(self)
        GLib.set_application_name("Software")
        quit_act = Gio.SimpleAction.new("quit", None)
        quit_act.connect("activate", lambda *_: self.quit())
        self.add_action(quit_act)
        self.set_accels_for_action("app.quit", ["<primary>q"])
        self.set_accels_for_action("app.new-window", ["<primary>n"])
        new_window = Gio.SimpleAction.new("new-window", None)
        new_window.connect("activate", self._new_window)
        self.add_action(new_window)
        self.set_accels_for_action("win.preferences", ["<primary>comma"])

    def _new_window(self, *_args):
        """Create and present an independent store window."""
        window = StoreWindow(self, self.config)
        window.present()

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        if args and args[0] in ("-h", "--help", "help"):
            cmdline.print_literal(CLI_HELP)
            return 0
        if args and args[0] in ("-v", "--version", "version"):
            cmdline.print_literal(f"Software {VERSION}\n")
            return 0
        win = self.props.active_window or StoreWindow(self, self.config)
        win.present()
        err = win.run_cli(args) if args else None
        if err:
            win.toast(err)
            cmdline.printerr_literal(f"cw-software: {err}\n")
            return 2 if err.startswith("unknown") else 0
        return 0
