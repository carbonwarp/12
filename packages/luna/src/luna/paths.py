"""On-disk locations, resolved through GLib."""
import os

from gi.repository import GLib

from . import _gi  # noqa: F401
from .constants import APP_DIR

DATA_DIR = os.path.join(GLib.get_user_data_dir(), APP_DIR)
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), APP_DIR)
CACHE_DIR = os.path.join(GLib.get_user_cache_dir(), APP_DIR)
FIRSTRUN_PATH = os.path.join(DATA_DIR, "firstrun")

SESSION_PATH = os.path.join(CONFIG_DIR, "session.json")
PERMS_PATH = os.path.join(CONFIG_DIR, "permissions.json")   # per-site mic/camera choices (0600)
PROFILES_DIR = os.path.join(DATA_DIR, "profiles")           # isolated per-app data (optional)
PROFILES_CACHE_DIR = os.path.join(CACHE_DIR, "profiles")
