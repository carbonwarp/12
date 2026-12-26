"""rpm-ostree CLI wrappers. Auth via rpm-ostreed/polkit. Every change needs a reboot."""
import json
import os
import platform
import re
import shutil
import subprocess
import sys

from gi.repository import GLib

from . import catalog
from .runner import capture

BUSY_TEXT = "Transaction in progress"


def available():
    return shutil.which("rpm-ostree") is not None


def valid_pkg(name):
    return bool(name) and not name.startswith("-") and " " not in name


def install_argv(pkg):
    return ["rpm-ostree", "install", "-y", "--idempotent", pkg]


def uninstall_argv(pkg):
    return ["rpm-ostree", "uninstall", pkg]


def update_argv():
    return ["rpm-ostree", "upgrade"]


def refresh_md_argv():
    return ["rpm-ostree", "refresh-md"]


def pty_argv(argv):
    """rpm-ostree only reports percentages to a terminal: run it under a pseudo-terminal."""
    helper = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ptyrun.py")
    return [sys.executable, helper, *argv]


def active_transaction(callback):
    """callback(title) while rpm-ostreed is busy (another client, automatic updates, our own
    update check), callback(None) when it is idle or the state cannot be read."""
    def done(st, out, err):
        try:
            txn = json.loads(out).get("transaction") if st == 0 else None
        except ValueError:
            txn = None
        callback(str(txn[0]) if txn and txn[0] else None)
    capture(["rpm-ostree", "status", "--json"], done, timeout=30)


def _base_id(d):
    """Identifies the OS image of a deployment, ignoring layered packages."""
    return (d.get("container-image-reference-digest") or d.get("base-checksum")
            or d.get("checksum") or "")


def status(callback):
    """callback(info, err). info = {'pending': bool, 'head_req': set, 'booted_req': set}"""
    def done(st, out, err):
        if st != 0:
            callback(None, err.strip() or "rpm-ostree status failed")
            return
        try:
            deps = json.loads(out).get("deployments") or []
        except ValueError:
            callback(None, "could not parse rpm-ostree status")
            return
        if not deps:
            callback(None, "no deployments found")
            return
        head = deps[0]
        booted = next((d for d in deps if d.get("booted")), head)
        callback({
            "pending": not head.get("booted", False),
            "staged": bool(head.get("staged", False)),
            # False when only packages were added/removed: that is not an OS update.
            "pending_os": not head.get("booted", False) and _base_id(head) != _base_id(booted),
            "head_version": head.get("version") or "",
            "booted_version": booted.get("version") or "",
            "head_req": set(head.get("requested-packages") or []),
            "booted_req": set(booted.get("requested-packages") or []),
        }, None)

    capture(["rpm-ostree", "status", "--json"], done)


def parse_check(status, out, err):
    """Interpret `rpm-ostree upgrade --check`. Returns (available, version, error)."""
    text = out + "\n" + err
    if status == 77 or "No updates available" in text:
        return False, "", None
    if status != 0 and BUSY_TEXT in text:
        return None, "", None  # busy, not broken: check again later
    if status != 0:
        return None, "", (err.strip() or out.strip() or "rpm-ostree upgrade --check failed")
    if "AvailableUpdate" in text:
        m = re.search(r"^\s*Version:\s*(\S+)", text, re.M)
        return True, (m.group(1) if m else ""), None
    return None, "", "unexpected output from rpm-ostree upgrade --check"


def check_update(callback):
    """Ask rpm-ostree whether a new deployment exists. callback(available, version, error)."""
    capture(["rpm-ostree", "upgrade", "--check"],
            lambda st, out, err: callback(*parse_check(st, out, err)), env={"LC_ALL": "C"}, timeout=90)


def changed_packages(preview):
    """Names of the packages `rpm-ostree upgrade --preview` says will be downloaded."""
    names, section = [], ""
    for line in preview.splitlines():
        m = re.match(r"^\s*([A-Za-z]+)\s*:(?:\s+(.*))?$", line)
        if m:
            section, rest = m.group(1), m.group(2) or ""
        else:
            rest = line.strip()
        if section in ("Upgraded", "Downgraded"):
            pkg = re.match(r"^(\S+) \S+ -> \S+$", rest)
            if pkg:
                names.append(pkg.group(1))
        elif section == "Added" and rest.count("-") >= 2 and " " not in rest:
            names.append(rest.rsplit("-", 2)[0])
    return sorted(set(names))


def _package_bytes(names):
    """Total download size of the newest repo builds of `names`. Blocking."""
    res = subprocess.run(
        ["dnf", "-q", "repoquery", "--available", "--latest-limit=1",
         f"--arch={platform.machine()},noarch", "--queryformat", "%{name}\t%{downloadsize}\n",
         *names], capture_output=True, text=True, timeout=120)
    sizes = {}
    for line in res.stdout.splitlines():
        name, _, size = line.partition("\t")
        if size.strip().isdigit():
            sizes[name] = int(size)
    return sum(sizes.values()), len(sizes)


def update_size(callback):
    """Size of the available OS update, after a successful check. callback(text or "").
    Image-based systems report the exact figure. OSTree-branch systems do not publish one, so
    it is estimated from the download size of the changed packages."""
    def preview_done(st, out, err):
        names = changed_packages(out)
        if not names or not catalog.dnf_available():
            callback("")
            return

        def sized(res):
            if isinstance(res, Exception) or not res[0]:
                callback("")
                return
            total, found = res
            callback(f"About {GLib.format_size(total)} · estimate from {found} changed packages")
        catalog.in_thread(lambda: _package_bytes(names), sized)

    def status_done(st, out, err):
        try:
            added = json.loads(out)["cached-update"]["manifest-diff"]["added-size"]
        except (ValueError, KeyError, TypeError):
            added = 0
        if st == 0 and added:
            callback(f"{GLib.format_size(added)} to download")
            return
        capture(["rpm-ostree", "upgrade", "--preview"], preview_done,
                env={"LC_ALL": "C"}, timeout=120)

    capture(["rpm-ostree", "status", "--json"], status_done, timeout=30)


def installed_names(callback):
    """Names of RPMs in the booted system. callback(set)."""
    capture(["rpm", "-qa", "--qf", "%{NAME}\\n"],
            lambda st, out, err: callback(set(out.split()) if st == 0 else set()))
