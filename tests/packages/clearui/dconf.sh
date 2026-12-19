#!/usr/bin/env bash

# Check if the variables used on entries exist using dconf dump 
# which requires the system running this script to have the all the extensions that the dconf file has
# Some extensions have weird things with its entries (ie. dash to dock)

if [[ $# -ge 1 ]]; then
  FILE=$1
else
  FILE=$(dirname $(realpath $0))/../../../packages/clearui/src/dconf/90-clearui # I feel like I lost my mind
fi

GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
RESET='\033[0m'

# Read each section from the configuration file.
while IFS= read -r section; do
    [[ -z "$section" ]] && continue

    path="/${section//./\/}/"

    declare -A actual=()
    declare -A expected=()

    # Read the actual dconf values.
    while IFS= read -r line; do
        [[ "$line" =~ ^[a-zA-Z0-9_-]+= ]] || continue

        key="${line%%=*}"
        actual["$key"]="${line#*=}"
    done < <(dconf dump "$path")

    # Read expected values from the corresponding file section.
    while IFS= read -r line; do
        [[ "$line" =~ ^[a-zA-Z0-9_-]+= ]] || continue

        key="${line%%=*}"
        expected["$key"]="${line#*=}"
    done < <(
        awk -v section="[$section]" '
            $0 == section { found=1; next }
            /^\[/ { found=0 }
            found { print }
        ' "$FILE"
    )

    echo
    echo "[$section]"

    for key in "${!expected[@]}"; do
        if [[ ! -v "actual[$key]" ]]; then
            printf "${RED}MISSING: %s${RESET}\n" "$key"
        elif [[ "${expected[$key]}" == "${actual[$key]}" ]]; then
            printf "${GREEN}OK: %s${RESET}\n" "$key"
        else
            printf "${YELLOW}OK: %s (value differs)${RESET}\n" "$key"
            printf "  File:  %s\n" "${expected[$key]}"
            printf "  dconf: %s\n" "${actual[$key]}"
        fi
    done

    unset actual expected
done < <(sed -n 's/^\[\(.*\)\]$/\1/p' "$FILE")

