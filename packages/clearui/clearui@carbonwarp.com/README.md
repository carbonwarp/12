# clearui

Apps and Paths menus, clock placement, notification position and an adaptive top bar
for GNOME Shell 45-50. ArcMenu and Global Menu work alongside it.

## Install

    ./install.sh                  # current user
    sudo ./install.sh --global    # all users

Log out and in, then: `gnome-extensions enable clearui@carbonwarp.com`.
A per-user copy takes priority over a global one with the same name.

When building an OS image:

    DESTDIR=/path/to/rootfs ./install.sh --global

## Settings

Preferences has a "Top bar" tab. Every setting is also in dconf:

    gsettings list-recursively org.gnome.shell.extensions.clearui
    dconf write /org/gnome/shell/extensions/clearui/panel-position "'bottom'"

For system-wide defaults see `dconf/00-clearui`.
