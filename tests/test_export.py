"""Verify the allowlist rejects additions, substitutions, links and encoded text."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

script = Path(__file__).resolve().parents[1]/'tools/check-export.py'
spec = importlib.util.spec_from_file_location('export_check', script)
scrub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scrub)


class Export(unittest.TestCase):
    def test_closed_content_list(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            root = Path(tmp)
            (root/'tools').mkdir()
            (root/'tools/check-export.py').write_text('# fixture\n')
            sample = root/'notes.md'
            sample.write_text('Reviewed text\n')
            pins = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in root.rglob('*') if p.is_file()}
            raw = json.dumps(pins).encode()
            (root/scrub.MANIFEST).write_bytes(raw)
            with patch.object(scrub, 'DIGEST', hashlib.sha256(raw).hexdigest()):
                scrub.check(root)
                extra = root/'untracked.md'
                extra.touch()
                with self.assertRaisesRegex(ValueError, 'unapproved file'):
                    scrub.check(root)
                extra.unlink()
                sample.write_text('unreviewed local identifier')
                with self.assertRaisesRegex(ValueError, 'content differs'):
                    scrub.check(root)
                sample.write_text('A'*96)
                with self.assertRaisesRegex(ValueError, 'unsafe text'):
                    scrub.check(root)
                sample.unlink()
                with self.assertRaisesRegex(ValueError, 'missing reviewed'):
                    scrub.check(root)
                sample.symlink_to(root/scrub.MANIFEST)
                with self.assertRaisesRegex(ValueError, 'link'):
                    scrub.check(root)
