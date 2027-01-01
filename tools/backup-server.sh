#!/usr/bin/env bash
# Ubuntu 24.04 amd64, standalone /opt layout. Run as root.
set -euo pipefail
umask 077
die() { printf '%s\n' "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || die "Run as root."
[[ $# == 1 && $1 = /*.tar.gz.gpg ]] || die "Usage: $0 /absolute/path/name.tar.gz.gpg"
[[ $(uname -m) == x86_64 ]] || die "This recovery profile requires x86_64."
archive=$(realpath -m -- "$1")
[[ -d $(dirname -- "$archive") && ! -e $archive && ! -L $archive && ! -e $archive.sha256 && ! -L $archive.sha256 ]] || die "Use a new output name in an existing directory."
case "$archive" in /opt/sillytavern/*|/opt/sillytavern-runtime/*) die "Choose a directory outside the application.";; esac
cd /
for item in opt/sillytavern/{server.js,config.yaml,data/_storage,node_modules,package.json} opt/sillytavern-runtime/bin/node etc/systemd/system/sillytavern.service; do
  [[ -e $item ]] || die "Missing /$item"
done
command -v gpg >/dev/null
tmp=$(mktemp -- "$archive.partial.XXXXXXXX")
trap 'rm -f -- "$tmp"' EXIT
args=(--no-symkey-cache --symmetric --cipher-algo AES256 --compress-algo none --output -)
if [[ ! -t 0 ]]; then
  # For automation, read the passphrase from stdin, never from the command line.
  args+=(--batch --pinentry-mode loopback --passphrase-fd 3)
  exec 3<&0
else
  export GPG_TTY="$(tty)"
fi
tar --exclude='opt/sillytavern/data/_cache' \
    --exclude='opt/sillytavern/data/_errors' \
    --exclude='opt/sillytavern/data/_uploads' \
    --exclude='opt/sillytavern/data/access.log' \
    --exclude='opt/sillytavern/data/content.log' \
    --exclude='opt/sillytavern/data/*/backups' \
    --exclude='opt/sillytavern/data/*/thumbnails' \
    --exclude='opt/sillytavern/backups' \
    --exclude-vcs --one-file-system -cf - \
    opt/sillytavern opt/sillytavern-runtime etc/systemd/system/sillytavern.service \
  | gzip -1 | gpg "${args[@]}" >"$tmp"
[[ -s $tmp ]] || die "Empty archive."
ln -- "$tmp" "$archive"
cd -- "$(dirname -- "$archive")"
( set -o noclobber; sha256sum -- "$(basename -- "$archive")" >"$archive.sha256" )
printf 'Encrypted backup created. Copy both files off this machine and keep the passphrase separately.\n'
