import io
import json
import pathlib
import struct
import unittest

from PIL import Image
from construct import ConstructError

from blit_font import process_image_font
from blit_map import tiled_to_binary
from core.struct_defs import blit_game, struct_blit_image

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
FORMATS = json.loads((FIXTURES / 'formats.json').read_text())


class FormatFixtures(unittest.TestCase):
    def test_sprite_decoders_match_independent_fixture_pixels(self):
        for fixture in FORMATS['sprites']:
            with self.subTest(encoding=fixture['encoding']):
                image = struct_blit_image.parse(bytes.fromhex(fixture['hex']))
                self.assertEqual(image.type, fixture['encoding'])
                self.assertEqual((image.data.width, image.data.height), (8, 2))
                self.assertEqual(list(image.data.pixels), fixture['pixels'])

    def test_sprite_encoders_match_independent_fixture_bytes(self):
        for fixture in FORMATS['sprites']:
            with self.subTest(encoding=fixture['encoding']):
                image = dict(type=fixture['encoding'], data=dict(
                    width=8, height=2,
                    palette=[dict(r=0, g=0, b=0, a=255),
                             dict(r=255, g=255, b=255, a=255)],
                    pixels=bytes(fixture['pixels'])))
                self.assertEqual(struct_blit_image.build(image), bytes.fromhex(fixture['hex']))

    def test_map_layer_order_empty_tile_and_transform(self):
        source = (FIXTURES / 'two_layers.tmx').read_text()
        actual = tiled_to_binary(source, empty_tile=255)
        expected = struct.pack('<4sHHHHHH', b'MTMX', 16, 2, 255, 2, 2, 2)
        expected += bytes([0, 255, 1, 2, 3, 2, 1, 0])
        expected += bytes([0, 0, 4, 0, 0, 0, 0, 0])
        self.assertEqual(actual, expected)

    def test_map_requires_16_bit_tiles_when_needed(self):
        source = '<map width="2" height="1"><layer id="1"><data encoding="csv">1,257</data></layer></map>'
        expected = struct.pack('<4sHHHHHHHH', b'MTMX', 16, 1, 0, 2, 1, 1, 0, 256)
        self.assertEqual(tiled_to_binary(source), expected)

    def test_legacy_package_header(self):
        package = blit_game.parse(bytes.fromhex(FORMATS['legacy_package_hex']))
        self.assertEqual(len(package.relo.relocs), 0)
        self.assertEqual(package.bin.value.render, 0x9000001D)
        self.assertEqual(package.bin.value.length, 0x9000001C)

    def test_image_font_matches_independent_columns(self):
        image = Image.new('1', (4, 8))
        for y in range(8):
            image.putpixel((2, y), 1)
            if y % 2 == 0:
                image.putpixel((3, y), 1)
        source = io.BytesIO()
        image.save(source, format='PNG')
        data, widths, width, height = process_image_font(source.getvalue(), 2, 8, 1, 1)
        actual = struct.pack('<4sBBBB', b'FONT', 2, width, height, 1)
        actual += bytes(widths) + bytes(data)
        self.assertEqual(actual, bytes.fromhex(FORMATS['font_hex']))

    def test_fixture_rejects_truncated_sprite_palette(self):
        raw = bytes.fromhex(FORMATS['sprites'][0]['hex'])
        with self.assertRaises(ConstructError):
            struct_blit_image.parse(raw[:20])
