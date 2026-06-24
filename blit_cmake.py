import pathlib
import click
import yaml

@click.command()
@click.option('--config', type=click.Path(exists=True, path_type=pathlib.Path), required=True, help='Asset config file')
@click.option('--cmake', 'output_cmake', type=click.Path(path_type=pathlib.Path), required=True, help='Output CMake file')
@click.option('--output-dir', type=click.Path(path_type=pathlib.Path), required=True, help='Asset output directory (same as blit_assets.py)')
def main(config, output_cmake, output_dir):
    """Generate CMake configuration for asset dependencies."""
    config_path = pathlib.Path(config)
    working_path = config_path.parent
    dest_path = pathlib.Path(output_dir)
    
    with open(config_path, 'r') as f:
        cfg = yaml.safe_load(f)
        
    all_inputs = []
    all_outputs = []
    
    for target, assets in cfg.items():
        all_outputs.append(str(dest_path / target))
        if target.endswith('.c'):
             all_outputs.append(str((dest_path / target).with_suffix('.h')))
             
        assets.pop('prefix', None)
        assets.pop('type', None)
        
        for pattern, options in assets.items():
            # Pattern is a glob
            files = list(working_path.glob(pattern))
            for f in files:
                all_inputs.append(str(f.relative_to(working_path)))
            
            # Also check if a palette file is specified as an option
            if isinstance(options, dict) and 'palette' in options:
                palette_file = working_path / options['palette']
                if palette_file.exists():
                    all_inputs.append(str(palette_file.relative_to(working_path)))

    # Unique values and forward slashes for CMake
    all_inputs = sorted(list(set(all_inputs)))
    all_outputs = sorted(list(set(all_outputs)))
    
    inputs_str = '\n    '.join(f'"{x.replace("\\", "/")}"' for x in all_inputs)
    outputs_str = '\n    '.join(f'"{x.replace("\\", "/")}"' for x in all_outputs)
    
    content = f"""# Auto Generated File - DO NOT EDIT!
set(ASSET_DEPENDS
    {inputs_str}
)

set(ASSET_OUTPUTS
    {outputs_str}
)
"""
    pathlib.Path(output_cmake).write_text(content)
    print(f"Generated CMake config at {output_cmake}")

if __name__ == '__main__':
    main()
