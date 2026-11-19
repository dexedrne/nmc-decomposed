"""Synthetic guards for portable manifests and enemy reward configuration."""
import csv
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from battle import TABLES
from config import preset
from formats import Member
from project import digest, package_manifest


class Integration(unittest.TestCase):
    def test_relocated_package(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            path = Path(tmp)/'manifest.tsv'
            def sample(directory, record):
                with path.open('w') as out:
                    writer = csv.writer(out, delimiter='\t')
                    writer.writerow(('path', 'size', 'sha256', 'hed', 'pkg', 'record_sha256'))
                    writer.writerow(('original/sample', 3, digest(b'abc'), directory+'p.hed',
                                     directory+'p.pkg', digest(record)))
                return package_manifest(path)[1]
            first = sample('game/', b'header')
            self.assertEqual(first, sample('elsewhere/', b'header'))
            self.assertNotEqual(first, sample('game/', b'changed'))

    def test_reward_multiplier(self):
        size, fields = TABLES['enmp']
        raw = bytearray(struct.pack('<II', 0, 2) + bytes(2*size))
        at = 8 + fields['Experience'][0]
        struct.pack_into('<H', raw, at, 30)
        entry = Member(8, 2, 0, b'enmp', 0, len(raw))
        edits = preset.resolve({'preset':'nmc', 'overrides':{'exp_multiplier':2}})
        with patch.object(preset, 'ENMP', digest(raw)):
            changed = preset.apply_member(edits, '00battle.bin', entry, raw)
            expected = raw.copy()
            struct.pack_into('<H', expected, at, 60)
            self.assertEqual(changed, expected)
        for value in (-1, 66, True, 1.5):
            with self.assertRaises(ValueError):
                preset.resolve({'preset':'nmc', 'overrides':{'exp_multiplier':value}})
