"""Build firmware/handover-lab-source-kit.zip: everything the Live Lab PC needs to BUILD the HANDOVER
image there (ModusToolbox is not installed on the build PC) and to run the Slot-1/Slot-2 runbooks.
SOURCE ONLY: no Arm hex, no hardware qualification, no secrets (no sk_room_key.h, no .env, no tokens).

    python firmware/tools/package_lab.py
"""
import hashlib
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW = ROOT / 'firmware'
ARCHIVE = FW / 'handover-lab-source-kit.zip'
SKIP_PARTS = {'.git', 'build', 'mtb_shared', '__pycache__', 'logs', 'out', 'runs'}
SKIP_NAMES = {'sk_room_key.h', 'ho_build_id.h', '.env'}


def files_under(base, patterns=('*',)):
    out = []
    for pat in patterns:
        for p in base.rglob(pat):
            rel = p.relative_to(ROOT)
            if p.is_file() and not (set(rel.parts) & SKIP_PARTS) and p.name not in SKIP_NAMES and p.suffix != '.pyc':
                out.append(p)
    return out


def main():
    subprocess.run([sys.executable, str(FW / 'tools/make_overlay_manifest.py')], check=True)
    files = files_under(FW / 'app')
    files += [FW / n for n in ('README.md', 'build_target.ps1', '.gitignore')]
    files += [FW / 'tools' / n for n in ('apply_overlay.ps1', 'overlay_manifest.json', 'make_overlay_manifest.py',
                                         'verify_source.py', 'snapshot_release.py')]
    files += [FW / 'reports' / n for n in ('QUALIFICATION.md', 'native-tests.log')]
    files += [p for p in (ROOT / 'hardware_checks').glob('*.md')] + [ROOT / 'hardware_checks/probe.py']
    files += files_under(ROOT / 'hardware_checks/slot1_audio')
    files += [ROOT / 'soundkey/__init__.py', ROOT / 'soundkey/README.md', ROOT / 'soundkey/gen_key_header.py',
              ROOT / 'soundkey/.env.example']
    files += files_under(ROOT / 'soundkey/py', ('*.py',))
    files += [ROOT / 'bridge' / n for n in ('serial_bridge.py', 'requirements.txt', 'requirements-oldpython.txt',
                                            'README.md', '.env.example')]
    files = sorted({p for p in files if p.is_file()})
    leaks = [p for p in files if p.name in SKIP_NAMES]
    assert not leaks, leaks
    stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')
    with zipfile.ZipFile(ARCHIVE, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in files:
            z.write(path, path.relative_to(ROOT).as_posix())
        # offline lab PC: pure-Python pyserial 3.5 (BSD-3-Clause) beside probe.py and serial_bridge.py; the
        # script's own folder is on sys.path, so `import serial` works without pip / internet
        site = ROOT / '.venv' / 'Lib' / 'site-packages'
        vendored = sorted((site / 'serial').rglob('*.py'))
        assert len(vendored) >= 20 and (site / 'pyserial-3.5.dist-info').is_dir(), 'pyserial 3.5 missing from .venv'
        for p in vendored:
            for dest in ('hardware_checks', 'bridge'):
                z.write(p, f'{dest}/{p.relative_to(site).as_posix()}')
        z.writestr('READ_FIRST.txt',
                   f'HANDOVER Live Lab source kit, CONTRACTS v1.2, built {stamp}. SOURCE ONLY: no Arm hex, nothing\n'
                   'here has run on the board yet. No secrets inside (no room key, no tokens).\n\n'
                   '1. Extract to C:\\Users\\<you>\\Desktop\\handover (keep the folder layout).\n'
                   '2. Open hardware_checks\\slot1.md and follow it top to bottom (copy-paste PowerShell).\n'
                   '   Build route A (no internet needed): firmware\\tools\\apply_overlay.ps1 onto the lab\'s stock\n'
                   '   ml-aihub-deploy-vision project, then firmware\\build_target.ps1. Route B: Project Creator import.\n'
                   '3. Probe output: python hardware_checks\\probe.py --port COM4 (close Tera Term first).\n'
                   '4. Audio-path test WAVs: hardware_checks\\slot1_audio\\ (PUBLIC test key only).\n'
                   'Never replay an old boot nonce or a pending command. Export evidence before the slot ends.\n')
    digest = hashlib.sha256(ARCHIVE.read_bytes()).hexdigest()
    ARCHIVE.with_suffix('.sha256').write_text(digest + '  ' + ARCHIVE.name + '\n', encoding='ascii')
    print(f'{ARCHIVE} ({ARCHIVE.stat().st_size / 1e6:.1f} MB, {len(files) + 1 + 2 * len(vendored)} entries)\nSHA256 {digest}')


if __name__ == '__main__':
    main()
