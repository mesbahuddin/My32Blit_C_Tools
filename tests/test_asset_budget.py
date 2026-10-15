import json
from pathlib import Path
import unittest
from click.testing import CliRunner
from PIL import Image
from blit_assets import main
from core.budget import asset_cost
from tests.test_sprites import sprite


class AssetBudget(unittest.TestCase):
    def test_costs_follow_encoding_and_palette_contract(self):
        for palette in (1, 3, 256):
            for encoding in ('RW', 'PK', 'RL'):
                raw = sprite(encoding, [0] * 33, palette)
                cost = asset_cost(raw, image=True)
                self.assertEqual(cost['encoded_bytes'], len(raw))
                self.assertEqual(cost['palette_entries'], palette)
                self.assertEqual(cost['decoded_pixel_bytes'], 33)
                self.assertEqual(cost['load_heap_bytes'], 0 if encoding == 'RW' else 33)
                self.assertEqual(cost['uncompressed_sprite_bytes'], 18 + 4 * palette + 33)
                self.assertEqual(cost['encoding'], encoding)
        # Raw files with coincidental sprite magic must not be classified as images.
        self.assertIsNone(asset_cost(b'SPRITEbad')['load_heap_bytes'])

    def test_manifest_reports_are_deterministic_and_do_not_change_payloads(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Image.new('RGBA', (9, 7), 'red').save('icon.png')
            Path('bytes.bin').write_bytes(b'abc')
            Path('assets.yml').write_text('assets.c:\n  icon.png: icon\nraw.bin:\n  type: raw\n  bytes.bin: data\n')
            for output in ('one', 'two'):
                result = runner.invoke(main, ['--config', 'assets.yml', '--output', output])
                self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(Path('one/asset-budget.json').read_bytes(), Path('two/asset-budget.json').read_bytes())
            report = json.loads(Path('one/asset-budget.json').read_text())
            image, raw = report['assets']
            self.assertEqual(image['decoded_pixel_bytes'], 63)
            self.assertEqual(raw['encoded_bytes'], 3)
            self.assertIsNone(raw['load_heap_bytes'])
            self.assertEqual(report['totals']['unknown_load_heap_assets'], 1)
            self.assertEqual(report['totals']['encoded_bytes'], image['encoded_bytes'] + 3)
            self.assertEqual(Path('one/raw.bin').read_bytes(), b'abc')
            self.assertEqual(Path('one/assets.c').read_bytes(), Path('two/assets.c').read_bytes())

    def test_custom_report_and_output_collision(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path('a.bin').write_bytes(b'a')
            Path('assets.yml').write_text('a.c:\n  a.bin: a\n')
            args = ['--config', 'assets.yml', '--output', 'out', '--report']
            result = runner.invoke(main, args + ['reports/cost.json'])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertTrue(Path('reports/cost.json').is_file())
            prior = Path('out/a.c').read_bytes()
            result = runner.invoke(main, args + ['out/a.c'])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn('conflicts with target', result.output)
            self.assertEqual(Path('out/a.c').read_bytes(), prior)
            for name in ('assets.yml', 'a.bin'):
                original = Path(name).read_bytes()
                result = runner.invoke(main, args + [name])
                self.assertNotEqual(result.exit_code, 0)
                self.assertIn('budget report conflicts', result.output)
                self.assertEqual(Path(name).read_bytes(), original)
            Image.new('RGBA', (1, 1), 'red').save('icon.png')
            Image.new('RGBA', (1, 1), 'red').save('palette.png')
            Path('assets.yml').write_text('a.c:\n  icon.png: {palette: palette.png}\n')
            original = Path('palette.png').read_bytes()
            result = runner.invoke(main, args + ['palette.png'])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn('conflicts with palette', result.output)
            self.assertEqual(Path('palette.png').read_bytes(), original)
