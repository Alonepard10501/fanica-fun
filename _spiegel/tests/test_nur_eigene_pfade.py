"""Der Commit-Schritt stagt nur spiegel/, committet höchstens einmal und holt vor dem Push nach."""

import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

import lauf

ICH = ['-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'core.autocrlf=false']


def git(ordner, *args):
    r = subprocess.run(['git', *ICH, *args], cwd=ordner, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(f'git {args}: {r.stderr}')
    return r.stdout


class NurEigenePfade(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        basis = pathlib.Path(self._tmp.name)
        self.fern = basis / 'fern.git'
        self.repo = basis / 'repo'
        git(basis, 'init', '-q', '--bare', '-b', 'main', str(self.fern))
        git(basis, 'init', '-q', '-b', 'main', str(self.repo))
        (self.repo / 'spiegel' / 'v1').mkdir(parents=True)
        for name, text in (('index.html', 'a'), ('app.apk', 'b'), ('spiegel/v1/stand.json', '{}')):
            (self.repo / name).write_text(text, encoding='utf-8')
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-q', '-m', 'Anfang')
        git(self.repo, 'remote', 'add', 'origin', str(self.fern))
        git(self.repo, 'push', '-q', '-u', 'origin', 'main')

    def tearDown(self):
        self._tmp.cleanup()

    def _fremde_aenderungen(self):
        (self.repo / 'index.html').write_text('geaendert', encoding='utf-8')
        (self.repo / 'app.apk').unlink()
        (self.repo / 'notiz.txt').write_text('x', encoding='utf-8')

    def _spiegel_aendern(self, text):
        (self.repo / 'spiegel' / 'v1' / 'stand.json').write_text(text, encoding='utf-8')
        (self.repo / 'spiegel' / 'v1' / '2027.json').write_text(text, encoding='utf-8')

    def _letzter_commit(self):
        return sorted(git(self.repo, 'show', '--name-only', '--format=', 'HEAD').split())

    def test_nur_spiegel_wird_committet(self):
        self._fremde_aenderungen()
        self._spiegel_aendern('{"a": 1}')
        self.assertTrue(lauf.committen(self.repo, 'Spiegel: Test', push=True))
        self.assertEqual(self._letzter_commit(), ['spiegel/v1/2027.json', 'spiegel/v1/stand.json'])
        self.assertEqual(git(self.repo, 'log', '-1', '--format=%an').strip(), 'github-actions[bot]')
        status = git(self.repo, 'status', '--porcelain')
        self.assertIn(' M index.html', status)
        self.assertIn(' D app.apk', status)
        self.assertIn('?? notiz.txt', status)
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD'), git(self.fern, 'rev-parse', 'main'))

    def test_ohne_aenderung_kein_commit(self):
        self._fremde_aenderungen()
        vorher = git(self.repo, 'rev-parse', 'HEAD')
        self.assertFalse(lauf.committen(self.repo, 'Spiegel: Test', push=True))
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD'), vorher)

    def test_hoechstens_ein_commit_je_lauf(self):
        self._spiegel_aendern('{"a": 2}')
        vorher = int(git(self.repo, 'rev-list', '--count', 'HEAD'))
        lauf.committen(self.repo, 'Spiegel: Test')
        self.assertEqual(int(git(self.repo, 'rev-list', '--count', 'HEAD')), vorher + 1)

    def test_fremd_gestagtes_verhindert_den_commit(self):
        self._fremde_aenderungen()
        git(self.repo, 'add', 'index.html')
        self._spiegel_aendern('{"a": 3}')
        vorher = git(self.repo, 'rev-parse', 'HEAD')
        self.assertFalse(lauf.committen(self.repo, 'Spiegel: Test'))
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD'), vorher)

    def test_pull_rebase_vor_dem_push(self):
        andere = pathlib.Path(self._tmp.name) / 'andere'
        git(pathlib.Path(self._tmp.name), 'clone', '-q', str(self.fern), str(andere))
        (andere / 'index.html').write_text('von Falk', encoding='utf-8')
        git(andere, 'commit', '-q', '-am', 'Webseite angepasst')
        git(andere, 'push', '-q')
        self._spiegel_aendern('{"a": 4}')
        self.assertTrue(lauf.committen(self.repo, 'Spiegel: Test', push=True))
        log = git(self.fern, 'log', '--format=%s', 'main').splitlines()
        self.assertEqual(log[:2], ['Spiegel: Test', 'Webseite angepasst'])

    def _stand(self, text):
        (self.repo / 'spiegel' / 'v1' / 'stand.json').write_text(text, encoding='utf-8')

    def test_nur_ausfall_ergibt_keinen_commit(self):
        self._stand('{"a": 1}')
        lauf.committen(self.repo, 'Spiegel: Grund')
        vorher = git(self.repo, 'rev-parse', 'HEAD')
        self._stand('{"a": 1, "ausfall": {"seit": "2026-12-11T12:00:00Z", "grund": "nicht erreichbar"}}')
        self.assertFalse(lauf.committen(self.repo, 'Spiegel: Test'))
        self._stand('{"a": 1, "ausfall": {"seit": "2026-12-11T12:00:00Z", "grund": "Zeitüberschreitung"}}')
        self.assertFalse(lauf.committen(self.repo, 'Spiegel: Test'))
        self._stand('{"a": 1}')
        self.assertFalse(lauf.committen(self.repo, 'Spiegel: Test'))
        self.assertEqual(git(self.repo, 'rev-parse', 'HEAD'), vorher)

    def test_ausfall_kommt_mit_einer_echten_aenderung_mit(self):
        self._stand('{"a": 1}')
        lauf.committen(self.repo, 'Spiegel: Grund')
        self._stand('{"a": 1, "lebenszeichen": "2026-12-17T12:00:00Z", "ausfall": {"seit": "x", "grund": "y"}}')
        self.assertTrue(lauf.committen(self.repo, 'Spiegel: Test'))
        self.assertIn('ausfall', git(self.repo, 'show', 'HEAD:spiegel/v1/stand.json'))

    def test_gescheiterter_push_meldet_false(self):
        git(self.repo, 'remote', 'set-url', 'origin', str(pathlib.Path(self._tmp.name) / 'gibt-es-nicht.git'))
        self._spiegel_aendern('{"a": 5}')
        with mock.patch.object(lauf.time, 'sleep'):
            self.assertFalse(lauf.committen(self.repo, 'Spiegel: Test', push=True))


if __name__ == '__main__':
    unittest.main()
