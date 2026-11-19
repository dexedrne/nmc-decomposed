"""Import private native donors or build the exact native additions."""
import argparse
import csv
import json
import re
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from project import ROOT, catalog, check_manifest, checked, destination, digest, inventory, require

PATCH = ROOT / 'patches/native'


def rows(file):
    with file.open() as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def ini_layout(data):
    # Keep comments and physical layout private. Store a field reference for each value.
    layout = []
    section = ''
    for line in data.decode('ascii').splitlines(keepends=True):
        header = re.fullmatch(r'\[(.+)\]\s*', line)
        if header:
            section = header[1]
        match = re.fullmatch(r'([\w]+)(=)([^\s#;]+)([^\r\n]*)(\r?\n)?', line)
        if match:
            layout.append([section, match[1], match[4] + (match[5] or '')])
        else:
            layout.append(line)
    return json.dumps(layout, ensure_ascii=True).encode('ascii')


def render_ini(layout, fields):
    values = {(r['section'], r['key']): r['value'] for r in fields}
    require(len(values) == len(fields), 'duplicate INI field')
    lines = []
    for line in json.loads(layout):
        if isinstance(line, list):
            section, key, tail = line
            line = key + '=' + values.pop((section, key)) + tail
        lines.append(line)
    require(not values, 'unused INI fields')
    return ''.join(lines).encode('ascii')


def lookup(stem):
    records = rows(PATCH / (stem + '.tsv'))
    tag = b'test' if stem == 'specialcommand' else bytes(4)
    data = bytearray(struct.pack('<4sI8x', tag, len(records)))
    for row in records:
        if stem == 'specialcommand':
            data.extend(struct.pack('<5H20xh', *(int(v) for v in row.values())))
        else:
            name = row.pop('name').encode('ascii')
            width, fmt = (12, '<12shh') if stem == 'command_menu_offsets' else (14, '<14sH')
            require(len(name) < width, 'lookup name too long')
            data.extend(struct.pack(fmt, name, *(int(v) for v in row.values())))
    if stem == 'specialcommand':
        data.extend(b'\xff' * 32)
    return bytes(data)


def run(args):
    ledger = inventory()
    owned = {p: r for p, r in catalog('docs/inventory/baseline.tsv').items() if r['writer'] == 'native'}
    require(all(r['decision'] == 'addition' for r in owned.values()), 'native baseline decision changed')
    recipes = rows(PATCH / 'files.tsv')
    require(len(recipes) == len(owned) == 20 and {r['path'] for r in recipes} == set(owned), 'native scope mismatch')
    importing = args.command == 'import'
    if importing:
        check_manifest(args.nmc)
    out = destination(args.cache if importing else args.out)
    require(not out.exists(), f'destination exists: {out}')
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = rows(PATCH / 'settings.tsv')
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'stage'
        for r in recipes:
            name, op, cache_pin = r['path'], r['operation'], r['cache_sha256']
            pin = ledger[name]['sha256']
            if importing:
                if op == 'lookup':
                    continue
                data = checked(args.nmc / name, pin)
                if op == 'ini':
                    data = ini_layout(data)
                require(digest(data) == cache_pin, f'donor mismatch: {name}')
                target = stage / cache_pin
            else:
                if op == 'lookup':
                    data = lookup(Path(name).stem)
                elif op in ('dll', 'ini'):
                    data = checked(args.cache / cache_pin, cache_pin)
                    if op == 'ini':
                        data = render_ini(data, [f for f in fields if f['path'] == name])
                else:
                    raise ValueError(f'unknown recipe: {op}')
                require(digest(data) == pin and len(data) == int(ledger[name]['bytes']), f'output mismatch: {name}')
                target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        stage.rename(out)
    print(out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    imp = sub.add_parser('import')
    imp.add_argument('--nmc', type=Path, required=True)
    build = sub.add_parser('build')
    build.add_argument('--out', type=Path, required=True)
    for p in (imp, build):
        p.add_argument('--cache', type=Path, required=True)
    try:
        run(parser.parse_args())
    except (OSError, ValueError, KeyError, struct.error) as e:
        parser.exit(1, f'native: {e}\n')
