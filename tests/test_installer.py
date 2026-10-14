import os
from pathlib import Path
import struct
import unittest

from tests.test_memory import ArmImage


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM installer fixture')
class StreamedInstaller(unittest.TestCase):
    def package(self, count=3000):
        positions = [4, 8, 12, 16] + list(range(28, 28 + (count - 4) * 4, 4))
        size = positions[-1] + 4
        binary = bytearray(size)
        struct.pack_into('<4s4I4B2H', binary, 0, b'BLIT', 0x9000001d, 0x9000001d,
                         0x9000001d, 0x90000000 + size, 0, 0, 0, 0, 1, 0)
        for position in positions[4:]:
            struct.pack_into('<I', binary, position, 0x9000001c)
        table = [0x90000000 + p for p in positions]
        return b'RELO' + struct.pack('<I', count) + struct.pack(f'<{count}I', *table) + binary, binary, positions

    def image(self, package):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'installer.elf')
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
        for flag in ('installer_fail_copy', 'installer_fail_erase', 'installer_fail_write'):
            image = self.image(package); self.flag(image, flag)
            self.assertEqual(image.call('installer_test_install'), 0)
