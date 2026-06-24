import struct
import pathlib
import click
import xml.etree.ElementTree as ET
from core.formatter import write_c_header, write_c_source

def csv_to_list(csv, base=10):
    return [int(v.strip(), base) for v in csv.split(',') if v.strip()]

def tiled_to_binary(data, empty_tile=0):
    root = ET.fromstring(data)
    layers = root.findall('layer')
    layer_data = []
    transform_data = []
    # Sort layers by ID
    layers.sort(key=lambda l: int(l.get('id')))

    use_16bits = False

    for layer_xml in layers:
        data_tag = layer_xml.find('data')
        if data_tag.get('encoding') != 'csv':
            raise ValueError("Only CSV encoding is supported for TMX files")
            
        raw_layer = csv_to_list(data_tag.text, 10)
        # Shift 1-indexed tiles to 0-indexed, and remap empty tile (0) to specified index
        # The highest three bits store the transform
        layer = [empty_tile if i == 0 else (i & 0x1FFFFFFF) - 1 for i in raw_layer]

        # Tile transforms
        layer_transforms = [i >> 29 for i in raw_layer]

        if any(v > 255 for v in layer):
            use_16bits = True

        layer_data += layer
        transform_data += layer_transforms

    if use_16bits:
        packed_tiles = struct.pack(f'<{len(layer_data)}H', *layer_data)
    else:
        packed_tiles = struct.pack(f'<{len(layer_data)}B', *layer_data)

    layer_count = len(layers)
    width = int(root.get("width"))
    height = int(root.get("height"))

    flags = 0
    have_transforms = any(v != 0 for v in transform_data)

    if use_16bits:
        flags |= (1 << 0) # BLIT_TMX_16BIT

    if have_transforms:
        flags |= (1 << 1) # BLIT_TMX_TRANSFORMS
    else:
        transform_data = []

    header = struct.pack(
        '<4sHHHHHH',
        b'MTMX',
        16, # header_len (sizeof(blit_tmx_t))
        flags,
        empty_tile,
        width,
        height,
        layer_count
    )
    
    return header + packed_tiles + bytes(transform_data)

@click.command()
@click.option('--input', 'input_file', type=click.Path(exists=True, path_type=pathlib.Path), required=True, help='Input .tmx file')
@click.option('--out-c', type=click.Path(path_type=pathlib.Path), help='Output .c file')
@click.option('--out-h', type=click.Path(path_type=pathlib.Path), help='Output .h file')
@click.option('--out-raw', type=click.Path(path_type=pathlib.Path), help='Output raw binary file')
@click.option('--name', type=str, help='Symbol name for C output')
@click.option('--empty-tile', type=int, default=0, help='Tile ID to use for empty tiles')
def main(input_file, out_c, out_h, out_raw, name, empty_tile):
    """Convert Tiled .tmx maps to 32Blit MTMX format."""
    with open(input_file, 'r') as f:
        data = f.read()
    
    map_data = tiled_to_binary(data, empty_tile)
    
    if out_raw:
        pathlib.Path(out_raw).write_bytes(map_data)
        print(f"Saved raw binary to {out_raw}")
        
    if out_c and out_h:
        if not name:
            name = pathlib.Path(input_file).stem
        write_c_header(out_h, [name])
        write_c_source(out_c, pathlib.Path(out_h).name, {name: map_data})
        print(f"Saved C source to {out_c} and header to {out_h}")

if __name__ == '__main__':
    main()
