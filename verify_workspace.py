"""Offline build, format, and ARM memory verification for adjacent 32Blit repositories."""
import argparse
from datetime import datetime, timezone
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import unittest

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parent


class RecordedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.records.append(dict(test=test.id(), status='passed'))

    def addExpectedFailure(self, test, error):
        super().addExpectedFailure(test, error)
        self.records.append(dict(test=test.id(), status='known_failure',
                                 detail=self._exc_info_to_string(error, test)))

    def addFailure(self, test, error):
        super().addFailure(test, error)
        self.records.append(dict(test=test.id(), status='failed',
                                 detail=self._exc_info_to_string(error, test)))

    def addError(self, test, error):
        super().addError(test, error)
        self.records.append(dict(test=test.id(), status='error',
                                 detail=self._exc_info_to_string(error, test)))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.records.append(dict(test=test.id(), status='skipped', detail=reason))

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        self.records.append(dict(test=test.id(), status='unexpected_success'))

    def addSubTest(self, test, subtest, error):
        super().addSubTest(test, subtest, error)
        if error is not None:
            self.records.append(dict(test=subtest.id(), status='failed',
                                     detail=self._exc_info_to_string(error, test)))


def run_command(command, log_path, records, cwd=None):
    print('+ ' + subprocess.list2cmdline([str(arg) for arg in command]), flush=True)
    try:
        result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors='replace',
                                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        output, code = result.stdout, result.returncode
    except OSError as error:
        output, code = str(error) + '\n', 1
    log_path.write_text(output, encoding='utf-8')
    print(output, end='' if output.endswith('\n') else '\n', flush=True)
    records.append(dict(command=[str(arg) for arg in command], exit_code=code,
                        log=str(log_path)))
    return code == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tools-only', action='store_true', help='Run offline tool fixtures without ARM builds')
    parser.add_argument('--strict', action='store_true', help='Fail if any known failure remains (release gate)')
    parser.add_argument('--build-root', type=Path, help='Parent directory for timestamped fresh builds/logs')
    args = parser.parse_args()
    parent = args.build_root or WORKSPACE / 'My32Blit_C' / 'build' / 'verification'
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output_dir = parent.resolve() / stamp
    output_dir.mkdir(parents=True)
    report = dict(timestamp_utc=stamp, python=sys.version,
                  python_executable=sys.executable, platform=platform.platform(),
                  dependencies={}, repositories={}, commands=[], tests=[])
    # Do not let exported paths from another run turn --tools-only into
    # checks of stale build artifacts.
    for key in ('BLIT_VERIFY_APP_ELF', 'BLIT_VERIFY_FIRMWARE_ELF',
                'BLIT_VERIFY_LAYOUT_REPORT', 'BLIT_VERIFY_SPRITE_REPORT', 'BLIT_VERIFY_CPU_DIR'):
        os.environ.pop(key, None)
    requirements = TOOLS / 'requirements-verified.txt'
    for line in requirements.read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        name, expected = line.split('==')
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            actual = None
        report['dependencies'][name] = dict(expected=expected, actual=actual)
    mismatches = [name for name, versions in report['dependencies'].items()
                  if versions['actual'] != versions['expected']]
    success = not mismatches
    if mismatches:
        print('Dependency mismatch; install requirements-verified.txt: ' + ', '.join(mismatches))

    for name in ('My32Blit_C', 'My32Blit_C_Tools', 'My32Blit_C_Boilerplate'):
        path = WORKSPACE / name
        if shutil.which('git') and (path / '.git').exists():
            command = ['git', '-c', f'safe.directory={path.as_posix()}', '-C', str(path),
                       'log', '-1', '--format=%H %s']
            result = subprocess.run(command, capture_output=True, text=True)
            report['repositories'][name] = result.stdout.strip() if result.returncode == 0 else 'unavailable'
        else:
            report['repositories'][name] = 'not a Git checkout'

    if not args.tools_only and success:
        for executable in ('cmake', 'ninja', 'arm-none-eabi-gcc'):
            success = run_command([executable, '--version'], output_dir / f'{executable}-version.log',
                                  report['commands']) and success
        if success:
            toolchain = WORKSPACE / 'My32Blit_C/cmake/toolchains/gcc-arm-none-eabi.cmake'
            for name, source in (('firmware', 'My32Blit_C'), ('boilerplate', 'My32Blit_C_Boilerplate')):
                build = output_dir / name
                configure = ['cmake', '-S', str(WORKSPACE / source), '-B', str(build), '-G', 'Ninja',
                             f'-DCMAKE_TOOLCHAIN_FILE={toolchain.as_posix()}', '-DCMAKE_BUILD_TYPE=MinSizeRel',
                             f'-DPython3_EXECUTABLE={Path(sys.executable).as_posix()}']
                configured = run_command(configure, output_dir / f'{name}-configure.log', report['commands'])
                built = configured and run_command(['cmake', '--build', str(build)],
                                                     output_dir / f'{name}-build.log', report['commands'])
                success = built and success
            if success:
                os.environ['BLIT_VERIFY_APP_ELF'] = str(output_dir / 'boilerplate/my_game.elf')
                os.environ['BLIT_VERIFY_FIRMWARE_ELF'] = str(output_dir / 'firmware/My32Blit_C.elf')
                os.environ['BLIT_VERIFY_LAYOUT_REPORT'] = str(output_dir / 'memory-layout.json')
                os.environ['BLIT_VERIFY_SPRITE_REPORT'] = str(output_dir / 'sprite-contract.json')

                cpu_dir = output_dir / 'cpu'
                cpu_dir.mkdir()
                fixtures = WORKSPACE / 'My32Blit_C/src/test/unit/memory'
                common = ['arm-none-eabi-gcc', '-mcpu=cortex-m7', '-mthumb', '-O2',
                          '-ffunction-sections', '-fdata-sections', '-nostdlib',
                          '-Wl,--gc-sections', '-I' + str(WORKSPACE / 'My32Blit_C/src/sdk')]
                for name, source in (
                    ('firmware-heap', WORKSPACE / 'My32Blit_C/src/platform/utils/sysmem.c'),
                    ('app-heap', WORKSPACE / 'My32Blit_C_Boilerplate/syscalls.c')):
                    command = common + [str(source), str(fixtures / 'heap_fixture.c'),
                                        '-T' + str(fixtures / 'heap_fixture.ld'),
                                        '-o', str(cpu_dir / f'{name}.elf')]
                    success = run_command(command, output_dir / f'{name}-compile.log',
                                          report['commands']) and success
                command = common + [str(fixtures / 'input_fixture.c'),
                                    '-Wl,-u,input_calibration_valid', '-Wl,-u,input_calibration_checksum',
                                    '-Wl,-u,input_axis',
                                    '-T' + str(fixtures / 'input_fixture.ld'), '-lgcc',
                                    '-o', str(cpu_dir / 'input.elf')]
                success = run_command(command, output_dir / 'input-compile.log',
                                      report['commands']) and success
                graphics = WORKSPACE / 'My32Blit_C/src/sdk/engine/graphics'
                command = common + ['-DBLIT_APP_BUILD', '-fno-builtin',
                                    '-I' + str(WORKSPACE / 'My32Blit_C/src/apps/launcher'),
                                    str(fixtures / 'sprite_fixture.c'), str(graphics / 'surface.c'),
                                    str(graphics / 'blend.c'), str(graphics / 'decode/sprite.c'),
                                    str(WORKSPACE / 'My32Blit_C/src/apps/launcher/metadata.c'),
                                    str(WORKSPACE / 'My32Blit_C/src/sdk/engine/types/rect.c'),
                                    '-T' + str(fixtures / 'input_fixture.ld'), '-Wl,-e,sprite_test_load',
                                    '-Wl,-u,sprite_test_pixel', '-Wl,-u,sprite_test_owned', '-Wl,-u,sprite_test_unload',
                                    '-Wl,-u,sprite_test_blit', '-Wl,-u,sprite_test_palette_blit', '-Wl,-u,metadata_test_load',
                                    '-Wl,-u,metadata_test_icon_size', '-Wl,-u,metadata_test_splash_size',
                                    '-Wl,-u,metadata_test_prefix',
                                    '-lgcc', '-o', str(cpu_dir / 'sprite.elf')]
                success = run_command(command, output_dir / 'sprite-compile.log',
                                      report['commands']) and success
                command = common + ['-I' + str(fixtures / 'stubs'),
                                    '-I' + str(WORKSPACE / 'My32Blit_C/src/sdk/engine'),
                                    '-I' + str(WORKSPACE / 'My32Blit_C/src/apps/launcher'), '-fno-builtin',
                                    str(fixtures / 'installer_fixture.c'),
                                    str(WORKSPACE / 'My32Blit_C/src/apps/launcher/flash_installer.c'),
                                    str(WORKSPACE / 'My32Blit_C/src/apps/launcher/flash_status.c'),
                                    str(WORKSPACE / 'My32Blit_C/src/apps/launcher/flash_cache.c'),
                                    '-Wl,-u,cache_test_install', '-Wl,-u,installer_test_validate',
                                    '-Wl,-u,installer_test_status',
                                    '-T' + str(fixtures / 'storage_fixture.ld'), '-Wl,-e,installer_test_install',
                                    '-lgcc', '-o', str(cpu_dir / 'installer.elf')]
                success = run_command(command, output_dir / 'installer-compile.log', report['commands']) and success
                command = common + ['-I' + str(fixtures / 'stubs'),
                                    '-I' + str(WORKSPACE / 'My32Blit_C/src/sdk/engine'),
                                    '-I' + str(WORKSPACE / 'My32Blit_C/src/apps/launcher'),
                                    str(fixtures / 'safety_fixture.c'),
                                    str(WORKSPACE / 'My32Blit_C/src/apps/launcher/flash_safety.c'),
                                    '-Wl,-u,safety_end', '-Wl,-u,safety_callback',
                                    '-T' + str(fixtures / 'input_fixture.ld'), '-Wl,-e,safety_begin',
                                    '-o', str(cpu_dir / 'safety.elf')]
                success = run_command(command, output_dir / 'safety-compile.log', report['commands']) and success
                sdk_root = WORKSPACE / 'My32Blit_C'
                command = common + ['-DSTM32H750xx', '-DUSE_HAL_DRIVER', '-fno-builtin',
                                    '-I' + str(sdk_root / 'src/platform/bsp'),
                                    '-I' + str(sdk_root / 'src/platform/utils'),
                                    '-I' + str(sdk_root / 'st'), '-I' + str(sdk_root / 'st/CMSIS'),
                                    '-I' + str(sdk_root / 'st/STM32H7xx_HAL_Driver/Inc'),
                                    str(fixtures / 'qspi_fixture.c'),
                                    str(sdk_root / 'src/platform/bsp/core/quadspi.c'),
                                    '-T' + str(fixtures / 'input_fixture.ld'), '-Wl,-e,driver_write',
                                    '-Wl,-u,driver_erase', '-Wl,-u,driver_read', '-Wl,-u,driver_map',
                                    '-lgcc', '-o', str(cpu_dir / 'qspi.elf')]
                success = run_command(command, output_dir / 'qspi-compile.log', report['commands']) and success
                command = common + ['-fno-builtin',
                                    '-I' + str(sdk_root / 'ext/fatfs/src'),
                                    '-I' + str(fixtures / 'stubs'),
                                    '-I' + str(sdk_root / 'src/sdk/engine'),
                                    str(fixtures / 'save_fixture.c'),
                                    str(sdk_root / 'src/sdk/engine/services/save.c'),
                                    str(sdk_root / 'src/sdk/engine/services/file.c'),
                                    '-T' + str(fixtures / 'storage_fixture.ld'), '-Wl,-e,save_context',
                                    '-Wl,-u,save_bind', '-Wl,-u,save_write', '-Wl,-u,save_read',
                                    '-Wl,-u,save_remove', '-Wl,-u,save_find', '-Wl,-u,save_seed', '-Wl,-u,append_open',
                                    '-Wl,-u,append_write', '-Wl,-u,append_close', '-Wl,-u,append_close_all',
                                    '-lc', '-lgcc', '-o', str(cpu_dir / 'save.elf')]
                success = run_command(command, output_dir / 'save-compile.log', report['commands']) and success
                command = common + ['-DBLIT_APP_BUILD', '-fno-builtin', '-I' + str(fixtures / 'stubs'),
                                    str(fixtures / 'bridge_fixture.c'), str(sdk_root / 'standalone/api_bridge.c'),
                                    '-T' + str(fixtures / 'input_fixture.ld'), '-Wl,-e,bridge_setup',
                                    '-Wl,-u,bridge_save', '-Wl,-u,bridge_load', '-Wl,-u,bridge_remove',
                                    '-Wl,-u,bridge_tick', '-Wl,-u,bridge_caps', '-Wl,-u,bridge_optional_calls', '-Wl,-u,bridge_diagnostics',
                                    '-lgcc', '-o', str(cpu_dir / 'bridge.elf')]
                success = run_command(command, output_dir / 'bridge-compile.log', report['commands']) and success
                command = common + ['-fno-builtin', '-I' + str(fixtures / 'stubs'),
                                    str(fixtures / 'audio_fixture.c'),
                                    str(sdk_root / 'src/sdk/engine/audio/audio.c'),
                                    '-T' + str(fixtures / 'input_fixture.ld'), '-Wl,-e,audio_prepare',
                                    '-Wl,-u,audio_reset', '-Wl,-u,audio_state',
                                    '-lgcc', '-o', str(cpu_dir / 'audio.elf')]
                success = run_command(command, output_dir / 'audio-compile.log', report['commands']) and success
                command = common + ['-fno-builtin', '-I' + str(fixtures / 'stubs'),
                                    str(fixtures / 'diagnostics_fixture.c'),
                                    str(sdk_root / 'src/sdk/engine/core/diagnostics.c'),
                                    str(sdk_root / 'src/sdk/engine/audio/audio.c'),
                                    str(sdk_root / 'standalone/diagnostic_alloc.c'),
                                    str(WORKSPACE / 'My32Blit_C_Boilerplate/syscalls.c'),
                                    '-T' + str(fixtures / 'heap_fixture.ld'), '-Wl,-e,diagnostic_start',
                                    '-Wl,-u,diagnostic_snapshot', '-Wl,-u,diagnostic_adjust',
                                    '-Wl,-u,diagnostic_request', '-Wl,-u,diagnostic_push', '-Wl,-u,diagnostic_tick',
                                    '-lgcc', '-o', str(cpu_dir / 'diagnostics.elf')]
                success = run_command(command, output_dir / 'diagnostics-compile.log', report['commands']) and success
                command = common + [str(fixtures / 'startup_fixture.c'),
                                    str(WORKSPACE / 'My32Blit_C/standalone/startup_user.S'),
                                    '-T' + str(WORKSPACE / 'My32Blit_C/src/sdk/app.ld'),
                                    '-o', str(cpu_dir / 'startup.elf')]
                success = run_command(command, output_dir / 'startup-compile.log',
                                      report['commands']) and success
                packaged = common + [str(fixtures / 'package_fixture.c'),
                                     str(WORKSPACE / 'My32Blit_C/standalone/startup_user.S'),
                                     '-Wl,--emit-relocs', '-T' + str(WORKSPACE / 'My32Blit_C/src/sdk/app.ld'),
                                     '-o', str(cpu_dir / 'package.elf')]
                success = run_command(packaged, output_dir / 'package-fixture-compile.log', report['commands']) and success
                success = run_command(['arm-none-eabi-objcopy', '-O', 'binary', str(cpu_dir / 'package.elf'),
                                       str(cpu_dir / 'package.bin')], output_dir / 'package-fixture-binary.log', report['commands']) and success
                success = run_command([sys.executable, str(TOOLS / 'blit_build.py'), 'relocs',
                                       '--elf-file', str(cpu_dir / 'package.elf'), '--bin-file', str(cpu_dir / 'package.bin'),
                                       '--output', str(cpu_dir / 'package.blit')], output_dir / 'package-fixture-pack.log', report['commands']) and success
                unsupported = packaged[:-2] + ['-DPACKAGE_UNSUPPORTED_MOVW', '-o', str(cpu_dir / 'unsupported.elf')]
                success = run_command(unsupported, output_dir / 'unsupported-compile.log', report['commands']) and success
                success = run_command(['arm-none-eabi-objcopy', '-O', 'binary', str(cpu_dir / 'unsupported.elf'),
                                       str(cpu_dir / 'unsupported.bin')], output_dir / 'unsupported-binary.log', report['commands']) and success
                log = output_dir / 'unsupported-package-reject.log'
                accepted = run_command([sys.executable, str(TOOLS / 'blit_build.py'), 'relocs',
                                        '--elf-file', str(cpu_dir / 'unsupported.elf'), '--bin-file', str(cpu_dir / 'unsupported.bin'),
                                        '--output', str(cpu_dir / 'unsupported.blit')], log, report['commands'])
                report['commands'][-1]['expected_rejection'] = True
                success = (not accepted and 'Unsupported MOVW/MOVT' in log.read_text()) and success
                for flag, region in (('MEMORY_OVERSIZE_D2', 'RAM_D2'),
                                     ('MEMORY_OVERSIZE_HOT', 'DTCMRAM')):
                    log = output_dir / f'{flag.lower()}-reject.log'
                    oversized = command[:-2] + [f'-D{flag}', '-o', str(cpu_dir / f'{flag}.elf')]
                    accepted = run_command(oversized, log, report['commands'])
                    report['commands'][-1]['expected_rejection'] = True
                    success = (not accepted and region in log.read_text() and
                               'overflowed' in log.read_text()) and success
                if success:
                    os.environ['BLIT_VERIFY_CPU_DIR'] = str(cpu_dir)

    if success:
        # Module names are loaded only after build paths are exported so
        # @skipUnless reflects this invocation, not a prior cached session.
        suite = unittest.defaultTestLoader.discover(str(TOOLS / 'tests'), top_level_dir=str(TOOLS))
        with (output_dir / 'tests.log').open('w', encoding='utf-8') as log:
            result = unittest.TextTestRunner(stream=log, verbosity=2,
                                            resultclass=RecordedResult).run(suite)
        print((output_dir / 'tests.log').read_text(), end='')
        report['tests'] = result.records
        report['tests_run'] = result.testsRun
        report['known_failures'] = len(result.expectedFailures)
        report['skipped'] = len(result.skipped)
        success = result.wasSuccessful() and (not args.strict or
                    (not result.expectedFailures and (args.tools_only or not result.skipped)))
    report['status'] = ('baseline_reproduced_with_known_failures' if success and report.get('known_failures')
                        else 'passed' if success else 'failed')
    report['mode'] = 'tools_only' if args.tools_only else 'fresh_builds_and_tools'
    report_path = output_dir / 'verification.json'
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"Verification: {report['status']}; report: {report_path}")
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
