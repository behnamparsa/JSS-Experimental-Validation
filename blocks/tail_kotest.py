"""Prove Android wrapper completion without publishing device logs or changing test sources."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path('kfswatch')
EVIDENCE = Path('evidence/kotest.json')
EXPECTED = 'Total 20, Failure 0'
SUMMARY = re.compile(r'\bSystem\.out(?:\s*\(\s*\d+\))?\s*:\s*(Total \d+, Failure \d+)\s*$')


def capture(lines):
    observed = [m[1] for line in lines if (m := SUMMARY.search(line))]
    if observed != [EXPECTED]:
        raise ValueError('Expected one Android Kotest summary with 20 tests and 0 failures')
    receipt = dict(wrapper='io.github.irgaly.kfswatch.AndroidTest#commonTest', summary=observed[0],
                   inner_names_reported=False, source='Android System.out')
    EVIDENCE.write_text(json.dumps(receipt, indent=2) + '\n')


def prepare():
    # Keep the upstream build script intact. Point just this Gradle invocation
    # at a sibling copy with one additional API 29 device in the existing DSL.
    base = ROOT/'build.gradle.kts'
    ref = json.loads(Path(__file__).with_name('provenance').joinpath('kfswatch.json').read_text())
    digest = subprocess.check_output(['git', 'hash-object', '--no-filters', str(base)], text=True).strip()
    anchor = '                localDevices {\n'
    s = base.read_text()
    if digest != ref['build_files'][str(base)] or s.count(anchor) != 1:
        raise ValueError('Unexpected kfswatch build script')
    added = '''                    val jssDevice by registering {
                        device = "Pixel 6"
                        apiLevel = 29
                        systemImageSource = "aosp"
                    }
'''
    overlay = ROOT/'jss-device.gradle.kts'
    with overlay.open('x') as f:
        f.write(s.replace(anchor, anchor + added))
    with (Path(os.environ['RUNNER_TEMP'])/'kfswatch.init.gradle').open('x') as f:
        f.write("""gradle.settingsEvaluated { settings ->
    if (settings.gradle.parent == null) {
        settings.project(':kfswatch').buildFileName = 'jss-device.gradle.kts'
    }
}
""")
    (EVIDENCE.parent/'gmd.txt').write_text('api=29\ndevice=Pixel 6\nsource=aosp\nmodule=:kfswatch\n')


def verify():
    if os.environ['STYLE'] == 'GMD':
        # Gradle owns the emulator lifecycle. Read UTP's per-case device log
        # after shutdown. Missing or duplicate observations invalidate the run.
        folder = ROOT/'build/outputs/androidTest-results/managedDevice'
        def lines():
            for p in folder.rglob('*'):
                if 'logcat' in p.name.lower() and p.suffix in {'.txt', '.log'} and p.is_file():
                    if p.is_symlink() or p.stat().st_size > 64_000_000:
                        raise ValueError('Invalid UTP report')
                    with p.open(errors='replace') as stream:
                        yield from stream
        capture(lines())
    if json.loads(EVIDENCE.read_text())['summary'] != EXPECTED:
        raise ValueError('Missing Android Kotest summary')
    print('Android Kotest verified', EXPECTED)


if __name__ == '__main__':
    if sys.argv[1:] == ['capture']:
        data = subprocess.check_output(['adb', 'logcat', '-d', '-v', 'brief', '-s', 'System.out:I'],
                                       text=True, errors='replace', timeout=30)
        capture(data.splitlines())
    elif sys.argv[1:] == ['prepare']:
        prepare()
    elif sys.argv[1:] == ['verify']:
        verify()
    else:
        raise SystemExit('Expected prepare, capture or verify')
