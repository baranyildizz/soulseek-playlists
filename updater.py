"""Updates from GitHub Releases: check at start, ask, verify the download, swap, restart.

The Windows package is replaced as a whole after the app has closed; settings and history
live elsewhere and are not touched. A git checkout is fast-forwarded instead.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import requests
from PySide6.QtCore import QThread, Signal

from i18n import tr

VERSION = '0.4.0'
REPOSITORY = 'baranyildizz/soulseek-playlists'
PACKAGE = 'Soulseek-Playlists-Windows.zip'
FOLDER = 'Soulseek Playlists'               # folder inside the package
EXE = 'Soulseek Playlists.exe'
MAX_SIZE = 600 * 1024 * 1024
HEADERS = {'Accept': 'application/vnd.github+json', 'User-Agent': 'SoulseekPlaylists'}
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

# Runs after the app has closed. Any failure puts the previous version back.
SWAP_SCRIPT = r'''param([int]$ProcessId, [string]$App, [string]$New, [string]$Exe)
$ErrorActionPreference = 'Stop'
$old = $App + '.eski'
try { Wait-Process -Id $ProcessId -Timeout 90 -ErrorAction Stop } catch { if (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue) { exit 1 } }
try {
    if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
    for ($i = 0; ; $i++) {
        try { Move-Item -LiteralPath $App -Destination $old; break } catch { if ($i -ge 20) { throw }; Start-Sleep -Milliseconds 500 }
    }
    try { Move-Item -LiteralPath $New -Destination $App }
    catch {
        if (Test-Path -LiteralPath $App) { Remove-Item -LiteralPath $App -Recurse -Force }
        Move-Item -LiteralPath $old -Destination $App
        throw
    }
    Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
} catch { $_.Exception.Message | Out-File -LiteralPath (Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'update-error.txt') -Encoding utf8 }
if (Test-Path -LiteralPath (Join-Path $App $Exe)) { Start-Process -FilePath (Join-Path $App $Exe) -WorkingDirectory $App }
'''


class UpdateError(Exception):
    """Message is ready to show."""


def version_tuple(text) -> tuple:
    """(0, 3, 0) from 'v0.3.0' or 'v0.3.0-beta.1'; () when it is not a version."""
    match = re.match(r'v?(\d+)\.(\d+)(?:\.(\d+))?', str(text or ''))
    return tuple(int(part or 0) for part in match.groups()) if match else ()


def parse_release(data) -> dict | None:
    """The newer release described by GitHub's answer, or None."""
    version = version_tuple(data.get('tag_name'))
    if not version or version <= version_tuple(VERSION) or data.get('draft'):
        return None
    asset = next((a for a in data.get('assets') or [] if a.get('name') == PACKAGE), {})
    digest = str(asset.get('digest') or '')
    url = str(asset.get('browser_download_url') or '')
    valid = (re.fullmatch(r'sha256:[0-9a-f]{64}', digest)
             and url.startswith(f'https://github.com/{REPOSITORY}/releases/download/')
             and 0 < int(asset.get('size') or 0) <= MAX_SIZE)
    return {'version': '.'.join(map(str, version)), 'url': url if valid else '',
            'sha256': digest.removeprefix('sha256:') if valid else '', 'size': int(asset.get('size') or 0),
            'page': f'https://github.com/{REPOSITORY}/releases/latest'}


def latest_release() -> dict | None:
    response = requests.get(f'https://api.github.com/repos/{REPOSITORY}/releases/latest', headers=HEADERS, timeout=(5, 15))
    response.raise_for_status()
    return parse_release(response.json())


def kind() -> str:
    """'package' (the exe), 'git' (a checkout that can be fast-forwarded) or 'manual'."""
    if getattr(sys, 'frozen', False):
        return 'package'
    return 'git' if (Path(__file__).resolve().parent / '.git').exists() and shutil.which('git') else 'manual'


def download_package(release, folder, progress=lambda percent: None, session=requests) -> Path:
    """Download, verify and unpack; returns the unpacked program folder."""
    if not release.get('url'):
        raise UpdateError(tr('Bu sürümün otomatik kurulabilen paketi yok.'))
    folder = Path(folder)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    archive, digest, received = folder / PACKAGE, hashlib.sha256(), 0
    with session.get(release['url'], headers={'User-Agent': HEADERS['User-Agent']}, stream=True, timeout=(5, 30)) as response:
        response.raise_for_status()
        with archive.open('wb') as stream:
            for chunk in response.iter_content(256 * 1024):
                received += len(chunk)
                if received > MAX_SIZE:
                    raise UpdateError(tr('İndirilen paket beklenenden büyük; güncelleme durduruldu.'))
                digest.update(chunk)
                stream.write(chunk)
                progress(min(99, received * 100 // max(1, release['size'])))
    if digest.hexdigest() != release['sha256']:
        archive.unlink()
        raise UpdateError(tr('İndirilen paket doğrulanamadı; güncelleme durduruldu.'))
    with zipfile.ZipFile(archive) as package:
        package.extractall(folder / 'new')
    archive.unlink()
    program = folder / 'new' / FOLDER
    if not (program / EXE).is_file() or not (program / '_internal').is_dir():
        raise UpdateError(tr('Paketin içeriği eksik; güncelleme durduruldu.'))
    return program


def swap_command(program, app, folder, process_id=None) -> list[str]:
    """Command to start just before exiting: waits for this process, swaps the folders, restarts."""
    script = Path(folder) / 'swap.ps1'
    script.write_text(SWAP_SCRIPT, encoding='utf-8-sig')
    return ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', str(script),
            '-ProcessId', str(process_id or os.getpid()), '-App', str(app), '-New', str(program), '-Exe', EXE]


def git(root, *args) -> str:
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, timeout=120, creationflags=NO_WINDOW,
                            env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
    if result.returncode:
        raise UpdateError(tr('Kaynak kod güncellenemedi (git {step}).').format(step=args[0]))
    return result.stdout.decode(errors='replace').strip()


def update_checkout(root) -> None:
    """Fast-forward a clean checkout of the main branch; local work is never overwritten."""
    if git(root, 'rev-parse', '--abbrev-ref', 'HEAD') != 'main' or git(root, 'status', '--porcelain', '-uno'):
        raise UpdateError(tr('Kaynak klasörde yerel değişiklik var; otomatik güncellenmedi.'))
    git(root, 'fetch', 'origin', 'main')
    git(root, 'merge', '--ff-only', 'FETCH_HEAD')


class UpdateCheck(QThread):
    found = Signal(dict)
    nothing = Signal(str)

    def run(self):
        try:
            release = latest_release()
        except (requests.RequestException, ValueError, TypeError):
            self.nothing.emit(tr('Güncelleme kontrol edilemedi; internet bağlantısını kontrol edin.'))
            return
        if release:
            self.found.emit(release)
        else:
            self.nothing.emit(tr('En güncel sürümü kullanıyorsunuz ({version}).').format(version=VERSION))


class UpdateInstall(QThread):
    """Prepares the update; `ready` carries the command that finishes it after the app has closed."""
    progress = Signal(int)
    ready = Signal(list)
    failed = Signal(str)

    def __init__(self, release, root, parent=None):
        super().__init__(parent)
        self.release, self.root = release, Path(root)

    def run(self):
        try:
            if kind() == 'package':
                folder = self.root / 'updates'
                app = Path(sys.executable).resolve().parent
                self.ready.emit(swap_command(download_package(self.release, folder, self.progress.emit), app, folder))
            else:
                source = Path(__file__).resolve().parent
                update_checkout(source)
                self.ready.emit([sys.executable, str(source / 'playlist_app.py')])
        except UpdateError as error:
            self.failed.emit(str(error))
        except (OSError, requests.RequestException, subprocess.SubprocessError, zipfile.BadZipFile):
            self.failed.emit(tr('Güncelleme indirilemedi veya hazırlanamadı. Mevcut sürüm çalışmaya devam ediyor.'))
