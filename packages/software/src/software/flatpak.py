"""Flatpak CLI wrappers. Never needs a reboot."""
import os
import platform
import re
import shutil
import sys

from .runner import capture


def available():
    return shutil.which("flatpak") is not None


def refresh_appstream_argv(scope):
    """Re-download the remote's AppStream data (names, descriptions, screenshot URLs)."""
    return ["flatpak", "update", *_scope(scope), "--appstream", "-y", "--noninteractive"]


def valid_term(term):
    return bool(term) and not term.startswith("-")


def _scope(scope):
    return ["--user"] if scope == "user" else ["--system"]


def _parse(out):
    apps, seen = [], set()
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        app_id = parts[0].strip()
        if "." not in app_id or " " in app_id or app_id in seen:
            continue  # header, junk or duplicate branch
        seen.add(app_id)
        desc = parts[2].strip() if len(parts) > 2 else ""
        apps.append((app_id, parts[1].strip(), desc))
    return apps


def list_remote(scope, remote, callback):
    """All apps of a remote (local cache). callback([(app_id, name, description)])."""
    argv = ["flatpak", "remote-ls", *_scope(scope), "--app", "--cached",
            "--columns=application,name,description", remote]
    capture(argv, lambda st, out, err: callback(_parse(out)))


def installed_ids(scope, callback):
    """callback(set_of_app_ids)"""
    def done(status, out, err):
        callback({l.strip() for l in out.splitlines() if "." in l and " " not in l.strip()})
    capture(["flatpak", "list", "--app", *_scope(scope), "--columns=application"], done)


def _has_libflatpak():
    try:
        import gi
        gi.require_version("Flatpak", "1.0")
        from gi.repository import Flatpak  # noqa: F401
        return True
    except (ImportError, ValueError):
        return False


def progress_argv(argv, remote="flathub"):
    """Swap a system install/update command for the libflatpak helper, which reports real
    percentages (`--noninteractive` prints none). Returns argv unchanged when not possible."""
    if argv[:1] != ["flatpak"] or len(argv) < 3 or argv[1] not in ("install", "update"):
        return argv
    if "--system" not in argv or "--appstream" in argv or not _has_libflatpak():
        return argv
    helper = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fp_progress.py")
    names = [a for a in argv[2:] if not a.startswith("-")]
    if argv[1] == "install":
        return [sys.executable, helper, "install", *names]          # remote, app id
    return [sys.executable, helper, "update", *names]               # [app id]


def install_argv(app_id, remote, scope):
    return ["flatpak", "install", *_scope(scope), "-y", "--noninteractive", remote, app_id]


def update_argv(app_id, scope):
    return ["flatpak", "update", *_scope(scope), "-y", "--noninteractive", app_id]


def update_all_argv(scope):
    return ["flatpak", "update", *_scope(scope), "-y", "--noninteractive"]


def updates(scope, callback):
    """Apps with a pending update, straight from the remotes (network).
    callback(set_of_app_ids) or callback(None) when the check failed."""
    def done(status, out, err):
        if status != 0:
            callback(None)
            return
        callback({l.strip() for l in out.splitlines() if "." in l and " " not in l.strip()})
    capture(["flatpak", "remote-ls", *_scope(scope), "--updates", "--app",
             "--columns=application"], done, env={"LC_ALL": "C"}, timeout=40)


def uninstall_argv(app_id, scope):
    return ["flatpak", "uninstall", *_scope(scope), "-y", "--noninteractive", app_id]


def icon_path(app_id, remote, scope):
    """Cached AppStream icon of a Flatpak app, or None."""
    arch = platform.machine()
    system = "/var/lib/flatpak"
    user = os.path.expanduser("~/.local/share/flatpak")
    for base in ([user, system] if scope == "user" else [system, user]):
        for size in ("128x128", "64x64", "48x48"):
            p = f"{base}/appstream/{remote}/{arch}/active/icons/{size}/{app_id}.png"
            if os.path.exists(p):
                return p
    return None


def parse_info(out):
    """`flatpak remote-info` output as a dict. Newer flatpak says "Download Size" /
    "Installed Size" where older releases say "Download" / "Installed": normalise to the latter."""
    info = {}
    for line in out.splitlines():
        m = re.match(r"^\s*([A-Za-z][A-Za-z -]*?):\s*(.+)$", line)
        if m:
            key = m.group(1).strip().lower()
            if key in ("download size", "installed size"):
                key = key.split()[0]
            info.setdefault(key, m.group(2).strip())
    return info


def remote_info(scope, remote, ref, callback):
    """`flatpak remote-info` of an app id or full ref, as a dict ({} on failure).
    An app with several branches makes the bare id ambiguous, so "stable" is tried next."""
    def run(name, retry):
        def done(status, out, err):
            if status != 0 and retry:
                run(retry, None)
                return
            callback(parse_info(out) if status == 0 else {})
        # C.UTF-8, not C: sizes contain a no-break space that plain C would mangle.
        capture(["flatpak", "remote-info", *_scope(scope), remote, name], done,
                env={"LC_ALL": "C.UTF-8"}, timeout=30)
    run(ref, None if "/" in ref else f"{ref}//stable")


def runtime_installed(ref, callback):
    """callback(bool): is the runtime present in any installation?"""
    capture(["flatpak", "info", f"runtime/{ref}"], lambda st, out, err: callback(st == 0))
