"""Assemble individually authenticated writers into one OpenKH copy manifest."""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from formats import require
from project import ROOT, package_manifest, catalog, checked, check_manifest, digest, inventory

SCRIPTS = {
    'ai': 'ai/members.py', 'rooms': 'rooms/rooms.py', 'native': 'native/native.py',
    'missions-messages': 'missions-messages/area.py', 'models-ui': 'models-ui/area.py',
    'audio': 'audio/rebuild.py',
}


def fresh(path, *inputs):
    path = path.resolve()
    require(not path.exists(), f'choose a fresh output: {path}')
    for source in inputs:
        require(not path.is_relative_to(source.resolve()), 'output overlaps input')
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def invoke(work, script, *args):
    subprocess.run([sys.executable, '-B', ROOT/'tools'/script, *args], check=True,
                   env={**os.environ, 'NMC_WORK': str(work)})


def import_assets(reference, output):
    check_manifest(reference)
    output = fresh(output, reference)
    with TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        cache = work/'assets'
        for name, record in inventory().items():
            checked(reference/name, record['sha256'])
        for area, script in SCRIPTS.items():
            invoke(work, script, 'import', '--nmc', reference, '--cache', cache/area)
        cache.rename(output)
    print('Authenticated donor cache created', output)


def assemble(args):
    clean = args.vanilla.resolve()
    require(args.assets and args.assets.is_dir(), 'full build requires --assets DIR')
    assets = args.assets.resolve()
    output = fresh(args.out, clean, assets)
    ledger = inventory()
    owners = catalog('docs/inventory/baseline.tsv')
    require(ledger.keys() == owners.keys(), 'ownership ledger mismatch')
    require(not (clean/'mod.yml').exists(), 'mod tree supplied as vanilla')
    with (ROOT/'patches/models-ui/packages.tsv').open() as stream:
        for row in csv.DictReader(stream, delimiter='\t'):
            manifest = clean/row['package']/'manifest.tsv'
            require(package_manifest(manifest)[1] == row['sha256'], f'clean package version mismatch: {manifest}')
    with TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        mod = work/'mod'
        files = mod/'installed'
        scripts = work/'members'
        invoke(work, SCRIPTS['ai'], 'build', '--clean', clean, '--cache', assets/'ai', '--output', scripts)
        for area in ('tables', *SCRIPTS):
            part = work/'areas'/area
            if area in ('ai', 'tables'):
                script = 'ai/common.py' if area == 'ai' else 'tables/build.py'
                invoke(work, script, '--clean', clean, '--out', part)
            else:
                params = [] if area == 'native' else ['--clean', clean]
                dest = ['--ai', scripts, '--output'] if area == 'models-ui' else ['--out']
                invoke(work, SCRIPTS[area], 'build', *params, '--cache', assets/area, *dest, part)
            names = {p.relative_to(part).as_posix() for p in part.rglob('*') if p.is_file()}
            require(names == {n for n,r in owners.items() if r['writer']==area}, f'{area} ownership mismatch')
            for name in names:
                target = files/name
                target.parent.mkdir(parents=True, exist_ok=True)
                (part/name).rename(target)
        pins = {n:r['sha256'] for n,r in ledger.items()}
        changes = configure(args, files, pins)
        report = dict(preset=args.preset, outputs=pins, changes=changes)
        (mod/'provenance.json').write_text(json.dumps(report, indent=2)+'\n')
        (mod/'mod.yml').write_text('title: Nobody May Cry reconstruction\nassets:\n'+''.join(
            f'- name: {n}\n  method: copy\n  source:\n  - name: installed/{n}\n' for n in ledger))
        mod.rename(output)
    print(f'{len(ledger)} files, {len(changes)} configured members')


def configure(args, files, pins):
    from config.preset import apply_member, resolve
    from formats import bar
    options = {'exp_multiplier': args.exp_multiplier}
    if args.rank_thresholds is not None:
        options['rank_thresholds'] = args.rank_thresholds
    edits = resolve(dict(preset=args.preset, overrides=options))
    for name, spec in edits.items():
        target = files/name
        data = bytearray(checked(target, pins[name]))
        entry = bar(data)[spec['ordinal']]
        before = bytes(entry.data(data))
        after = apply_member(edits, name, entry, before)
        require(len(after) == entry.size and before != after, f'ineffective edit: {name}')
        data[entry.offset:entry.offset+entry.size] = after
        target.write_bytes(data)
        pins[name] = digest(data)
    return edits
