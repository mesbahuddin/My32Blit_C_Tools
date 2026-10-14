import argparse
import struct
import sys
import os
import datetime
import binascii
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
import yaml
from core.struct_defs import struct_blit_meta_standalone, struct_blit_image
from blit_image import image_to_sprite

ENUM_RELOC_TYPE_ARM_ABS32 = 2

# Production startup adds the installation offset to these load bases once.
STARTUP_LOAD_BASES = {'_sidata', '_sidtcm_data', '_siram_d2', '_siitcm_text'}

def collect_relocations(elf, binary):
    loads = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD' and s['p_filesz']]
    base = min(s['p_paddr'] for s in loads if 0x90000000 <= s['p_paddr'] < 0x92000000)
    end = base + len(binary)

    def load_address(vma):
        for segment in loads:
            if segment['p_vaddr'] <= vma and vma + 4 <= segment['p_vaddr'] + segment['p_filesz']:
                address = segment['p_paddr'] + vma - segment['p_vaddr']
                if base <= address and address + 4 <= end:
                    return address
        raise ValueError(f'Relocation at {vma:#x} has no binary load image')

    offsets = set()
    for section in elf.iter_sections():
        if not isinstance(section, RelocationSection):
            continue
        target = elf.get_section(section['sh_info'])
        if not target['sh_flags'] & 2 or target['sh_type'] == 'SHT_NOBITS':
            continue
        symbols = elf.get_section(section['sh_link'])
        for relocation in section.iter_relocations():
            # GNU ld can retain unwind relocation records for discarded input
            # entries. Only fields inside the linked output section exist.
            if not target['sh_addr'] <= relocation['r_offset'] or relocation['r_offset'] + 4 > target['sh_addr'] + target['sh_size']:
                continue
            symbol = symbols.get_symbol(relocation['r_info_sym'])
            kind = relocation['r_info_type']
            if base <= (symbol['st_value'] & ~1) <= end:
                if kind in (43, 44, 47, 48):
                    raise ValueError(f'Unsupported MOVW/MOVT flash relocation at {relocation["r_offset"]:#x}')
                if kind in (3, 10, 28, 29, 30, 42) and not base <= relocation['r_offset'] < end:
                    raise ValueError(f'Unsupported relative RAM-to-flash relocation at {relocation["r_offset"]:#x}')
            if kind not in (2, 38):  # ABS32 / TARGET1
                continue
            if symbol.name in STARTUP_LOAD_BASES:
                continue
            address = load_address(relocation['r_offset'])
            value = struct.unpack_from('<I', binary, address - base)[0]
            if base <= (value & ~1) <= end:
                if address % 4:
                    raise ValueError(f'Unaligned relocation at {address:#x}')
                offsets.add(address)

    # These sections contain pointer tables even in ELFs without their REL sections.
    for name in ('.got', '.init_array', '.preinit_array', '.fini_array'):
        section = elf.get_section_by_name(name)
        if section:
            if section['sh_size'] % 4:
                raise ValueError(f'{name}: pointer table is not word aligned')
            for index in range(0, section['sh_size'], 4):
                address = load_address(section['sh_addr'] + index)
                value = struct.unpack_from('<I', binary, address - base)[0]
                if base <= (value & ~1) <= end:
                    offsets.add(address)
    return sorted(offsets)

def get_empty_sprite(w=8, h=8):
    return {
        'type': 'RW',
        'data': {
            'width': w,
            'height': h,
            'palette': [dict(r=0, g=0, b=0, a=0)],
            'pixels': b'\0' * (w * h)
        }
    }

def build_blit(elf_path, bin_path, output_path, metadata_path=None):
    with open(elf_path, 'rb') as f:
        elffile = ELFFile(f)

        with open(bin_path, 'rb') as bin_f:
            binary = bin_f.read()
        all_offsets = collect_relocations(elffile, binary)

        # 3. Create Metadata block
        meta_data = None
        if metadata_path:
            with open(metadata_path, 'r') as mf:
                meta = yaml.safe_load(mf)
                
                # Setup icon/splash
                icon_path = meta.get('icon')
                if isinstance(icon_path, dict): icon_path = icon_path.get('file')
                splash_path = meta.get('splash')
                if isinstance(splash_path, dict): splash_path = splash_path.get('file')
                working_dir = os.path.dirname(metadata_path)
                
                if icon_path:
                    icon_path = os.path.join(working_dir, icon_path)
                    icon = struct_blit_image.parse(image_to_sprite(open(icon_path, 'rb').read()))
                else:
                    icon = get_empty_sprite(8, 8)
                
                if splash_path:
                    splash_path = os.path.join(working_dir, splash_path)
                    splash = struct_blit_image.parse(image_to_sprite(open(splash_path, 'rb').read()))
                else:
                    splash = get_empty_sprite(8, 8)

                meta_content = {
                    'date': datetime.datetime.now().strftime("%Y%m%dT%H%M%S"),
                    'title': meta.get('title', 'Unknown'),
                    'description': meta.get('description', ''),
                    'version': meta.get('version', 'v0.0.1'),
                    'author': meta.get('author', 'Unknown'),
                    'category': meta.get('category', 'game'),
                    'url': meta.get('url', ''),
                    'filetypes': [],
                    'icon': icon,
                    'splash': splash,
                    'checksum': 0 # Placeholder
                }
                
                # BLITMETA checksum covers the unrelocated game image.
                checksum = binascii.crc32(binary)
                meta_content['checksum'] = checksum
                meta_data = struct_blit_meta_standalone.build({'data': meta_content})

        # 4. Write final .blit file
        with open(output_path, 'wb') as out_f:
            # RELO Header
            out_f.write(b"RELO" + struct.pack("<L", len(all_offsets)))
            for off in all_offsets:
                out_f.write(struct.pack("<L", off))
            
            # Binary Data
            out_f.write(binary)
            
            # Metadata Block
            if meta_data:
                out_f.write(meta_data)

    print(f"Generated {output_path} ({len(all_offsets)} relocs, {'with' if meta_data else 'no'} metadata)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=('relocs',))
    parser.add_argument("--elf-file", required=True)
    parser.add_argument("--bin-file", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--metadata", help="Path to metadata.yml")
    args = parser.parse_args()
    
    if args.command == "relocs":
        try:
            build_blit(args.elf_file, args.bin_file, args.output, args.metadata)
        except Exception as error:
            parser.error(str(error))
