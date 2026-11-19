"""Verify a writer projection against the NMC oracle and its declared member edits."""
import argparse
import json
from pathlib import Path

from preset import DEFAULT, configure_members, distinct, resolve
from formats import bar, require
from project import checked, check_manifest, digest, inventory


def check(reference, built, paths, edits):
    ledger = inventory()
    check_manifest(reference)
    require(paths <= ledger.keys() and edits.keys() <= paths, 'unknown or out-of-scope edited path')
    report = None
    if (built/'mod.yml').is_file():
        require({p.name for p in built.iterdir()} == {'mod.yml', 'installed', 'provenance.json'},
                'unexpected mod folder contents')
        report = json.loads((built/'provenance.json').read_text(), object_pairs_hook=distinct)
        require(report['changes'] == json.loads(json.dumps(edits)), 'declared member changes differ')
        require(list(report['outputs']) == list(ledger) and paths == ledger.keys(), 'declared paths differ')
        lines = ['title: Nobody May Cry reconstruction', 'assets:']
        for name in ledger:
            lines.extend([f'- name: {name}', '  method: copy', '  source:', f'  - name: installed/{name}'])
        require((built/'mod.yml').read_text().splitlines() == lines, 'mod copy map differs')
        built = built/'installed'
    require({p.relative_to(built).as_posix() for p in built.rglob('*') if p.is_file()} == paths,
            'built path set differs from declared projection')
    changed = set()
    for path in sorted(paths):
        original = checked(reference/path, ledger[path]['sha256'])
        expected = original
        if path in edits:
            members = [(e, e.data(original)) for e in bar(original)]
            expected = bytearray(original)
            for (entry, previous), payload in zip(members, configure_members(edits, path, members)):
                if payload != previous:
                    require(len(payload) == entry.size, 'configured member size changed')
                    expected[entry.offset:entry.offset+entry.size] = payload
                    changed.add((path, entry.ordinal))
        if report is not None:
            require(report['outputs'][path] == digest(expected), f'wrong declared fingerprint: {path}')
        require((built/path).read_bytes() == expected, f'configured output differs: {path}')
    require(changed == {(path, row['ordinal']) for path, row in edits.items()}, 'affected member set differs')
    print(f'{len(paths)} files verified, {len(changed)} changed members')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--built', type=Path, required=True)
    parser.add_argument('--config', type=Path, default=DEFAULT)
    parser.add_argument('--path', action='append', help='repeat for an explicit projection; default is all')
    args = parser.parse_args()
    try:
        check(args.reference, args.built, set(args.path or inventory()),
              resolve(json.loads(args.config.read_text(), object_pairs_hook=distinct)))
    except (ValueError, OSError) as exc:
        parser.exit(1, f'config check: {exc}\n')
