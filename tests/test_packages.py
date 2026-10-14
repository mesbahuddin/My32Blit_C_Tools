import json
import binascii
import os
from pathlib import Path
import struct
import unittest

from blit import inspect_package
from tests.test_memory import ArmImage
from core.struct_defs import struct_blit_meta_standalone
from blit_build import get_empty_sprite


class PackageValidation(unittest.TestCase):
    def package(self):
        binary = struct.pack('<4s4I4B2H', b'BLIT', 0x9000001d, 0x9000001d,
                             0x9000001d, 0x90000020, 0, 0, 0, 0, 1, 0) + b'\x70\x47\0\0'
        return b'RELO' + struct.pack('<5I', 4, 0x90000004, 0x90000008, 0x9000000c, 0x90000010) + binary

    def test_valid_package_at_three_offsets(self):
        for offset in (0, 0x10000, 0x20000):
            self.assertTrue(inspect_package(self.package(), offset)['valid'])

    def test_rejects_truncation_duplicates_outside_ram_targets_and_bad_offsets(self):
        raw = self.package()
        bad = [raw[:7], raw[:20], raw[:-1]]
        for position, value in ((8, 0x90000005), (12, 0x90000004), (8, 0x90000020), (28, 0x24000000)):
            modified = bytearray(raw); struct.pack_into('<I', modified, position, value); bad.append(modified)
        for data in bad:
            self.assertFalse(inspect_package(data)['valid'])
        for offset in (-65536, 1, 0x800000):
            self.assertFalse(inspect_package(raw, offset)['valid'])

    def test_game_checksum_corruption_and_explicit_legacy_metadata_warning(self):
        package = self.package()
        fields = dict(checksum=binascii.crc32(package[24:]), date='', title='Fixture',
                      description='', version='1', author='Test', category='demo', url='',
                      filetypes=[], icon=get_empty_sprite(1, 1), splash=get_empty_sprite(1, 1))
        meta = struct_blit_meta_standalone.build(dict(data=fields))
        self.assertTrue(inspect_package(package + meta)['valid'])
        damaged = bytearray(package + meta); damaged[52] ^= 1
        report = inspect_package(damaged)
        self.assertFalse(report['valid'])
        self.assertIn('Game image checksum mismatch', report['errors'])
        fields['checksum'] = binascii.crc32(meta[14:])
        legacy = struct_blit_meta_standalone.build(dict(data=fields))
        report = inspect_package(package + legacy)
        self.assertTrue(report['valid'])
        self.assertTrue(any('Legacy metadata-only checksum' in warning for warning in report['warnings']))


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM package fixture')
class InstalledPackages(unittest.TestCase):
    def test_actual_packaged_startup_constructors_and_custom_pointers_at_three_offsets(self):
        root = Path(os.environ['BLIT_VERIFY_CPU_DIR'])
        raw = (root / 'package.blit').read_bytes()
        count = struct.unpack_from('<I', raw, 4)[0]
        relocs = struct.unpack_from(f'<{count}I', raw, 8)
        binary = raw[8 + 4 * count:]
        for offset in (0, 0x10000, 0x20000):
            with self.subTest(offset=offset):
                self.assertTrue(inspect_package(raw, offset)['valid'])
                image = ArmImage(root / 'package.elf', offset)
                installed = bytearray(binary)
                for address in relocs:
                    position = address - 0x90000000
                    value = struct.unpack_from('<I', installed, position)[0]
                    struct.pack_into('<I', installed, position, value + offset)
                image.cpu.mem_write(0x90000000 + offset, bytes(installed))
                for repeat in range(2):
                    for lo, hi in (('_sdata', '_edata'), ('_sbss', '_ebss'),
                                   ('_dtcm_start', '_dtcm_end'), ('_sdtcm_bss', '_edtcm_bss'),
                                   ('_ram_d2_start', '_ram_d2_end'), ('_sram_d2_bss', '_eram_d2_bss')):
                        image.cpu.mem_write(image.symbols[lo], b'\xa5' * (image.symbols[hi] - image.symbols[lo]))
                    self.assertEqual(image.call('do_init', offset), 1)
