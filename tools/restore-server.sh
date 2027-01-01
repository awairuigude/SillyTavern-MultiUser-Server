#!/usr/bin/env bash
# Restore only your own authenticated backup. Never install an untrusted archive.
set -euo pipefail
umask 077
die() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 1 || ( $# == 2 && $2 == --install ) ]] || die "Usage: $0 /path/name.tar.gz.gpg [--install]"
[[ $EUID == 0 && $(uname -m) == x86_64 ]] || die "Run as root on Ubuntu 24.04 amd64."
archive=$(realpath -e -- "$1")
[[ -f $archive && -f $archive.sha256 ]] || die "Archive or checksum missing."
unit=/etc/systemd/system/sillytavern.service
check_empty() {
  for p in /opt/sillytavern /opt/sillytavern-runtime "$unit"; do
    [[ ! -e $p && ! -L $p ]] || die "Existing installation at $p. Refusing to overwrite."
  done
  [[ $(systemctl show -p LoadState --value sillytavern.service) == not-found ]] || die "Service already registered."
  if getent passwd sillytavern >/dev/null || getent group sillytavern >/dev/null; then
    die "Use a clean host without an existing sillytavern account or group."
  fi
}
for cmd in gpg sha256sum tar python3; do command -v "$cmd" >/dev/null || die "Missing $cmd"; done
if [[ ${2:-} == --install ]]; then
  check_empty
  command -v curl >/dev/null || die "Missing curl"
fi
read -r wanted _ <"$archive.sha256"
[[ $wanted =~ ^[0-9a-f]{64}$ && $(sha256sum -- "$archive" | cut -d' ' -f1) == "$wanted" ]] || die "Checksum mismatch."
stage=$(mktemp -d /opt/.st-restore.XXXXXXXX)
trap 'rm -rf -- "$stage"' EXIT
args=(--no-symkey-cache --output "$stage/verified.tar.gz" --decrypt)
if [[ ! -t 0 ]]; then
  args+=(--batch --pinentry-mode loopback --passphrase-fd 0)
else
  export GPG_TTY="$(tty)"
fi
gpg "${args[@]}" -- "$archive"
mkdir "$stage/root"
# Python's data filter rejects device files and escaping paths/symlinks. Restore
# original mode bits for private files, never ownership or setuid from the tar.
python3 - "$stage" <<'PY'
import os, sys, tarfile
from pathlib import Path
base = Path(sys.argv[1])
dest = base / 'root'
def allowed(member, target):
    p = Path(member.name)
    if '..' in p.parts or not (p.is_relative_to('opt/sillytavern')
            or p.is_relative_to('opt/sillytavern-runtime')
            or p == Path('etc/systemd/system/sillytavern.service')):
        raise ValueError('Unexpected archive path')
    clean = tarfile.data_filter(member, target)
    return clean.replace(mode=member.mode & 0o755) if clean.isfile() or clean.isdir() else clean
with tarfile.open(base / 'verified.tar.gz', 'r:gz') as bundle:
    bundle.extractall(dest, filter=allowed)
for rel in ['opt/sillytavern', 'opt/sillytavern-runtime', 'opt/sillytavern/data/_storage',
            'opt/sillytavern/node_modules', 'opt/sillytavern/data/_community']:
    path = dest / rel
    if not path.is_dir() or path.resolve() != path:
        raise ValueError('Invalid directory ' + rel)
for rel in ['opt/sillytavern-runtime/bin/node', 'etc/systemd/system/sillytavern.service',
            'opt/sillytavern/server.js', 'opt/sillytavern/package.json', 'opt/sillytavern/config.yaml']:
    path = dest / rel
    if not path.is_file() or path.resolve() != path or not path.stat().st_size:
        raise ValueError('Invalid file ' + rel)
print('Archive integrity and layout verified.')
PY
if [[ ${2:-} != --install ]]; then
  echo "Verification only. No service installed."
  exit 0
fi
check_empty
useradd --system --user-group --home-dir /opt/sillytavern --shell /usr/sbin/nologin sillytavern
app=$stage/root/opt/sillytavern
runtime=$stage/root/opt/sillytavern-runtime
chown -hR sillytavern:sillytavern "$app"
chmod 750 "$app"
chmod 600 "$app/config.yaml"
mv -T --no-clobber "$runtime" /opt/sillytavern-runtime
mv -T --no-clobber "$app" /opt/sillytavern
[[ ! -e $app && ! -e $runtime ]] || die "Unexpected installation conflict."
install -m 0644 "$stage/root$unit" "$unit"
systemctl daemon-reload
systemctl enable --now sillytavern.service
for i in {1..90}; do
  if curl --noproxy '*' -fsS --max-time 3 http://127.0.0.1:7893/ -o /dev/null 2>/dev/null; then
    systemctl is-active --quiet sillytavern.service
    echo "SillyTavern responds on 127.0.0.1:7893. Configure your proxy, HTTPS and offsite backups separately."
    exit 0
  fi
  sleep 1
done
die "Files installed. Check journalctl -u sillytavern -n 80 and config.yaml before switching DNS."
