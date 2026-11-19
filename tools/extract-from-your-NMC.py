"""Import authenticated NMC donors into a fresh local cache."""
import argparse
import tempfile
import subprocess
from integration import import_assets
from pathlib import Path
from formats import bar, selected, require
from project import MODEL, checked, check_manifest, destination, digest, inventory, recipe


def extract(root,cache):
    check_manifest(root)
    archive = checked(root/MODEL, inventory()[MODEL]['sha256'])
    members = bar(archive)
    cache = destination(cache)
    cache.mkdir(parents=True,exist_ok=True)
    for donor in recipe('M_EX760_RAW')['donors']:
        entry = selected(members, donor['ordinal'], donor['kind'], donor['name'], donor['link'])
        data = entry.data(archive)
        sha = donor['sha256']
        require(entry.size == donor['size'] and digest(data) == sha, 'donor identity mismatch')
        path = cache/sha
        if path.exists():
            checked(path,sha)
        else:
            with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
                tmp.write(data)
            Path(tmp.name).replace(path)
    print(f'3 authenticated model members in {cache}')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nmc',type=Path,required=True)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--subset', choices=['d1'])
    args = p.parse_args()
    try: (extract if args.subset else import_assets)(args.nmc,args.cache)
    except (ValueError,OSError,subprocess.CalledProcessError) as e: p.exit(1,f'extract: {e}\n')
