import struct
import tempfile
import unittest
from pathlib import Path
from project import catalog
from battle import edit_table, row_offsets
from formats import bar, bdx_triggers, event_commands, message_index, programs, selected
from rebuild import worldpoint


class Formats(unittest.TestCase):
    def test_linked_bar_duplicate_and_padding(self):
        header = struct.pack('<4sIII',b'BAR\1',2,0,0)
        make = lambda link: struct.pack('<HH4sII',2,link,b'same',52,2)
        raw = header+make(0)+make(1)+bytes(4)+b'xy'
        es = bar(raw)
        self.assertEqual(selected(es,1,2,'same',1).data(raw),b'xy')
        with self.assertRaises(ValueError): selected(es,1,2,'same',0)
        with self.assertRaises(ValueError): bar(raw[:-1])

    def test_table_tail_and_duplicate_ids(self):
        raw = struct.pack('<II',2,2)+bytes(48)+b'tail'
        patched = edit_table('przt',raw,{'set':[['SmallHpOrbs',9,'1']]})
        self.assertEqual(row_offsets('przt',raw),{'0':8,'1':32})
        self.assertEqual(patched,raw[:34]+bytes([9])+raw[35:])
        with self.assertRaises(ValueError): row_offsets('przt',raw[:45])

    def test_ard(self):
        self.assertEqual(programs(struct.pack('<hHhH',4,4,-1,0)),[(4,b'')])
        self.assertEqual(list(event_commands(struct.pack('<HHH',4,9,0))),[(9,b'')])
        with self.assertRaises(ValueError): programs(struct.pack('<hH',4,3))
        with self.assertRaises(ValueError): list(event_commands(bytes([8,0,0,0])))

    def test_bdx(self):
        raw = bytes(28)+struct.pack('<iiiiH',3,14,0,0,0)
        self.assertEqual(bdx_triggers(raw),[(3,14)])
        with self.assertRaises(ValueError): bdx_triggers(raw[:28]+struct.pack('<ii',3,100)+raw[36:])

    def test_message_offsets_preserve_suffix(self):
        raw = struct.pack('<IIIIII',1,2,99,24,100,25)+b'xyz\0'
        self.assertEqual(message_index(raw),[(99,24),(100,25)])
        with self.assertRaises(ValueError): message_index(raw[:24])

    def test_duplicate_normalized_paths(self):
        with tempfile.NamedTemporaryFile(dir=Path(__file__).parent) as stream:
            stream.write(b'path\nobj/Example\nobj/example\n')
            stream.flush()
            with self.assertRaisesRegex(ValueError,'duplicate path'): catalog(Path(stream.name))

    def test_flat(self):
        r = dict(rows=2,row=1,field='AreaId',**{'from':0,'to':3})
        self.assertEqual(worldpoint(bytes(16),r),bytes(5)+bytes([3,0,0]))
        with self.assertRaises(ValueError): worldpoint(bytes(7),r)
