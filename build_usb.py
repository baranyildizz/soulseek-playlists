"""Folder for a USB stick: one-click installer, the Windows package and the official slskd zip.

python build_usb.py <release folder> <slskd-…-win-x64.zip> <target folder>
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# Official release asset of slskd 0.26.0, the version this app is tested with.
SLSKD_SHA256 = '942299d8c97da6cc1f6cd82dcd4a3662b97b82fbd1742df4bec165b79357268a'


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def main(release, slskd, target):
    release, target = Path(release), Path(target)
    if sha256(slskd) != SLSKD_SHA256:
        raise SystemExit('slskd zip is not the official 0.26.0 download')
    if target.exists():
        raise SystemExit(f'{target} already exists')
    files = target / 'dosyalar'
    files.mkdir(parents=True)
    shutil.copy2(ROOT / 'installer' / 'KUR.cmd', target)
    shutil.copy2(ROOT / 'installer' / 'KURULUM.txt', target)
    shutil.copy2(ROOT / 'installer' / 'kur.ps1', files)
    shutil.copy2(release / 'Soulseek-Playlists-Windows.zip', files)
    shutil.copy2(slskd, files / 'slskd-win-x64.zip')
    sums = {name: sha256(files / name) for name in ('Soulseek-Playlists-Windows.zip', 'slskd-win-x64.zip')}
    (files / 'SHA256.json').write_text(json.dumps(sums, indent=2), encoding='utf-8')
    print('USB folder:', target)


if __name__ == '__main__':
    main(*sys.argv[1:4])
