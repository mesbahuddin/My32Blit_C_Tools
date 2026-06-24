import textwrap
import os

wrapper = textwrap.TextWrapper(
    break_on_hyphens=False, initial_indent='    ', subsequent_indent='    ', width=80
)

def c_initializer(data):
    if isinstance(data, str):
        data = data.encode('utf-8')
    values = ', '.join(f'0x{c:02x}' for c in data)
    return f' = {{\n{wrapper.fill(values)}\n}}'

def c_declaration(symbol, data=None, is_header=False):
    if is_header:
        return textwrap.dedent(
            f'''\
            extern const uint8_t {symbol}[];
            extern const uint32_t {symbol}_length;
            '''
        )
    else:
        initializer = c_initializer(data) if data else ''
        size = f' = {len(data)}' if data else ''
        return textwrap.dedent(
            f'''\
            const uint32_t {symbol}_length{size};
            const uint8_t {symbol}[]{initializer};
            '''
        )

def write_c_header(path, symbols):
    lines = ['// Auto Generated File - DO NOT EDIT!', '#pragma once', '#include <stdint.h>', '']
    for symbol in symbols:
        lines.append(c_declaration(symbol, is_header=True))
    with open(path, 'w') as f:
        f.write('\n'.join(lines))

def write_c_source(path, header_name, symbols_data):
    lines = ['// Auto Generated File - DO NOT EDIT!', f'#include "{header_name}"', '']
    for symbol, data in symbols_data.items():
        lines.append(c_declaration(symbol, data=data, is_header=False))
    with open(path, 'w') as f:
        f.write('\n'.join(lines))
