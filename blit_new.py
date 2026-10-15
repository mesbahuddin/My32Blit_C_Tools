"""Create a minimal standalone C game using an adjacent 32Blit SDK."""
import argparse
import io
import json
import os
from pathlib import Path
import re

from PIL import Image
import yaml

TOOLS = Path(__file__).resolve().parent
TEMPLATE = TOOLS / 'templates/minimal'
RESERVED = {'con', 'prn', 'aux', 'nul', 'all', 'clean', 'help', 'install', 'test',
            'edit_cache', 'rebuild_cache', 'package', 'package_source'} | {
                f'{prefix}{number}' for prefix in ('com', 'lpt') for number in range(1, 10)}


def display_text(value, field, limit):
    if not isinstance(value, str) or not 1 <= len(value) <= limit or any(
            not 32 <= ord(char) <= 126 for char in value):
        raise ValueError(f'{field} must contain 1-{limit} printable ASCII characters')
    return value


def generate_project(output, *, name=None, title=None, author='Your Name', save_id=None, sdk=None):
    output = Path(output).absolute()
    name = name if name is not None else output.name.lower()
    if not re.fullmatch(r'[a-z][a-z0-9_-]{0,31}', name) or name in RESERVED:
        raise ValueError('name must be 1-32 lowercase letters/digits/_/-, start with a letter, '
                         'and not be a reserved build/device name; use --name for a directory with spaces')
    title = display_text(title if title is not None else name.replace('_', ' ').replace('-', ' ').title(), 'title', 25)
    author = display_text(author, 'author', 17)
    identity = save_id if save_id is not None else name
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', identity):
        raise ValueError('save ID must be 1-48 ASCII letters/digits/_/-')
    identity = identity.lower()
    sdk = Path(sdk if sdk is not None else TOOLS.parent / 'My32Blit_C').resolve()
    for relative in ('My32Blit_C.cmake', 'cmake/32blit-app.toolchain',
                     'src/sdk/engine/app_callbacks.h', 'src/sdk/engine/diagnostics.h'):
        if not (sdk / relative).is_file():
            raise ValueError(f'SDK is missing {relative}: {sdk}; select the hardened SDK with --sdk')
    for path in (output, sdk):
        if any(char in str(path) for char in ';\r\n"$'):
            raise ValueError('CMake project/SDK paths cannot contain semicolons, newlines, quotes or dollar signs')
    if output.exists() or output.is_symlink():
        raise FileExistsError(f'destination already exists: {output}; choose a new directory')
    try:
        relative_sdk = Path(os.path.relpath(sdk, output)).as_posix()
        cmake_sdk = '${CMAKE_CURRENT_SOURCE_DIR}/' + relative_sdk
        preset_sdk = '${sourceDir}/' + relative_sdk
    except ValueError:  # Windows SDK and output on different drives.
        cmake_sdk = preset_sdk = sdk.as_posix()
    replacements = {'@NAME@': name, '@TITLE_C@': json.dumps(title),
                    '@SAVE_ID@': identity, '@SDK_PATH@': cmake_sdk}
    # Prepare/validate every input before reserving the destination. No file in
    # an existing project is overwritten, including a destination created in a race.
    files = {}
    for relative in ('CMakeLists.txt', 'game.c', 'syscalls.c', 'README.md', '.gitignore'):
        text = (TEMPLATE / relative).read_text(encoding='utf-8')
        text = re.sub(r'@(NAME|TITLE_C|SAVE_ID|SDK_PATH)@',
                      lambda match: replacements[match.group(0)], text)
        files[relative] = text.encode('utf-8')
    files['metadata.yml'] = yaml.safe_dump(dict(title=title, description='A minimal 32Blit C game.',
                                               author=author, version='v0.1.0', category='game',
                                               icon='assets/icon.png'), sort_keys=False).encode('utf-8')
    files['assets.yml'] = b'assets.c:\n  assets/icon.png:\n    name: asset_icon\n    packed: false\n'
    presets = dict(version=3,
                   configurePresets=[dict(name='MinSizeRel', generator='Ninja',
                       binaryDir='${sourceDir}/build/${presetName}',
                       toolchainFile=preset_sdk + '/cmake/32blit-app.toolchain',
                       cacheVariables=dict(CMAKE_BUILD_TYPE='MinSizeRel', BLIT_SDK_PATH=preset_sdk))],
                   buildPresets=[dict(name='MinSizeRel', configurePreset='MinSizeRel')])
    files['CMakePresets.json'] = (json.dumps(presets, indent=4) + '\n').encode('utf-8')
    # A small code-generated placeholder, shared by the package icon and demo.
    icon = Image.new('RGBA', (8, 8))
    icon.putdata([(255, 210, 60, 255) if x in (y, 7-y) else (25, 130, 210, 255)
                  for y in range(8) for x in range(8)])
    png = io.BytesIO()
    icon.save(png, format='PNG')
    files['assets/icon.png'] = png.getvalue()
    output.mkdir(parents=True, exist_ok=False)
    for relative, data in files.items():
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('xb') as stream:
            stream.write(data)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='New project directory (must not exist)')
    parser.add_argument('--name', help='CMake/package name; defaults to lowercase directory name')
    parser.add_argument('--title', help='Display title, 1-25 printable ASCII characters')
    parser.add_argument('--author', default='Your Name', help='Author, 1-17 printable ASCII characters')
    parser.add_argument('--save-id', help='Stable save identity; defaults to project name')
    parser.add_argument('--sdk', type=Path, help='SDK directory; defaults to the sibling My32Blit_C')
    args = parser.parse_args()
    try:
        path = generate_project(args.directory, name=args.name, title=args.title,
                                author=args.author, save_id=args.save_id, sdk=args.sdk)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f'Created {path}')
    print('From that directory: cmake --preset MinSizeRel')
    print('                     cmake --build --preset MinSizeRel')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
