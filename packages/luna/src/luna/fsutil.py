"""Filesystem helpers. Importable without gi (paths are imported lazily)."""
import json
import os

from .constants import APP_DIR, LEGACY_APP_DIR, VERSION


def atomic_write_json(path, data, mode=0o666, indent=None):
    """Write JSON to path + ".tmp", then rename over path. Raises OSError.

    mode is subject to the umask; the 0o666 default matches a plain open().
    """
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=indent)
    os.replace(tmp, path)

def onboarding_done():
    from .paths import FIRSTRUN_PATH
    return os.path.exists(FIRSTRUN_PATH)

def mark_onboarding_done():
    from .paths import DATA_DIR, FIRSTRUN_PATH
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(FIRSTRUN_PATH, "w") as f:
            f.write(VERSION + "\n")
    except OSError:
        pass

def migrate_legacy_dirs():
    """Move data from the old 'aiapps' directories so users keep sign-ins/apps."""
    from gi.repository import GLib

    from . import _gi  # noqa: F401
    for base in (GLib.get_user_data_dir(), GLib.get_user_config_dir(), GLib.get_user_cache_dir()):
        old, new = os.path.join(base, LEGACY_APP_DIR), os.path.join(base, APP_DIR)
        if os.path.isdir(old) and not os.path.exists(new):
            try:
                os.rename(old, new)
            except OSError:
                pass
