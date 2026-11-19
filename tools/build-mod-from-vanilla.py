"""Build a complete OpenKH mod or an explicit data subset."""
import argparse
import json
import tempfile
import subprocess
from integration import assemble
from pathlib import Path
from formats import require
from project import DATA, MODEL, catalog, checked, destination, digest, inventory, recipe
from rebuild import worldpoint, battle, room, model


def build(args):
    if args.subset is None:
        return assemble(args)
    require(args.preset == 'nmc' and args.exp_multiplier == 1 and args.rank_thresholds is None,
            'configuration requires the complete build')
    reference = inventory()
    baseline = catalog('docs/inventory/baseline.tsv')
    root = args.vanilla.resolve()
    require(root.is_dir(),'vanilla root missing')
    require(not any(root.glob('*-hd-modlist.txt')) and not (root/'mod.yml').exists(),'applied/mod tree cannot be vanilla')
    scope = list(DATA)
    if args.subset in ('d1','regional-control'):
        require(args.assets is not None,'model needs a donor cache for geometry, texture and collision')
        scope.append(MODEL)
    limitations = ['File parity only: playable room, mission, motion, HD and native dependencies are outside this subset.']
    if args.subset == 'data':
        limitations.append(f'Custom enemy AI, geometry and collision omitted: {MODEL}')
    elif args.subset == 'regional-control':
        limitations.append(f'JP structural control for {MODEL}; clean PC source pending.')
    print('\n'.join(limitations))
    report = {'limitations':limitations,'preset':'nmc','subset':args.subset,'inputs':{},'outputs':{},'donors':[]}
    def load(name):
        pin = baseline[name]['base_sha256']
        require(pin, f'clean PC payload missing: {name}')
        report['inputs'][name] = pin
        source = root/name
        if (root/'kh2_first').is_dir():
            source = root/('kh2_'+baseline[name]['package'])/'original'/name
        return checked(source,pin)
    output = destination(args.out)
    require(not output.exists(), 'output already exists')
    for source in [root,args.assets,args.control]:
        if source is not None:
            require(not output.is_relative_to(source.resolve()), 'output overlaps input')
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)/'build'
        for name in scope:
            if name == DATA[0]: data = worldpoint(load(name),recipe('worldpoint'))
            elif name == DATA[1]: data = battle(load(name),recipe('battle'))
            elif name == DATA[2]: data = room(load,recipe('eh05'))
            else:
                r = recipe('M_EX760_RAW')
                if args.subset == 'regional-control':
                    require(args.control is not None,'regional-control requires --control DIR')
                    base = checked(args.control/name,r['control_sha256'])
                    report['inputs']['JP control/'+name] = r['control_sha256']
                else: base = load(name)
                data = model(base,args.assets,r)
                report['donors'] = r['donors']
            sha = digest(data)
            require(len(data)==int(reference[name]['bytes']) and sha==reference[name]['sha256'], f'{name}: output fingerprint mismatch')
            path = stage/'installed'/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            report['outputs'][name] = sha
        (stage/'mod.yml').write_text('title: D1 reconstruction\nassets:\n'+''.join(
            f'- name: {n}\n  method: copy\n  source:\n  - name: installed/{n}\n' for n in scope))
        (stage/'provenance.json').write_text(json.dumps(report,indent=2)+'\n')
        stage.rename(output)
    print(f'{args.subset}: {len(scope)} installed files in {output}')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('vanilla','assets','out','control'):
        p.add_argument('--'+name,type=Path,required=name in ('vanilla','out'))
    p.add_argument('--preset',choices=['nmc','standard-with-ltn-enemies'],required=True)
    p.add_argument('--exp-multiplier', type=int, default=1, help='scale enemy reward Experience')
    p.add_argument('--rank-thresholds', type=float, nargs=6)
    p.add_argument('--subset',choices=['data','d1','regional-control'])
    args = p.parse_args()
    try: build(args)
    except (ValueError,OSError,KeyError,subprocess.CalledProcessError) as e: p.exit(1,f'build: {e}\n')
