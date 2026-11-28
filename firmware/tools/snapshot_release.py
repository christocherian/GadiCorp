"""Create an immutable source checkpoint. A source checkpoint is NOT flashable."""
import argparse
import hashlib
import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

FW = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--id', required=True)
    p.add_argument('--hex', type=Path, help='Only a real combined application image from a successful target build')
    p.add_argument('--build-log', type=Path)
    a = p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', a.id):
        p.error('Invalid build ID')
    if a.hex and (a.hex.suffix.lower() != '.hex' or not a.hex.is_file() or not a.build_log or not a.build_log.is_file()):
        p.error('A flashable snapshot needs an existing combined .hex and target build log')
    release = FW/'releases'/a.id
    release.mkdir(parents=True, exist_ok=False)
    files = sorted(x for x in (FW/'app').rglob('*') if x.is_file() and
                   not any(part in {'.git','build','mtb_shared'} for part in x.relative_to(FW/'app').parts) and
                   x.name not in ('sk_room_key.h', 'ho_build_id.h'))
    manifest = dict(build_id=a.id, created_utc=datetime.now(timezone.utc).isoformat(),
                    contract='v1.2 (CONTRACTS S12 normative)', base='AI Hub deploy vision release-v1.1.2',
                    target='KIT_PSE84_EVAL_EPC2', toolchain='GCC_ARM Debug hardfp (requested)',
                    status='TARGET_BUILT_NOT_HARDWARE_QUALIFIED' if a.hex else 'SOURCE_ONLY_NOT_FLASHABLE',
                    hardware_qualified=False, mask_validated=False,
                    unimplemented_adapters=['speaker audio (clips are events only)', 'physical ADC pot', 'RGB LED', 'watchdog'],
                    unverified_on_hardware=['mask producer contract (HO_MASK_VALIDATED=0)', 'desk zones (HO_DESK_ENABLED=0)',
                                            'PDM mic on CM55 (HO_AUDIO_PDM=0 stub by default)', 'UART/RTOS timing', 'DSI card', 'BTN GPIO'],
                    files={str(x.relative_to(FW/'app')).replace('\\','/'):sha(x) for x in files})
    with zipfile.ZipFile(release/'source.zip','w',zipfile.ZIP_DEFLATED) as z:
        for x in files:
            z.write(x, 'app/'+x.relative_to(FW/'app').as_posix())
    manifest['source_zip_sha256'] = sha(release/'source.zip')
    if a.hex:
        shutil.copyfile(a.hex, release/'combined.hex')
        shutil.copyfile(a.build_log, release/'target-build.log')
        manifest['hex_sha256'] = sha(release/'combined.hex')
    (release/'build-info.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    (release/'README.md').write_text(
        f'# {a.id}\n\nStatus: **{manifest["status"]}**. Hardware qualification has not been performed.\n\n'
        'Restore source: extract source.zip to a fresh directory inside firmware/. In ModusToolbox Project Creator, '
        'select KIT_PSE84_EVAL_EPC2 and Browse for application -> extracted app; create the generated project inside firmware/mtb_workspace. '
        'Or overlay it onto a stock v1.1.2 project with firmware/tools/apply_overlay.ps1. Build GCC_ARM Debug hardfp using firmware/build_target.ps1 -ProjectPath <project>. '
        'Program only the verified combined application for the lab board\'s existing QSPI boot configuration; keep its provisioning unchanged. '
        'Close Tera Term/bridge before the qualification probe; reset -> unbound/CHECKING -> fresh relay binding -> sync_policy. '
        'Run hardware_checks/slot1.md then slot2.md. Do not restore a previous boot nonce or queued command.\n\n'
        'This checkpoint does not certify a working mask hook, PDM capture, desk zones, speaker audio or ADC (host tests only: firmware/reports/QUALIFICATION.md). '
        'If no combined.hex is present, there is no firmware binary to flash.\n',encoding='utf-8')
    print(release)


if __name__ == '__main__':
    main()
