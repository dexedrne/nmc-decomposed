"""Resolve an NMC configuration and supply edits to the owning BAR writer."""
import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'ai'))
from enemy import ACTORS, configure
from check_style import MODEL, PIN, offset
from formats import require
from project import ROOT, digest

DEFAULT = ROOT / 'patches/config/nmc.json'
ENMP = 'ed55c41abb3e28bcd707238c9f5e62e5daeb45292a7d3f5a6a6ac81f663f0970'
RANKS = (1000, 2500, 4000, 5500, 7000, 8500)
RECOVERY = (500, 1500, 3000, 4500, 6000, 7500, 9000)


def distinct(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'duplicate JSON key')
    return result


def number(value, low, high):
    require(type(value) in (int, float) and low <= value <= high, 'threshold outside interval')
    rounded, = struct.unpack('<f', struct.pack('<f', value))
    require(math.isfinite(rounded) and rounded == value, 'threshold must be exact binary32')
    return rounded


def resolve(config):
    require(isinstance(config, dict) and config.keys() == {'preset', 'overrides'}
            and config['preset'] in ('nmc', 'standard-with-ltn-enemies'), 'unknown preset or missing overrides')
    opts = config['overrides']
    require(isinstance(opts, dict) and opts.keys() <= {'standard_ltn', 'rank_thresholds', 'glow_above', 'exp_multiplier'},
            'unknown override')
    selected = opts.get('standard_ltn', [])
    if config['preset'] == 'standard-with-ltn-enemies':
        require('standard_ltn' not in opts, 'preset already selects the enemy list')
        selected = [p for p, actor in ACTORS.items() if actor['category'] == 'enemy']
    require(isinstance(selected, list), 'standard_ltn needs a physical path list')
    edits = {}
    for path in selected:
        require(isinstance(path, str) and path in ACTORS and ACTORS[path]['category'] == 'enemy',
                f'unreviewed enemy {path}')
        require(path not in edits, f'duplicate enemy {path}')
        actor = ACTORS[path]
        edits[path] = dict(ordinal=int(actor['ordinal']), kind=3, name=actor['raw_name_hex'],
                           link=int(actor['link']), sha256=actor['sha256'], standard_ltn=True)
    ranks = opts.get('rank_thresholds', list(RANKS))
    require(isinstance(ranks, list) and len(ranks) == 6, 'six rank thresholds required')
    literals = {}
    for i, value in enumerate(ranks):
        value = number(value, RECOVERY[i], RECOVERY[i+1])
        require(value > RECOVERY[i], 'rank would change at recovery value')
        if value != RANKS[i]:
            literals[24784 + 16*i] = value
    glow = number(opts.get('glow_above', 5500), 0, 10000)
    require(glow < 10000, 'glow must be reachable below cap')
    if glow != 5500:
        literals[1090] = glow
    if literals:
        edits[MODEL] = dict(ordinal=2, kind=3, name='646f6e61', link=0, sha256=PIN, literals=literals)
    multiplier = opts.get('exp_multiplier', 1)
    require(type(multiplier) is int and 0 <= multiplier <= 65, 'enemy EXP multiplier must be an integer from 0 to 65')
    if multiplier != 1:
        edits['00battle.bin'] = dict(ordinal=8, kind=2, name='656e6d70', link=0, exp_multiplier=multiplier)
    return edits


def apply_member(edits, path, entry, payload):
    """Call on each member of a freshly reconstructed NMC file before packing."""
    edit = edits.get(path)
    if edit is None or entry.ordinal != edit['ordinal']:
        return payload
    if path == '00battle.bin':
        from battle import TABLES, row_offsets
        require((entry.kind, entry.name, entry.link) == (2, b'enmp', 0) and digest(payload) == ENMP,
                'enemy parameter member mismatch')
        field, fmt = TABLES['enmp'][1]['Experience']
        result = bytearray(payload)
        for start in row_offsets('enmp', payload).values():
            at = start + field
            value = struct.unpack_from(fmt, payload, at)[0] * edit['exp_multiplier']
            require(value <= 65535, 'enemy EXP overflow')
            struct.pack_into(fmt, result, at, value)
        return bytes(result)
    require((entry.kind, entry.name.hex(), entry.link, digest(payload)) ==
            (edit['kind'], edit['name'], edit['link'], edit['sha256']), f'member mismatch: {path}')
    if path != MODEL:
        return configure(path, payload, standard_ltn=True)
    result = bytearray(payload)
    for pc, value in edit['literals'].items():
        struct.pack_into('<f', result, offset(pc + 1), value)
    return bytes(result)


def configure_members(edits, path, members):
    """Return ordered payloads for one outer writer. Reject a missing selector."""
    members = list(members)
    edit = edits.get(path)
    if edit is not None:
        require(sum(entry.ordinal == edit['ordinal'] for entry, _ in members) == 1,
                f'missing or repeated configured ordinal: {path}')
    return [apply_member(edits, path, entry, payload) for entry, payload in members]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', nargs='?', type=Path, default=DEFAULT)
    args = parser.parse_args()
    try:
        print(json.dumps(resolve(json.loads(args.config.read_text(), object_pairs_hook=distinct)), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f'config: {exc}\n')
