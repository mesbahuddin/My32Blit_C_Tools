import binascii
from construct import (Adapter, Bytes, Checksum, Const, GreedyBytes, Int8ul,
                       Int16ul, Int32ub, Int32ul, Optional, PaddedString,
                       Prefixed, PrefixedArray, RawCopy, Rebuild, Struct, len_,
                       this)

from .compression import packers

class PaletteCountAdapter(Adapter):
    def _decode(self, obj, context, path):
        if obj == 0:
            obj = 256
        return obj

    def _encode(self, obj, context, path):
        if obj == 256:
            obj = 0
        return obj

class ImageSizeAdapter(Adapter):
    """
    Adds the header and type size to the size field.
    The size field itself is already counted.
    """
    def _decode(self, obj, context, path):
        return obj - 8

    def _encode(self, obj, context, path):
        return obj + 8

class ImageCompressor(Adapter):
    def validate(self, obj, encoded):
        data = obj['data']
        if obj.get('type') not in (None, 'RW', 'PK', 'RL'):
            raise ValueError('Unknown sprite encoding')
        if not 0 < data['width'] <= 32767 or not 0 < data['height'] <= 32767:
            raise ValueError('Invalid sprite dimensions')
        if not 1 <= len(data['palette']) <= 256:
            raise ValueError('Invalid sprite palette size')
        if not encoded or obj.get('type') == 'RW':
            pixels = data['pixels']
            if len(pixels) != self.num_pixels(obj):
                raise ValueError('Sprite pixel count does not match dimensions')
            if any(pixel >= len(data['palette']) for pixel in pixels):
                raise ValueError('Sprite pixel index exceeds palette')

    def bit_length(self, obj):
        """Compute the required bit length for image data.
        Uses the count of items in the palette to determine how
        densely we can pack the image data.
        """
        if obj.get('type', None) == "RW":
            return 8
        else:
            return max(1, (len(obj['data']['palette']) - 1).bit_length())

    def num_pixels(self, obj):
        return obj['data']['width'] * obj['data']['height']

    def _decode(self, obj, context, path):
        self.validate(obj, encoded=True)
        if obj['type'] != 'RW':
            obj['data']['pixels'] = packers[obj['type']].decompress(
                obj['data']['pixels'], self.bit_length(obj), self.num_pixels(obj)
            )
        self.validate(obj, encoded=False)
        return obj

    def _encode(self, obj, context, path):
        self.validate(obj, encoded=False)
        obj = obj.copy()   # we are going to mutate this, so make a deep copy
        obj['data'] = obj['data'].copy()
        bl = self.bit_length(obj)
        if obj.get('type', None) is None:
            all_comp = [(k, v.compress(obj['data']['pixels'], bl)) for k, v in packers.items()]
            best = min(all_comp, key=lambda x: len(x[1]))
            # Put the best type back into the object.
            obj['type'] = best[0]
            obj['data']['pixels'] = best[1]
        elif obj['type'] != 'RW':
            obj['data']['pixels'] = packers[obj['type']].compress(obj['data']['pixels'], bl)
        return obj

struct_blit_pixel = Struct(
    'r' / Int8ul,
    'g' / Int8ul,
    'b' / Int8ul,
    'a' / Int8ul
)

struct_blit_image_compressed = Struct(
    'header' / Const(b'SPRITE'),
    'type' / PaddedString(2, 'ASCII'),
    'data' / Prefixed(ImageSizeAdapter(Int32ul), Struct(
        'width' / Int16ul,
        'height' / Int16ul,
        'format' / Const(0x02, Int8ul),
        'palette' / PrefixedArray(PaletteCountAdapter(Int8ul), struct_blit_pixel),
        'pixels' / GreedyBytes,
    ), includelength=True)
)

struct_blit_image = ImageCompressor(struct_blit_image_compressed)

struct_blit_meta = Struct(
    'header' / Const(b'BLITMETA'),
    'data' / Prefixed(Int16ul, Struct(
        'checksum' / Checksum(
            Int32ul,
            lambda data: binascii.crc32(data),
            this._._.bin.data
        ),
        'date' / PaddedString(16, 'ascii'),
        'title' / PaddedString(25, 'ascii'),
        'description' / PaddedString(129, 'ascii'),
        'version' / PaddedString(17, 'ascii'),
        'author' / PaddedString(17, 'ascii'),
        Const(b'BLITTYPE'),
        'category' / PaddedString(17, 'ascii'),
        'url' / PaddedString(129, 'ascii'),
        'filetypes' / PrefixedArray(Int8ul, PaddedString(5, 'ascii')),
        'icon' / struct_blit_image,
        'splash' / struct_blit_image
    ))
)

struct_blit_meta_standalone = Struct(
    'header' / Const(b'BLITMETA'),
    'data' / Prefixed(Int16ul, Struct(
        'checksum' / Int32ul,
        'date' / PaddedString(16, 'ascii'),
        'title' / PaddedString(25, 'ascii'),
        'description' / PaddedString(129, 'ascii'),
        'version' / PaddedString(17, 'ascii'),
        'author' / PaddedString(17, 'ascii'),
        Const(b'BLITTYPE'),
        'category' / PaddedString(17, 'ascii'),
        'url' / PaddedString(129, 'ascii'),
        'filetypes' / PrefixedArray(Int8ul, PaddedString(5, 'ascii')),
        'icon' / struct_blit_image,
        'splash' / struct_blit_image
    ))
)

struct_blit_bin = Struct(
    'header' / Const(b'BLIT'),
    'render' / Int32ul,
    'update' / Int32ul,
    'init' / Int32ul,
    'length' / Int32ul,
    'bin' / Bytes((this.length & 0x0FFFFFFF) - 20)
)

struct_blit_relo = Struct(
    'header' / Const(b'RELO'),
    'relocs' / PrefixedArray(Int32ul, Struct(
        'reloc' / Int32ul
    ))
)

blit_game = Struct(
    'relo' / Optional(struct_blit_relo),
    'bin' / RawCopy(struct_blit_bin),
    'meta' / Optional(struct_blit_meta)
)
