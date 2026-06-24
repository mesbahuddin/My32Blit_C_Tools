import os
import pathlib
import click
import yaml
import re
from blit_image import image_to_sprite
from blit_map import tiled_to_binary
from blit_font import process_image_font, process_ft_font
from core.formatter import write_c_header, write_c_source
import struct

def make_symbol_name(base=None, working_path=None, input_file=None, prefix=None):
    if base:
        name = base.format(
            filename=input_file.stem,
            fullname=input_file.name
        )
    else:
        # Fallback to file path based name
        rel_path = input_file.relative_to(working_path)
        name = '_'.join(rel_path.parts).replace('.', '_')
    
    name = re.sub('[^0-9A-Za-z_]', '_', name).lower()
    if prefix:
        name = prefix + name
    return name

def build_asset(path, builder_type, **options):
    ext = path.suffix.lower()
    data = path.read_bytes()
    
    if builder_type == 'image' or (not builder_type and ext in ('.png', '.gif', '.bmp')):
        return image_to_sprite(data, **options)
    
    if builder_type == 'map' or (not builder_type and ext == '.tmx'):
        # Map needs string for XML parsing in current impl, or bytes if adjusted
        return tiled_to_binary(data.decode('utf-8'), **options)
    
    if builder_type == 'font' or (not builder_type and ext in ('.ttf', '.font.png')):
        # Check if ttf
        if ext == '.ttf':
            _, widths, w, h = process_ft_font(data, 
                                              options.get('num_chars', 96), 
                                              options.get('base_char', ord(' ')),
                                              options.get('height', 8))
            font_data, _, _, _ = process_ft_font(data, options.get('num_chars', 96), options.get('base_char', ord(' ')), options.get('height', 8))
        else:
            font_data, widths, w, h = process_image_font(data, 
                                                        options.get('num_chars', 96), 
                                                        options.get('height', 0),
                                                        options.get('horizontal_spacing', 1),
                                                        options.get('space_width', 3))
        
        header = struct.pack('<4sBBBB', b'FONT', options.get('num_chars', 96), w, h, options.get('vertical_spacing', 1))
        return header + bytes(widths) + bytes(font_data)

    # Raw/Binary fallback
    return data

@click.command()
@click.option('--config', type=click.Path(exists=True, path_type=pathlib.Path), required=True, help='Asset config file (assets.yml)')
@click.option('--output', 'output_dir', type=click.Path(path_type=pathlib.Path), required=True, help='Output directory for generated files')
@click.option('--force/--no-force', default=False, help='Force overwrite')
@click.option('--compress/--no-compress', default=False, help='Enable automatic compression (PK/RL selection)')
def main(config, output_dir, force, compress):
    """32Blit Asset Pipeline."""
    config_path = pathlib.Path(config)
    working_path = config_path.parent
    dest_path = pathlib.Path(output_dir)
    dest_path.mkdir(parents=True, exist_ok=True)
    
    with open(config_path, 'r') as f:
        cfg = yaml.safe_load(f)
        
    for target, assets in cfg.items():
        print(f"Building target: {target}")
        target_path = dest_path / target
        header_path = target_path.with_suffix('.h')
        
        prefix = assets.pop('prefix', None)
        target_type = assets.pop('type', 'c') # 'c' or 'raw'
        
        target_assets = {} # name -> bytes
        
        for pattern, options in assets.items():
            # options can be a string (name) or a dict
            if isinstance(options, str):
                options = {'name': options}
            elif options is None:
                options = {}
            
            # Handle globs
            files = list(working_path.glob(pattern))
            if not files:
                print(f"Warning: No files found for pattern {pattern}")
                continue
                
            for input_file in files:
                # Clone options and remove 'name'
                asset_opts = options.copy()
                asset_name = make_symbol_name(asset_opts.pop('name', None), working_path, input_file, prefix)
                builder_type = asset_opts.pop('builder', asset_opts.pop('type', None))
                
                # Resolve paths in options relative to working_path
                for opt_key in ['palette']:
                    if opt_key in asset_opts:
                        asset_opts[opt_key] = str(working_path / asset_opts[opt_key])

                print(f"  {input_file.relative_to(working_path)} -> {asset_name}")
                asset_data = build_asset(input_file, builder_type, **asset_opts)
                target_assets[asset_name] = asset_data
                
        if target_type == 'c':
            write_c_header(header_path, target_assets.keys())
            write_c_source(target_path, header_path.name, target_assets)
            print(f"Done: {target_path} and {header_path}")
        else:
            # Raw output (only makes sense for single file target usually)
            if len(target_assets) == 1:
                target_path.write_bytes(list(target_assets.values())[0])
                print(f"Done: {target_path} (raw)")
            else:
                print(f"Error: Raw target {target} has multiple assets. Use 'c' type for packing.")

if __name__ == '__main__':
    main()
rint(f"Error: Raw target {target} has multiple assets. Use 'c' type for packing.")

if __name__ == '__main__':
    main()
