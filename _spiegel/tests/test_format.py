"""Schema v1, Lizenzblock, Quellname nur im Lizenzblock, Archivformate der Quelle."""

import copy
import io
import json
import pathlib
import tarfile
import tempfile
import unittest
import zipfile

import hilfe
import f1db
import format as fmt


def _tgz(eintraege, kommentar=None):
    puffer = io.BytesIO()
    kopf = {'comment': kommentar} if kommentar else {}
    with tarfile.open(fileobj=puffer, mode='w:gz', format=tarfile.PAX_FORMAT, pax_headers=kopf) as t:
        for name, daten in eintraege.items():
            info = tarfile.TarInfo(name)
            info.size = len(daten)
            t.addfile(info, io.BytesIO(daten))
    return puffer.getvalue()


class Format(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d26 = hilfe.gebaut(2026)
        cls.d27 = hilfe.gebaut(2027)
        cls.probe = hilfe.json_laden(hilfe.FIXTURES / 'formatprobe.json')

    def test_schema_v1(self):
        for d in (self.d26, self.d27):
            self.assertEqual(fmt.schema_fehler(d), [])
            self.assertEqual(d['format'], 1)
        self.assertEqual(self.d26['saison'], 2026)
        self.assertRegex(self.d26['erzeugt'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')

    def test_schema_findet_fehler(self):
        d = copy.deepcopy(self.d26)
        del d['lizenz']['daten_link']
        d['rennen']['1']['ergebnis']['stand'] = 'irgendwie'
        d['kalender'][0]['stadt'] = ''
        self.assertGreaterEqual(len(fmt.schema_fehler(d)), 3)

    def test_kalender_folgt_dem_datum_nicht_der_nummer(self):
        d = copy.deepcopy(self.d26)
        neu = dict(d['kalender'][11], runde=24, stadt='Istanbul', datum='2026-08-09')
        d['kalender'].insert(11, neu)
        self.assertEqual(fmt.schema_fehler(d), [])
        d['kalender'].append(d['kalender'].pop(11))
        self.assertEqual(fmt.schema_fehler(d), ['kalender: nicht nach Datum geordnet'])
        neu['runde'] = 12
        d['kalender'].insert(11, d['kalender'].pop())
        self.assertEqual(fmt.schema_fehler(d), ['kalender: runden nicht eindeutig'])

    def test_quelle_nur_datensatz_oder_nachtrag(self):
        self.assertEqual(fmt.QUELLEN, ('datensatz', 'nachtrag'))
        for quelle in ('datensatz', 'nachtrag'):
            d = copy.deepcopy(self.d26)
            d['rennen']['1']['ergebnis']['quelle'] = quelle
            self.assertEqual(fmt.schema_fehler(d), [])
        d = copy.deepcopy(self.d26)
        d['rennen']['1']['ergebnis']['quelle'] = 'fremd'
        self.assertEqual(len(fmt.schema_fehler(d)), 1)

    def test_lizenzblock_vollstaendig(self):
        l = self.d26['lizenz']
        for k in ('urheber', 'lizenz', 'lizenz_link', 'veraendert', 'daten_link', 'gewaehrleistung'):
            self.assertTrue(l.get(k, '').strip(), k)
        self.assertIn('CC BY 4.0', l['lizenz'])
        self.assertTrue(l['lizenz_link'].startswith('https://creativecommons.org/licenses/by/4.0'))
        self.assertTrue(l['daten_link'].startswith('https://'))

    def test_quellname_nur_im_lizenzblock(self):
        for d in (self.d26, self.d27):
            ohne = {k: v for k, v in d.items() if k != 'lizenz'}
            self.assertNotIn('f1db', json.dumps(ohne, ensure_ascii=False).lower())
            self.assertIn('F1DB', json.dumps(d['lizenz'], ensure_ascii=False))

    def test_folgejahr_ohne_uhrzeiten(self):
        self.assertEqual(len(self.d27['kalender']), 24)
        k = self.d27['kalender'][0]
        self.assertEqual(k['datum'], '2027-03-14')
        self.assertIsNone(k['rennen'])
        self.assertIsNone(k['quali'])
        self.assertEqual(k['quali_datum'], '2027-03-13')
        self.assertTrue(all(s['zeit'] is None for s in k['sessions']))
        self.assertEqual(self.d27['rennen'], {})
        self.assertEqual(self.d27['wm'], {'fahrer': [], 'teams': []})
        self.assertGreaterEqual(len(self.d27['fahrer']), 20)

    def test_wm_stand(self):
        wm = self.d26['wm']
        self.assertEqual(wm['fahrer'][0], {'platz': 1, 'name': 'Antonelli', 'team': 'Mercedes', 'punkte': 442})
        self.assertEqual(wm['teams'][0], {'platz': 1, 'team': 'Mercedes', 'punkte': 736})

    def test_wann_bleibt_bei_gleichem_block(self):
        spaeter = hilfe.gebaut(2026, alt=self.d26, jetzt='2026-12-11T08:00:00Z')
        self.assertEqual(spaeter['rennen'], self.d26['rennen'])
        geaendert = copy.deepcopy(self.d26)
        geaendert['rennen']['2']['ergebnis']['plaetze'][0]['zeit'] = 'x'
        neu = hilfe.gebaut(2026, alt=geaendert, jetzt='2026-12-11T08:00:00Z')
        self.assertEqual(neu['rennen']['2']['ergebnis']['wann'], '2026-12-11T08:00:00Z')
        self.assertEqual(neu['rennen']['1']['ergebnis']['wann'], hilfe.JETZT)

    def test_schreiben_nur_bei_aenderung(self):
        with tempfile.TemporaryDirectory() as tmp:
            ziel = pathlib.Path(tmp)
            a = hilfe.abgleich.lauf(ziel, {2026: hilfe.saison_roh(2026), 2027: hilfe.saison_roh(2027)}, hilfe.TABELLEN, hilfe.JETZT)
            self.assertEqual(a, {2026: 'geschrieben', 2027: 'geschrieben'})
            vorher = {p.name: p.read_bytes() for p in ziel.iterdir()}
            self.assertEqual(sorted(vorher), ['2026.json', '2027.json', 'stand.json'])
            b = hilfe.abgleich.lauf(ziel, {2026: hilfe.saison_roh(2026)}, hilfe.TABELLEN, '2026-12-11T08:00:00Z')
            self.assertEqual(b, {2026: 'unveraendert'})
            self.assertEqual(vorher, {p.name: p.read_bytes() for p in ziel.iterdir()})
            stand = hilfe.json_laden(ziel / 'stand.json')
            self.assertEqual(stand['format'], 1)
            self.assertEqual([s['saison'] for s in stand['saisons']], [2026, 2027])
            self.assertNotIn('f1db', json.dumps({k: v for k, v in stand.items() if k != 'lizenz'}).lower())

    def test_release_archive_tgz_und_zip(self):
        inhalt = json.dumps({'races': [], 'seasons': []}).encode()
        tgz = _tgz({'package/package.json': b'{}', 'package/data/f1db.json': inhalt})
        self.assertEqual(f1db.release_aus_archiv(tgz, 'f1db-json-single.tgz'), {'races': [], 'seasons': []})
        puffer = io.BytesIO()
        with zipfile.ZipFile(puffer, 'w') as z:
            z.writestr('f1db.json', inhalt)
        self.assertEqual(f1db.release_aus_archiv(puffer.getvalue(), 'f1db-json-single.zip'), {'races': [], 'seasons': []})

    def test_roh_archiv_lesen(self):
        tgz = _tgz({
            'f1db-f1db-abc1234/src/data/seasons/2026/races/01-australia/race.yml': b'round: 1\n',
            'f1db-f1db-abc1234/src/data/drivers/x.yml': b'id: x\n',
            'f1db-f1db-abc1234/src/data/seasons/1999/races/01-x/race.yml': b'round: 1\n',
            'f1db-f1db-abc1234/README.md': b'x',
        })
        dateien, stand = f1db.roh_aus_archiv(tgz, {2026})
        self.assertEqual(stand, 'abc1234')
        self.assertEqual(sorted(dateien), ['drivers/x.yml', 'seasons/2026/races/01-australia/race.yml'])

    def test_roh_archiv_mit_pax_kommentar(self):
        commit = 'be0925ba638aae1cf02879948f8c54029ee67043'
        tgz = _tgz({'f1db-main/src/data/seasons/2026/races/01-australia/race.yml': b'round: 1\n'}, commit)
        dateien, stand = f1db.roh_aus_archiv(tgz, {2026})
        self.assertEqual(stand, commit[:12])
        self.assertEqual(sorted(dateien), ['seasons/2026/races/01-australia/race.yml'])
        self.assertEqual(self.probe['roh']['wurzel_im_archiv'], 'f1db-main/src/data/')

    def test_beste_quali_zeit_q3_vor_q2_vor_q1(self):
        race = 'round: 1\ndate: 2026-03-08\ntime: 04:00\ncircuitId: melbourne\n'
        quali = (
            '- position: 1\n  driverNumber: 63\n  driverId: a\n  constructorId: t\n'
            '  q1: "1:20.000"\n  q2: "1:19.000"\n  q3: "1:18.000"\n'
            '- position: 2\n  driverNumber: 12\n  driverId: b\n  constructorId: t\n'
            '  q1: "1:20.500"\n  q2: "1:19.500"\n  q3:\n'
            '- position: 3\n  driverNumber: 16\n  driverId: c\n  constructorId: u\n'
            '  q1: "1:21.000"\n  q2:\n  q3:\n'
        )
        dateien = {
            'seasons/2026/races/01-australia/race.yml': race,
            'seasons/2026/races/01-australia/qualifying-results.yml': quali,
        }
        s = f1db.aus_roh(dateien, 2026)
        self.assertEqual([e['zeit'] for e in s['rennen'][0]['quali']], ['1:18.000', '1:19.500', '1:21.000'])
        echt = hilfe.gebaut(2026)['rennen']['1']['quali']['plaetze']
        self.assertEqual(echt[0]['zeit'], '1:18.518')

    def test_pruefsumme(self):
        daten = b'abc'
        summen = 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad *f1db-json-single.tgz\n'
        self.assertTrue(f1db.pruefsumme_passt(daten, 'f1db-json-single.tgz', summen))
        self.assertFalse(f1db.pruefsumme_passt(b'abd', 'f1db-json-single.tgz', summen))
        self.assertFalse(f1db.pruefsumme_passt(daten, 'andere.tgz', summen))

    def test_formatprobe_belegt_die_pfade_des_lesers(self):
        roh = self.probe['roh']
        self.assertTrue(set(f1db.RENNDATEIEN) <= set(roh['dateien_je_rennen_2026']))
        self.assertIn('race.yml', roh['dateien_je_rennen_2027'])
        self.assertEqual(len(roh['rennordner_2026']), 23)
        self.assertTrue(all(o[:2].isdigit() and o[2] == '-' for o in roh['rennordner_2026']))
        for name, felder in f1db.FELDER.items():
            self.assertTrue(set(felder) <= set(roh['felder'][name]), name)
        rel = self.probe['release']
        self.assertEqual(rel['v2027.0.0-alpha1']['smile'], [])
        self.assertIn('package/data/f1db.json', rel['v2027.0.0-alpha1']['inhalt_tgz'])
        self.assertIn(f1db.RELEASE_ASSET, rel['v2027.0.0-alpha1']['assets_json'])
        self.assertIn(f1db.RELEASE_ASSET, rel['v2026.23.0']['assets_json'])


if __name__ == '__main__':
    unittest.main()
