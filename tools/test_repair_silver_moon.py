import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import repair_silver_moon as moon


class RepairTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'data'
        self.file = self.root / 'sample' / 'settings.json'
        self.file.parent.mkdir(parents=True)
        self.backup = self.root.parent / 'backup'
        self.code = "(() => { const t={url: 'https://example.invalid/silver-moon.js',};})();"
        p = patch.object(moon, 'LOADERS', {moon.digest(self.code.encode())})
        p.start()
        self.addCleanup(p.stop)

    def settings(self, enabled=True, prefix='[metacognition]'):
        loader = {'enabled': enabled, 'content': self.code, 'data': {'keep': True}}
        return json.dumps({
            'power_user': {'reasoning': {'auto_parse': True, 'prefix': prefix, 'suffix': '</thinking>'}},
            'oai_settings': {
                'extensions': {'tavern_helper': {'scripts': [loader]}},
                'prompts': [{'content': '<thinking>\n[metacognition]'}],
            },
        }).encode()

    def test_no_effect_on_other_users_or_unknown_versions(self):
        for data in [b'{}', self.settings().replace(b'const t=', b'let t=')]:
            self.assertEqual(moon.patch(data, 'stub()', True)[0], data)
        with self.assertRaises(ValueError):
            moon.visual_module(b'wrong source')

    def test_preserve_switch_and_custom_parser(self):
        for enabled, prefix in [(False, '[metacognition]'), (True, '<custom>')]:
            new, count, _ = moon.patch(self.settings(enabled, prefix), 'stub()', True)
            self.assertEqual(count, 1)
            cfg = json.loads(new)
            self.assertEqual(cfg['power_user']['reasoning']['prefix'], prefix)
            obj = cfg['oai_settings']['extensions']['tavern_helper']['scripts'][0]
            self.assertEqual(obj['enabled'], enabled)
            self.assertEqual(obj['data'], {'keep': True})

    def test_backup_restore_and_idempotence(self):
        original = self.settings()
        self.file.write_bytes(original)
        pending, _ = moon.plan(self.root, 'stub()')
        self.assertEqual(self.file.read_bytes(), original)
        moon.apply(self.root, pending, self.backup)
        updated = self.file.read_bytes()
        self.assertEqual(json.loads(updated)['power_user']['reasoning']['prefix'], '<thinking>')
        self.assertEqual(moon.plan(self.root, 'stub()'), ([], 0))
        self.file.write_bytes(updated + b' ')
        with self.assertRaises(RuntimeError):
            moon.restore(self.root, self.backup)
        self.file.write_bytes(updated)
        moon.restore(self.root, self.backup)
        self.assertEqual(self.file.read_bytes(), original)

    def test_guard_concurrent_changes(self):
        self.file.write_bytes(self.settings())
        pending, _ = moon.plan(self.root, 'stub()')
        self.file.write_bytes(b'{}')
        with self.assertRaises(RuntimeError):
            moon.apply(self.root, pending, self.backup)
        self.assertEqual(self.file.read_bytes(), b'{}')


if __name__ == '__main__':
    unittest.main()
