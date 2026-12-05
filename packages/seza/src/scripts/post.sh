#!/bin/sh
set -eu

so=/usr/lib64/security/pam_seza.so
base=/usr/share/authselect/default/local
p=/usr/share/authselect/vendor/seza
stage="$p.new"

test -f "$so"
test -d "$base"

# 1. Build the profile in a staging dir. Live PAM is not touched yet.
rm -rf "$stage"
mkdir -p "$stage"
cp -aL "$base/." "$stage/"

# 2. Prepend the SEZA lines to each stack (new file, then rename)
for f in system-auth password-auth fingerprint-auth smartcard-auth; do
  [ -f "$stage/$f" ] || continue
  {
    printf 'account     required      pam_seza.so\n'
    printf 'session     required      pam_seza.so\n'
    cat "$stage/$f"
  } > "$stage/$f.tmp"
  chmod --reference="$stage/$f" "$stage/$f.tmp"
  mv -f "$stage/$f.tmp" "$stage/$f"
done

# 3. Verify before anything goes live
for f in system-auth password-auth; do
  grep -q '^account.*pam_seza\.so' "$stage/$f"
  grep -q '^session.*pam_seza\.so' "$stage/$f"
done

# 4. Swap into place
rm -rf "$p"
mv "$stage" "$p"

# 5. Render and activate 
authselect select seza --force

systemctl enable seza.service || :
