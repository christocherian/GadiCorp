"""Verify (1) the vendor boot/security files are byte-identical to the official v1.1.2 ZIP and exactly
the four intended CM55 files are modified, (2) the vendored Sound Key library matches soundkey/c and its
VERSION.txt, (3) no generated secret room-key header is inside firmware/ (it must never be shipped)."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / '00_challenge_brief/infineon_docs/code-examples/machine-learning/mtb-example-psoc-edge-ml-aihub-deploy-vision-release-v1.1.2.zip'
EXPECTED = {'proj_cm55/Makefile', 'proj_cm55/source/main.c',
            'proj_cm55/source/inference_task.c', 'proj_cm55/source/lcd_task.c'}
VENDORED = ROOT / 'firmware/app/proj_cm55/source/handover/soundkey'


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    modified, count = [], 0
    if not ARCHIVE.is_file() or not (ROOT / 'soundkey/c').is_dir():
        # the Live Lab kit has neither the official ZIP nor soundkey/c: check what the kit can check
        found = [p.as_posix() for p in (ROOT / 'firmware').rglob('sk_room_key.h') if 'target_stubs' not in p.parts]
        print('repo-only checks skipped (official ZIP / soundkey/c not here). In the lab use '
              'tools/apply_overlay.ps1 -DryRun against the stock project (hash check per file).')
        print(f'room-key header inside firmware/: {found or "none"}')
        raise SystemExit(1 if found else 0)
    with zipfile.ZipFile(ARCHIVE) as source:
        for item in source.infolist():
            if item.is_dir():
                continue
            relative = item.filename.split('/', 1)[1]
            target = ROOT / 'firmware/app' / relative
            assert target.is_file(), f'Missing vendor file {relative}'
            count += 1
            if source.read(item) != target.read_bytes():
                modified.append(relative)
    assert set(modified) == EXPECTED, f'Unexpected vendor changes: {modified}'
    version = (VENDORED / 'VERSION.txt').read_text(encoding='utf-8')
    lib = sorted(p.name for p in (ROOT / 'soundkey/c').glob('sk_*.[ch]'))
    for n in lib:
        h = sha((VENDORED / n).read_bytes())
        assert h == sha((ROOT / 'soundkey/c' / n).read_bytes()), f'vendored {n} differs from soundkey/c'
        assert f'{h}  {n}' in version, f'VERSION.txt does not list {n} with its current hash'
    found = [p.as_posix() for p in (ROOT / 'firmware').rglob('sk_room_key.h') if 'target_stubs' not in p.parts]
    assert not found, f'a generated room-key header is inside firmware/: {found} (delete it; never ship it)'
    print(json.dumps({'vendor_files': count, 'modified': sorted(modified),
                      'boot_and_security': 'byte-identical to official zip',
                      'official_zip_sha256': sha(ARCHIVE.read_bytes()),
                      'vendored_soundkey': f'{len(lib)} files identical to soundkey/c and listed in VERSION.txt',
                      'room_key_header_in_tree': False}, indent=2))


if __name__ == '__main__':
    main()
