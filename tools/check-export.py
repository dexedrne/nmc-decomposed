"""Check a source distribution against its reviewed content allowlist."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = 'content-allowlist.json'
DIGEST = 'a5d0b32d3660a9a6abc8d1e958b35fd1e84d0f48d39f90c1b15721ce9441708d'
BAD = re.compile(
    r'(?i)(?:(?<![\w])[A-Z]:[\\/]|(?<![\w/])/(?:home|users|mnt|tmp|var|opt|usr/local)/|'
    r'data:[^\s,]+;base64,|(?:\\x[\da-f]{2}){12,}|(?:[\da-f]{2} ){16,}|'
    r'[a-z0-9+/]{80,}={0,2})'
)


def check(root):
    raw = (root/MANIFEST).read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError('allowlist fingerprint mismatch')
    pins = json.loads(raw)
    expected = set(pins) | {MANIFEST, 'tools/check-export.py'}
    dirs = {str(parent) for name in expected for parent in Path(name).parents}
    found = set()
    for directory, children, files in os.walk(root):
        for name in children + files:
            path = Path(directory)/name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink() or (name in children and rel not in dirs):
                raise ValueError(f'unapproved directory or link: {rel}')
            if name in children:
                continue
            if rel not in expected or not path.is_file():
                raise ValueError(f'unapproved file: {rel}')
            data = path.read_bytes()
            text = data.decode('utf-8')
            if any(ord(c)<32 and c not in '\n\t\r' for c in text) or BAD.search(text):
                raise ValueError(f'unsafe text: {rel}')
            if rel == 'tools/check-export.py':
                data = data.replace(DIGEST.encode(), b'ALLOWLIST_DIGEST', 1)
            if rel in pins and hashlib.sha256(data).hexdigest() != pins[rel]:
                raise ValueError(f'content differs from reviewed version: {rel}')
            found.add(rel)
    if found != expected:
        raise ValueError(f'missing reviewed files: {sorted(expected-found)}')
    print(f'{len(found)} reviewed files, {sum((root/n).stat().st_size for n in found):,} bytes; scrub passed')


if __name__ == '__main__':
    try:
        check(ROOT)
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
