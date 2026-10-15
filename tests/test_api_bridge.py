import os
from pathlib import Path
import struct
import unittest
from tests.test_memory import ArmImage


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds the production bridge fixture')
class ApiBridge(unittest.TestCase):
    def image(self, mode):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'bridge.elf')
        self.assertEqual(image.call('bridge_setup', mode), 0 if mode == 5 else 1)
        return image

    def test_old_invalid_or_missing_capabilities_fail_closed_without_global_save(self):
        for mode in (0, 2, 3, 4):
            image = self.image(mode)
            for function in ('bridge_save', 'bridge_load', 'bridge_remove'):
                self.assertEqual(image.call(function, 1), 0)
            self.assertEqual(image.read_word('bridge_open_calls'), 0)
            self.assertEqual(image.call('bridge_caps', 3), 0)
            self.assertEqual(image.call('bridge_optional_calls'), 1)
        self.image(5)

    def test_new_bridge_delegates_exact_slot_and_capabilities(self):
        image = self.image(1)
        self.assertEqual(image.call('bridge_caps', 3), 1)
        for function, slot in (('bridge_save', 1), ('bridge_load', 0), ('bridge_remove', 0xffffffff)):
            self.assertEqual(image.call(function, slot), 1)
            self.assertEqual(image.read_word('bridge_last_slot'), slot)
        self.assertEqual(bytes(image.cpu.mem_read(image.symbols['bridge_payload'], 8)), b'\x5a' * 8)
        self.assertEqual(image.read_word('bridge_open_calls'), 0)

    def test_input_sync_preserves_outputs_and_publishes_changes(self):
        image = self.image(1)
        self.assertEqual(image.call('bridge_tick', 2), 0)
        expected_v = struct.unpack('<I', struct.pack('<f', .6))[0]
        expected_b = struct.unpack('<I', struct.pack('<f', .4))[0]
        self.assertEqual(image.read_word('bridge_last_vibration'), expected_v)
        self.assertEqual(image.read_word('bridge_last_backlight'), expected_b)
        self.assertEqual(image.read_word('bridge_last_rgba'), 0xff090807)
        self.assertGreater(image.read_word('bridge_output_calls'), 0)
        address = image.symbols['blit_input']
        self.assertEqual(struct.unpack('<4I', image.cpu.mem_read(address, 16)), (2, 2, 0, 2))
        image.call('bridge_tick', 0)
        self.assertEqual(struct.unpack('<4I', image.cpu.mem_read(address, 16)), (0, 0, 2, 0))
        self.assertEqual(image.read_word('bridge_last_vibration'), expected_v)

    def test_nonzero_update_result_reaches_firmware_exit(self):
        image = self.image(1)
        image.cpu.mem_write(image.symbols['bridge_update_result'], struct.pack('<I', 1))
        self.assertEqual(image.call('bridge_tick', 0), 1)
        self.assertEqual(image.read_word('bridge_exit_calls'), 1)


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds production audio fixture')
class AudioLifecycle(unittest.TestCase):
    def test_reset_clears_callbacks_and_pcm_but_preserves_user_volume(self):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'audio.elf')
        for pointer, target in (('blit_channels', 'internal_channels'), ('blit_audio_volume_ptr', 'internal_volume')):
            image.cpu.mem_write(image.symbols[pointer], struct.pack('<I', image.symbols[target]))
        self.assertEqual(image.call('audio_prepare'), 3)
        self.assertEqual(image.call('audio_reset'), 0)
        self.assertEqual(image.call('audio_state'), 1)
