import os
from pathlib import Path
import struct
import unittest

from tests.test_memory import ArmImage


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM input fixture')
class JoystickDpad(unittest.TestCase):
    def setUp(self):
        self.image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'input.elf')
        self.word('input_enabled', 1)

    def word(self, name, value):
        self.image.cpu.mem_write(self.image.symbols[name], struct.pack('<I', value))

    def sample(self, x=0, y=0, physical=0):
        self.word('input_physical', physical)
        self.word('input_y_bits', struct.unpack('<I', struct.pack('<f', y))[0])
        return self.image.call('input_sample', struct.unpack('<I', struct.pack('<f', x))[0])

    def test_physical_direction_does_not_latch_stick_in_hysteresis_band(self):
        for x, y, button in ((.39, 0, 2), (-.39, 0, 1), (0, .39, 8), (0, -.39, 4)):
            with self.subTest(button=button):
                self.assertEqual(self.sample(x, y), 0)
                self.assertEqual(self.sample(x, y, button), button)
                self.assertEqual(self.sample(x, y), 0)
                self.assertEqual(self.sample(x, y, 1 if button == 2 else 2), 1 if button == 2 else 2)
                self.assertEqual(self.sample(x, y), 0)

    def test_stick_hysteresis_remains_until_actual_release_threshold(self):
        self.assertEqual(self.sample(.46), 2)
        self.assertEqual(self.sample(.39), 2)
        self.assertEqual(self.sample(.34), 0)
        self.assertEqual(self.sample(-.46), 1)
        self.assertEqual(self.sample(-.39), 1)
        self.assertEqual(self.sample(-.34), 0)
        self.assertEqual(self.sample(.46, -.46), 6)
        self.assertEqual(self.sample(.34, -.34), 0)

    def test_decoupling_clears_synthesized_state_and_keeps_physical_buttons(self):
        self.assertEqual(self.sample(.46), 2)
        self.word('input_enabled', 0)
        self.assertEqual(self.sample(.39, physical=1), 1)
        self.word('input_enabled', 1)
        self.assertEqual(self.sample(.39), 0)
