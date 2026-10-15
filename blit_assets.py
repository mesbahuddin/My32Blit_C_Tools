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
import json
from core.budget import asset_cost, make_report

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
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name):
        raise ValueError(f'Invalid C asset symbol: {name}')
    return name

def build_asset(path, builder_type, **options):
    if builder_type not in (None, 'image', 'map', 'font', 'raw', 'binary'):
        raise ValueError(f'Unknown asset builder: {builder_type}')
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
@click.option('--report', type=click.Path(path_type=pathlib.Path), help='JSON budget path (default: OUTPUT/asset-budget.json)')
def main(config, output_dir, force, compress, report):
    """32Blit Asset Pipeline."""
    config_path = pathlib.Path(config)
    working_path = config_path.parent
    dest_path = pathlib.Path(output_dir)
    dest_path.mkdir(parents=True, exist_ok=True)
    report_path = report or dest_path / 'asset-budget.json'
    records = []
    if report_path.resolve() == config_path.resolve():
        raise click.ClickException(f'{config_path}: budget report conflicts with config')
    
    with open(config_path, 'r') as f:
        try:
            cfg = yaml.safe_load(f)
        except yaml.YAMLError as error:
            raise click.ClickException(f'{config_path}: {error}') from error
        
    if not isinstance(cfg, dict) or not cfg:
        raise click.ClickException(f'{config_path}: expected a nonempty target mapping')
    if any(not isinstance(k, str) or not isinstance(v, dict) for k, v in cfg.items()):
        raise click.ClickException(f'{config_path}: targets must map string names to asset mappings')
    # Never let the report overwrite generated payloads or their headers.
    for target in cfg:
        output = dest_path / target
        if report_path.resolve() in (output.resolve(), output.with_suffix('.h').resolve()):
            raise click.ClickException(f'{config_path}: budget report conflicts with target {target}')
    for target, assets in sorted(cfg.items()):
        if not isinstance(target, str) or not isinstance(assets, dict):
            raise click.ClickException(f'{config_path}: invalid target definition')
        assets = assets.copy()
        print(f"Building target: {target}")
        target_path = dest_path / target
        if not target_path.resolve().is_relative_to(dest_path.resolve()):
            raise click.ClickException(f'{config_path}: target escapes output directory: {target}')
        target_path.parent.mkdir(parents=True, exist_ok=True)
        header_path = target_path.with_suffix('.h')
        
        prefix = assets.pop('prefix', None)
        target_type = assets.pop('type', 'c') # 'c' or 'raw'
        if target_type not in ('c', 'raw'):
            raise click.ClickException(f'{config_path}: unknown target type: {target_type}')
        
        target_assets = {} # name -> bytes
        if any(not isinstance(pattern, str) for pattern in assets):
            raise click.ClickException(f'{config_path}: asset patterns must be strings')
        
        for pattern, options in sorted(assets.items()):
            # options can be a string (name) or a dict
            if isinstance(options, str):
                options = {'name': options}
            elif options is None:
                options = {}
            if not isinstance(options, dict):
                raise click.ClickException(f'{config_path}: invalid options for {pattern}')
            
            # Handle globs
            files = sorted(working_path.glob(pattern))
            if not files:
                raise click.ClickException(f'{config_path}: no files match {pattern}')
                
            for input_file in files:
                if report_path.resolve() == input_file.resolve():
                    raise click.ClickException(f'{input_file}: budget report conflicts with input')
                # Clone options and remove 'name'
                asset_opts = options.copy()
                try:
                    asset_name = make_symbol_name(asset_opts.pop('name', None), working_path, input_file, prefix)
                except (ValueError, KeyError) as error:
                    raise click.ClickException(f'{input_file}: {error}') from error
                if asset_name in target_assets:
                    raise click.ClickException(f'{input_file}: duplicate asset symbol {asset_name}')
                builder_type = asset_opts.pop('builder', asset_opts.pop('type', None))
                
                # Resolve paths in options relative to working_path
                for opt_key in ['palette']:
                    if opt_key in asset_opts:
                        asset_opts[opt_key] = str(working_path / asset_opts[opt_key])
                        if report_path.resolve() == pathlib.Path(asset_opts[opt_key]).resolve():
                            raise click.ClickException(f'{input_file}: budget report conflicts with {opt_key}')

                print(f"  {input_file.relative_to(working_path)} -> {asset_name}")
                try:
                    asset_data = build_asset(input_file, builder_type, **asset_opts)
                except Exception as error:
                    raise click.ClickException(f'{input_file}: {error}') from error
                target_assets[asset_name] = asset_data
                is_image = builder_type == 'image' or (not builder_type and input_file.suffix.lower() in ('.png', '.gif', '.bmp'))
                records.append(dict(target=target, symbol=asset_name,
                    source=input_file.relative_to(working_path).as_posix(),
                    source_bytes=input_file.stat().st_size,
                    **asset_cost(asset_data, image=is_image)))
                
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
                raise click.ClickException(f'{config_path}: raw target {target} requires exactly one asset')

    budget = make_report(records)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(budget, indent=2) + '\n', encoding='utf-8')
    totals = budget['totals']
    print(f"Asset budget: {totals['encoded_bytes']} encoded bytes; "
          f"{totals['known_load_heap_bytes']} known load-heap bytes; "
          f"{totals['unknown_load_heap_assets']} assets with unknown load heap. Report: {report_path}")

if __name__ == '__main__':
    main()
