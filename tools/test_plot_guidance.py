#!/usr/bin/env python3
"""Synthetic tests, no server data or network needed."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import plot_guidance as pg


def preset():
    rows = [dict(identifier=str(i), enabled=i in (68, 73, 75, 77)) for i in range(67, 78)]
    prompts = [dict(r, name=pg.LABELS.get(r['identifier'], 'other'), role='system',
                    injection_position=0, system_prompt=False, marker=False) for r in rows]
    return dict(prompts=prompts, prompt_order=[dict(character_id=100001, order=rows)])


class GuidanceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'data' / 'account'
        self.preset = self.root / 'OpenAI Settings' / (pg.NAME + '.json')
        self.settings = self.root / 'settings.json'
        self.preset.parent.mkdir(parents=True)
        self.preset.write_text(json.dumps(preset()), encoding='utf8')
        self.settings.write_text(json.dumps(dict(oai_settings=dict(
            preset(), preset_settings_openai=pg.NAME, extra=123))), encoding='utf8')
        self.backup = self.root.parent.parent / 'before'

    def test_idempotent(self):
        pending = pg.plan(self.root)
        self.assertEqual(len(pending), 2)
        for path, old, new in pending:
            path.write_bytes(new)
            data = json.loads(new)
            if path == self.settings:
                self.assertEqual(data['oai_settings']['extra'], 123)
            cfg = data.get('oai_settings', data)
            for rows in (cfg['prompts'], cfg['prompt_order'][0]['order']):
                self.assertEqual([r['identifier'] for r in rows if r['enabled']], ['71', pg.ID, '77'])
        self.assertFalse(pg.plan(self.root))

    def test_other_preset(self):
        self.settings.write_text('{}')
        self.assertEqual([p for p, _, _ in pg.plan(self.root)], [self.preset])

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            pg.plan(self.root, '../other.json')
        cfg = preset()
        cfg['prompt_order'][0]['order'][0]['enabled'] = True
        with self.assertRaises(ValueError):
            pg.update_prompts(cfg)
        cfg = preset()
        pg.update_prompts(cfg)
        pg.entry(cfg['prompts'], pg.ID)['content'] += ' revised'
        with self.assertRaises(ValueError):
            pg.update_prompts(cfg)

    def test_world(self):
        rules = {'2': (pg.digest(b'old rule'), 'new rule')}
        item = dict(constant=True, content='description\n  - old rule\n')
        book = dict(entries={'2': item})
        with patch.object(pg, 'DIRECTIVES', rules):
            pg.update_book(book)
            pg.update_book(book)
            self.assertEqual(item['content'], 'description\n  - new rule\n')
            item['content'] = 'other'
            with self.assertRaises(ValueError):
                pg.update_book(book)

    @unittest.skipUnless(os.name == 'posix', 'POSIX ownership required')
    def test_restore(self):
        before = self.settings.read_bytes()
        pg.apply(self.root, pg.plan(self.root), self.backup)
        after = self.settings.read_bytes()
        self.settings.write_bytes(after + b'\n')
        with self.assertRaises(RuntimeError):
            pg.restore(self.root, self.backup)
        self.settings.write_bytes(after)
        pg.restore(self.root, self.backup)
        self.assertEqual(self.settings.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
