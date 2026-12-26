"""Install or update system Flatpaks through libflatpak, printing one overall percentage.

usage: fp_progress.py install REMOTE APP_ID
       fp_progress.py update [APP_ID]
"""
import sys
import warnings

import gi
gi.require_version("Flatpak", "1.0")
from gi.repository import Flatpak, GLib  # noqa: E402

# PyGObject noise from a libflatpak signal argument; it would land in the command output.
warnings.filterwarnings("ignore", message=".*G_VALUE_HOLDS_FLAGS.*")


def say(text):
    print(text, flush=True)


def app_ref(inst, remote, app_id):
    arch = Flatpak.get_default_arch()
    try:
        return inst.fetch_remote_ref_sync(remote, Flatpak.RefKind.APP, app_id, arch,
                                          "stable", None).format_ref()
    except GLib.Error:
        for ref in inst.list_remote_refs_sync(remote, None):
            if (ref.get_kind() == Flatpak.RefKind.APP and ref.get_name() == app_id
                    and ref.get_arch() == arch):
                return ref.format_ref()
        raise


def run(args):
    inst = Flatpak.Installation.new_system(None)
    tx = Flatpak.Transaction.new_for_installation(inst, None)
    tx.add_default_dependency_sources()
    if args[0] == "install":
        remote, app_id = args[1], args[2]
        tx.add_install(remote, app_ref(inst, remote, app_id), None)
    else:
        if len(args) > 1:
            refs = [inst.get_current_installed_app(args[1], None)]
        else:
            refs = inst.list_installed_refs_for_update(None)
        if not refs:
            say("Nothing to update")
            return 0
        for ref in refs:
            tx.add_update(ref.format_ref(), None, None)

    state = {"total": 0, "count": 1, "done_bytes": 0, "done": 0, "error": ""}

    def ready(t):
        ops = t.get_operations()
        state["count"] = max(1, len(ops))
        state["total"] = sum(op.get_download_size() for op in ops)
        if state["total"]:
            say(f"Total download: {GLib.format_size(state['total'])}")
        return True

    def report(op, percent):
        size, total = op.get_download_size(), state["total"]
        if total:
            overall = (state["done_bytes"] + size * percent / 100) / total
        else:
            overall = (state["done"] + percent / 100) / state["count"]
        name = op.get_ref().split("/")[1]
        step = f"{min(state['done'] + 1, state['count'])}/{state['count']}"
        amount = f" of {GLib.format_size(total)}" if total else ""
        say(f"{name} ({step}) {min(99, int(overall * 100))}%{amount}")

    def new_operation(_t, op, prog):
        prog.set_update_frequency(250)
        prog.connect("changed", lambda p: report(op, p.get_progress()))
        report(op, 0)

    def operation_done(_t, op, *_):
        state["done"] += 1
        state["done_bytes"] += op.get_download_size()

    def operation_error(_t, op, error, details):
        say(f"warning: {op.get_ref()}: {error.message}")
        if details & Flatpak.TransactionErrorDetails.NON_FATAL:
            return True
        state["error"] = error.message
        return False

    tx.connect("ready", ready)
    tx.connect("new-operation", new_operation)
    tx.connect("operation-done", operation_done)
    tx.connect("operation-error", operation_error)
    tx.connect("choose-remote-for-ref", lambda *_: 0)
    try:
        tx.run(None)
    except GLib.Error as e:
        say(f"error: {state['error'] or e.message}")
        return 1
    say("100%")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run(sys.argv[1:]))
    except GLib.Error as e:
        say(f"error: {e.message}")
        sys.exit(1)
