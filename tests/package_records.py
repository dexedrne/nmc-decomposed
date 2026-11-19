"""Exercise the CLI's encrypted records, HD alignment, 64-bit seeks and failures."""
import csv
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

script = Path(__file__).resolve().parents[1] / 'tools/egs_extract.py'
mask = bytes.fromhex('b7721219075dd38436e581d4e7ac5aee')
name = 'map/Å.map'
main = bytes(range(256)) * 10000
leaves = [('textures/-0.dds', b'A' * 2000, 1),
          ('-1.dds', bytes(range(237)) * 2, -1), ('-2.dds', b'PLAIN', -2)]


def encrypt(data):
    return bytes(x ^ mask[i % 16] if i < 256 else x for i, x in enumerate(data))


def aligned(data):
    return data + b'\xcd' * (-len(data) % 16)


with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as temp:
    root = Path(temp)
    pkg, hed, names = [root / n for n in ('test.pkg', 'test.hed', 'names.txt')]
    names.write_text(name + '\n', encoding='utf-8')
    stored = zlib.compress(main).ljust(16384, b'\0')
    seed = struct.pack('<4i', len(main), 3, len(stored), 0)
    headers = bytearray(seed)
    bodies = bytearray(encrypt(stored))
    expected = {'original/' + name: main}
    for leaf, data, mode in leaves:
        blob = zlib.compress(data) if mode > 0 else data
        headers.extend(struct.pack('<32s4i', leaf.encode(), 9999, 8888,
                                   len(data) - 4 if mode > 0 else len(data),
                                   len(blob) if mode > 0 else mode))
        padded = aligned(blob)
        bodies.extend(encrypt(padded) if mode > -2 else padded)
        expected['remastered/' + name + '/' + leaf] = data if mode > 0 else padded
    offset = 11 * 1024**3
    with pkg.open('wb') as f:
        f.seek(offset)
        f.write(headers + bodies)
    entry = struct.pack('<16sqii', hashlib.md5(name.encode()).digest(), offset,
                        len(headers) + len(bodies), len(main))
    hed.write_bytes(entry)

    def run(folder):
        return subprocess.run([sys.executable, str(script), '--pkg', str(pkg), '--hed', str(hed),
                               '--out', str(root / folder), '--names', str(names), '--list-found'],
                              capture_output=True, text=True)

    result = run('ok')
    assert result.returncode == 0 and result.stdout.splitlines() == [name], result
    with (root / 'ok/manifest.tsv').open() as f:
        rows = list(csv.DictReader(f, delimiter='\t'))
    assert [row['path'] for row in rows] == list(expected)
    for row in rows:
        data = expected[row['path']]
        assert (root / 'ok' / row['path']).read_bytes() == data
        assert int(row['size']) == len(data)
        assert row['sha256'] == hashlib.sha256(data).hexdigest()
        assert row['record_sha256'] == hashlib.sha256(entry + headers).hexdigest()

    names.write_text(name + '\nabsent\n', encoding='utf-8')
    mixed = run('mixed')
    assert mixed.returncode and 'NOT FOUND' in mixed.stderr and 'absent' in mixed.stderr
    assert (root / 'mixed/original' / name).read_bytes() == main
    names.write_text(name + '\n', encoding='utf-8')
    with pkg.open('r+b') as f:
        f.seek(offset + len(headers) + 2)
        f.write(bytes([0xff ^ mask[2]]))  # reserved DEFLATE block type
    bad = run('bad')
    assert bad.returncode and name in bad.stderr and 'DEFLATE' in bad.stderr
    assert list((root / 'bad').iterdir()) == []
    with pkg.open('r+b') as f:
        f.seek(offset + 16)
        f.write(b'../escape\0')
    bad = run('unsafe')
    assert bad.returncode and 'unsafe asset path' in bad.stderr
print('Passed encrypted, compressed, raw and padded HD outputs, sparse 11 GiB offset and error cases.')
