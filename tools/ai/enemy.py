"""Opt-in Standard/LTN predicates for reviewed, hash-pinned NMC enemy members."""
import argparse
import csv
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from formats import bar, bdx_triggers, require
from project import ROOT, catalog, checked, digest, inventory

DOCS = ROOT / 'docs/ai'
READER_HASH = '623729c96dbecd7368b5d875d2cb8da5ba30a929ba803f1eade8ef520ff75daa'


def records(name):
    with (DOCS / name).open() as f:
        return list(csv.DictReader(f, delimiter='\t'))


ACTORS = {r['path']: r for r in records('enemy-actors.tsv')}
SITES = {}
for row in records('enemy-branches.tsv'):
    SITES.setdefault(row['routine_group'], []).append(row)


def offset(pc):
    return 16 + 2 * pc


def operands(member, pc):
    # Relative call, push integer, subtract, conditional jump.
    return struct.unpack_from('<HhHHHHHh', member, offset(pc - 6))


def configure(path, member, *, standard_ltn=False):
    """Apply only to physical paths selected by the caller. Default is exact NMC."""
    require(type(standard_ltn) is bool, 'standard_ltn must be a boolean')
    if not standard_ltn:
        return member
    actor = ACTORS.get(path)
    require(actor and actor['category'] == 'enemy', f'path outside enemy allowlist: {path}')
    require(digest(member) == actor['sha256'], f'unexpected enemy script: {path}')
    helper = int(actor['helper_pc'])
    require(digest(member[offset(helper):offset(helper + 16)]) == READER_HASH, 'reader mismatch')
    result = bytearray(member)
    # Ignore bit 1 locally. (slot & 0xfd) == 1 accepts exactly 1 and 3.
    struct.pack_into('<H', result, offset(helper + 12), 0xfd)
    for site in SITES[actor['routine_group']]:
        pc = int(site['branch_pc'])
        call, rel, push, value, high, sub, branch, disp = operands(member, pc)
        require(call == 0x108 and pc - 4 + rel == helper and
                (push, value, high, sub) == (0, 3, 0, 0x46) and
                branch == (0x47 if site['jump_if'] == '==' else 0x87) and
                pc + 2 + disp == int(site['jump_pc']), f'comparison mismatch: {path} PC {pc}')
        struct.pack_into('<H', result, offset(pc - 3), 1)
    return bytes(result)


def check_excluded_arms(src, group, site):
    for name, matches in [('match_pc', True), ('other_pc', False)]:
        pc = int(site[name])
        if group == 'tt01':
            if matches:
                opcode, package, trap, index = struct.unpack_from('<HIHH', src, offset(pc))
                require((opcode, package, trap >> 6, index) == (0, 7, 3, 80), 'tt01 package call')
            else:
                require(struct.unpack_from('<H', src, offset(pc))[0] == 0x89, 'tt01 package skip')
        elif group == 'P_EX020':
            # Both arms address the same seven fields relative to the command table.
            for i, expected in enumerate((727, 775, 823, 871, 10519, 10567, 10615)):
                push, where = struct.unpack_from('<HI', src, offset(pc + 11*i + 2))
                require(push == 0 and where == expected, 'item command offset')
                push, flag, trap, index = struct.unpack_from('<HIHH', src, offset(pc + 11*i + 6))
                require((push, flag, trap >> 6, index) == (0, 2 if matches else 0, 3, 69), 'item flag write')
        else:
            opcode, multiplier = struct.unpack_from('<HI', src, offset(pc))
            require(opcode == 0 and multiplier == (2 if matches else 5), 'player HP multiplier')


def check(reference, clean):
    ledger = inventory()
    baselines = catalog('docs/inventory/baseline.tsv')
    enemy = [r for r in ACTORS.values() if r['category'] == 'enemy']
    require((len(ACTORS), len(enemy), len({r['sha256'] for r in enemy})) == (97, 83, 59),
            'difficulty consumer coverage')
    counts = {'enemy': 0, 'room': 0, 'controller': 0}
    for path, actor in ACTORS.items():
        outer = checked(reference / path, ledger[path]['sha256'])
        entry = bar(outer)[int(actor['ordinal'])]
        require((entry.kind, entry.name.hex(), entry.link, entry.offset, entry.size) ==
                (3, actor['raw_name_hex'], int(actor['link']), int(actor['member_offset']),
                 int(actor['member_bytes'])), f'BAR selector: {path}')
        src = entry.data(outer)
        require(digest(src) == actor['sha256'] and configure(path, src) == src, f'default: {path}')
        group = actor['routine_group']
        helper = int(actor['helper_pc'])
        require(digest(src[offset(helper):offset(helper + 16)]) == READER_HASH, f'reader: {path}')
        signature = src[offset(helper):offset(helper + 16)]
        if actor['pc_package']:
            require(baselines[path]['package'] == actor['pc_package'], f'clean package: {path}')
            base = checked(clean / ('kh2_' + actor['pc_package']) / 'original' / path, actor['pc_outer_sha256'])
            scripts = [e.data(base) for e in bar(base) if e.kind == 3 and e.size]
            require(all(signature not in s for s in scripts), f'difficulty reader in clean file: {path}')
            require(actor['pc_control'] == ('reader absent' if scripts else 'no type 3'), f'clean control: {path}')
        else:
            require(baselines[path]['decision'] == 'addition' and actor['pc_control'] == 'added outer file',
                    f'addition status: {path}')
        sites = SITES[group]
        is_enemy = actor['category'] == 'enemy'
        if is_enemy:
            configured = configure(path, src, standard_ltn=True)
            changes = {i for i, (a, b) in enumerate(zip(src, configured)) if a != b}
            allowed = {offset(helper + 12), *(offset(int(s['branch_pc']) - 3) for s in sites)}
            require(len(configured) == len(src) and changes == allowed, f'edit bounds: {path}')
        else:
            for site in sites:
                check_excluded_arms(src, group, site)
            try:
                configure(path, src, standard_ltn=True)
            except ValueError as e:
                require('outside enemy allowlist' in str(e), str(e))
            else:
                raise ValueError(f'excluded consumer admitted: {path}')
        # Compare raw direct-call candidates with callback-aware instruction boundaries.
        calls = {int(s['branch_pc']) - 6 for s in sites}
        extra = {'M_EX500': {4576}, 'M_EX570': {3133}}.get(group, set())  # operand lookalikes
        require(all(pc != helper for _, pc in bdx_triggers(src)), f'reader is a trigger: {path}')
        candidates = set()
        words = (len(src) - 16) // 2
        for i in range(words - 1):
            opcode, rel = struct.unpack_from('<Hh', src, offset(i))
            if opcode & 0x0f == 8 and i + 2 + rel == helper:
                candidates.add(i)
            if opcode & 0xffcf in (0x07, 0x47, 0x87):
                require(i + 2 + rel != helper, f'jump directly to reader: {path} PC {i}')
            if i + 2 < words:
                wide, = struct.unpack_from('<i', src, offset(i + 1))
                require(opcode & 0x0f != 11 or i + 3 + wide != helper,
                        f'32-bit call to reader: {path} PC {i}')
                # A direct registered callback uses a pushed absolute word PC.
                require(opcode & 0x3f != 0 or wide != helper,
                        f'pushed reader address: {path} PC {i}')
        require(candidates == calls | extra, f'unreviewed helper caller: {path}')
        for site in sites:
            pc = int(site['branch_pc'])
            counts[actor['category']] += 1
            for data, slots in [(src, {int(site['compare_slot'])})] + ([(configured, {1, 3})] if is_enemy else []):
                call, rel, push, value, high, sub, branch, disp = operands(data, pc)
                require(call == 0x108 and pc - 4 + rel == helper and (push, high, sub) == (0, 0, 0x46)
                        and branch in (0x47, 0x87), f'unsupported comparison at {path}:{pc}')
                mask, = struct.unpack_from('<I', data, offset(helper + 12))
                for saved in range(256):
                    equal = ((saved & mask) - value == 0)
                    jump = equal if branch == 0x47 else not equal
                    observed = pc + 2 + (disp if jump else 0)
                    expected = int(site['match_pc'] if saved in slots else site['other_pc'])
                    require(observed == expected, f'{path} PC {pc} slot {saved}: {observed} != {expected}')
    require(counts == {'enemy': 234, 'room': 1, 'controller': 13}, 'comparison coverage')
    # Same enemy family, separate physical model without the difficulty helper.
    excluded = 'obj/M_EX760_RAW.mdlx'
    data = checked(reference / excluded, ledger[excluded]['sha256'])
    require(excluded not in ACTORS, 'RAW actor incorrectly admitted')
    require(all(signature not in m.data(data) for m in bar(data) if m.kind == 3), 'RAW control changed')
    dusk = 'obj/M_EX990.mdlx'
    outer = (reference / dusk).read_bytes()
    source = bar(outer)[int(ACTORS[dusk]['ordinal'])].data(outer)
    for invalid in (source[:-1], configure(dusk, source, standard_ltn=True)):
        try:
            configure(dusk, invalid, standard_ltn=True)
        except ValueError as e:
            require('unexpected enemy script' in str(e), str(e))
        else:
            raise ValueError('corrupt or previously configured Dusk was admitted')
    print('83 enemies, 59 payloads, 234 enemy branches, 14 excluded branches, 1 excluded enemy passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', required=True, type=Path)
    parser.add_argument('--clean', required=True, type=Path)
    args = parser.parse_args()
    try:
        check(args.reference, args.clean)
    except (ValueError, OSError) as exc:
        parser.exit(1, f'enemy check: {exc}\n')
