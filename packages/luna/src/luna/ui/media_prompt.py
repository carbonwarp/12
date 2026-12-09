"""Mic/camera/screen permission requests for a Window."""
from gi.repository import Adw, GLib, WebKit

from .. import _gi  # noqa: F401
from ..constants import MEDIA_KINDS, MEDIA_LABELS
from ..permissions import media_request_kinds
from ..util import norm_host


def on_permission(win, view, req):
    host = norm_host(view.get_uri())
    if isinstance(req, WebKit.UserMediaPermissionRequest):
        handle_media_request(win, req, host)
        return True
    info = getattr(WebKit, "DeviceInfoPermissionRequest", None)  # device names for pickers
    if info is not None and isinstance(req, info):
        ok = bool(host) and any(win.app.perms.effective(host, k) == "allow"
                                for k in MEDIA_KINDS)
        req.allow() if ok else req.deny()
        return True
    return False

def handle_media_request(win, req, host):
    perms = win.app.perms
    kinds, display = media_request_kinds(req)
    if not host or not (kinds or display):
        req.deny()
        return
    if display:  # screen sharing: always asked, never remembered
        prompt_media(win, req, host, [], True)
        return
    states = {k: perms.effective(host, k) for k in kinds}
    if "block" in states.values():
        req.deny()
        return
    ask = [k for k, s in states.items() if s == "ask"]
    if ask:
        prompt_media(win, req, host, ask, False)
    else:
        req.allow()

def prompt_media(win, req, host, ask, display):
    key = (host, tuple(ask), display)
    if key in win.pending_media:  # same site asking again: one dialog answers all
        win.pending_media[key].append(req)
        return
    win.pending_media[key] = [req]
    if display:
        d = Adw.AlertDialog(heading=f"Share your screen with {host}?",
                            body="This applies only this time.")
        d.add_response("deny", "Deny")
    else:
        what = " and ".join(MEDIA_LABELS[k] for k in ask)
        d = Adw.AlertDialog(heading=f"Allow {host} to use your {what}?",
                            body="Your choice is remembered for this site. You can change "
                                 "it any time in Preferences.")
        d.add_response("deny", "Not Now")
        d.add_response("block", "Block")
    d.add_response("allow", "Allow")
    d.set_response_appearance("allow", Adw.ResponseAppearance.SUGGESTED)
    d.set_default_response("allow")
    d.set_close_response("deny")

    def done(dlg, res):
        try:
            choice = dlg.choose_finish(res)
        except GLib.Error:
            choice = "deny"
        reqs = win.pending_media.pop(key, [])
        if not display and choice in ("allow", "block"):
            for k in ask:
                win.app.perms.set_decision(host, k, choice)
            if win.app.prefs:
                win.app.prefs.refresh_perms()
        for r in reqs:
            try:
                r.allow() if choice == "allow" else r.deny()
            except Exception:
                pass  # the page went away while the dialog was open
    d.choose(win, None, done)
