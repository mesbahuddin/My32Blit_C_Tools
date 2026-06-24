import argparse
import sys
import os

def pack_asset(input_path, output_c, output_h, array_name):
    try:
        with open(input_path, 'rb') as f:
            data = f.read()
    except Exception as e:
        print(f"Error reading {input_path}: {e}")
        return False
        
    length = len(data)
    
    # Write Header
    with open(output_h, 'w') as f:
        f.write(f"#pragma once\n\n")
        f.write(f"#include <stdint.h>\n\n")
        f.write(f"extern const uint8_t {array_name}[{length}];\n")
        f.write(f"extern const uint32_t {array_name}_length;\n")

    # Write Source
    with open(output_c, 'w') as f:
        f.write(f"#include \"{os.path.basename(output_h)}\"\n\n")
        f.write(f"const uint32_t {array_name}_length = {length};\n\n")
        f.write(f"const uint8_t {array_name}[{length}] = {{\n    ")
        
        for i, byte in enumerate(data):
            f.write(f"0x{byte:02x}, ")
            if (i + 1) % 12 == 0:
                f.write("\n    ")
                
        f.write("\n};\n")
        
    print(f"Packed {input_path} -> {array_name} ({length} bytes)")
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pack assets into C arrays for 32Blit C")
    parser.add_argument("--input", required=True, help="Input raw binary file")
    parser.add_argument("--out-c", required=True, help="Output .c file")
    parser.add_argument("--out-h", required=True, help="Output .h file")
    parser.add_argument("--name", required=True, help="Name of the C array")
    
    args = parser.parse_args()
    
    if not pack_asset(args.input, args.out_c, args.out_h, args.name):
        sys.exit(1)
