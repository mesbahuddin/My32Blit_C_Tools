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


    def calibration_record(self, **changes):
        import zlib
        values = dict(magic=0xCA1B0003, min_x=0, max_x=65535, min_y=0, max_y=65535,
                      center_x=41000, center_y=32500, alpha=.15, decoupled=0, reserved=b"\0" * 3)
        values.update(changes)
        payload = struct.pack('<I6HfB3s', *values.values())
        return payload + struct.pack('<I', zlib.crc32(payload))

    def set_record(self, record):
        self.image.cpu.mem_write(self.image.symbols['input_calibration'], record)

    def axis(self, raw):
        return struct.unpack('<f', struct.pack('<I', self.image.call('input_axis', raw)))[0]

    def test_board_record_requires_crc_ranges_finite_filter_and_known_flags(self):
        record = self.calibration_record()
        self.set_record(record)
        self.assertEqual(self.image.call('input_calibration_valid'), 1)
        self.assertEqual(self.image.call('input_calibration_checksum'), struct.unpack('<I', record[-4:])[0])
        for changes in (dict(magic=0xCA1B0002), dict(center_x=0), dict(center_y=65535),
                        dict(min_x=42000), dict(max_y=32000), dict(alpha=float('nan')),
                        dict(alpha=float('inf')), dict(alpha=0), dict(alpha=1.01),
                        dict(decoupled=2), dict(reserved=b'abc')):
            with self.subTest(changes=changes):
                self.set_record(self.calibration_record(**changes))
                self.assertEqual(self.image.call('input_calibration_valid'), 0)
        for index in range(len(record)):
            damaged = bytearray(record)
            damaged[index] ^= 1
            self.set_record(bytes(damaged))
            self.assertEqual(self.image.call('input_calibration_valid'), 0)

    def test_calibrated_axis_is_quiet_at_center_and_reaches_both_limits(self):
        self.set_record(self.calibration_record())
        for raw in (40000, 40950, 41000, 41050, 42000):
            self.assertEqual(self.axis(raw), 0)
        self.assertEqual(self.axis(0), -1)
        self.assertEqual(self.axis(65535), 1)
        values = [self.axis(raw) for raw in range(0, 65536, 100)]
        self.assertEqual(values, sorted(values))
        self.assertLess(self.axis(35000), 0)
        self.assertGreater(self.axis(46000), 0)
