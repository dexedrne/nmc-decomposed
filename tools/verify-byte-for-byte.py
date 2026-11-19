"""Compare installed game paths, checking both streams against the independently pinned ledger."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
from battle import TABLES, row_offsets
from formats import bar, require
from project import DATA, MODEL, check_manifest, inventory


def files(root, checkout=False):
    require(root.is_dir(), f'missing directory: {root}')
    names = set()
    for directory,dirs,children in os.walk(root):
        if Path(directory) == root and checkout and '.git' in dirs: dirs.remove('.git')
        for name in children:
            path = (Path(directory)/name).relative_to(root).as_posix()
            if checkout and path in ('mod.yml','icon.png','preview.png'): continue
            names.add(path)
    return names


def location(path, offset):
    if path.suffix.lower() in ('.bin','.bar','.ard','.mdlx'):
        data = path.read_bytes()
        if data.startswith(b'BAR\x01'):
            entries = bar(data)
            if offset < 16: return 'BAR header'
            if offset < 16+16*len(entries): return f'BAR directory ordinal {(offset-16)//16}'
            for e in entries:
                if e.offset <= offset < e.offset+e.size:
                    name = e.name.rstrip(b'\0').decode('latin1')
                    label = f'ordinal {e.ordinal} type {e.kind} {name} linked {e.link}'
                    if path.name == '00battle.bin' and name in TABLES:
                        for key,p in row_offsets(name,e.data(data)).items():
                            if p <= offset-e.offset < p+TABLES[name][0]: return f'{label} row {key}'
                    return label
            return 'BAR padding/tail'
        if path.name == DATA[0]: return f'teleport row {offset//4}'
    return 'file data/EOF'


def compare(expected, actual, record):
    hashes = [hashlib.sha256(),hashlib.sha256()]
    lengths = [0,0]
    first = None
    with expected.open('rb') as left, actual.open('rb') as right:
        while True:
            blocks = left.read(65536),right.read(65536)
            if not any(blocks): break
            if first is None and blocks[0] != blocks[1]:
                first = lengths[0]+next(i for i,(a,b) in enumerate(itertools.zip_longest(*blocks)) if a!=b)
            for i,block in enumerate(blocks):
                hashes[i].update(block)
                lengths[i] += len(block)
    if first is not None or any(h.hexdigest()!=record['sha256'] for h in hashes) or lengths != [int(record['bytes'])]*2:
        where = 'identical streams differ from pin' if first is None else f'first offset {first} ({location(expected,first)})'
        raise ValueError(f'{record["path"]}: {where}; reference {lengths[0]}, built {lengths[1]}, pinned {record["bytes"]} bytes')


def verify(args):
    ledger = inventory()
    scope = set(ledger)
    if args.subset: scope = set(DATA) if args.subset=='data' else {*DATA,MODEL}
    if args.path:
        require(all(n in ledger for n in args.path),'unknown verification path')
        scope = set(args.path)
    checkout = (args.reference/'mod.yml').is_file()
    if checkout: check_manifest(args.reference)
    refs = files(args.reference,checkout)
    if checkout:
        require(refs == set(ledger), f'reference checkout path mismatch: {sorted(refs ^ set(ledger))[:12]}')
        refs &= scope
    built = args.built
    if (built/'provenance.json').is_file() or (built/'mod.yml').is_file():
        require({p.name for p in built.iterdir()} == {'provenance.json','mod.yml','installed'}, 'unexpected mod folder contents')
        report = json.loads((built/'provenance.json').read_text())
        require(report['preset']=='nmc' and report['outputs']=={n:ledger[n]['sha256'] for n in scope},
                'provenance output pins mismatch')
        if 'subset' not in report:
            require(report.get('changes') == {} and list(report['outputs']) == list(ledger),
                    'unexpected overrides or install order')
        title = 'D1 reconstruction' if 'subset' in report else 'Nobody May Cry reconstruction'
        expected_map = ['title: '+title,'assets:']
        for n in report['outputs']:
            expected_map.extend([f'- name: {n}', '  method: copy', '  source:', f'  - name: installed/{n}'])
        require((built/'mod.yml').read_text().splitlines()==expected_map,'mod copy map mismatch')
        built = built/'installed'
    outputs = files(built)
    errors = []
    for label,found in [('reference',refs),('built',outputs)]:
        for name in sorted(scope-found): errors.append(f'{label} missing {name}')
        for name in sorted(found-scope): errors.append(f'{label} extra {name}')
    for name in sorted(scope & refs & outputs):
        try: compare(args.reference/name,built/name,ledger[name])
        except ValueError as e: errors.append(str(e))
    require(not errors,'\n'.join(errors))
    print(f'{len(scope)} matches, {sum(int(ledger[n]["bytes"]) for n in scope):,} bytes; zero missing, extra or different')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--built',type=Path,required=True)
    select = p.add_mutually_exclusive_group()
    select.add_argument('--subset',choices=['data','d1'])
    select.add_argument('--path',action='append')
    args = p.parse_args()
    try: verify(args)
    except (OSError,ValueError) as e: p.exit(1,f'verify: {e}\n')
