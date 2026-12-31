#!/usr/bin/env python3
'''Offline migration for the two known Silver Moon v1.2.0 launchers.'''
import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

SOURCE = '4f8a3b3ef77a5ddc1dbfb5ca39f429faef55498fb67fa711f8c29c64b5378b36'
LOADERS = {
    '81b1ae3daebf8f226f37e4f89aedff22b97810370794499cbb78fc797a2eb549',
    '83549d0bffd14a4bd88e972c34224d4016bd57d22a8eedcebcc0a015ebcb8940',
}
MARKER = 'silver-moon.js'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def visual_module(raw):
    if digest(raw) != SOURCE:
        raise ValueError('Unexpected silver-moon.js version or line endings')
    source = raw.decode()
    start = source.index('  function getST()')
    end = source.index('  // =====', start)
    return (source[:start] + source[end:]).replace('    injectConfig();', '').rstrip()


def replace_loader(code, module):
    if digest(code.encode()) not in LOADERS:
        raise ValueError('Unknown loader')
    url = re.search(r"url: '([^']+/silver-moon.js)',", code)[0]
    code = code.replace(url, 'run: loadSilverMoon,')
    code = code.replace('await import(script.url);',
                        'if (script.run) script.run();\n            else await import(script.url);')
    return (code.rstrip().removesuffix('})();') +
            '    // Silver Moon v1.2.0: keep the original visual module, respect native reasoning settings.\n'
            '    function loadSilverMoon() {\n' + module + '\n    }\n})();')


def patch(data, module, settings):
    if MARKER.encode() not in data:
        return data, 0, 0
    obj = json.loads(data)
    preset = obj.get('oai_settings', {}) if settings else obj
    scripts = preset.get('extensions', {}).get('tavern_helper', {}).get('scripts', [])
    changes = []
    skipped = 0
    active = False
    for script in scripts:
        code = script.get('content', '')
        if MARKER not in code:
            continue
        if digest(code.encode()) not in LOADERS:
            skipped += 1
            continue
        script['content'] = replace_loader(code, module)
        changes.append((code, script['content']))
        active |= bool(script.get('enabled'))
    reasoning = obj.get('power_user', {}).get('reasoning', {})
    # Repair the specific override only for an active preset requesting both tags.
    if (settings and active and reasoning.get('auto_parse') is True
            and reasoning.get('prefix') == '[metacognition]' and reasoning.get('suffix') == '</thinking>'
            and any(re.search(r'<thinking>\s*\[metacognition\]', p.get('content') or '')
                    for p in preset.get('prompts', []))):
        changes.append((reasoning['prefix'], '<thinking>'))
        reasoning['prefix'] = '<thinking>'
    # Preserve unrelated bytes, including numeric IDs and whitespace.
    for before, after in changes:
        tokens = {json.dumps(before, ensure_ascii=a).encode() for a in (True, False)}
        if sum(data.count(t) for t in tokens) != 1:
            raise ValueError('Ambiguous replacement, no write')
        data = data.replace(next(t for t in tokens if t in data), json.dumps(after, ensure_ascii=False).encode())
    if json.loads(data) != obj:
        raise ValueError('Unexpected change, no write')
    return data, len(changes), skipped


def plan(root, module):
    unknown = 0
    pending = []
    for user in sorted(root.iterdir()):
        if user.is_symlink() or not user.is_dir() or user.name.startswith(('_', '.')):
            continue
        settings = user / 'settings.json'
        presets = user / 'OpenAI Settings'
        files = [settings]
        if not presets.is_symlink():
            files.extend(sorted(presets.glob('*.json')))
        for path in files:
            if path.is_symlink() or not path.is_file():
                continue
            old = path.read_bytes()
            new, count, skipped = patch(old, module, path == settings)
            unknown += skipped
            if count:
                pending.append((path, old, new))
    return pending, unknown


def swap(path, old, new):
    st = path.stat()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.silver-')
    try:
        with os.fdopen(fd, 'wb') as out:
            if os.geteuid() == 0:
                os.fchown(fd, st.st_uid, st.st_gid)
            elif (st.st_uid, st.st_gid) != (os.geteuid(), os.fstat(fd).st_gid):
                raise PermissionError('Run as file owner with matching group or as root')
            os.fchmod(fd, stat.S_IMODE(st.st_mode))
            out.write(new)
            out.flush()
            os.fsync(fd)
        if path.is_symlink() or path.read_bytes() != old:
            raise RuntimeError('Concurrent edit detected')
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def apply(root, pending, backup):
    if not pending:
        return
    if backup.resolve().is_relative_to(root.resolve()):
        raise ValueError('Use a new private backup directory outside the data root')
    backup.mkdir(mode=0o700, parents=False, exist_ok=False)
    manifest = {}
    for path, old, new in pending:
        rel = path.relative_to(root)
        dest = backup / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(old)
        if dest.read_bytes() != old:
            raise IOError('Backup verification failed')
        manifest[str(rel)] = {'before': digest(old), 'after': digest(new)}
    (backup / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    done = []
    try:
        for path, old, new in pending:
            swap(path, old, new)
            done.append((path, old, new))
            if path.read_bytes() != new:
                raise IOError('Readback failed')
    except Exception:
        for path, old, new in reversed(done):
            if path.read_bytes() == new:
                swap(path, new, old)
        raise


def restore(root, backup):
    # Trust only private backups created by this tool, never an uploaded archive.
    manifest = json.loads((backup / 'manifest.json').read_text())
    pending = []
    for rel, expected in manifest.items():
        target = root / rel
        original = backup / rel
        if (not target.resolve().is_relative_to(root) or target.is_symlink()
                or not original.resolve().is_relative_to(backup.resolve())):
            raise ValueError('Invalid backup path')
        before = original.read_bytes()
        after = target.read_bytes()
        if digest(before) != expected['before']:
            raise ValueError('Invalid backup checksum')
        if before == after:
            continue
        if digest(after) != expected['after']:
            raise RuntimeError('Newer edits found, merge manually')
        pending.append((target, after, before))
    for path, after, before in pending:
        swap(path, after, before)
    print(f'restored={len(pending)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('source', type=Path, nargs='?')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--restore', type=Path, metavar='PRIVATE_BACKUP_DIR')
    action.add_argument('--apply', type=Path, metavar='NEW_PRIVATE_BACKUP_DIR')
    args = parser.parse_args()
    root = args.data.resolve(strict=True)
    if args.restore:
        return restore(root, args.restore)
    if not args.source:
        parser.error('A local copy of the original Silver Moon script is required')
    pending, skipped = plan(root, visual_module(args.source.read_bytes()))
    print(f'files={len(pending)} settings={sum(p.name == "settings.json" for p, _, _ in pending)} '
          f'unknown_launchers={skipped}')
    if args.apply:
        os.umask(0o077)
        apply(root, pending, args.apply)
        print(f'updated={len(pending)}')


if __name__ == '__main__':
    main()
