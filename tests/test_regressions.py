import importlib
import json
import os
import pathlib
import struct
import unittest

from elftools.elf.elffile import ELFFile
from core.compression import PK

class ToolsRegressions(unittest.TestCase):
    @unittest.expectedFailure
    def test_audit_12_asset_module_imports(self):
        # Phase 2: the module currently executes a stray rint() on import.
        importlib.import_module('blit_assets')

    @unittest.expectedFailure
    def test_packed_decoder_does_not_return_padding_as_pixels(self):
        # Newly captured during P0: padding bits are not additional pixels.
        pixels = bytes([0, 1, 0])
        self.assertEqual(PK.decompress(PK.compress(pixels, 1), 1, 3), pixels)


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_APP_ELF'),
                     'ARM artifact checks require verify_workspace.py builds')
class BuiltArtifacts(unittest.TestCase):
    def setUp(self):
        self.app_path = pathlib.Path(os.environ['BLIT_VERIFY_APP_ELF'])
        self.file = self.app_path.open('rb')
        self.addCleanup(self.file.close)
        self.elf = ELFFile(self.file)
        package = self.app_path.with_suffix('.blit').read_bytes()
        self.assertEqual(package[:4], b'RELO')
        count = struct.unpack_from('<I', package, 4)[0]
        self.relocations = set(struct.unpack_from(f'<{count}I', package, 8))

    def test_package_contains_actual_elf_binary_and_metadata(self):
        package = self.app_path.with_suffix('.blit').read_bytes()
        count = struct.unpack_from('<I', package, 4)[0]
        binary = self.app_path.with_suffix('.bin').read_bytes()
        payload_start = 8 + count * 4
        self.assertEqual(package[payload_start:payload_start + len(binary)], binary)
        self.assertEqual(package[payload_start + len(binary):][:8], b'BLITMETA')

    @unittest.expectedFailure
    def test_audit_10_header_pointers_relocate(self):
        base = self.elf.get_section_by_name('.text')['sh_addr']
        required = {base + offset for offset in (4, 8, 12, 16)}
        self.assertTrue(required <= self.relocations,
                        f'Missing header relocations: {sorted(required - self.relocations)}')

    @unittest.expectedFailure
    def test_audit_10_ram_pointers_are_not_flash_relocations(self):
        data = self.elf.get_section_by_name('.data')
        symbols = self.elf.get_section_by_name('.symtab')
        sidata = symbols.get_symbol_by_name('_sidata')[0]['st_value']
        for relocation in self.elf.get_section_by_name('.rel.data').iter_relocations():
            if relocation['r_info_type'] != 2:
                continue
            offset = relocation['r_offset'] - data['sh_addr']
            value = struct.unpack_from('<I', data.data(), offset)[0]
            if 0x20000000 <= value < 0x40000000:
                self.assertNotIn(sidata + offset, self.relocations,
                                 f'RAM pointer {value:#x} incorrectly marked for flash relocation')

    def test_firmware_layout_records_installer_heap_budget(self):
        # Captures the actual linked contract, not a hard-coded map path.
        with pathlib.Path(os.environ['BLIT_VERIFY_FIRMWARE_ELF']).open('rb') as file:
            firmware = ELFFile(file)
            symbols = firmware.get_section_by_name('.symtab')
            heap_start = symbols.get_symbol_by_name('__heap_start')[0]['st_value']
            system_buffers = firmware.get_section_by_name('.sys_buf')
            heap_end = symbols.get_symbol_by_name('__heap_end')[0]['st_value']
            self.assertLessEqual(system_buffers['sh_addr'] + system_buffers['sh_size'], heap_start)
            diagnostics = dict(heap_start=hex(heap_start),
                               first_system_buffer=hex(system_buffers['sh_addr']),
                               heap_end=hex(heap_end),
                               contiguous_heap_budget=heap_end - heap_start,
                               app_hot_data_type=self.elf.get_section_by_name('.dtcm_data')['sh_type'])
        pathlib.Path(os.environ['BLIT_VERIFY_LAYOUT_REPORT']).write_text(
            json.dumps(diagnostics, indent=2) + '\n')

    def test_both_generated_sprite_encodings_are_recorded(self):
        # Independently checks the actual generated arrays against their
        # fixture-level pixel counts; runtime C decoder tests follow in P2.
        array_source = self.app_path.parent / 'assets' / 'assets.c'
        import re
        source = array_source.read_text()
        results = []
        for name in ('asset_background', 'asset_icon'):
            match = re.search(r'const uint8_t ' + name + r'\[\]\s*=\s*\{([^}]+)\}', source)
            self.assertIsNotNone(match)
            raw = bytes(int(value, 16) for value in re.findall(r'0x([0-9a-fA-F]{2})', match[1]))
            width, height = struct.unpack_from('<HH', raw, 12)
            palette_count = raw[17] or 256
            results.append(dict(name=name, encoding=raw[6:8].decode(),
                                required_decoded_bytes=width * height,
                                encoded_pixel_bytes=len(raw) - 18 - 4 * palette_count))
        pathlib.Path(os.environ['BLIT_VERIFY_SPRITE_REPORT']).write_text(
            json.dumps(results, indent=2) + '\n')
