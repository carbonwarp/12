#! /usr/bin/env bash
set -euxo pipefail
# Installs extension that is not available as .rpm in the base repo/s.


GNOME_VERSION=50
EXT_IDS=(
 3628    # arcmenu@arcmenu.com
 7065    # tilingshell@ferrarodomenico.com
 5263    # gtk4-ding@smedius.gitlab.com
 11599   # sticky-notes@johanan.in
 11414   # global-menu@unmade.space
)


DEST=build/extensions
EGO="https://extensions.gnome.org"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$DEST"
UUIDS=()

for id in "${EXT_IDS[@]}"; do
    echo ">> Extension $id (GNOME $GNOME_VERSION)"

    info="$(curl -fsSL "$EGO/extension-info/?pk=$id&shell_version=$GNOME_VERSION")"

    uuid="$(jq -er '.uuid' <<<"$info")" \
        || { echo "!! $id: no uuid in response" >&2; exit 1; }
    dl="$(jq -er '.download_url' <<<"$info")" \
        || { echo "!! $id ($uuid): no build for GNOME $GNOME_VERSION" >&2; exit 1; }

    curl -fsSL -o "$TMP/$uuid.zip" "$EGO$dl"

    rm -rf "${DEST:?}/$uuid"
    mkdir -p "$DEST/$uuid"
    unzip -q -o "$TMP/$uuid.zip" -d "$DEST/$uuid"

    # compile schemas if the zip shipped only the XML
    if compgen -G "$DEST/$uuid/schemas/*.gschema.xml" >/dev/null \
       && [ ! -f "$DEST/$uuid/schemas/gschemas.compiled" ]; then
        glib-compile-schemas "$DEST/$uuid/schemas"
    fi

    UUIDS+=("$uuid")
    echo "   installed $uuid"
done

chmod -R a+rX "$DEST"

echo "Done: ${UUIDS[*]}"

patch_e(){
  sed -i 's/const welcome = existed ? null : welcomeNote(this._workAreas(), store.next_id, this._workspace());/const welcome = null;/' $DEST/sticky-notes@johanan.in/notes.js
}

patch_e


