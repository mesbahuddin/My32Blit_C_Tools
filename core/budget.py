"""Asset payload costs; excludes linker alignment and allocator/object overhead."""
from .struct_defs import struct_blit_image


def asset_cost(data, image=False):
    cost = dict(encoded_bytes=len(data), encoding=None, width=None, height=None,
                palette_entries=None, palette_bytes=None, decoded_pixel_bytes=None,
                load_heap_bytes=None, uncompressed_sprite_bytes=None,
                encoded_to_uncompressed_ratio=None)
    if image:
        sprite = struct_blit_image.parse(data)
        pixels = sprite.data.width * sprite.data.height
        palette_bytes = len(sprite.data.palette) * 4
        uncompressed = 18 + palette_bytes + pixels
        cost.update(encoding=sprite.type, width=sprite.data.width,
                    height=sprite.data.height, palette_entries=len(sprite.data.palette),
                    palette_bytes=palette_bytes, decoded_pixel_bytes=pixels,
                    load_heap_bytes=0 if sprite.type == 'RW' else pixels,
                    uncompressed_sprite_bytes=uncompressed,
                    encoded_to_uncompressed_ratio=round(len(data) / uncompressed, 6))
    return cost


def make_report(records):
    return dict(schema_version=1, assets=records, totals=dict(
        asset_count=len(records),
        encoded_bytes=sum(r['encoded_bytes'] for r in records),
        known_load_heap_bytes=sum(r['load_heap_bytes'] or 0 for r in records),
        unknown_load_heap_assets=sum(r['load_heap_bytes'] is None for r in records)))
