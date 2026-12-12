"""Quellenseite: Pflichtangaben nach CC BY 4.0 Abschnitt 3(a) in Deutsch und Englisch, gültige Links, „F1DB“ nur dort."""

import html.parser
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
SEITE = REPO / 'quellen.html'
BASIS = 'https://alonepard10501.github.io/fanica-fun/'
EXTERN = {'https://github.com/f1db/f1db', 'https://creativecommons.org/licenses/by/4.0/',
          'https://creativecommons.org/licenses/by/4.0/deed.de', 'https://creativecommons.org/licenses/by/4.0/deed.en'}


class _Leser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.bloecke, self._sprache, self.texte = [], {}, [], {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'a' and a.get('href'):
            self.links.append(a['href'])
        if a.get('data-sprache'):
            self._sprache.append((tag, a['data-sprache']))
            self.texte.setdefault(a['data-sprache'], '')
        elif self._sprache and tag == self._sprache[-1][0]:
            self._sprache.append((tag, None))

    def handle_endtag(self, tag):
        if self._sprache and tag == self._sprache[-1][0]:
            self._sprache.pop()

    def handle_data(self, data):
        for _, s in self._sprache:
            if s:
                self.texte[s] += data


def _lesen(pfad):
    p = _Leser()
    p.feed(pfad.read_text(encoding='utf-8'))
    return p


def _browser():
    kandidaten = [shutil.which(n) for n in ('msedge', 'chromium', 'chromium-browser', 'google-chrome')]
    kandidaten += [os.path.join(os.environ.get(v, ''), 'Microsoft', 'Edge', 'Application', 'msedge.exe')
                   for v in ('ProgramFiles(x86)', 'ProgramFiles')]
    return next((k for k in kandidaten if k and os.path.isfile(k)), None)


def _flach(text):
    return re.sub(r'\s+', ' ', text)


class Quellenseite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seite = _lesen(SEITE)
        cls.de = _flach(cls.seite.texte.get('de', ''))
        cls.en = _flach(cls.seite.texte.get('en', ''))

    def test_deutsch_und_englisch_mit_umschalter(self):
        self.assertGreater(len(self.de), 400)
        self.assertGreater(len(self.en), 400)
        roh = SEITE.read_text(encoding='utf-8')
        self.assertIn("sprache('de')", roh)
        self.assertIn("sprache('en')", roh)
        self.assertIn('fanica_sprache', roh)

    def test_pflichtangaben_deutsch(self):
        for teil in ('F1DB', 'Marcel Overdijk', 'CC BY 4.0', 'Creative Commons Namensnennung 4.0 International',
                     'verändert', 'Schreibweise der App', 'ohne Gewähr', 'Abschnitt 5', 'billigt',
                     'Inoffizielle Fan-App', 'keine Verbindung zur Formula One Group', 'Organisator'):
            self.assertIn(teil, self.de, teil)

    def test_pflichtangaben_englisch(self):
        for teil in ('F1DB', 'Marcel Overdijk', 'CC BY 4.0', 'Creative Commons Attribution 4.0 International',
                     'modified', 'spelling used in the app', 'as is', 'Section 5', 'endorse',
                     'Unofficial fan app', 'not associated with the Formula One Group', 'organiser'):
            self.assertIn(teil, self.en, teil)

    def test_pflichtlinks(self):
        for link in ('https://github.com/f1db/f1db', 'https://creativecommons.org/licenses/by/4.0/'):
            self.assertIn(link, self.seite.links)
        for datei in ('2026.json', '2027.json', 'stand.json'):
            self.assertIn(BASIS + 'spiegel/v1/' + datei, self.seite.links)

    def test_links_gueltig(self):
        for link in self.seite.links:
            if link.startswith(BASIS):
                ziel = link[len(BASIS):].split('#')[0] or 'index.html'
                self.assertTrue((REPO / ziel).is_file(), link)
            elif link.startswith('#'):
                continue
            else:
                self.assertIn(link, EXTERN, link)

    def test_keine_verworfene_quelle_kein_grand_prix(self):
        roh = SEITE.read_text(encoding='utf-8').lower()
        self.assertNotIn('wiki', roh)
        self.assertNotIn('grand prix', roh)

    def test_zeitbezug_ab_dem_update_vor_2027(self):
        for teil in ('ab dem App-Update vor der Saison 2027', 'Die derzeit im Store erhältliche Fassung'):
            self.assertIn(teil, self.de, teil)
        for teil in ('from the app update before the 2027 season', 'The version currently available in the stores'):
            self.assertIn(teil, self.en, teil)

    def test_aufzaehlung_vollstaendig(self):
        for teil in ('Fahrer', 'Teams', 'Startnummern', 'Sessionzeiten'):
            self.assertGreaterEqual(self.de.count(teil), 2, teil)
        for teil in ('drivers', 'teams', 'car numbers', 'session times'):
            self.assertGreaterEqual(self.en.count(teil), 2, teil)

    def test_startseite_verlinkt_die_quellenseite_im_fuss(self):
        roh = (REPO / 'index.html').read_text(encoding='utf-8')
        fuss = roh[roh.index('<footer>'):roh.index('</footer>')]
        self.assertEqual(roh.count('quellen.html'), 1)
        self.assertIn(f'href="{BASIS}quellen.html"', fuss)

    def test_fusslink_in_beiden_sprachen_uebersetzt(self):
        roh = (REPO / 'index.html').read_text(encoding='utf-8')
        fuss = roh[roh.index('<footer>'):roh.index('</footer>')]
        m = re.search(r'<a href="' + re.escape(BASIS) + r'quellen\.html" data-i="(\w+)">', fuss)
        self.assertIsNotNone(m)
        werte = {}
        for sprache in ('de', 'en'):
            block = roh[roh.index(f' {sprache}: {{'):]
            block = block[:block.index('\n },')] if '\n },' in block else block[:block.index('\n }')]
            treffer = re.search(r'\b' + m.group(1) + r':"([^"]+)"', block)
            self.assertIsNotNone(treffer, sprache)
            werte[sprache] = treffer.group(1)
        self.assertEqual(werte, {'de': 'Datenquellen &amp; Lizenzen', 'en': 'Data sources &amp; licences'})

    def test_sprachparameter_setzt_sich_in_beide_richtungen_durch(self):
        roh = SEITE.read_text(encoding='utf-8')
        self.assertNotRegex(roh, r'get\("lang"\)\s*===\s*"(de|en)"')
        self.assertIn('SPRACHEN.includes(', roh)

    @unittest.skipUnless(_browser(), 'kein Browser für den Lauf ohne Fenster')
    def test_sprachparameter_im_browser(self):
        url = SEITE.as_uri()
        with tempfile.TemporaryDirectory() as profil:
            def lang(suffix):
                r = subprocess.run([_browser(), '--headless=new', '--disable-gpu', f'--user-data-dir={profil}',
                                    '--dump-dom', url + suffix], capture_output=True, text=True, timeout=90,
                                   encoding='utf-8', errors='replace')
                treffer = re.search(r'<html lang="(\w+)"', r.stdout)
                if treffer is None:
                    self.skipTest('Browser ohne Fenster lieferte keine Seite')
                return treffer.group(1)
            self.assertEqual(lang('?lang=en'), 'en')
            self.assertEqual(lang(''), 'en')
            self.assertEqual(lang('?lang=de'), 'de')
            self.assertEqual(lang(''), 'de')

    def test_f1db_nur_auf_der_quellenseite(self):
        for p in REPO.rglob('*'):
            rel = p.relative_to(REPO)
            if not p.is_file() or rel.parts[0].startswith(('_', '.')) or p == SEITE:
                continue
            if p.suffix.lower() not in ('.html', '.md', '.json', '.txt', '.js'):
                continue
            text = p.read_text(encoding='utf-8', errors='replace')
            if rel.parts[:2] == ('spiegel', 'v1'):
                d = json.loads(text)
                d.pop('lizenz', None)
                text = json.dumps(d, ensure_ascii=False)
            self.assertNotIn('f1db', text.lower(), str(rel))


if __name__ == '__main__':
    unittest.main()
