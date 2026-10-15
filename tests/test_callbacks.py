"""Reject callbacks that would feed an undefined exit status to the bridge."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'requires ARM compiler from full verification')
class CallbackContract(unittest.TestCase):
    def test_compile_rejects_legacy_void_update_and_wrong_init(self):
        sdk = Path(__file__).resolve().parents[2] / 'My32Blit_C/src/sdk'
        compiler = shutil.which('arm-none-eabi-gcc')
        self.assertIsNotNone(compiler)
        for definition, valid in (
            ('int update(uint32_t time) { (void)time; return 0; }', True),
            ('void update(uint32_t time) { (void)time; }', False),
            ('void init(void) {}', False),
        ):
            with self.subTest(definition=definition):
                result = subprocess.run(
                    [compiler, '-mcpu=cortex-m7', '-mthumb', '-DBLIT_APP_BUILD',
                     '-I' + str(sdk), '-I' + str(sdk.parent / 'utils'),
                     '-x', 'c', '-fsyntax-only', '-'],
                    input='#include "engine/engine.h"\n' + definition,
                    capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, valid, result.stderr)
                if not valid:
                    self.assertIn('conflicting types', result.stderr)
