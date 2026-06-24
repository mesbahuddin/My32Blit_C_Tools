import io
import struct
import pathlib
import click
from PIL import Image
from core.formatter import write_c_header, write_c_source

def process_image_font(data, num_chars, height, horizontal_spacing, space_width):
    image = Image.open(io.BytesIO(data)).convert('1')
    w, h = image.size
    rows = 1
    cols = num_chars

    if height != 0 and height != h:
        rows = h // height
        cols = num_chars // rows

    char_width = w // cols
    char_height = h // rows

    font_data = []
    font_widths = []

    for c in range(0, num_chars):
        char_w = 0
        char_col = c % cols
        char_row = c // cols

        for x in range(0, char_width):
            byte = 0
            for y in range(0, char_height):
                bit = y % 8
                if bit == 0 and y > 0:
                    font_data.append(byte)
                    byte = 0
                
                # Check pixel (0 = black/empty in '1' mode if not inverted, but typically fonts are white on black)
                # PIL '1' mode: 0 is black, 255 is white.
                if image.getpixel((x + char_col * char_width, y + char_row * char_height)) != 0:
                    byte |= 1 << bit
                    if x + 1 > char_w:
                        char_w = x + 1
            font_data.append(byte)

        if c == 0:  # space
            font_widths.append(space_width)
        else:
            font_widths.append(char_w + horizontal_spacing)

    return font_data, font_widths, char_width, char_height

def process_ft_font(data, num_chars, base_char, height):
    try:
        import freetype
    except ImportError:
        raise ImportError("freetype-py is required for TTF font support. Install with 'pip install freetype-py'")

    if height == 0:
        raise ValueError("Height must be specified for TTF font files")

    face = freetype.Face(io.BytesIO(data))
    face.set_pixel_sizes(0, height)

    char_width = 0
    char_height = 0
    min_y = height
    font_widths = []

    # measure
    for c in range(0, num_chars):
        face.load_char(c + base_char, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_MONO)
        font_widths.append(face.glyph.advance.x >> 6)
        if face.glyph.bitmap.width + face.glyph.bitmap_left > char_width:
            char_width = face.glyph.bitmap.width + face.glyph.bitmap_left
        if (height - face.glyph.bitmap_top) + face.glyph.bitmap.rows > char_height:
            char_height = height - face.glyph.bitmap_top + face.glyph.bitmap.rows
        if height - face.glyph.bitmap_top < min_y:
            min_y = height - face.glyph.bitmap_top

    char_height -= min_y
    font_data = []

    # convert
    for c in range(0, num_chars):
        face.load_char(c + base_char, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_MONO)
        x_off = face.glyph.bitmap_left
        y_off = height - face.glyph.bitmap_top - min_y

        for x in range(0, char_width):
            byte = 0
            for y in range(0, char_height):
                bit = y % 8
                if bit == 0 and y > 0:
                    font_data.append(byte)
                    byte = 0
                
                if x < x_off or x - x_off >= face.glyph.bitmap.width or y < y_off or y - y_off >= face.glyph.bitmap.rows:
                    continue

                if face.glyph.bitmap.buffer[(x - x_off) // 8 + (y - y_off) * face.glyph.bitmap.pitch] & (0x80 >> ((x - x_off) & 7)):
                    byte |= 1 << bit
            font_data.append(byte)

    return font_data, font_widths, char_width, char_height

@click.command()
@click.option('--input', 'input_file', type=click.Path(exists=True, path_type=pathlib.Path), required=True, help='Input font file (.png or .ttf)')
@click.option('--out-c', type=click.Path(path_type=pathlib.Path), help='Output .c file')
@click.option('--out-h', type=click.Path(path_type=pathlib.Path), help='Output .h file')
@click.option('--out-raw', type=click.Path(path_type=pathlib.Path), help='Output raw binary file')
@click.option('--name', type=str, help='Symbol name for C output')
@click.option('--height', type=int, default=0, help='Font height (required for TTF)')
@click.option('--num-chars', type=int, default=96, help='Number of characters to extract')
@click.option('--base-char', type=int, default=ord(' '), help='ASCII code of first character')
@click.option('--h-space', 'horizontal_spacing', type=int, default=1, help='Horizontal spacing')
@click.option('--v-space', 'vertical_spacing', type=int, default=1, help='Vertical spacing')
@click.option('--space-w', 'space_width', type=int, default=3, help='Space character width')
def main(input_file, out_c, out_h, out_raw, name, height, num_chars, base_char, horizontal_spacing, vertical_spacing, space_width):
    """Convert images or TTF fonts to 32Blit FONT format."""
    input_path = pathlib.Path(input_file)
    data = input_path.read_bytes()
    
    if input_path.suffix.lower() == '.ttf':
        font_data, font_widths, char_width, char_height = process_ft_font(data, num_chars, base_char, height)
    else:
        font_data, font_widths, char_width, char_height = process_image_font(data, num_chars, height, horizontal_spacing, space_width)
    
    # Binary FONT format: 'FONT', num_chars, char_width, char_height, vertical_spacing, widths[], data[]
    header = struct.pack('<4sBBBB', b'FONT', num_chars, char_width, char_height, vertical_spacing)
    full_binary = header + bytes(font_widths) + bytes(font_data)
    
    if out_raw:
        pathlib.Path(out_raw).write_bytes(full_binary)
        print(f"Saved raw binary to {out_raw}")
        
    if out_c and out_h:
        if not name:
            name = input_path.stem
        write_c_header(out_h, [name])
        write_c_source(out_c, pathlib.Path(out_h).name, {name: full_binary})
        print(f"Saved C source to {out_c} and header to {out_h}")

if __name__ == '__main__':
    main()
