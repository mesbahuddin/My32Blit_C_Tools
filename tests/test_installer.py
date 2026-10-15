import os
from pathlib import Path
import struct
import unittest
import zlib

from tests.test_memory import ArmImage


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM installer fixture')
class StreamedInstaller(unittest.TestCase):
    def status(self, image):
        return [image.call('installer_test_status', field) for field in range(6)]

    def trace(self, image):
        count = image.read_word('installer_trace_count')
        data = bytes(image.cpu.mem_read(image.symbols['installer_trace'], count * 24))
        return list(struct.iter_unpack('<6I', data))

    def test_progress_stages_complete_in_order_and_stay_bounded(self):
        package, _, _ = self.package()
        image = self.image(package)
        self.assertEqual(image.call('installer_test_install'), 1)
        trace = self.trace(image)
        stages = [row[1] for i, row in enumerate(trace) if not i or row[1] != trace[i - 1][1]]
        self.assertEqual(stages, [0, 1, 2, 4, 5, 6, 7, 8])
        for i, row in enumerate(trace):
            self.assertLessEqual(row[3], row[4])
            if i and row[1] == trace[i - 1][1]:
                self.assertGreaterEqual(row[3], trace[i - 1][3])
        self.assertEqual(self.status(image), [0, 8, 0, 1, 1, 1])

    def test_failures_report_specific_cause_and_preserve_primary_error(self):
        package, _, _ = self.package()
        for flag, error, touched in [('installer_fail_read', 3, 0),
                ('installer_fail_seek', 3, 0), ('installer_fail_alloc', 8, 0),
                ('installer_fail_erase', 10, 1), ('installer_fail_write', 11, 1),
                ('installer_fail_readback', 12, 1), ('installer_corrupt_readback', 12, 1),
                ('storage_fail_close', 14, 1), ('storage_blocked', 1, 0)]:
            with self.subTest(flag=flag):
                image = self.image(package); self.flag(image, flag)
                self.assertEqual(image.call('installer_test_install'), 0)
                self.assertEqual(self.status(image)[2], error)
                self.assertEqual(self.status(image)[5], touched)
                self.assertNotEqual(self.status(image)[1], 8)
        image = self.image(package)
        self.flag(image, 'installer_fail_read'); self.flag(image, 'storage_fail_close')
        self.assertEqual(image.call('installer_test_install'), 0)
        self.assertEqual(self.status(image)[2], 3)

    def test_checksum_failure_is_read_only_and_retry_clears_error(self):
        package, _, _ = self.package(8)
        # Change the stored CRC, leaving relocation targets valid so this
        # exercises checksum rejection rather than earlier table validation.
        corrupt = bytearray(package); corrupt[-1] ^= 1
        image = self.image(corrupt)
        self.assertEqual(image.call('installer_test_install'), 0)
        self.assertEqual(self.status(image)[1:3], [2, 9])
        self.assertEqual(self.status(image)[5], 0)
        self.assertEqual(image.read_word('installer_erase_count'), 0)
        image.cpu.mem_write(image.symbols['installer_input'], bytes(package))
        self.assertEqual(image.call('installer_test_install'), 1)
        self.assertEqual(self.status(image)[2], 0)

    def package(self, count=3000):
        positions = [4, 8, 12, 16] + list(range(28, 28 + (count - 4) * 4, 4))
        size = positions[-1] + 4
        binary = bytearray(size)
        struct.pack_into('<4s4I4B2H', binary, 0, b'BLIT', 0x9000001d, 0x9000001d,
                         0x9000001d, 0x90000000 + size, 0, 0, 0, 0, 1, 0)
        for position in positions[4:]:
            struct.pack_into('<I', binary, position, 0x9000001c)
        table = [0x90000000 + p for p in positions]
        metadata = b'BLITMETA' + struct.pack('<HI', 4, zlib.crc32(binary))
        return b'RELO' + struct.pack('<I', count) + struct.pack(f'<{count}I', *table) + binary + metadata, binary, positions

    def image(self, package):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'installer.elf')
        image.instruction_budget = 50000000
        image.cpu.mem_write(image.symbols['installer_input'], bytes(package))
        image.cpu.mem_write(image.symbols['installer_size'], struct.pack('<I', len(package)))
        return image

    def flag(self, image, name, value=1):
        image.cpu.mem_write(image.symbols[name], struct.pack('<I', value))

    def test_actual_installer_streams_3000_relocations_through_4k_heap(self):
        package, binary, positions = self.package()
        for offset in (0, 0x10000, 0x20000):
            image = self.image(package)
            self.assertEqual(image.call('installer_test_install', offset), 1)
            expected = bytearray(binary)
            for position in positions:
                value = struct.unpack_from('<I', expected, position)[0]
                struct.pack_into('<I', expected, position, value + offset)
            self.assertEqual(bytes(image.cpu.mem_read(image.symbols['installer_output'], len(binary))), expected)
            self.assertEqual(image.read_word('installer_peak_request'), 4096)
            self.assertGreater(image.read_word('installer_watchdog_count'), 0)

    def test_invalid_tables_and_allocation_failure_never_erase(self):
        package, _, _ = self.package(8)
        invalid = [package[:7], package[:-1]]
        for position, value in ((8, 0x8ffffffc), (12, 0x90000004), (8, 0x90000005),
                                (8 + 8 * 4 + 28, 0x24000000)):
            data = bytearray(package); struct.pack_into('<I', data, position, value); invalid.append(data)
        for data in invalid:
            image = self.image(data)
            self.assertEqual(image.call('installer_test_install'), 0)
            self.assertEqual(image.read_word('installer_erase_count'), 0)
        for flag in ('installer_fail_alloc', 'installer_fail_read'):
            image = self.image(package); self.flag(image, flag)
            self.assertEqual(image.call('installer_test_install'), 0)
            self.assertEqual(image.read_word('installer_erase_count'), 0)

    def test_io_failures_never_report_success(self):
        package, _, _ = self.package(8)
        for flag in ('installer_fail_copy', 'installer_fail_erase', 'installer_fail_write',
                     'installer_fail_readback', 'installer_corrupt_readback', 'storage_fail_close'):
            image = self.image(package); self.flag(image, flag)
            self.assertEqual(image.call('installer_test_install'), 0)


    def test_read_only_preflight_accepts_good_package_without_erasing(self):
        package, _, _ = self.package()
        image = self.image(package)
        self.assertEqual(image.call('installer_test_validate'), 1)
        self.assertEqual(image.read_word('installer_erase_count'), 0)
        self.assertEqual(image.read_word('installer_write_count'), 0)
        self.assertEqual(image.read_word('storage_busy'), 0)

    def test_checksum_preflight_rejects_corrupt_legacy_and_missing_metadata(self):
        package, binary, _ = self.package(8)
        bad = bytearray(package); bad[-15] ^= 1
        for data in (bad, package[:-14], package[:-1], package[:-4] + b'\0' * 4):
            image = self.image(data)
            self.assertEqual(image.call('installer_test_install'), 0)
            self.assertEqual(image.read_word('installer_erase_count'), 0)

    def test_partial_copy_or_readback_failure_never_commits_magic(self):
        package, _, _ = self.package()
        for flag, value in (('installer_fail_write_at', 2), ('installer_fail_copy', 1),
                            ('installer_fail_readback', 1), ('installer_corrupt_readback', 1),
                            ('storage_fail_close', 1)):
            image = self.image(package); self.flag(image, flag, value)
            self.assertEqual(image.call('installer_test_install'), 0)
            magic = bytes(image.cpu.mem_read(image.symbols['installer_output'], 4))
            self.assertEqual(magic, b'\xff' * 4)
            self.assertEqual(image.read_word('installer_write_magic_count'), 0)
            self.assertEqual(image.read_word('storage_busy'), 0)

    def test_valid_magic_is_programmed_only_after_verification_and_context_guard(self):
        package, _, _ = self.package(8)
        image = self.image(package)
        self.assertEqual(image.call('installer_test_install'), 1)
        self.assertEqual(image.read_word('installer_write_magic_count'), 1)
        self.assertEqual(bytes(image.cpu.mem_read(image.symbols['installer_output'], 4)), b'BLIT')
        image = self.image(package); self.flag(image, 'storage_blocked')
        self.assertEqual(image.call('installer_test_install'), 0)
        self.assertEqual(image.read_word('installer_erase_count'), 0)


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM cache fixture')
class VerifiedAssetCache(unittest.TestCase):
    image = StreamedInstaller.image
    flag = StreamedInstaller.flag
    status = StreamedInstaller.status
    trace = StreamedInstaller.trace

    def test_cache_hit_and_refresh_report_distinct_stages(self):
        image = self.image(self.asset())
        self.assertEqual(self.install(image), 1)
        self.assertEqual(self.status(image), [1, 8, 0, 1, 1, 1])
        self.flag(image, 'installer_trace_count', 0)
        self.assertEqual(self.install(image), 1)
        self.assertEqual([row[1] for i, row in enumerate(self.trace(image))
            if not i or row[1] != self.trace(image)[i - 1][1]], [0, 2, 3, 8])
        self.assertEqual(self.status(image), [1, 8, 0, 1, 1, 0])

    def test_cache_failure_reports_write_and_record_errors(self):
        for flag, error in [('installer_fail_write', 11), ('storage_fail_record', 16),
                            ('installer_fail_erase', 10), ('installer_fail_readback', 12)]:
            image = self.image(self.asset()); self.flag(image, flag)
            self.assertEqual(self.install(image), 0)
            self.assertEqual(self.status(image)[2], error)
            self.assertEqual(image.read_word('storage_busy'), 0)
    def asset(self, size=9000):
        return bytes((i * 37 + i // 256) & 255 for i in range(size))

    def install(self, image, offset=0x800000):
        return image.call('cache_test_install', offset)

    def source(self, image, data):
        image.cpu.mem_write(image.symbols['installer_input'], bytes(data))
        self.flag(image, 'installer_size', len(data))

    def test_first_install_repeat_hit_and_same_header_content_change(self):
        data = self.asset(); image = self.image(data)
        self.flag(image, 'storage_mapped', 1)
        self.assertEqual(self.install(image), 1)
        self.assertEqual(image.read_word('cache_record_size'), 20)
        erased = image.read_word('installer_erase_count')
        self.assertEqual(self.install(image), 1)
        self.assertEqual(image.read_word('installer_erase_count'), erased)
        changed = bytearray(data); changed[5000] ^= 1
        self.source(image, changed)
        self.assertEqual(self.install(image), 1)
        self.assertGreater(image.read_word('installer_erase_count'), erased)
        self.assertEqual(bytes(image.cpu.mem_read(image.symbols['installer_output'], len(changed))), changed)
        self.assertEqual(image.read_word('storage_mapped'), 1)
        self.assertEqual(image.read_word('storage_busy'), 0)

    def test_size_changes_corrupt_flash_and_legacy_records_force_refresh(self):
        data = self.asset(); image = self.image(data)
        self.assertEqual(self.install(image, 0x1000000), 1)
        for change in ('size', 'flash', 'missing', 'version'):
            erased = image.read_word('installer_erase_count')
            if change == 'size': self.source(image, data[:-100])
            elif change == 'flash': image.cpu.mem_write(image.symbols['installer_output'] + 6000, b'broken')
            elif change == 'missing': self.flag(image, 'cache_record_size', 0)
            else: image.cpu.mem_write(image.symbols['cache_record_data'], b'OLD!')
            self.assertEqual(self.install(image, 0x1000000), 1)
            self.assertGreater(image.read_word('installer_erase_count'), erased)

    def test_cache_preflight_failures_do_not_erase(self):
        for flag in ('installer_fail_alloc', 'installer_fail_read', 'installer_short_read', 'storage_blocked', 'storage_fail_unlink'):
            image = self.image(self.asset()); self.flag(image, flag)
            self.assertEqual(self.install(image), 0)
            self.assertEqual(image.read_word('installer_erase_count'), 0)
        for offset, size in ((0, 100), (0x800001, 100), (0x1000000, 0x1000001), (0x800000, 0x800001), (0x800000, 0)):
            image = self.image(b''); self.flag(image, 'installer_size', size)
            self.assertEqual(self.install(image, offset), 0)
            self.assertEqual(image.read_word('installer_erase_count'), 0)

    def test_interruption_and_io_failures_leave_no_valid_cache_and_retry_recovers(self):
        for flag, value in (('installer_fail_copy', 1), ('installer_fail_write_at', 2),
                            ('installer_fail_erase', 1), ('installer_fail_readback', 1),
                            ('installer_corrupt_readback', 1), ('storage_fail_record', 1),
                            ('storage_fail_close', 1)):
            image = self.image(self.asset()); self.flag(image, flag, value)
            self.assertEqual(self.install(image), 0)
            self.assertEqual(image.read_word('cache_record_size'), 0)
            self.assertEqual(image.read_word('storage_busy'), 0)
            self.flag(image, flag, 0)
            self.assertEqual(self.install(image), 1)
            self.assertEqual(image.read_word('cache_record_size'), 20)

    def test_copy_crosses_sector_and_short_final_chunk(self):
        data = self.asset(65536 + 17); image = self.image(data)
        self.assertEqual(self.install(image), 1)
        self.assertEqual(image.read_word('installer_erase_count'), 2)
        self.assertEqual(bytes(image.cpu.mem_read(image.symbols['installer_output'], len(data))), data)


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM safety fixture')
class FlashWriteContext(unittest.TestCase):
    def test_production_guard_rejects_games_isr_callbacks_and_reentrancy(self):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'safety.elf')
        def word(name, value):
            image.cpu.mem_write(image.symbols[name], struct.pack('<I', value))
        # Fixture's pointer-valued initialized data is loaded at its RAM VMA.
        word('blit_channels', image.symbols['safety_channels'])
        self.assertEqual(image.call('safety_begin'), 1)
        self.assertEqual(image.call('safety_begin'), 0)
        image.call('safety_end')
        word('safety_app_mode', 1)
        self.assertEqual(image.call('safety_begin'), 1)
        image.call('safety_end')
        word('safety_app_mode', 2)
        self.assertEqual(image.call('safety_begin'), 0)
        word('safety_app_mode', 1)
        word('safety_ipsr', 15)
        self.assertEqual(image.call('safety_begin'), 0)
        word('safety_ipsr', 0)
        for callback in (0x08001235, 0x90001235):
            image.call('safety_callback', callback)
            self.assertEqual(image.call('safety_begin'), 0)
        image.call('safety_callback', 0)
        self.assertEqual(image.call('safety_begin'), 1)


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds production QSPI fixture')
class QspiDriver(unittest.TestCase):
    def image(self):
        return ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'qspi.elf')

    def word(self, image, name, value):
        image.cpu.mem_write(image.symbols[name], struct.pack('<I', value))

    def test_unaligned_pages_split_without_crossing_page_boundaries(self):
        image = self.image(); self.word(image, 'driver_length', 300)
        self.assertEqual(image.call('driver_write', 250), 0)
        self.assertEqual(image.read_word('driver_page_count'), 3)
        addresses = struct.unpack('<3I', image.cpu.mem_read(image.symbols['driver_page_addresses'], 12))
        lengths = struct.unpack('<3I', image.cpu.mem_read(image.symbols['driver_page_lengths'], 12))
        self.assertEqual(addresses, (250, 256, 512))
        self.assertEqual(lengths, (6, 256, 38))

    def test_page_command_transmit_and_poll_failure_stop_immediately(self):
        for flag, value in (('driver_fail_command_at', 2), ('driver_fail_transmit_at', 1), ('driver_fail_poll_at', 2)):
            image = self.image(); self.word(image, 'driver_length', 600); self.word(image, flag, value)
            self.assertNotEqual(image.call('driver_write'), 0)
            self.assertLessEqual(image.read_word('driver_page_count'), 1)

    def test_range_erase_read_and_map_failures_are_propagated(self):
        for offset, length in ((0x2000000, 1), (0, 0x2000001), (0xfffffff0, 32)):
            image = self.image(); self.word(image, 'driver_length', length)
            self.assertNotEqual(image.call('driver_write', offset), 0)
            self.assertEqual(image.read_word('driver_command_count'), 0)
        image = self.image()
        self.assertNotEqual(image.call('driver_erase', 1), 0)
        self.word(image, 'driver_fail_poll_at', 2)
        self.assertNotEqual(image.call('driver_erase', 0), 0)
        image = self.image(); self.word(image, 'driver_length', 16); self.word(image, 'driver_fail_receive', 1)
        self.assertNotEqual(image.call('driver_read', 0), 0)
        self.word(image, 'driver_fail_map', 1)
        self.assertNotEqual(image.call('driver_map'), 0)
