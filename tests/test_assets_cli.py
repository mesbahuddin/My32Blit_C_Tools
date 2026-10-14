from pathlib import Path
import unittest
from click.testing import CliRunner
from blit_assets import main


class AssetManifest(unittest.TestCase):
    def test_deterministic_globs_and_duplicate_symbol_failure(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path('b.bin').write_bytes(b'b'); Path('a.bin').write_bytes(b'a')
            Path('assets.yml').write_text('assets.c:\n  "*.bin": {name: "asset_{filename}"}\n')
            for output in ('one', 'two'):
                result = runner.invoke(main, ['--config', 'assets.yml', '--output', output])
                self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(Path('one/assets.c').read_bytes(), Path('two/assets.c').read_bytes())
            source = Path('one/assets.c').read_text()
            self.assertLess(source.index('asset_a'), source.index('asset_b'))
            Path('assets.yml').write_text('assets.c:\n  "*.bin": {name: same}\n')
            result = runner.invoke(main, ['--config', 'assets.yml', '--output', 'bad'])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn('b.bin: duplicate asset symbol same', result.output)

    def test_invalid_manifests_fail_with_file_context(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            Path('a.bin').write_bytes(b'a')
            for contents in ('[]', 'assets.c:\n  missing.png: image\n',
                             'assets.c:\n  a.bin: {name: "123bad"}\n',
                             'assets.c:\n  a.bin: {builder: unknown}\n',
                             'assets.c:\n  a.bin: [invalid]\n'):
                Path('assets.yml').write_text(contents)
                result = runner.invoke(main, ['--config', 'assets.yml', '--output', 'bad'])
                self.assertNotEqual(result.exit_code, 0)
                self.assertTrue('assets.yml' in result.output or 'a.bin' in result.output, result.output)
