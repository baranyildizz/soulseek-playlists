import hashlib
import io
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import updater


def package(files=('Soulseek Playlists/Soulseek Playlists.exe', 'Soulseek Playlists/_internal/x.dll')):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for name in files:
            archive.writestr(name, 'new')
    return stream.getvalue()


class FakeSession:
    def __init__(self, data): self.data = data
    def get(self, *args, **kwargs): return self
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def raise_for_status(self): pass
    def iter_content(self, size): return [self.data[:10], self.data[10:]]


def release(tag='v99.0.0', **asset):
    return {'tag_name': tag, 'assets': [dict({
        'name': updater.PACKAGE, 'size': 10, 'digest': 'sha256:' + 'a' * 64,
        'browser_download_url': f'https://github.com/{updater.REPOSITORY}/releases/download/{tag}/{updater.PACKAGE}'}, **asset)]}


class UpdaterTests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(updater.version_tuple('v0.3.0-beta.1'), (0, 3, 0))
        self.assertGreater(updater.version_tuple('v0.10.0'), updater.version_tuple('v0.9.5'))
        self.assertIsNone(updater.parse_release(release('v' + updater.VERSION)))
        self.assertIsNone(updater.parse_release(release('v0.1.0')))
        self.assertIsNone(updater.parse_release(release('nightly')))
        self.assertEqual(updater.parse_release(release())['version'], '99.0.0')

    def test_only_verified_packages_of_this_repository_are_installable(self):
        for bad in ({'digest': None}, {'digest': 'md5:1'}, {'browser_download_url': 'https://example.com/x.zip'},
                    {'size': updater.MAX_SIZE + 1}, {'name': 'other.zip'}):
            self.assertEqual(updater.parse_release(release(**bad))['url'], '', bad)

    def test_download_is_verified(self):
        data = package()
        good = {'url': 'x', 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        with tempfile.TemporaryDirectory() as folder:
            program = updater.download_package(good, Path(folder) / 'u', session=FakeSession(data))
            self.assertTrue((program / updater.EXE).is_file())
            with self.assertRaises(updater.UpdateError):
                updater.download_package(dict(good, sha256='0' * 64), Path(folder) / 'u', session=FakeSession(data))
            self.assertFalse((Path(folder) / 'u' / 'new').exists())
            broken = package(('readme.txt',))
            with self.assertRaises(updater.UpdateError):
                updater.download_package({'url': 'x', 'size': 1, 'sha256': hashlib.sha256(broken).hexdigest()},
                                         Path(folder) / 'u', session=FakeSession(broken))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_swap_waits_replaces_and_rolls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            app, new, work = root / 'Program ü' / 'App', root / 'work' / 'new' / 'App', root / 'work'
            for path, text in ((app, 'old'), (new, 'new')):
                path.mkdir(parents=True)
                (path / 'marker.txt').write_text(text)
            running = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(2)'])
            started = time.time()
            subprocess.run(updater.swap_command(new, app, work, running.pid), check=True, timeout=60)
            self.assertGreater(time.time() - started, 1.5)
            running.wait()
            self.assertEqual((app / 'marker.txt').read_text(), 'new')
            self.assertFalse(app.with_name('App.eski').exists())
            subprocess.run(updater.swap_command(root / 'missing', app, work, running.pid), check=True, timeout=60)
            self.assertEqual((app / 'marker.txt').read_text(), 'new')
            self.assertTrue((work / 'update-error.txt').is_file())

    def test_checkout_is_only_fast_forwarded_when_clean(self):
        with tempfile.TemporaryDirectory() as folder:
            origin, clone = Path(folder) / 'origin', Path(folder) / 'clone'
            env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com',
                       GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.com')

            def run(*args):
                subprocess.run(['git', *map(str, args)], check=True, capture_output=True, env=env)
            run('init', '-b', 'main', origin)
            (origin / 'a.txt').write_text('1')
            run('-C', origin, 'add', '.')
            run('-C', origin, 'commit', '-m', '1')
            run('clone', origin, clone)
            (origin / 'a.txt').write_text('2')
            run('-C', origin, 'commit', '-am', '2')
            (clone / 'a.txt').write_text('mine')
            with self.assertRaises(updater.UpdateError):
                updater.update_checkout(clone)
            self.assertEqual((clone / 'a.txt').read_text(), 'mine')
            run('-C', clone, 'checkout', '--', '.')
            (clone / 'user-data.txt').write_text('kept')
            updater.update_checkout(clone)
            self.assertEqual(((clone / 'a.txt').read_text(), (clone / 'user-data.txt').read_text()), ('2', 'kept'))


if __name__ == '__main__':
    unittest.main()
