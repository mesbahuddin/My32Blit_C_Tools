from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

from PIL import Image
import yaml
from blit import inspect_package
from blit_new import generate_project, TOOLS

SDK = TOOLS.parent / 'My32Blit_C'


class GameGenerator(unittest.TestCase):
    def test_custom_metadata_literal_title_paths_and_stable_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'game with spaces'
            title = 'A "quote" @SAVE_ID@'
            generate_project(root, name='little_game', title=title, author='A & B',
                             save_id='Stable-ID', sdk=SDK)
            metadata = yaml.safe_load((root / 'metadata.yml').read_text(encoding='utf-8'))
            self.assertEqual(metadata['title'], title)
            self.assertEqual(metadata['author'], 'A & B')
            source = (root / 'game.c').read_text(encoding='utf-8')
            self.assertIn(json.dumps(title), source)
            self.assertIn('blit_set_save_identity("stable-id")', source)
            self.assertIn('int update(uint32_t time)', source)
            presets = json.loads((root / 'CMakePresets.json').read_text(encoding='utf-8'))
            self.assertTrue(presets['configurePresets'][0]['toolchainFile'].endswith('/cmake/32blit-app.toolchain'))
            with Image.open(root / 'assets/icon.png') as icon:
                self.assertEqual(icon.size, (8, 8))
            self.assertTrue((root / 'syscalls.c').is_file())

    def test_existing_directory_or_file_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / 'existing'
            target.mkdir()
            sentinel = target / 'game.c'
            sentinel.write_bytes(b'user source')
            with self.assertRaises(FileExistsError):
                generate_project(target, sdk=SDK)
            self.assertEqual(sentinel.read_bytes(), b'user source')
            self.assertEqual(list(target.iterdir()), [sentinel])
            target = root / 'existing_file'
            target.write_bytes(b'user file')
            with self.assertRaises(FileExistsError):
                generate_project(target, sdk=SDK)
            self.assertEqual(target.read_bytes(), b'user file')

    def test_invalid_arguments_fail_before_creating_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'new_game'
            for options in ({'name': '../escape'}, {'name': 'con'}, {'name': 'all'},
                            {'name': 'UpperCase'}, {'name': '1game'}, {'name': 'x' * 33},
                            {'title': 'x' * 26}, {'title': 'line\nbreak'}, {'title': '\u2603'},
                            {'author': 'x' * 18}, {'save_id': '../save'}, {'save_id': ''},
                            {'sdk': Path(temp) / 'missing-sdk'}):
                with self.subTest(options=options):
                    with self.assertRaises(ValueError):
                        generate_project(root, **{'sdk': SDK, **options})
                    self.assertFalse(root.exists())

    def test_cli_creates_default_project_and_reports_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'new_game'
            command = [sys.executable, '-B', str(TOOLS / 'blit_new.py'), str(target), '--sdk', str(SDK)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Created', result.stdout)
            metadata = yaml.safe_load((target / 'metadata.yml').read_text(encoding='utf-8'))
            self.assertEqual(metadata['title'], 'New Game')
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('destination already exists', result.stderr)

    def test_sdk_without_tracked_heap_support_is_rejected_before_creation(self):
        with tempfile.TemporaryDirectory() as temp:
            sdk = Path(temp) / 'old-sdk'
            for relative in ('My32Blit_C.cmake', 'cmake/32blit-app.toolchain', 'src/sdk/engine/app_callbacks.h'):
                path = sdk / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('')
            target = Path(temp) / 'new_game'
            with self.assertRaisesRegex(ValueError, 'diagnostics.h'):
                generate_project(target, sdk=sdk)
            self.assertFalse(target.exists())


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_APP_ELF'), 'full verification builds generated ARM project')
class GeneratedProjectBuild(unittest.TestCase):
    def test_presets_package_offsets_and_bounded_generated_heap(self):
        from tests.test_memory import ArmImage
        root = Path(os.environ['BLIT_VERIFY_APP_ELF']).parent.parent / 'generated project'
        generate_project(root, name='first_game', title='First "Game"', sdk=SDK)
        log = root.parent / 'generated-project.log'

        def run(command):
            result = subprocess.run(command, cwd=root, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors='replace')
            with log.open('a', encoding='utf-8') as stream:
                stream.write(subprocess.list2cmdline(command) + '\n' + result.stdout)
            self.assertEqual(result.returncode, 0, result.stdout)

        run(['cmake', '--preset', 'MinSizeRel', f'-DPython3_EXECUTABLE={Path(sys.executable).as_posix()}'])
        run(['cmake', '--build', '--preset', 'MinSizeRel', '-j', '4'])
        build = root / 'build/MinSizeRel'
        package = (build / 'first_game.blit').read_bytes()
        for offset in (0, 65536, 131072):
            report = inspect_package(package, offset)
            self.assertTrue(report['valid'], report)
            self.assertEqual(report['metadata']['title'], 'First "Game"')
            self.assertEqual(report['metadata']['icon'], [8, 8])

        # Execute the emitted syscalls source against production boundary
        # symbols: generation must never reintroduce the old unbounded heap.
        fixture = SDK / 'src/test/unit/memory'
        heap = build / 'generated-heap.elf'
        run(['arm-none-eabi-gcc', '-mcpu=cortex-m7', '-mthumb', '-O2', '-nostdlib',
             '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
             '-I' + str(SDK / 'src/sdk'), str(root / 'syscalls.c'),
             str(fixture / 'heap_fixture.c'), '-T' + str(fixture / 'heap_fixture.ld'),
             '-o', str(heap)])
        image = ArmImage(heap)
        start, end = image.symbols['__heap_start'], image.symbols['__heap_end']
        self.assertEqual(image.call('_sbrk', end - start), start)
        self.assertEqual(image.call('_sbrk', 1), 0xffffffff)
        self.assertEqual(image.read_word('memory_test_errno'), 12)
        self.assertEqual(image.call('_sbrk', start - end), end)
        self.assertEqual(image.call('_sbrk', -1), 0xffffffff)
