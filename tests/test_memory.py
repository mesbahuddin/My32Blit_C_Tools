import os
from pathlib import Path
import struct
import unittest

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC


class ArmImage:
    """Execute production ARM routines against mapped SRAM and FLASH."""
    def __init__(self, path, flash_offset=0):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        for address, size in ((0x00000000, 0x10000), (0x08000000, 0x20000), (0x90000000, 0x100000),
                              (0x20000000, 0x20000), (0x24000000, 0x80000),
                              (0x30000000, 0x48000), (0x00100000, 0x1000)):
            self.cpu.mem_map(address, size)
        self.symbols = {}
        with Path(path).open('rb') as file:
            elf = ELFFile(file)
            for symbol in elf.get_section_by_name('.symtab').iter_symbols():
                self.symbols[symbol.name] = symbol['st_value']
            for segment in elf.iter_segments():
                if segment['p_type'] == 'PT_LOAD' and segment['p_filesz']:
                    address = segment['p_paddr']
                    if 0x90000000 <= address < 0x92000000:
                        address += flash_offset
                    self.cpu.mem_write(address, segment.data())
        self.flash_offset = flash_offset

    def call(self, name, arg=0):
        self.cpu.reg_write(UC_ARM_REG_SP, 0x2001ff00)
        self.cpu.reg_write(UC_ARM_REG_LR, 0x00100001)
        self.cpu.reg_write(UC_ARM_REG_R0, arg & 0xffffffff)
        address = self.symbols[name]
        if 0x90000000 <= address < 0x92000000:
            address += self.flash_offset
        self.cpu.emu_start(address | 1, 0x00100000, count=getattr(self, 'instruction_budget', 1000000))
        if self.cpu.reg_read(UC_ARM_REG_PC) != 0x00100000:
            raise AssertionError('ARM routine exceeded its instruction budget')
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def read_word(self, name):
        return struct.unpack('<I', self.cpu.mem_read(self.symbols[name], 4))[0]


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_CPU_DIR'), 'Full verification builds ARM CPU fixtures')
class HeapBoundaries(unittest.TestCase):
    def test_both_real_sbrk_implementations_obey_bounds(self):
        for name in ('firmware-heap', 'app-heap'):
            with self.subTest(implementation=name):
                image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / f'{name}.elf')
                start, end = image.symbols['__heap_start'], image.symbols['__heap_end']
                self.assertEqual(image.call('_sbrk', 0), start)
                self.assertEqual(image.call('_sbrk', end - start), start)
                self.assertEqual(image.call('_sbrk', 1), 0xffffffff)
                self.assertEqual(image.read_word('memory_test_errno'), 12)  # newlib ENOMEM
                self.assertEqual(image.call('_sbrk', 0), end)
                self.assertEqual(image.call('_sbrk', start - end), end)
                self.assertEqual(image.call('_sbrk', -1), 0xffffffff)
                self.assertEqual(image.call('_sbrk', 0), start)
                for huge in (0x7fffffff, -0x80000000):
                    self.assertEqual(image.call('_sbrk', huge), 0xffffffff)
                    self.assertEqual(image.call('_sbrk', 0), start)
                self.assertEqual(image.call('_sbrk', 8), start)
                self.assertEqual(image.call('_sbrk', -8), start + 8)

    def test_real_startup_initializes_custom_sections_at_two_offsets_and_relaunch(self):
        for offset in (0, 0x10000):
            with self.subTest(flash_offset=offset):
                image = ArmImage(Path(os.environ['BLIT_VERIFY_CPU_DIR']) / 'startup.elf', offset)
                for repeat in range(2):
                    for name in ('ordinary_data', 'ordinary_bss', 'hot_data', 'hot_bss', 'd2_data', 'd2_bss'):
                        image.cpu.mem_write(image.symbols[name], b'\xa5' * 4)
                    image.cpu.mem_write(0x20018000, b'CLOG')
                    self.assertEqual(image.call('do_init', offset), 1)
                    self.assertEqual(bytes(image.cpu.mem_read(0x20018000, 4)), b'CLOG')


@unittest.skipUnless(os.environ.get('BLIT_VERIFY_FIRMWARE_ELF'), 'Full verification supplies linked memory images')
class MemoryOwnership(unittest.TestCase):
    def test_firmware_reset_clears_owned_buffers_and_preserves_retained_data(self):
        image = ArmImage(os.environ['BLIT_VERIFY_FIRMWARE_ELF'])
        image.cpu.mem_write(0x20000000, b'\xa5' * 0x20000)
        image.cpu.mem_write(0x30000000, b'\xa5' * 0xfc00)
        image.cpu.mem_write(image.symbols['__crash_log_start'], b'CLOG')
        reached_main = []

        def hook(cpu, address, size, userdata):
            if address == (image.symbols['main'] & ~1):
                reached_main.append(True)
                cpu.emu_stop()
            elif address in {image.symbols['SystemInit'] & ~1,
                             image.symbols['__libc_init_array'] & ~1}:
                # Peripheral configuration and libc constructors are outside
                # this reset-memory test; execute the actual assembly loops.
                cpu.reg_write(UC_ARM_REG_PC, cpu.reg_read(UC_ARM_REG_LR))

        image.cpu.hook_add(UC_HOOK_CODE, hook)
        image.cpu.emu_start(image.symbols['Reset_Handler'] | 1, 0x00100000, count=1000000)
        self.assertTrue(reached_main)
        for start, end in (('__sys_buf_start', '__sys_buf_end'),
                           ('__dma_data_start', '__dma_data_end')):
            length = image.symbols[end] - image.symbols[start]
            self.assertEqual(bytes(image.cpu.mem_read(image.symbols[start], length)), b'\0' * length)
        self.assertEqual(bytes(image.cpu.mem_read(image.symbols['__crash_log_start'], 4)), b'CLOG')
        # Firmware startup must not claim the application D2 slice.
        self.assertEqual(bytes(image.cpu.mem_read(0x3000c000, 4)), b'\xa5' * 4)

    def test_linked_firmware_and_app_memory_are_disjoint(self):
        def read(path):
            with Path(path).open('rb') as file:
                elf = ELFFile(file)
                symbols = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols()}
                sections = {s.name: (s['sh_addr'], s['sh_size']) for s in elf.iter_sections()}
                return symbols, sections
        fw, fw_sections = read(os.environ['BLIT_VERIFY_FIRMWARE_ELF'])
        app, app_sections = read(os.environ['BLIT_VERIFY_APP_ELF'])
        self.assertGreaterEqual(fw['__heap_end'] - fw['__heap_start'], 16 * 1024)
        self.assertEqual(app['__heap_end'], app['__ltdc_start'])
        self.assertGreaterEqual(fw['__stack_end'] - fw['__stack_start'], 16 * 1024)
        for section in ('.data', '.bss'):
            start, size = fw_sections[section]
            self.assertLessEqual(start + size, app_sections['.dtcm_data'][0])
        for section in ('.sys_buf', '.dma_data'):
            start, size = fw_sections[section]
            self.assertLessEqual(start + size, fw['__heap_start'])
        self.assertLessEqual(fw['__heap_end'], app_sections['.ram_d2'][0])
        self.assertLessEqual(app['_dtcm_end'], fw['__crash_log_start'])
        self.assertLessEqual(app['_edtcm_bss'], fw['__crash_log_start'])
        self.assertLessEqual(fw['__crash_log_end'], fw['__stack_start'])
