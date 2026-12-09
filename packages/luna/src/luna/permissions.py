"""Per-site mic/camera decisions and request inspection."""
import json
import os

from gi.repository import WebKit

from . import _gi  # noqa: F401
from .constants import MEDIA_KINDS
from .fsutil import atomic_write_json, onboarding_done


# ---------------------------------------------------------------- permissions
class PermissionStore:
    """Per-site microphone/camera decisions, kept on this device only.

    File: ~/.config/carbonwarp-luna/permissions.json (mode 0600, atomic writes).
    Nothing secret is stored (just site -> allow/block), so no keyring is needed.

      mode   "allow_all": sites with no saved choice are allowed
             "ask":       sites with no saved choice trigger a prompt
      sites  {"host": {"microphone": "allow"|"block", "camera": ...}}
    A saved per-site choice always beats the mode.

    Upgrade path: if the file doesn't exist yet and onboarding was already
    completed, the user is on an older build that allowed everything, so the
    mode starts as "allow_all" until they change it. Brand-new users start on "ask".
    """

    def __init__(self, path):
        self.path = path
        self.mode = "ask"
        self.sites = {}
        self.load()

    def load(self):
        try:
            with open(self.path) as f:
                data = json.load(f)
        except FileNotFoundError:
            self.mode = "allow_all" if onboarding_done() else "ask"
            return
        except (OSError, ValueError):
            return  # unreadable/corrupt: fail closed ("ask", nothing granted)
        if not isinstance(data, dict):
            return
        if data.get("mode") in ("allow_all", "ask"):
            self.mode = data["mode"]
        sites = data.get("sites")
        if isinstance(sites, dict):
            for host, entry in sites.items():
                if not (isinstance(host, str) and isinstance(entry, dict)):
                    continue
                clean = {k: v for k, v in entry.items()
                         if k in MEDIA_KINDS and v in ("allow", "block")}
                if clean:
                    self.sites[host] = clean

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
            atomic_write_json(self.path, {"version": 1, "mode": self.mode, "sites": self.sites},
                              mode=0o600, indent=2)
        except OSError:
            pass

    def decision(self, host, kind):
        return self.sites.get(host, {}).get(kind)

    def effective(self, host, kind):
        """'allow', 'block' or 'ask' for this site and device kind."""
        d = self.decision(host, kind)
        if d:
            return d
        return "allow" if self.mode == "allow_all" else "ask"

    def set_decision(self, host, kind, value):
        """value: 'allow', 'block', or None to fall back to the default mode."""
        entry = self.sites.setdefault(host, {})
        if value in ("allow", "block"):
            entry[kind] = value
        else:
            entry.pop(kind, None)
        if not entry:
            self.sites.pop(host, None)
        self.save()

    def set_mode(self, mode):
        self.mode = "allow_all" if mode == "allow_all" else "ask"
        self.save()

    def reset_all(self, mode):
        """Forget every per-site choice and set the default for all sites."""
        self.sites = {}
        self.set_mode(mode)

def media_request_kinds(req):
    """Return (device kinds the page wants, whether it wants screen capture)."""
    def flag(prop, func):
        try:
            return bool(getattr(req.props, prop))
        except Exception:
            pass
        try:
            return bool(getattr(WebKit, func)(req))
        except Exception:
            return None

    display = bool(flag("is_for_display_device", "user_media_permission_is_for_display_device"))
    audio = flag("is_for_audio_device", "user_media_permission_is_for_audio_device")
    video = flag("is_for_video_device", "user_media_permission_is_for_video_device")
    if audio is None and video is None and not display:
        audio = video = True  # can't tell what it wants: treat as both
    kinds = [k for k, on in (("microphone", audio), ("camera", video)) if on]
    return kinds, display
