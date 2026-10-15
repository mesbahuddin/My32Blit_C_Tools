"""Build adjacent example/game consumers and validate packages without deployment."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from blit import inspect_package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-root', type=Path, required=True,
                        help='New output directory; existing directories are rejected')
    args = parser.parse_args()
    root = args.build_root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    workspace = Path(__file__).resolve().parent.parent
    toolchain = workspace / 'My32Blit_C/cmake/toolchains/gcc-arm-none-eabi.cmake'
    report = dict(projects=[], packages=[], status='failed')
    success = True
    for name, folder, count in (('examples', 'My32Blit_C_Examples', 33),
                                ('doom', 'My32Blit_C_Doom', 1),
                                ('pop', 'My32Blit_C_PoP', 1)):
        build = root / name
        entry = dict(name=name, source=str(workspace / folder), expected_packages=count, commands=[])
        report['projects'].append(entry)
        commands = [('configure', ['cmake', '-S', str(workspace / folder), '-B', str(build), '-G', 'Ninja',
                                  f'-DCMAKE_TOOLCHAIN_FILE={toolchain.as_posix()}',
                                  f'-DPython3_EXECUTABLE={Path(sys.executable).as_posix()}',
                                  '-DCMAKE_BUILD_TYPE=MinSizeRel']),
                    ('build', ['cmake', '--build', str(build), '-j', '6'])]
        for stage, command in commands:
            print(f'{name}: {stage}', flush=True)
            result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, errors='replace')
            log = root / f'{name}-{stage}.log'
            log.write_text(result.stdout, encoding='utf-8')
            entry['commands'].append(dict(command=command, exit_code=result.returncode, log=str(log)))
            if result.returncode:
                success = False
                break
        packages = sorted(build.rglob('*.blit')) if build.exists() else []
        if len(packages) != count:
            success = False
        for package in packages:
            data = package.read_bytes()
            checks = [inspect_package(data, offset) for offset in (0, 65536, 131072)]
            report['packages'].append(dict(file=str(package), sha256=hashlib.sha256(data).hexdigest(),
                                           checks=checks))
            success = all(check['valid'] for check in checks) and success
    report['status'] = 'passed' if success else 'failed'
    (root / 'consumers.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"Consumer verification: {report['status']}; {len(report['packages'])} packages; {root}")
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
