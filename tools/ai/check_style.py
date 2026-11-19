"""Exercise the installed rank and glow comparisons around each binary32 boundary."""
import argparse
import struct
from pathlib import Path

from common import offset
from formats import bar, require, selected
from project import checked, digest, inventory

MODEL = 'obj/P_EX020.mdlx'
PIN = '5494c8c0180eafffbad54222ac1deb7cab8a9ca3f478fd897309c97d11c824e6'


def comparison(script, pc, value):
    push, threshold, sub, test, branch, jump = struct.unpack_from('<HfHHHh', script, offset(pc))
    require((push, sub, branch) == (0x10, 0x56, 0x47), 'expected push.s/sub.s/beqz')
    if test == 0x195:
        condition = value < threshold
    elif test == 0x2d5:
        condition = value > threshold
    else:
        raise ValueError(f'unexpected sign test at {pc + 4}')
    return pc + 7 if condition else pc + 7 + jump


def rank(script, value):
    if value == 0:
        pc = 24775
    else:
        pc = 24784
        while pc <= 24864:
            target = comparison(script, pc, value)
            if target == pc + 7:
                pc = target
                break
            if target == 24878:
                pc = target
                break
            require(target == pc + 14, 'unexpected next rank branch')
            pc = target + 2
    push, result, store, slot = struct.unpack_from('<HIHH', script, offset(pc))
    require((push, store, slot) == (0, 0x41, 228), 'expected rank write')
    return result


def neighbors(value):
    bits, = struct.unpack('<I', struct.pack('<f', value))
    return [struct.unpack('<f', struct.pack('<I', bits + step))[0] for step in (-1, 0, 1)]


def check(nmc):
    data = checked(nmc / MODEL, inventory()[MODEL]['sha256'])
    script = selected(bar(data), 2, 3, 'dona').data(data)
    require(digest(script) == PIN, 'unexpected controller')
    require(struct.unpack_from('<Hh', script, offset(24773)) == (0x87, 7), 'zero-rank branch')
    require(rank(script, 0) == 0, 'zero rank')
    for i, threshold in enumerate((1000, 2500, 4000, 5500, 7000, 8500), 1):
        require([rank(script, v) for v in neighbors(threshold)] == [i, i+1, i+1], f'rank at {threshold}')
    require([comparison(script, 1090, v) for v in neighbors(5500)] == [1102, 1102, 1097], 'glow boundary')
    print('18 rank boundary cases, zero gauge and 3 Luminous Drive boundary cases passed')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--nmc', required=True, type=Path)
    check(p.parse_args().nmc)
