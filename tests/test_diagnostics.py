import os
from pathlib import Path
import struct
import unittest
from tests.test_memory import ArmImage


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'full verification builds ARM diagnostics fixtures')
class Diagnostics(unittest.TestCase):
    def image(self):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'diagnostics.elf')
        image.instruction_budget = 15000000
        for pointer, target in (('blit_channels', 'internal_channels'), ('blit_audio_volume_ptr', 'internal_volume')):
            image.cpu.mem_write(image.symbols[pointer], struct.pack('<I', image.symbols[target]))
        self.assertEqual(image.call('diagnostic_start'), 1)
        return image

    def snapshot(self, image):
        self.assertEqual(image.call('diagnostic_snapshot', 72), 1)
        raw = bytes(image.cpu.mem_read(image.symbols['diagnostic_buffer'], 80))
        self.assertEqual(raw[72:], b'\xa5' * 8)
        return struct.unpack('<18I', raw[:72])

    def test_heap_peak_survives_shrink_and_failures_do_not_move_break(self):
        image = self.image()
        self.assertEqual(self.snapshot(image)[:8], (1, 72, 7, 4096, 0, 0, 4096, 0))
        self.assertEqual(image.call('diagnostic_adjust', 1024), 0x24001000)
        self.assertEqual(self.snapshot(image)[4:8], (1024, 1024, 3072, 0))
        image.call('diagnostic_adjust', -1024)
        self.assertEqual(image.call('diagnostic_adjust', 4097), 0xffffffff)
        self.assertEqual(self.snapshot(image)[4:8], (0, 1024, 4096, 1))

    def test_allocation_failures_exclude_zero_size_requests_and_queries_allocate_nothing(self):
        image = self.image()
        for kind in range(7):
            self.assertEqual(image.call('diagnostic_request', kind), 1)
        data = self.snapshot(image)
        self.assertEqual(data[8:11], (123, 456, 3))
        calls = image.read_word('diagnostic_malloc_calls')
        for _ in range(3): self.snapshot(image)
        self.assertEqual(image.read_word('diagnostic_malloc_calls'), calls)

    def test_pcm_capacity_drops_peak_and_one_empty_event_per_episode(self):
        image = self.image()
        image.call('diagnostic_tick', 20)
        self.assertEqual(self.snapshot(image)[11:], (4095, 0, 0, 0, 0, 0, 0))
        self.assertEqual(image.call('diagnostic_push', 5000), 4095)
        self.assertEqual(self.snapshot(image)[11:], (4095, 4095, 4095, 4095, 0, 905, 0))
        image.call('diagnostic_tick', 4096)
        self.assertEqual(self.snapshot(image)[11:], (4095, 0, 4095, 4095, 4095, 905, 1))
        image.call('diagnostic_tick', 100)
        self.assertEqual(self.snapshot(image)[17], 1)
        image.call('diagnostic_push', 3)
        image.call('diagnostic_tick', 4)
        self.assertEqual(self.snapshot(image)[17], 2)
        image.call('diagnostic_start')
        self.assertEqual(self.snapshot(image)[11:], (4095, 0, 0, 0, 0, 0, 0))

    def test_short_snapshot_request_preserves_buffer(self):
        image = self.image()
        for size in (0, 71):
            self.assertEqual(image.call('diagnostic_snapshot', size), 0)
            self.assertEqual(bytes(image.cpu.mem_read(image.symbols['diagnostic_buffer'], 80)), b'\xa5' * 80)

    def test_api_11_prefix_still_saves_and_rejects_unavailable_diagnostics(self):
        for mode in (0, 1, 2, 3, 4, 6, 8, 9):
            image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'bridge.elf')
            image.call('bridge_setup', mode)
            self.assertEqual(image.call('bridge_diagnostics', 72), 0, mode)
            self.assertEqual(image.read_word('bridge_diagnostic_calls'), 0, mode)
            self.assertEqual(image.call('bridge_caps', 4), 0, mode)
            if mode == 6:
                self.assertEqual(image.call('bridge_save', 1), 1)
                self.assertEqual(image.call('bridge_caps', 3), 1)

    def test_api_12_snapshot_is_bounded_and_negotiated(self):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'bridge.elf')
        image.call('bridge_setup', 7)
        self.assertEqual(image.call('bridge_caps', 4), 1)
        self.assertEqual(image.call('bridge_diagnostics', 71), 0)
        self.assertEqual(image.read_word('bridge_diagnostic_calls'), 0)
        self.assertEqual(image.call('bridge_diagnostics', 72), 1)
        raw = bytes(image.cpu.mem_read(image.symbols['bridge_diagnostic_buffer'], 80))
        self.assertEqual(struct.unpack_from('<2I', raw), (1, 72))
        self.assertEqual(struct.unpack_from('<I', raw, 48)[0], 123)
        self.assertEqual(raw[72:], b'\xa5' * 8)
