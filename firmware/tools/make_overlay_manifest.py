"""Write tools/overlay_manifest.json: for each vendor file HANDOVER modifies, the SHA256 of the official
ml-aihub-deploy-vision v1.1.2 original and of our version; plus our added files. apply_overlay.ps1 uses it
to refuse an overlay onto a different example version (unless -Force) and to verify the copy."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW = ROOT / 'firmware'
ZIP = ROOT / '00_challenge_brief/infineon_docs/code-examples/machine-learning/mtb-example-psoc-edge-ml-aihub-deploy-vision-release-v1.1.2.zip'
MODIFIED = ['proj_cm55/Makefile', 'proj_cm55/source/main.c', 'proj_cm55/source/inference_task.c', 'proj_cm55/source/lcd_task.c']
sha = lambda b: hashlib.sha256(b).hexdigest()


def main():
    with zipfile.ZipFile(ZIP) as z:
        names = {n.split('/', 1)[1]: n for n in z.namelist() if '/' in n}
        modified = {rel: {'vendor_sha256': sha(z.read(names[rel])), 'ours_sha256': sha((FW / 'app' / rel).read_bytes())}
                    for rel in MODIFIED}
    added = {p.relative_to(FW / 'app').as_posix(): sha(p.read_bytes())
             for p in sorted((FW / 'app/proj_cm55/source/handover').rglob('*'))
             if p.is_file() and p.name not in ('sk_room_key.h', 'ho_build_id.h')}
    out = {'base': 'mtb-example-psoc-edge-ml-aihub-deploy-vision v1.1.2', 'base_zip_sha256': sha(ZIP.read_bytes()),
           'modified': modified, 'added': added}
    (FW / 'tools/overlay_manifest.json').write_text(json.dumps(out, indent=1) + '\n', encoding='utf-8')
    print(f'overlay_manifest.json: {len(modified)} modified vendor files, {len(added)} added files')


if __name__ == '__main__':
    main()
