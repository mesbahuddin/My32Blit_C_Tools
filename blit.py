"""Inspect or validate a 32Blit package without writing to a device."""
import argparse
import binascii
import json
from pathlib import Path
import struct

from core.struct_defs import struct_blit_meta_standalone

BASE = 0x90000000


def inspect_package(data, offset=0):
    report = dict(valid=False, bytes=len(data), installation_offset=offset, errors=[], warnings=[])
    errors = report['errors']
    try:
        start, relocs = 0, []
        if data[:4] == b'RELO':
            if len(data) < 8:
                raise ValueError('Truncated relocation header')
            count = struct.unpack_from('<I', data, 4)[0]
            if count > (len(data) - 8) // 4:
                raise ValueError('Truncated relocation table')
            start = 8 + 4 * count
            relocs = list(struct.unpack_from(f'<{count}I', data, 8))
            if count > 65536:
                errors.append('Relocation count exceeds streamed firmware limit (65536)')
        else:
            report['warnings'].append('Legacy package without a relocation prefix')
        if data[start:start + 4] != b'BLIT' or len(data) - start < 28:
            raise ValueError('Missing or truncated BLIT game header')
        render, tick, init, end = struct.unpack_from('<4I', data, start + 4)
        size = end - BASE
        if size < 28 or size > len(data) - start:
            raise ValueError('Game image length exceeds the package')
        if offset < 0 or offset % 65536 or offset + size > 8 * 1024 * 1024:
            errors.append('Installation offset must be sector-aligned and fit the 8 MiB app partition')
        binary = data[start:start + size]
        for name, value in (('render', render), ('tick', tick), ('init', init)):
            if not value & 1 or not BASE <= (value & ~1) < end:
                errors.append(f'{name} pointer is not a Thumb entrypoint inside the game image')
        major, minor = struct.unpack_from('<HH', binary, 24)
        if major != 1:
            errors.append(f'Unsupported firmware API major version {major}')
        if relocs != sorted(set(relocs)):
            errors.append('Relocations must be unique and sorted')
        for address in relocs:
            if address % 4 or not BASE <= address or address + 4 > end:
                errors.append(f'Invalid relocation address {address:#x}')
                continue
            value = struct.unpack_from('<I', binary, address - BASE)[0]
            if not BASE <= (value & ~1) <= end:
                errors.append(f'Relocation {address:#x} targets outside the game image')
        if offset and not {BASE + x for x in (4, 8, 12, 16)} <= set(relocs):
            errors.append('Nonzero installation requires all four game-header relocations')
        report.update(binary_bytes=size, relocation_count=len(relocs),
                      api_version=[major, minor],
                      relocated_entrypoints={k: v + offset for k, v in dict(render=render, tick=tick, init=init).items()})
        metadata = data[start + size:]
        if metadata:
            if len(metadata) < 10 or metadata[:8] != b'BLITMETA' or struct.unpack_from('<H', metadata, 8)[0] + 10 != len(metadata):
                raise ValueError('Invalid metadata length/header or trailing package data')
            meta = struct_blit_meta_standalone.parse(metadata).data
            crc = binascii.crc32(binary)
            if meta.checksum != crc:
                if meta.checksum == binascii.crc32(metadata[14:]):
                    report['warnings'].append('Legacy metadata-only checksum; game image integrity is not verified')
                else:
                    errors.append('Game image checksum mismatch')
            report['metadata'] = dict(title=meta.title, author=meta.author, version=meta.version,
                                      icon=[meta.icon.data.width, meta.icon.data.height],
                                      splash=[meta.splash.data.width, meta.splash.data.height])
        else:
            report['warnings'].append('No metadata/checksum')
    except Exception as error:
        errors.append(str(error))
    report['valid'] = not errors
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('inspect', 'validate'))
    parser.add_argument('package', type=Path)
    parser.add_argument('--offset', type=lambda x: int(x, 0), default=0)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        report = inspect_package(args.package.read_bytes(), args.offset)
    except OSError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f'{args.package}: {"valid" if report["valid"] else "INVALID"}')
        print(f'Image: {report.get("binary_bytes", "?")} bytes; relocations: {report.get("relocation_count", "?")}')
        if 'metadata' in report:
            print(f'{report["metadata"]["title"]} by {report["metadata"]["author"]}')
        for kind in ('errors', 'warnings'):
            for message in report[kind]:
                print(f'{kind[:-1]}: {message}')
    return 1 if args.command == 'validate' and not report['valid'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
