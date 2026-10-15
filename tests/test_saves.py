import os
from pathlib import Path
import struct
import unittest
from tests.test_memory import ArmImage


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM save/file fixture')
class SaveContracts(unittest.TestCase):
    def setUp(self):
        self.image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'save.elf')
        self.image.instruction_budget = 5000000
        self.context('game_a')

    def word(self, name, value):
        self.image.cpu.mem_write(self.image.symbols[name], struct.pack('<I', value & 0xffffffff))

    def string(self, name, value):
        self.image.cpu.mem_write(self.image.symbols[name], value.encode() + b'\0')

    def context(self, name):
        self.string('save_identity', name)
        return self.image.call('save_context')

    def write(self, payload, slot=0):
        self.image.cpu.mem_write(self.image.symbols['save_input'], payload)
        self.word('save_size', len(payload)); self.word('save_slot', slot)
        return self.image.call('save_write')

    def read(self, size, slot=0):
        self.word('save_size', size); self.word('save_slot', slot)
        self.image.cpu.mem_write(self.image.symbols['save_output'], b'\xa5' * size)
        ok = self.image.call('save_read')
        return ok, bytes(self.image.cpu.mem_read(self.image.symbols['save_output'], size))

    def find(self, path):
        self.string('save_lookup', path)
        return self.image.call('save_find') - 1

    def corrupt(self, path, offset=20):
        index = self.find(path); self.assertGreaterEqual(index, 0)
        address = self.image.symbols['fs_data'] + index * 2048 + offset
        original = self.image.cpu.mem_read(address, 1)[0]
        self.image.cpu.mem_write(address, bytes([original ^ 1]))

    def test_two_games_two_slots_default_and_relaunch_are_independent(self):
        for game in ('game_a', 'game_b'):
            self.assertEqual(self.context(game), 1)
            for slot in (0, 1, -1):
                self.assertEqual(self.write((game + str(slot)).encode(), slot), 1)
        for game in ('game_b', 'game_a'):
            self.context(game)
            for slot in (0, 1, -1):
                payload = (game + str(slot)).encode()
                self.assertEqual(self.read(len(payload), slot), (1, payload))

    def test_identity_validation_locking_and_no_global_legacy_import(self):
        for bad in ('', '../x', 'a/b', '.', 'a.b', 'x' * 49):
            self.string('save_identity', bad)
            self.assertEqual(self.image.call('save_bind'), 0)
        self.string('save_identity', 'Stable_Game')
        self.assertEqual(self.image.call('save_bind'), 1)
        self.assertEqual(self.write(b'new'), 1)
        self.assertGreaterEqual(self.find('/save/stable_game/slot0.bsv'), 0)
        self.string('save_identity', 'other_game')
        self.assertEqual(self.image.call('save_bind'), 0)
        self.string('save_identity', 'STABLE_GAME')
        self.assertEqual(self.image.call('save_bind'), 1)
        self.string('save_lookup', '/save.dat')
        self.image.cpu.mem_write(self.image.symbols['save_input'], b'old')
        self.word('save_size', 3)
        self.assertEqual(self.image.call('save_seed'), 1)
        self.context('fresh_game')
        self.assertEqual(self.read(3), (0, b'\xa5' * 3))
        self.assertGreaterEqual(self.find('/save.dat'), 0)

    def test_corrupt_primary_recovers_backup_and_corrupt_both_preserves_destination(self):
        self.assertEqual(self.write(b'first'), 1)
        self.assertEqual(self.write(b'newer'), 1)
        self.corrupt('/save/game_a/slot0.bsv')
        self.assertEqual(self.read(5), (1, b'first'))
        self.corrupt('/save/game_a/slot0.bsv.bak')
        self.assertEqual(self.read(5), (0, b'\xa5' * 5))

    def test_invalid_envelope_length_version_slot_and_header_fail_safely(self):
        for offset in (0, 4, 6, 8, 12, 16):
            self.setUp(); self.assertEqual(self.write(b'payload'), 1)
            self.corrupt('/save/game_a/slot0.bsv', offset)
            self.assertEqual(self.read(7), (0, b'\xa5' * 7))
        self.setUp(); self.write(b'payload')
        index = self.find('/save/game_a/slot0.bsv')
        self.image.cpu.mem_write(self.image.symbols['fs_lengths'] + index * 4, struct.pack('<I', 26))
        self.assertEqual(self.read(7), (0, b'\xa5' * 7))
        for slot in (-2, 10):
            self.assertEqual(self.write(b'bad', slot), 0)
        self.word('save_size', 65537)
        self.assertEqual(self.image.call('save_write'), 0)

    def test_failed_staging_or_commit_recovers_previous_valid_save(self):
        for flag in ('fs_fail_open', 'fs_fail_close', 'fs_fail_mkdir', 'fs_short_write', 'fs_fail_unlink'):
            self.setUp(); self.write(b'first')
            self.word(flag, 1)
            self.assertEqual(self.write(b'newer'), 0)
            self.word(flag, 0)
            self.assertEqual(self.read(5), (1, b'first'))
        for rename_delta in (1, 2):
            self.setUp(); self.write(b'first')
            self.word('fs_fail_rename_at', self.image.read_word('fs_renames') + rename_delta)
            self.assertEqual(self.write(b'newer'), 0)
            self.word('fs_fail_rename_at', 0)
            self.assertEqual(self.read(5), (1, b'first'))

    def test_mid_payload_write_failure_keeps_previous_multichunk_save(self):
        first = b'a' * 1000
        self.assertEqual(self.write(first), 1)
        self.word('fs_fail_write_at', self.image.read_word('fs_writes') + 3)
        self.assertEqual(self.write(b'b' * 1000), 0)
        self.word('fs_fail_write_at', 0)
        self.assertEqual(self.read(1000), (1, first))

    def test_short_read_fails_and_remove_deletes_backup_and_staged_records(self):
        self.write(b'first'); self.write(b'newer')
        self.word('fs_short_read', 1)
        self.assertEqual(self.read(5), (0, b'\xa5' * 5))
        self.word('fs_short_read', 0)
        self.assertEqual(self.image.call('save_remove'), 1)
        self.assertEqual(self.read(5), (0, b'\xa5' * 5))
        self.assertEqual(self.find('/save/game_a/slot0.bsv.bak'), -1)

    def test_append_plus_write_preserves_all_writes_even_at_stale_offset(self):
        self.assertEqual(self.image.call('append_open', 6), 1)
        self.image.cpu.mem_write(self.image.symbols['save_input'], b'one')
        self.word('save_size', 3)
        self.assertEqual(self.image.call('append_write', 0), 3)
        self.assertEqual(self.image.call('append_close'), 1)
        self.assertEqual(self.image.call('append_open', 6), 1)
        self.image.cpu.mem_write(self.image.symbols['save_input'], b'two')
        self.assertEqual(self.image.call('append_write', 0), 3)
        self.assertEqual(self.image.call('append_write', 0), 3)
        self.assertEqual(self.image.call('append_close'), 1)
        index = self.find('/p4_log.txt')
        data = bytes(self.image.cpu.mem_read(self.image.symbols['fs_data'] + index * 2048, 9))
        self.assertEqual(data, b'onetwotwo')

    def test_app_switch_closes_the_file_pool(self):
        for _ in range(8):
            self.assertEqual(self.image.call('append_open', 6), 1)
        self.assertEqual(self.image.call('append_open', 6), 0)
        self.image.call('append_close_all')
        self.assertEqual(self.image.call('append_open', 6), 1)
