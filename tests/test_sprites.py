import os
from pathlib import Path
import struct
import unittest

from core.struct_defs import struct_blit_image, struct_blit_meta_standalone
from tests.test_memory import ArmImage


def sprite(encoding, pixels, palette_count=2):
    return struct_blit_image.build(dict(type=encoding, data=dict(width=len(pixels), height=1,
        palette=[dict(r=i, g=255-i, b=0, a=0 if i == 0 else 255) for i in range(palette_count)], pixels=bytes(pixels))))


class PythonSpriteBounds(unittest.TestCase):
    def test_round_trips_non_byte_aligned_pixels_and_palette_sizes(self):
        for palette in (1, 2, 3, 16, 17, 256):
            for length in (1, 3, 7, 9, 33):
                pixels = bytes(i % palette for i in range(length))
                for encoding in ('RW', 'PK', 'RL', None):
                    with self.subTest(palette=palette, length=length, encoding=encoding):
                        self.assertEqual(struct_blit_image.parse(sprite(encoding, pixels, palette)).data.pixels, pixels)

    def test_rejects_invalid_pixels_dimensions_and_truncated_streams(self):
        with self.assertRaises(ValueError):
            sprite('PK', [2], 2)
        raw = sprite('PK', [0, 1, 0])
        for bad in (raw[:-1], raw[:6] + b'ZZ' + raw[8:], raw[:12] + b'\0\0' + raw[14:]):
            with self.assertRaises(Exception):
                struct_blit_image.parse(bad)


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM sprite fixture')
class ArmSprites(unittest.TestCase):
    def image(self, raw):
        image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'sprite.elf')
        image.cpu.mem_write(image.symbols['sprite_input'], raw)
        image.cpu.mem_write(image.symbols['sprite_arena'], b'\xa5' * 4096)
        return image

    def test_actual_surface_loader_round_trips_all_encodings(self):
        for palette in (1, 2, 3, 17, 256):
            pixels = bytes(i % palette for i in range(33))
            for encoding in ('RW', 'PK', 'RL'):
                with self.subTest(palette=palette, encoding=encoding):
                    raw = sprite(encoding, pixels, palette)
                    image = self.image(raw)
                    self.assertEqual(image.call('sprite_test_load', len(raw)), 1)
                    self.assertEqual(bytes(image.call('sprite_test_pixel', i) for i in range(len(pixels))), pixels)
                    self.assertEqual(image.call('sprite_test_owned'), encoding != 'RW')
                    self.assertEqual(image.call('sprite_test_unload'), encoding != 'RW')
                    self.assertEqual(image.call('sprite_test_unload'), encoding != 'RW')
                    self.assertEqual(image.read_word('sprite_surface'), 0)

    def test_malformed_and_allocation_failure_leave_empty_surface_and_guards(self):
        raw = sprite('PK', [0, 1, 0])
        malformed = [raw[:-1], raw[:6] + b'ZZ' + raw[8:], raw[:12] + b'\0\0' + raw[14:],
                     raw[:-1] + b'\xff']
        # A 256-pixel RLE run in a three-pixel image must fail before writing.
        run = bytearray(raw[:26] + b'\xff\xc0')
        run[6:8] = b'RL'; struct.pack_into('<I', run, 8, len(run))
        malformed.append(bytes(run))
        for bad in malformed:
            image = self.image(bad)
            self.assertEqual(image.call('sprite_test_load', len(bad)), 0)
            self.assertEqual(image.read_word('sprite_surface'), 0)
            self.assertEqual(bytes(image.cpu.mem_read(image.symbols['sprite_arena'], 4096)), b'\xa5' * 4096)
        image = self.image(raw)
        image.cpu.mem_write(image.symbols['sprite_fail_alloc'], struct.pack('<I', 1))
        self.assertEqual(image.call('sprite_test_load', len(raw)), 0)
        self.assertEqual(image.read_word('sprite_surface'), 0)

    def test_palette_alpha_survives_decode_and_blit(self):
        for encoding in ('RW', 'PK', 'RL'):
            raw = sprite(encoding, [0, 1, 0], 2)
            image = self.image(raw)
            self.assertEqual(image.call('sprite_test_load', len(raw)), 1)
            self.assertEqual(image.call('sprite_test_blit'), 1)
            actual = bytes(image.cpu.mem_read(image.symbols['sprite_rgba'], 12))
            self.assertEqual(actual, bytes([0, 0, 0, 255, 1, 254, 0, 255, 0, 0, 0, 255]))
            self.assertEqual(image.call('sprite_test_palette_blit'), 1)
            self.assertEqual(bytes(image.cpu.mem_read(image.symbols['sprite_rgba'], 3)), b'\x09\x01\x09')
            opaque = bytearray(raw); opaque[21] = 255
            image = self.image(bytes(opaque))
            self.assertEqual(image.call('sprite_test_load', len(opaque)), 1)
            image.call('sprite_test_palette_blit')
            self.assertEqual(bytes(image.cpu.mem_read(image.symbols['sprite_rgba'], 3)), b'\x00\x01\x00')

    def test_metadata_uses_total_sprite_sizes_and_skips_filetypes(self):
        icon = struct_blit_image.parse(sprite('PK', [0, 1, 0]))
        splash = struct_blit_image.parse(sprite('RL', [1] * 7))
        raw = struct_blit_meta_standalone.build(dict(data=dict(checksum=0, date='', title='Fixture',
            description='', version='1', author='Test', category='demo', url='',
            filetypes=['png'], icon=icon, splash=splash)))
        image = self.image(raw)
        self.assertEqual(image.call('metadata_test_load', len(raw)), 1)
        self.assertEqual(image.call('metadata_test_icon_size'), len(struct_blit_image.build(icon)))
        self.assertEqual(image.call('metadata_test_splash_size'), len(struct_blit_image.build(splash)))
        self.assertEqual(bytes(image.cpu.mem_read(image.symbols['sprite_metadata'], 7)), b'Fixture')
        for cut in (8, 30, len(raw) - 1):
            self.assertEqual(image.call('metadata_test_load', cut), 0)

    def test_large_metadata_keeps_text_from_bounded_prefix(self):
        raw = struct_blit_meta_standalone.build(dict(data=dict(checksum=0, date='', title='Fixture',
            description='', version='1', author='Test', category='demo', url='', filetypes=[],
            icon=struct_blit_image.parse(sprite('PK', [0, 1, 0])),
            splash=struct_blit_image.parse(sprite('RW', [1] * 5000)))))
        image = self.image(raw[:4096])
        self.assertEqual(image.call('metadata_test_load', 4096), 0)
        self.assertEqual(image.call('metadata_test_prefix', 4096), 1)
        self.assertEqual(bytes(image.cpu.mem_read(image.symbols['sprite_metadata'], 7)), b'Fixture')
        self.assertGreater(image.call('metadata_test_icon_size'), 0)
        self.assertEqual(image.call('metadata_test_splash_size'), 0)
