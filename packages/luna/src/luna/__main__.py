"""Entry point."""
import sys

from gi.repository import GLib

from . import _gi  # noqa: F401
from .app import App
from .constants import APP_NAME


def main():
    GLib.set_application_name(APP_NAME)
    return App().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())

