"""Exercise the real CMake/Ninja graph on disposable sources, never the user's files."""
from pathlib import Path
import os
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
import yaml
from blit import inspect_package
from blit_cmake import generate

TOOLS = Path(__file__).resolve().parents[1]
SDK = TOOLS.parent / 'My32Blit_C'


class DependencyManifest(unittest.TestCase):
    def test_invalid_or_missing_inputs_fail_during_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = root / 'assets.yml'
            for text in ('[]', 'assets.c:\n  missing.png: {}\n', '../escape.c: {}'):
                config.write_text(text)
                with self.assertRaises(ValueError):
                    generate(config, root / 'output', 'assets')

    def test_absolute_inputs_raw_outputs_palette_and_nested_glob(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'nested').mkdir()
            (root / 'nested/a.bin').write_bytes(b'a')
            (root / 'palette.png').write_bytes(b'p')
            config = root / 'assets.yml'
            config.write_text('bundle.raw:\n  type: raw\n  "nested/**/*.bin": {palette: palette.png}\n')
            content = generate(config, root / 'output', 'assets')
            self.assertIn((root / 'nested/a.bin').as_posix(), content)
            self.assertIn((root / 'palette.png').as_posix(), content)
            self.assertIn('GLOB_RECURSE', content)
            self.assertNotIn('bundle.h', content)
            self.assertIn('core/formatter.py', content)


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_APP_ELF'), 'requires full ARM verification')
class IncrementalBuild(unittest.TestCase):
    def test_audit_11_actual_incremental_assets_and_packages(self):
        # Keep artifacts next to the fresh verification build for diagnosis.
        root = Path(os.environ['BLIT_VERIFY_APP_ELF']).parent.parent / 'incremental'
        source, build, tools = root / 'source with spaces', root / 'build with spaces', root / 'tools'
        source.mkdir(parents=True)
        tools.mkdir()
        for file in TOOLS.glob('*.py'):
            shutil.copy2(file, tools / file.name)
        shutil.copytree(TOOLS / 'core', tools / 'core', ignore=shutil.ignore_patterns('__pycache__'))
        template = TOOLS.parent / 'My32Blit_C_Boilerplate'
        for name in ('game.c', 'syscalls.c', 'metadata.yml', 'assets.yml'):
            shutil.copy2(template / name, source / name)
        shutil.copytree(template / 'assets', source / 'assets')
        (source / 'CMakeLists.txt').write_text(
            f'cmake_minimum_required(VERSION 3.22)\nproject(my_game C ASM)\n'
            f'include("{SDK.as_posix()}/My32Blit_C.cmake")\n'
            'blit_executable(my_game "game.c;syscalls.c" "${CMAKE_CURRENT_SOURCE_DIR}/metadata.yml")\n'
            'blit_assets_yaml(my_game assets.yml)\n', encoding='utf-8')
        log = root / 'commands.log'

        def run(*args):
            result = subprocess.run(args, capture_output=True, text=True, errors='replace')
            with log.open('a', encoding='utf-8') as stream:
                stream.write(subprocess.list2cmdline(args) + '\n' + result.stdout + result.stderr)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        def rebuild():
            run('cmake', '--build', str(build), '-j', '4')
            report = inspect_package((build / 'my_game.blit').read_bytes(), 65536)
            self.assertTrue(report['valid'], report)
            return report

        def stamps():
            return tuple((build / name).stat().st_mtime_ns for name in
                         ('assets/assets.c', 'my_game.elf', 'my_game.bin', 'my_game.blit'))

        run('cmake', '-S', str(source), '-B', str(build), '-G', 'Ninja',
            f'-DCMAKE_TOOLCHAIN_FILE={SDK.as_posix()}/cmake/toolchains/gcc-arm-none-eabi.cmake',
            f'-DPython3_EXECUTABLE={sys.executable}', f'-DTOOLS_DIR={tools.as_posix()}',
            f'-DCMAKE_OBJCOPY={Path(shutil.which("arm-none-eabi-objcopy")).as_posix()}',
            '-DCMAKE_BUILD_TYPE=MinSizeRel')
        rebuild()
        initial = stamps()
        budget_path = build / 'assets/my_game_asset_budget.json'
        budget = json.loads(budget_path.read_text())
        self.assertGreater(budget['totals']['encoded_bytes'], 0)
        budget_stamp = budget_path.stat().st_mtime_ns
        rebuild()
        self.assertEqual(stamps(), initial, 'no-op build changed outputs')
        self.assertEqual(budget_path.stat().st_mtime_ns, budget_stamp)
        image = source / 'assets/no-image.png'
        with Image.open(image) as original:
            changed = original.convert('RGBA')
        changed.putpixel((0, 0), (255, 0, 255, 255))
        changed.save(image)
        rebuild()
        self.assertNotEqual(stamps()[0], initial[0], 'image edit failed to regenerate assets')
        self.assertNotEqual(stamps()[1], initial[1], 'image edit failed to relink')

        before = stamps()
        metadata = source / 'metadata.yml'
        cfg = yaml.safe_load(metadata.read_text(encoding='utf-8'))
        cfg['title'] = 'Incremental package test'
        cfg['splash'] = 'assets/no-image.png'
        metadata.write_text(yaml.safe_dump(cfg), encoding='utf-8')
        self.assertEqual(rebuild()['metadata']['title'], cfg['title'])
        self.assertEqual(stamps()[:3], before[:3], 'metadata edit rebuilt executable/assets')
        self.assertNotEqual(stamps()[3], before[3])

        # A metadata-only image exercises icon/splash dependencies independently
        # of compiled image assets.
        shutil.copy2(image, source / 'package.png')
        cfg['icon'] = {'file': 'package.png'}
        cfg['splash'] = 'package.png'
        metadata.write_text(yaml.safe_dump(cfg), encoding='utf-8')
        rebuild()
        before = stamps()
        Image.new('RGBA', (8, 8), (0, 255, 0, 255)).save(source / 'package.png')
        self.assertEqual(rebuild()['metadata']['icon'], [8, 8])
        self.assertEqual(stamps()[:3], before[:3])
        self.assertNotEqual(stamps()[3], before[3])

        # Manifest edit, then glob addition/removal with the YAML untouched.
        (source / 'raw').mkdir()
        (source / 'raw/one.bin').write_bytes(b'one')
        manifest = source / 'assets.yml'
        with manifest.open('a', encoding='utf-8') as stream:
            stream.write('\nextra.c:\n  "raw/**/*.bin": {name: "extra_{filename}"}\n')
        rebuild()
        extra = build / 'assets/extra.c'
        self.assertIn('extra_one', extra.read_text())
        (source / 'raw/two.bin').write_bytes(b'two')
        rebuild()
        self.assertIn('extra_two', extra.read_text())
        (source / 'raw/two.bin').unlink()
        rebuild()
        self.assertNotIn('extra_two', extra.read_text())
        (source / 'raw/nested').mkdir()
        (source / 'raw/nested/deep.bin').write_bytes(b'deep')
        rebuild()
        self.assertIn('extra_deep', extra.read_text())
        (source / 'raw/nested/deep.bin').unlink()
        rebuild()
        self.assertNotIn('extra_deep', extra.read_text())

        Image.new('RGBA', (1, 1), (255, 0, 0, 255)).save(source / 'sample.png')
        Image.new('RGBA', (2, 1), (255, 0, 0, 255)).save(source / 'palette.png')
        with manifest.open('a', encoding='utf-8') as stream:
            stream.write('\npalette_asset.c:\n  sample.png: {name: sample, palette: palette.png}\n')
        rebuild()
        palette_source = build / 'assets/palette_asset.c'
        before_palette = palette_source.read_bytes()
        Image.new('RGBA', (2, 1), (0, 0, 255, 255)).save(source / 'palette.png')
        rebuild()
        self.assertNotEqual(palette_source.read_bytes(), before_palette, 'palette edit ignored')

        before = stamps()
        with (tools / 'core/formatter.py').open('a', encoding='utf-8') as stream:
            stream.write('\n# Dependency verification edit\n')
        rebuild()
        self.assertNotEqual(stamps()[0], before[0], 'compiler module edit ignored')
        (build / 'my_game.blit').unlink()
        rebuild()
        (build / 'my_game.bin').unlink()
        rebuild()
        before = stamps()
        rebuild()
        self.assertEqual(stamps(), before, 'incremental graph never settles')
        budget_path.unlink()
        rebuild()
        self.assertTrue(budget_path.is_file(), 'deleted budget report was not regenerated')
