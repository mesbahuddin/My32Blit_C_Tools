import io
import pathlib
import click
from PIL import Image
from core.palette import Colour, Palette
from core.struct_defs import struct_blit_image
from core.formatter import write_c_header, write_c_source

def image_to_sprite(data, palette=None, transparent=None, strict=False, packed=True, compress=False):
    if palette is None:
        palette = Palette()
    else:
        palette = Palette(palette)
    
    if transparent is not None:
        transparent = Colour(transparent)
        palette.set_transparent_colour(*transparent)
        
    # Since we already have bytes, we need to pass PIL an io.BytesIO object
    image = Image.open(io.BytesIO(data)).convert('RGBA')
    image = palette.quantize_image(image, transparent=transparent, strict=strict)
    
    return struct_blit_image.build({
        'type': None if packed else 'RW',  # None means let the compressor decide
        'data': {
            'width': image.size[0],
            'height': image.size[1],
            'palette': palette.tostruct(),
            'pixels': image.tobytes(),
        },
    })

@click.command()
@click.option('--input', 'input_file', type=click.Path(exists=True, path_type=pathlib.Path), required=True, help='Input image file')
@click.option('--out-c', type=click.Path(path_type=pathlib.Path), help='Output .c file')
@click.option('--out-h', type=click.Path(path_type=pathlib.Path), help='Output .h file')
@click.option('--out-raw', type=click.Path(path_type=pathlib.Path), help='Output raw binary file')
@click.option('--name', type=str, help='Symbol name for C output')
@click.option('--palette', type=click.Path(exists=True, path_type=pathlib.Path), help='Palette file')
@click.option('--transparent', type=str, help='Transparent color (R,G,B or hex)')
@click.option('--packed/--no-packed', default=True, help='Use PK/RL compression')
@click.option('--compress/--no-compress', default=False, help='Enable automatic compression selection')
@click.option('--strict/--no-strict', default=False, help='Strict palette matching')
def main(input_file, out_c, out_h, out_raw, name, palette, transparent, packed, compress, strict):
    """Convert images to 32Blit SPRITE format."""
    with open(input_file, 'rb') as f:
        data = f.read()
    
    sprite_data = image_to_sprite(data, palette, transparent, strict, packed)
    
    if out_raw:
        pathlib.Path(out_raw).write_bytes(sprite_data)
        print(f"Saved raw binary to {out_raw}")
        
    if out_c and out_h:
        if not name:
            name = pathlib.Path(input_file).stem
        write_c_header(out_h, [name])
        write_c_source(out_c, pathlib.Path(out_h).name, {name: sprite_data})
        print(f"Saved C source to {out_c} and header to {out_h}")

if __name__ == '__main__':
    main()
