"""URL/name/time helpers. GLib (used only for GLib.Uri) is imported lazily."""
import re
import time


def _glib():
    from gi.repository import GLib

    from . import _gi  # noqa: F401
    return GLib

# ---------------------------------------------------------------- helpers
def host_of(url):
    GLib = _glib()
    try:
        return GLib.Uri.parse(url, GLib.UriFlags.NONE).get_host() or ""
    except GLib.Error:
        return ""

def norm_host(url):
    return host_of(url or "").lower()

def profile_name(pid):
    """Filesystem-safe directory name for an app id."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(pid)).lstrip(".") or "app"

def same_site(a_url, b_url):
    a, b = host_of(a_url), host_of(b_url)
    return bool(a and b and (a == b or b.endswith("." + a) or a.endswith("." + b)))

def normalize_url(text):
    GLib = _glib()
    text = text.strip()
    if not text:
        return None
    if "://" not in text:
        text = "https://" + text
    try:
        uri = GLib.Uri.parse(text, GLib.UriFlags.NONE)
    except GLib.Error:
        return None
    if uri.get_scheme() not in ("http", "https") or not uri.get_host():
        return None
    return text

def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "app"

def fmt_time(ts):
    return time.strftime("%c", time.localtime(ts))
