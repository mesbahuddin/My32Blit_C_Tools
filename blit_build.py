import argparse
import struct
import sys
import os
import datetime
import binascii
from elftools.elf.elffile import ELFFile
import yaml
from core.struct_defs import struct_blit_meta_standalone, struct_blit_image
from blit_image import image_to_sprite

ENUM_RELOC_TYPE_ARM_ABS32 = 2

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

        def get_flash_addr_offsets(section):
            if not section: return []
            section_data = section.data()
            section_addrs = struct.unpack(f'<{len(section_data) // 4}I', section_data)
            # Find any pointer that points into QSPI space (0x90xxxxxx)
            return [section['sh_addr'] + i * 4 for i, addr in enumerate(section_addrs) if (addr & 0xFF000000) == 0x90000000]

        # 1. Scan .got, .init_array, .fini_array for pointers to flash
        got_offsets = get_flash_addr_offsets(elffile.get_section_by_name('.got'))
        init_offsets = get_flash_addr_offsets(elffile.get_section_by_name('.init_array'))
        fini_offsets = get_flash_addr_offsets(elffile.get_section_by_name('.fini_array'))
        
        # 2. Scan .rel.data for relocations
        reloc_offsets = []
        sdata_rel = elffile.get_section_by_name('.rel.data')
        if sdata_rel:
            symtab = elffile.get_section_by_name('.symtab')
            data_sec = elffile.get_section_by_name('.data')
            data_vma = data_sec['sh_addr']
            sidata = symtab.get_symbol_by_name('_sidata')[0]['st_value']
            
            for reloc in sdata_rel.iter_relocations():
                if reloc['r_info_type'] == ENUM_RELOC_TYPE_ARM_ABS32:
                    reloc_offsets.append((reloc['r_offset'] - data_vma) + sidata)

        all_offsets = sorted(list(set(got_offsets + init_offsets + fini_offsets + reloc_offsets)))

        # 3. Create Metadata block
        meta_data = None
        if metadata_path and os.path.exists(metadata_path):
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
                
                # Build once to calculate checksum
                raw_meta = struct_blit_meta_standalone.build({'data': meta_content})
                # Checksum is at offset 10 (8 magic + 2 len = 10)
                # But struct_blit_meta_standalone starts with MAGIC 'BLITMETA'
                # So the Prefixed part starts after 'BLITMETA'
                # Let's just use the Prefixed payload for checksum
                # In ttblit, checksum is calculated on everything after checksum field
                
                # Wait, my struct_blit_meta_standalone has checksum as first field in 'data'
                # Let's re-verify checksum logic in reference tools.
                # Actually, simpler: build it, then patch checksum.
                
                # Re-calculating checksum matching reference: binascii.crc32 of everything in data after checksum
                raw_payload = struct_blit_meta_standalone.build({'data': meta_content})
                # raw_payload is MAGIC(8) + LEN(2) + CHECKSUM(4) + ...
                checksum = binascii.crc32(raw_payload[14:])
                meta_content['checksum'] = checksum
                meta_data = struct_blit_meta_standalone.build({'data': meta_content})

        # 4. Write final .blit file
        with open(output_path, 'wb') as out_f:
            # RELO Header
            out_f.write(b"RELO" + struct.pack("<L", len(all_offsets)))
            for off in all_offsets:
                out_f.write(struct.pack("<L", off))
            
            # Binary Data
            with open(bin_path, 'rb') as bin_f:
                out_f.write(bin_f.read())
            
            # Metadata Block
            if meta_data:
                out_f.write(meta_data)

    print(f"Generated {output_path} ({len(all_offsets)} relocs, {'with' if meta_data else 'no'} metadata)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command")
    parser.add_argument("--elf-file", required=True)
    parser.add_argument("--bin-file", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--metadata", help="Path to metadata.yml")
    args = parser.parse_args()
    
    if args.command == "relocs":
        build_blit(args.elf_file, args.bin_file, args.output, args.metadata)
