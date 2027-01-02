#!/bin/sh
# Usage: ./install.sh                  install for the current user
#        sudo ./install.sh --global    install for all users
# Set DESTDIR to install into an OS image being built.
set -eu
uuid=clearui@carbonwarp.com
schema=org.gnome.shell.extensions.clearui.gschema.xml
src=$(cd "$(dirname "$0")" && pwd)
case ${1:-} in
    '') data=${XDG_DATA_HOME:-${HOME:?}/.local/share} ;;
    --global) data=/usr/share ;;
    *) echo "usage: $0 [--global]" >&2; exit 2 ;;
esac
dest=${DESTDIR:-}$data/gnome-shell/extensions/$uuid
schemas=${DESTDIR:-}$data/glib-2.0/schemas

umask 022
if [ "$src" != "$dest" ]; then
    mkdir -p "$dest/schemas" "$dest/dconf"
    cp "$src"/*.js "$src/metadata.json" "$src/stylesheet.css" "$src/install.sh" "$src/README.md" "$dest/"
    cp "$src/schemas/$schema" "$dest/schemas/"
    cp "$src/dconf/00-clearui" "$dest/dconf/"
    chmod -R a+rX "$dest"
fi
glib-compile-schemas "$dest/schemas"
# Also register the schema so gsettings and dconf-editor find it
mkdir -p "$schemas"
cp "$src/schemas/$schema" "$schemas/"
glib-compile-schemas "$schemas"
echo "Installed to $dest"
